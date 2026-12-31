import asyncio
import html
import random
import re
import secrets
import time
from contextlib import suppress

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

import state
from config import (
    BJ_COOLDOWN,
    BJ_MAX_BET,
    BJ_MIN_BET,
    BJ_RANKS,
    BJ_RANK_NAMES,
    BJ_SUITS,
    BJ_TIMEOUT,
    CASE_BASIC_PRICE,
    CASE_COOLDOWN,
    CASE_INFO,
    CASE_PREMIUM_PRICE,
    CASE_SELECT_TIMEOUT,
    DICE_ANIMATION_DELAY,
    DICE_COOLDOWN,
    DICE_MAX_BET,
    DICE_MIN_BET,
    DICE_MULTIPLIERS,
    MINES_COOLDOWN,
    MINES_GRID_DIM,
    MINES_GRID_SIZE,
    MINES_HOUSE_EDGE,
    MINES_MAX_BET,
    MINES_MIN_BET,
    MINES_MIN_CASHOUT_MOVES,
    MINES_OPTIONS,
    MINES_TIMEOUT,
    ROPE_BREAK_CHANCE,
    ROPE_COOLDOWN,
    ROPE_HOUSE_EDGE,
    ROPE_MAX_BET,
    ROPE_MIN_BET,
    ROPE_MIN_CASHOUT_STEPS,
    ROPE_TIMEOUT,
    TOWER_COOLDOWN,
    TOWER_HOUSE_EDGE,
    TOWER_MAX_BET,
    TOWER_MIN_BET,
    TOWER_MIN_CASHOUT_FLOOR,
    TOWER_MODES,
    TOWER_TIMEOUT,
    WHEEL_COLORS,
    WHEEL_COLOR_ALIASES,
    WHEEL_COOLDOWN,
    WHEEL_MAX_BET,
    WHEEL_MIN_BET,
    WHEEL_SECTORS,
)
from db import (
    apply_casino_round_db,
    credit_payout_db,
    get_larp_level,
    get_stat_ts,
    record_game_loss_db,
    start_game_db,
    upsert_chat,
)
from utils import (
    cleanup_expired_mines,
    cleanup_expired_roulettes,
    cleanup_expired_towers,
    clear_temp_warn,
    delete_message_safe,
    find_active_game,
    format_delta,
    format_remaining,
    get_active_block_reason,
    send_cooldown_reply,
    send_temp_warn,
)

router = Router()

def create_bj_deck() -> list[tuple[str, str]]:
    deck = [(rank, suit) for suit in BJ_SUITS for rank in BJ_RANKS]
    random.shuffle(deck)
    return deck


def bj_card_points(hand: list[tuple[str, str]]) -> tuple[list[int], int]:
    face_values = {"J": 2, "Q": 3, "K": 4}
    values = []
    ace_indexes = []
    for i, (rank, _) in enumerate(hand):
        if rank in face_values:
            values.append(face_values[rank])
        elif rank == "A":
            values.append(11)
            ace_indexes.append(i)
        else:
            values.append(int(rank))

    total = sum(values)
    for idx in ace_indexes:
        if total <= 21:
            break
        values[idx] = 1
        total -= 10
    return values, total


def bj_hand_value(hand: list[tuple[str, str]]) -> int:
    return bj_card_points(hand)[1]


def format_bj_cards(hand: list[tuple[str, str]]) -> str:
    values, total = bj_card_points(hand)
    cards = "  ".join(
        f"<code>{BJ_RANK_NAMES.get(r, r)}{s}</code>" for r, s in hand
    )
    if len(values) > 1:
        expr = " + ".join(map(str, values))
        return f"{cards}\n<i>({expr} = {total})</i>"
    return cards


def format_bj_board(game: dict) -> tuple[str, InlineKeyboardMarkup]:
    game_id = game["game_id"]
    safe_name = html.escape(game["user_name"])
    p_val = bj_hand_value(game["player_hand"])
    d_open_val = bj_hand_value(game["dealer_hand"])

    text = (
        f"🃏 <b>Очко (21)</b> | Игрок: <b>{safe_name}</b>\n"
        f"Ставка: <b>{game['amount']} Lp</b>\n\n"
        f"🎩 <b>Дилер</b> ({d_open_val}):\n"
        f"{format_bj_cards(game['dealer_hand'])}\n\n"
        f"👤 <b>Твои карты</b> ({p_val}):\n"
        f"{format_bj_cards(game['player_hand'])}"
    )

    buttons = [
        [
            InlineKeyboardButton(text="🃏 Ещё", callback_data=f"bj_hit:{game_id}"),
            InlineKeyboardButton(text="✋ Хватит", callback_data=f"bj_stand:{game_id}"),
        ]
    ]

    return text, InlineKeyboardMarkup(inline_keyboard=buttons)


async def resolve_bj_game(
    bot: Bot,
    game: dict,
    auto_stand: bool = False,
) -> None:
    chat_id = game["chat_id"]
    message_id = game.get("message_id")
    if not message_id:
        return

    deck = game["deck"]
    dealer_hand = game["dealer_hand"]
    player_hand = game["player_hand"]

    while bj_hand_value(dealer_hand) < 17 and deck:
        dealer_hand.append(deck.pop())

    p_val = bj_hand_value(player_hand)
    d_val = bj_hand_value(dealer_hand)
    amount = game["amount"]
    balance_before = game["balance_before"]
    safe_name = html.escape(game["user_name"])

    note = ""
    if auto_stand:
        note = "⏰ <i>Время вышло — ход передан дилеру автоматически.</i>\n"

    if d_val > 21 or p_val > d_val:
        payout = amount * 2
        new_balance = credit_payout_db(
            chat_id, game["user_id"], game["user_name"], payout, count_win=True
        )
        reason = "У дилера перебор!" if d_val > 21 else "Ты обыграл дилера!"
        outcome_line = (
            f"🏆 <b>Победа! {reason}</b>\n"
            f"💰 Выплата: <b>{payout} Lp</b> (<b>+{amount} Lp</b>)"
        )
    elif p_val == d_val:
        new_balance = credit_payout_db(
            chat_id, game["user_id"], game["user_name"], amount, count_win=False
        )
        outcome_line = (
            f"🤝 <b>Ничья!</b>\n"
            f"💰 Ставка возвращена: <b>{amount} Lp</b>"
        )
    else:
        record_game_loss_db(chat_id, game["user_id"], amount)
        new_balance = get_larp_level(chat_id, game["user_id"])
        outcome_line = (
            f"💀 <b>Дилер победил!</b>\n"
            f"💸 Проигрыш: <b>-{amount} Lp</b>"
        )

    text = (
        f"🃏 <b>Очко (21)</b> | Игрок: <b>{safe_name}</b>\n"
        f"Ставка: <b>{amount} Lp</b>\n"
        f"{note}\n"
        f"🎩 <b>Дилер</b> ({d_val}):\n"
        f"{format_bj_cards(dealer_hand)}\n\n"
        f"👤 <b>Твои карты</b> ({p_val}):\n"
        f"{format_bj_cards(player_hand)}\n\n"
        f"{outcome_line}\n"
        f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
    )
    with suppress(TelegramAPIError):
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=text,
            reply_markup=None,
        )


async def bj_timeout_worker(
    bot: Bot, game_id: str, action_token: str, delay: int
) -> None:
    await asyncio.sleep(delay)
    game = state.active_bj.get(game_id)
    if not game or game.get("action_token") != action_token or game.get("locked"):
        return

    game = state.active_bj.pop(game_id, None)
    if not game:
        return

    await resolve_bj_game(bot, game, auto_stand=True)


def schedule_bj_timeout(bot: Bot, game: dict, delay: int = BJ_TIMEOUT) -> None:
    token = secrets.token_hex(4)
    game["action_token"] = token
    task = asyncio.create_task(
        bj_timeout_worker(bot, game["game_id"], token, delay)
    )
    state.background_tasks.add(task)
    task.add_done_callback(state.background_tasks.discard)


def calc_mines_multiplier(mines_count: int, opened_count: int) -> float:
    if opened_count <= 0:
        return 1.0
    mult = 1.0
    for i in range(opened_count):
        mult *= (MINES_GRID_SIZE - i) / (MINES_GRID_SIZE - mines_count - i)
    return max(1.01, round(mult * (1.0 - MINES_HOUSE_EDGE), 2))


def format_mines_config_message(
    game_id: str, user_name: str, amount: int
) -> tuple[str, InlineKeyboardMarkup]:
    safe_name = html.escape(user_name)
    text = (
        f"💣 <b>Мины</b> | Игрок: <b>{safe_name}</b>\n"
        f"Ставка: <b>{amount} Lp</b> | Поле: <b>{MINES_GRID_DIM}×{MINES_GRID_DIM}</b>\n"
        f"Вывод выигрыша доступен со <b>{MINES_MIN_CASHOUT_MOVES}-го хода</b>.\n\n"
        f"Выбери количество мин (больше мин — выше множитель):"
    )
    option_buttons = []
    for m in MINES_OPTIONS:
        min_mult = calc_mines_multiplier(m, MINES_MIN_CASHOUT_MOVES)
        option_buttons.append(
            InlineKeyboardButton(
                text=f"{m} (от x{min_mult:.2f})",
                callback_data=f"mines_cfg:{game_id}:{m}",
            )
        )
    if len(option_buttons) <= 3:
        rows = [option_buttons]
    else:
        rows = [
            option_buttons[i : i + 2] for i in range(0, len(option_buttons), 2)
        ]
    rows.append(
        [
            InlineKeyboardButton(
                text="❌ Отмена",
                callback_data=f"mines_cancel:{game_id}",
            )
        ]
    )
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


def render_mines_reveal(
    mines: set[int], opened: set[int], exploded_idx: int | None = None
) -> str:
    rows = []
    for r in range(MINES_GRID_DIM):
        row_cells = []
        for c in range(MINES_GRID_DIM):
            idx = r * MINES_GRID_DIM + c
            if idx == exploded_idx:
                row_cells.append("💥")
            elif idx in mines:
                row_cells.append("💣")
            elif idx in opened:
                row_cells.append("💎")
            else:
                row_cells.append("⬜")
        rows.append("".join(row_cells))
    return "\n".join(rows)


def format_mines_board(game: dict) -> tuple[str, InlineKeyboardMarkup]:
    game_id = game["game_id"]
    safe_name = html.escape(game["user_name"])
    amount = game["amount"]
    mines_count = game["mines_count"]
    opened = game["opened"]
    opened_count = len(opened)
    total_safe = MINES_GRID_SIZE - mines_count

    current_mult = calc_mines_multiplier(mines_count, opened_count)
    current_payout = round(amount * current_mult) if opened_count > 0 else amount
    next_mult = (
        calc_mines_multiplier(mines_count, opened_count + 1)
        if opened_count < total_safe
        else current_mult
    )

    lines = [
        f"💣 <b>Мины</b> | Игрок: <b>{safe_name}</b>",
        f"Ставка: <b>{amount} Lp</b> | Мин на поле: <b>{mines_count}</b>",
        f"Открыто: <b>{opened_count}/{total_safe}</b>",
    ]
    if opened_count >= MINES_MIN_CASHOUT_MOVES:
        lines.append(
            f"Текущий выигрыш: <b>{current_payout} Lp</b> (x{current_mult:.2f})"
        )
    elif opened_count > 0:
        left = MINES_MIN_CASHOUT_MOVES - opened_count
        lines.append(
            f"🔒 Вывод со {MINES_MIN_CASHOUT_MOVES}-го хода (открой ещё <b>{left}</b>)"
        )
    lines.append(f"Следующая клетка: <b>x{next_mult:.2f}</b>")

    keyboard_rows = []
    for r in range(MINES_GRID_DIM):
        row = []
        for c in range(MINES_GRID_DIM):
            idx = r * MINES_GRID_DIM + c
            cell_label = "💎" if idx in opened else "⬜"
            row.append(
                InlineKeyboardButton(
                    text=cell_label,
                    callback_data=f"mines_open:{game_id}:{idx}",
                )
            )
        keyboard_rows.append(row)

    if opened_count >= MINES_MIN_CASHOUT_MOVES:
        keyboard_rows.append(
            [
                InlineKeyboardButton(
                    text=f"💰 Забрать {current_payout} Lp (x{current_mult:.2f})",
                    callback_data=f"mines_cashout:{game_id}",
                )
            ]
        )

    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=keyboard_rows)


async def mines_timeout_worker(
    bot: Bot, game_id: str, action_token: str, delay: int
) -> None:
    await asyncio.sleep(delay)
    game = state.active_mines.get(game_id)
    if not game or game.get("action_token") != action_token:
        return

    game = state.active_mines.pop(game_id, None)
    if not game or not game.get("message_id"):
        return

    chat_id = game["chat_id"]
    message_id = game["message_id"]
    safe_name = html.escape(game["user_name"])

    if game["stage"] == "choosing_mines":
        with suppress(TelegramAPIError):
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text="⌛ Время на выбор количества мин истекло.",
                reply_markup=None,
            )
        return

    opened_count = len(game["opened"])
    amount = game["amount"]
    balance_before = game["balance_before"]
    reveal = render_mines_reveal(game["mines"], game["opened"])

    if opened_count >= MINES_MIN_CASHOUT_MOVES:
        mult = calc_mines_multiplier(game["mines_count"], opened_count)
        payout = round(amount * mult)
        new_balance = credit_payout_db(
            chat_id, game["user_id"], game["user_name"], payout, count_win=True
        )
        profit = payout - amount
        text = (
            f"⏰ <b>Время вышло — выигрыш забран автоматически!</b>\n"
            f"Игрок: <b>{safe_name}</b> | Мин: <b>{game['mines_count']}</b> | x{mult:.2f}\n\n"
            f"{reveal}\n\n"
            f"💰 Выплата: <b>{payout} Lp</b> ({format_delta(profit)})\n"
            f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
        )
    elif opened_count == 0:
        new_balance = credit_payout_db(
            chat_id, game["user_id"], game["user_name"], amount, count_win=False
        )
        text = (
            f"⌛ <b>Время игры в мины истекло</b>\n"
            f"Игрок <b>{safe_name}</b> не открыл ни одной клетки — ставка <b>{amount} Lp</b> возвращена.\n"
            f"Баланс: <b>{new_balance} Lp</b>"
        )
    else:
        record_game_loss_db(chat_id, game["user_id"], amount)
        new_balance = get_larp_level(chat_id, game["user_id"])
        text = (
            f"⌛ <b>Время игры в мины истекло</b>\n"
            f"Игрок <b>{safe_name}</b> не дошёл до {MINES_MIN_CASHOUT_MOVES}-го хода — "
            f"ставка <b>{amount} Lp</b> сгорела.\n\n"
            f"{reveal}\n\n"
            f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
        )

    with suppress(TelegramAPIError):
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=text,
            reply_markup=None,
        )


def schedule_mines_timeout(bot: Bot, game: dict, delay: int = MINES_TIMEOUT) -> None:
    token = secrets.token_hex(4)
    game["action_token"] = token
    task = asyncio.create_task(
        mines_timeout_worker(bot, game["game_id"], token, delay)
    )
    state.background_tasks.add(task)
    task.add_done_callback(state.background_tasks.discard)


def calc_tower_multiplier(mode: str, passed_floors: int) -> float:
    if passed_floors <= 0:
        return 1.0
    cfg = TOWER_MODES[mode]
    doors = cfg["doors"]
    traps = cfg["traps"]
    mult = 1.0
    for i in range(passed_floors):
        mult *= doors[i] / (doors[i] - traps)
    return round(mult * (1.0 - TOWER_HOUSE_EDGE), 2)


def render_tower_reveal(
    game: dict, exploded: tuple[int, int] | None = None
) -> str:
    cfg = TOWER_MODES.get(game.get("mode", "tower"), TOWER_MODES["tower"])
    doors = cfg["doors"]
    lines = []
    for floor in range(len(doors), 0, -1):
        trap_door = game["traps"][floor - 1]
        cells = []
        for door in range(doors[floor - 1]):
            if exploded == (floor, door):
                cells.append("💥")
            elif door == trap_door:
                cells.append("💣")
            elif floor <= game["floor"] and game["opened"].get(floor) == door:
                cells.append("💎")
            else:
                cells.append("⬜")
        lines.append(f"{floor}| " + "".join(cells))
    return "\n".join(lines)


def format_tower_board(game: dict) -> tuple[str, InlineKeyboardMarkup]:
    game_id = game["game_id"]
    mode = game.get("mode", "tower")
    cfg = TOWER_MODES.get(mode, TOWER_MODES["tower"])
    doors = cfg["doors"]
    total_floors = len(doors)
    min_cashout_floor = cfg.get("min_cashout_floor", TOWER_MIN_CASHOUT_FLOOR)
    safe_name = html.escape(game["user_name"])
    amount = game["amount"]
    passed = game["floor"]
    current_floor = passed + 1

    lines = [
        f"{cfg['emoji']} <b>{cfg['name']}</b> | Игрок: <b>{safe_name}</b>",
        f"Ставка: <b>{amount} Lp</b> | Этаж: <b>{passed}/{total_floors}</b>",
    ]
    if passed >= min_cashout_floor:
        mult = calc_tower_multiplier(mode, passed)
        payout = round(amount * mult)
        lines.append(f"Текущий выигрыш: <b>{payout} Lp</b> (x{mult:.2f})")
    elif passed > 0:
        left = min_cashout_floor - passed
        lines.append(
            f"🔒 Вывод со {min_cashout_floor}-го этажа (пройди ещё {left})"
        )
    else:
        lines.append("Выбери одну из дверей на текущем этаже:")
    if passed < total_floors:
        next_mult = calc_tower_multiplier(mode, passed + 1)
        lines.append(f"Следующий этаж: <b>x{next_mult:.2f}</b>")

    rows = []
    for floor in range(total_floors, 0, -1):
        row = []
        for door in range(doors[floor - 1]):
            callback_data = f"tower_open:{game_id}:{floor}:{door}"
            if floor == current_floor:
                label = "🚪"
            elif floor <= passed:
                label = "💎" if game["opened"].get(floor) == door else "⬜"
            else:
                label = "🔒"
            row.append(
                InlineKeyboardButton(text=label, callback_data=callback_data)
            )
        rows.append(row)

    if passed >= min_cashout_floor:
        mult = calc_tower_multiplier(mode, passed)
        payout = round(amount * mult)
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"💰 Забрать {payout} Lp (x{mult:.2f})",
                    callback_data=f"tower_cashout:{game_id}",
                )
            ]
        )

    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


async def tower_timeout_worker(
    bot: Bot, game_id: str, action_token: str, delay: int
) -> None:
    await asyncio.sleep(delay)
    game = state.active_towers.get(game_id)
    if (
        not game
        or game.get("action_token") != action_token
        or game.get("locked")
    ):
        return

    game = state.active_towers.pop(game_id, None)
    if not game or not game.get("message_id"):
        return

    chat_id = game["chat_id"]
    message_id = game["message_id"]

    if game["stage"] == "choosing_mode":
        with suppress(TelegramAPIError):
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text="⌛ Время на выбор режима истекло.",
                reply_markup=None,
            )
        return

    mode = game.get("mode", "tower")
    cfg = TOWER_MODES.get(mode, TOWER_MODES["tower"])
    total_floors = len(cfg["doors"])
    min_cashout_floor = cfg.get("min_cashout_floor", TOWER_MIN_CASHOUT_FLOOR)
    safe_name = html.escape(game["user_name"])
    amount = game["amount"]
    balance_before = game["balance_before"]
    passed = game["floor"]

    if passed >= min_cashout_floor:
        mult = calc_tower_multiplier(mode, passed)
        payout = round(amount * mult)
        new_balance = credit_payout_db(
            chat_id, game["user_id"], game["user_name"], payout, count_win=True
        )
        profit = payout - amount
        reveal = render_tower_reveal(game)
        text = (
            f"⏰ <b>Время вышло — выигрыш забран автоматически!</b>\n"
            f"Игрок: <b>{safe_name}</b> | {cfg['emoji']} {cfg['name']} | "
            f"Этаж: <b>{passed}/{total_floors}</b> | <b>x{mult:.2f}</b>\n\n"
            f"{reveal}\n\n"
            f"💰 Выплата: <b>{payout} Lp</b> ({format_delta(profit)})\n"
            f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
        )
    elif passed == 0:
        new_balance = credit_payout_db(
            chat_id, game["user_id"], game["user_name"], amount, count_win=False
        )
        text = (
            f"⌛ <b>Время игры в башню истекло</b>\n"
            f"Игрок <b>{safe_name}</b> не прошёл ни одного этажа — "
            f"ставка <b>{amount} Lp</b> возвращена.\n"
            f"Баланс: <b>{new_balance} Lp</b>"
        )
    else:
        record_game_loss_db(chat_id, game["user_id"], amount)
        new_balance = get_larp_level(chat_id, game["user_id"])
        reveal = render_tower_reveal(game)
        text = (
            f"⌛ <b>Время игры в башню истекло</b>\n"
            f"Игрок <b>{safe_name}</b> не дошёл до {min_cashout_floor}-го этажа — "
            f"ставка <b>{amount} Lp</b> сгорела.\n\n"
            f"{reveal}\n\n"
            f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
        )

    with suppress(TelegramAPIError):
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=text,
            reply_markup=None,
        )


def schedule_tower_timeout(
    bot: Bot, game: dict, delay: int = TOWER_TIMEOUT
) -> None:
    token = secrets.token_hex(4)
    game["action_token"] = token
    task = asyncio.create_task(
        tower_timeout_worker(bot, game["game_id"], token, delay)
    )
    state.background_tasks.add(task)
    task.add_done_callback(state.background_tasks.discard)


def calc_rope_multiplier(steps: int) -> float:
    if steps <= 0:
        return 1.0
    try:
        mult = ((1.0 / (1.0 - ROPE_BREAK_CHANCE)) ** steps) * (
            1.0 - ROPE_HOUSE_EDGE
        )
    except OverflowError:
        return float("inf")
    return round(mult, 2)


def render_rope_scale(steps: int, snapped: bool = False) -> str:
    lines = []
    if snapped:
        lines.append(f"{steps + 1}| 💥 Обрыв!")
    else:
        next_mult = calc_rope_multiplier(steps + 1)
        lines.append(f"{steps + 1}| ┆  (x{next_mult:.2f})")
        if steps > 0:
            lines.append(f"{steps}| 🧗 x{calc_rope_multiplier(steps):.2f}")

    lower = max(1, steps - 5)
    if snapped:
        for i in range(steps, lower - 1, -1):
            lines.append(f"{i}| │")
    else:
        for i in range(steps - 1, lower - 1, -1):
            lines.append(f"{i}| │")

    if steps > 6:
        lines.append(f"⋮ (ниже ещё {steps - 6} м)")

    lines.append("0| 🧗 Старт" if steps == 0 else "0| 🏁 Старт")

    return "\n".join(lines)


def format_rope_board(game: dict) -> tuple[str, InlineKeyboardMarkup]:
    game_id = game["game_id"]
    safe_name = html.escape(game["user_name"])
    amount = game["amount"]
    steps = game["steps"]
    break_pct = round(ROPE_BREAK_CHANCE * 100)

    lines = [
        f"🧗 <b>Верёвка</b> | Игрок: <b>{safe_name}</b>",
        f"Ставка: <b>{amount} Lp</b> | Пройдено шагов: <b>{steps}</b>",
        f"Шанс обрыва: {break_pct}%",
    ]
    if steps >= ROPE_MIN_CASHOUT_STEPS:
        mult = calc_rope_multiplier(steps)
        payout = round(amount * mult)
        lines.append(f"Текущий выигрыш: <b>{payout} Lp</b> (x{mult:.2f})")
    next_mult = calc_rope_multiplier(steps + 1)
    lines.append(f"Множитель следующего шага: <b>x{next_mult:.2f}</b>")
    lines.append("")
    lines.append(render_rope_scale(steps))

    rows = []
    if steps == 0:
        rows.append(
            [
                InlineKeyboardButton(
                    text="🧗 Лезть вверх",
                    callback_data=f"rope_climb:{game_id}",
                )
            ]
        )
    else:
        mult = calc_rope_multiplier(steps)
        payout = round(amount * mult)
        rows.append(
            [
                InlineKeyboardButton(
                    text="🧗 Лезть дальше",
                    callback_data=f"rope_climb:{game_id}",
                )
            ]
        )
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"💰 Забрать {payout} Lp (x{mult:.2f})",
                    callback_data=f"rope_cashout:{game_id}",
                )
            ]
        )

    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


async def rope_timeout_worker(
    bot: Bot, game_id: str, action_token: str, delay: int
) -> None:
    await asyncio.sleep(delay)
    game = state.active_ropes.get(game_id)
    if (
        not game
        or game.get("action_token") != action_token
        or game.get("locked")
    ):
        return

    game = state.active_ropes.pop(game_id, None)
    if not game or not game.get("message_id"):
        return

    chat_id = game["chat_id"]
    message_id = game["message_id"]
    safe_name = html.escape(game["user_name"])
    amount = game["amount"]
    balance_before = game["balance_before"]
    steps = game["steps"]

    if steps >= ROPE_MIN_CASHOUT_STEPS:
        mult = calc_rope_multiplier(steps)
        payout = round(amount * mult)
        new_balance = credit_payout_db(
            chat_id, game["user_id"], game["user_name"], payout, count_win=True
        )
        profit = payout - amount
        scale = render_rope_scale(steps)
        text = (
            f"⏰ <b>Время вышло — выигрыш забран автоматически!</b>\n"
            f"Игрок: <b>{safe_name}</b> | 🧗 Верёвка | "
            f"Шагов: <b>{steps}</b> | <b>x{mult:.2f}</b>\n\n"
            f"{scale}\n\n"
            f"💰 Выплата: <b>{payout} Lp</b> ({format_delta(profit)})\n"
            f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
        )
    else:
        new_balance = credit_payout_db(
            chat_id, game["user_id"], game["user_name"], amount, count_win=False
        )
        text = (
            f"⌛ <b>Время игры в верёвку истекло</b>\n"
            f"Игрок <b>{safe_name}</b> не сделал ни одного рывка — "
            f"ставка <b>{amount} Lp</b> возвращена.\n"
            f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
        )

    with suppress(TelegramAPIError):
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=text,
            reply_markup=None,
        )


def schedule_rope_timeout(
    bot: Bot, game: dict, delay: int = ROPE_TIMEOUT
) -> None:
    token = secrets.token_hex(4)
    game["action_token"] = token
    task = asyncio.create_task(
        rope_timeout_worker(bot, game["game_id"], token, delay)
    )
    state.background_tasks.add(task)
    task.add_done_callback(state.background_tasks.discard)


@router.message(
    Command("bj", "ochko", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_bj(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    now_ts = time.time()
    now_mono = time.monotonic()

    last_ts = get_stat_ts(chat_id, user.id, "last_bj")
    elapsed = now_ts - last_ts
    if elapsed < BJ_COOLDOWN:
        await send_cooldown_reply(message, bot, "bj", BJ_COOLDOWN - elapsed)
        return

    upsert_chat(chat_id, message.chat.title)
    cleanup_expired_roulettes(now_mono)
    cleanup_expired_mines(now_mono)
    cleanup_expired_towers(now_mono)

    if find_active_game(chat_id, user.id, only="bj"):
        await send_temp_warn(
            message, bot, "bj",
            "У тебя уже открыта партия в очко. Заверши её сначала.",
        )
        return

    reason = get_active_block_reason(chat_id, user.id, skip=("bj", "case"))
    if reason:
        await send_temp_warn(message, bot, "bj", reason)
        return

    raw_arg = (command.args or "").strip()
    is_all = raw_arg.lower() == "all"
    if not is_all and (not raw_arg.isdigit() or int(raw_arg) <= 0):
        await send_temp_warn(
            message, bot, "bj",
            f"Укажи ставку целым числом от <b>{BJ_MIN_BET}</b> до <b>{BJ_MAX_BET} Lp</b> или <code>all</code>, например:\n"
            f"<code>/bj 50</code> или <code>/bj all</code>",
        )
        return

    user_level = get_larp_level(chat_id, user.id)
    if is_all:
        if user_level <= 0:
            await send_temp_warn(
                message, bot, "bj",
                "Недостаточно ларпа для ставки. Твой баланс: <b>0 Lp</b>.",
            )
            return
        amount = user_level
    else:
        amount = int(raw_arg)
        if amount < BJ_MIN_BET:
            await send_temp_warn(
                message, bot, "bj",
                f"Минимальная ставка в очко — <b>{BJ_MIN_BET} Lp</b>.",
            )
            return

        if amount > BJ_MAX_BET:
            await send_temp_warn(
                message, bot, "bj",
                f"Максимальная ставка в очко — <b>{BJ_MAX_BET} Lp</b>.",
            )
            return

        if user_level < amount:
            await send_temp_warn(
                message, bot, "bj",
                f"Недостаточно ларпа для ставки. Твой баланс: <b>{user_level} Lp</b>.",
            )
            return

    balance_before = start_game_db(
        chat_id=chat_id,
        user_id=user.id,
        name=user.full_name,
        username=user.username,
        amount=amount,
        now_ts=now_ts,
        cooldown_col="last_bj",
    )
    if balance_before is None:
        await send_temp_warn(message, bot, "bj", "Недостаточно ларпа для ставки.")
        return

    clear_temp_warn(bot, "bj", chat_id, user.id)

    deck = create_bj_deck()
    player_hand = [deck.pop()]
    dealer_hand = [deck.pop()]

    game_id = secrets.token_hex(4)
    game = {
        "game_id": game_id,
        "chat_id": chat_id,
        "message_id": None,
        "user_id": user.id,
        "user_name": user.full_name,
        "amount": amount,
        "balance_before": balance_before,
        "deck": deck,
        "player_hand": player_hand,
        "dealer_hand": dealer_hand,
        "locked": False,
        "action_token": "",
        "created_at": now_mono,
    }
    state.active_bj[game_id] = game

    text, keyboard = format_bj_board(game)
    sent = await message.reply(text, reply_markup=keyboard)
    if game_id in state.active_bj:
        state.active_bj[game_id]["message_id"] = sent.message_id
        schedule_bj_timeout(bot, state.active_bj[game_id], BJ_TIMEOUT)


@router.callback_query(F.data.startswith("bj_hit:"))
async def cb_bj_hit(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = state.active_bj.get(game_id)

    if not game:
        await callback.answer("Эта партия уже завершена.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    if game["locked"]:
        await callback.answer()
        return

    game["locked"] = True
    try:
        game["player_hand"].append(game["deck"].pop())
        p_val = bj_hand_value(game["player_hand"])

        if p_val > 21:
            state.active_bj.pop(game_id, None)
            amount = game["amount"]
            record_game_loss_db(game["chat_id"], game["user_id"], amount)
            new_balance = get_larp_level(game["chat_id"], game["user_id"])
            d_val = bj_hand_value(game["dealer_hand"])
            safe_name = html.escape(game["user_name"])
            text = (
                f"🃏 <b>Очко (21)</b> | Игрок: <b>{safe_name}</b>\n"
                f"Ставка: <b>{amount} Lp</b>\n\n"
                f"🎩 <b>Дилер</b> ({d_val}):\n"
                f"{format_bj_cards(game['dealer_hand'])}\n\n"
                f"👤 <b>Твои карты</b> ({p_val}):\n"
                f"{format_bj_cards(game['player_hand'])}\n\n"
                f"💥 <b>Перебор!</b>\n"
                f"💸 Проигрыш: <b>-{amount} Lp</b>\n"
                f"Баланс: {game['balance_before']} Lp → <b>{new_balance} Lp</b>"
            )
            await callback.answer("💥 Перебор!")
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(text, reply_markup=None)
            return

        if p_val == 21:
            state.active_bj.pop(game_id, None)
            await callback.answer("21! Ход дилера...")
            await resolve_bj_game(bot, game, auto_stand=False)
            return

        text, keyboard = format_bj_board(game)
        schedule_bj_timeout(bot, game, BJ_TIMEOUT)
        await callback.answer(f"Сумма: {p_val}")
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(text, reply_markup=keyboard)
    finally:
        if game_id in state.active_bj:
            state.active_bj[game_id]["locked"] = False


@router.callback_query(F.data.startswith("bj_stand:"))
async def cb_bj_stand(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = state.active_bj.get(game_id)

    if not game:
        await callback.answer("Эта партия уже завершена.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    if game["locked"]:
        await callback.answer()
        return

    game["locked"] = True
    state.active_bj.pop(game_id, None)
    await callback.answer("Дилер открывает карты...")
    await resolve_bj_game(bot, game, auto_stand=False)


@router.message(
    Command("mines", "mine", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_mines(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    now_ts = time.time()
    now_mono = time.monotonic()

    last_ts = get_stat_ts(chat_id, user.id, "last_mines")
    elapsed = now_ts - last_ts
    if elapsed < MINES_COOLDOWN:
        await send_cooldown_reply(message, bot, "mines", MINES_COOLDOWN - elapsed)
        return

    upsert_chat(chat_id, message.chat.title)
    cleanup_expired_roulettes(now_mono)
    cleanup_expired_mines(now_mono)
    cleanup_expired_towers(now_mono)

    if find_active_game(chat_id, user.id, only="mines"):
        await send_temp_warn(
            message, bot, "mines",
            "У тебя уже открыта игра в мины. Заверши её сначала.",
        )
        return

    reason = get_active_block_reason(chat_id, user.id, skip=("mines", "case"))
    if reason:
        await send_temp_warn(message, bot, "mines", reason)
        return

    raw_arg = (command.args or "").strip()
    is_all = raw_arg.lower() == "all"
    if not is_all and (not raw_arg.isdigit() or int(raw_arg) <= 0):
        await send_temp_warn(
            message, bot, "mines",
            f"Укажи ставку целым числом от <b>{MINES_MIN_BET}</b> до <b>{MINES_MAX_BET} Lp</b> или <code>all</code>, например:\n"
            f"<code>/mines 50</code> или <code>/mines all</code>",
        )
        return

    user_level = get_larp_level(chat_id, user.id)
    if is_all:
        if user_level <= 0:
            await send_temp_warn(
                message, bot, "mines",
                "Недостаточно ларпа для ставки. Твой баланс: <b>0 Lp</b>.",
            )
            return
        amount = user_level
    else:
        amount = int(raw_arg)
        if amount < MINES_MIN_BET:
            await send_temp_warn(
                message, bot, "mines",
                f"Минимальная ставка в минах — <b>{MINES_MIN_BET} Lp</b>.",
            )
            return

        if amount > MINES_MAX_BET:
            await send_temp_warn(
                message, bot, "mines",
                f"Максимальная ставка в минах — <b>{MINES_MAX_BET} Lp</b>.",
            )
            return

        if user_level < amount:
            await send_temp_warn(
                message, bot, "mines",
                f"Недостаточно ларпа для ставки. Твой баланс: <b>{user_level} Lp</b>.",
            )
            return

    clear_temp_warn(bot, "mines", chat_id, user.id)

    game_id = secrets.token_hex(4)
    game = {
        "game_id": game_id,
        "chat_id": chat_id,
        "message_id": None,
        "user_id": user.id,
        "user_name": user.full_name,
        "user_username": user.username,
        "amount": amount,
        "balance_before": user_level,
        "stage": "choosing_mines",
        "mines_count": 0,
        "mines": set(),
        "opened": set(),
        "locked": False,
        "action_token": "",
        "created_at": now_mono,
    }
    state.active_mines[game_id] = game

    text, keyboard = format_mines_config_message(game_id, user.full_name, amount)
    sent = await message.reply(text, reply_markup=keyboard)
    if game_id in state.active_mines:
        state.active_mines[game_id]["message_id"] = sent.message_id
        schedule_mines_timeout(bot, state.active_mines[game_id], MINES_TIMEOUT)


@router.callback_query(F.data.startswith("mines_cfg:"))
async def cb_mines_cfg(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    parts = callback.data.split(":")
    if len(parts) != 3 or not parts[2].isdigit():
        return
    game_id, mines_count = parts[1], int(parts[2])
    game = state.active_mines.get(game_id)

    if not game or game["stage"] != "choosing_mines":
        await callback.answer("Эта игра уже неактуальна.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    if mines_count not in MINES_OPTIONS:
        await callback.answer()
        return

    if game["locked"]:
        await callback.answer()
        return

    chat_id = game["chat_id"]
    user_id = game["user_id"]
    now_ts = time.time()

    elapsed = now_ts - get_stat_ts(chat_id, user_id, "last_mines")
    if elapsed < MINES_COOLDOWN:
        state.active_mines.pop(game_id, None)
        rem = format_remaining(MINES_COOLDOWN - elapsed)
        await callback.answer(
            f"⏳ Снова играть в мины можно через {rem}", show_alert=True
        )
        if isinstance(callback.message, Message):
            await delete_message_safe(
                bot, callback.message.chat.id, callback.message.message_id
            )
        return

    if find_active_game(chat_id, user_id, skip=("mines", "case")):
        state.active_mines.pop(game_id, None)
        await callback.answer(
            "Сначала закончи активную игру или скройся от погони!", show_alert=True
        )
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    "❌ Игра в мины отменена.", reply_markup=None
                )
        return

    game["locked"] = True
    try:
        balance_before = start_game_db(
            chat_id=chat_id,
            user_id=user_id,
            name=callback.from_user.full_name,
            username=callback.from_user.username,
            amount=game["amount"],
            now_ts=now_ts,
            cooldown_col="last_mines",
        )
        if balance_before is None:
            state.active_mines.pop(game_id, None)
            await callback.answer("Недостаточно Lp для ставки!", show_alert=True)
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(
                        "❌ Игра отменена: недостаточно ларпа для ставки.",
                        reply_markup=None,
                    )
            return

        game["user_name"] = callback.from_user.full_name
        game["balance_before"] = balance_before
        game["mines_count"] = mines_count
        game["mines"] = set(random.sample(range(MINES_GRID_SIZE), mines_count))
        game["opened"] = set()
        game["stage"] = "playing"

        text, keyboard = format_mines_board(game)
        schedule_mines_timeout(bot, game, MINES_TIMEOUT)

        await callback.answer(f"Поле создано ({mines_count} мин)!")
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(text, reply_markup=keyboard)
    finally:
        if game_id in state.active_mines:
            state.active_mines[game_id]["locked"] = False


@router.callback_query(F.data.startswith("mines_cancel:"))
async def cb_mines_cancel(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = state.active_mines.get(game_id)

    if not game or game["stage"] != "choosing_mines":
        await callback.answer("Эту игру уже нельзя отменить.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Отменить игру может только её автор.", show_alert=True)
        return

    state.active_mines.pop(game_id, None)
    await callback.answer("Игра отменена.")
    if isinstance(callback.message, Message):
        safe_name = html.escape(game["user_name"])
        with suppress(TelegramAPIError):
            await callback.message.edit_text(
                f"❌ <b>{safe_name}</b> отменил игру в мины.",
                reply_markup=None,
            )


@router.callback_query(F.data.startswith("mines_open:"))
async def cb_mines_open(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    parts = callback.data.split(":")
    if len(parts) != 3 or not parts[2].isdigit():
        return
    game_id, cell_idx = parts[1], int(parts[2])
    game = state.active_mines.get(game_id)

    if not game or game["stage"] != "playing":
        await callback.answer("Эта игра уже завершена.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    if cell_idx < 0 or cell_idx >= MINES_GRID_SIZE:
        await callback.answer()
        return

    if cell_idx in game["opened"]:
        await callback.answer("Эта клетка уже открыта.")
        return

    if game["locked"]:
        await callback.answer()
        return

    game["locked"] = True
    try:
        chat_id = game["chat_id"]
        amount = game["amount"]
        balance_before = game["balance_before"]
        safe_name = html.escape(game["user_name"])

        if cell_idx in game["mines"]:
            state.active_mines.pop(game_id, None)
            record_game_loss_db(chat_id, game["user_id"], amount)
            reveal = render_mines_reveal(game["mines"], game["opened"], exploded_idx=cell_idx)
            new_balance = get_larp_level(chat_id, game["user_id"])
            text = (
                f"💥 <b>БАХ! Ты подорвался на мине!</b>\n"
                f"Игрок: <b>{safe_name}</b> | Ставка: <b>{amount} Lp</b> | Мин: <b>{game['mines_count']}</b>\n\n"
                f"{reveal}\n\n"
                f"💸 Проигрыш: <b>-{amount} Lp</b>\n"
                f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
            )
            await callback.answer("💥 БАХ! Мина!")
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(text, reply_markup=None)
            return

        game["opened"].add(cell_idx)
        opened_count = len(game["opened"])
        total_safe = MINES_GRID_SIZE - game["mines_count"]

        if opened_count >= total_safe:
            state.active_mines.pop(game_id, None)
            mult = calc_mines_multiplier(game["mines_count"], opened_count)
            payout = round(amount * mult)
            new_balance = credit_payout_db(
                chat_id, game["user_id"], game["user_name"], payout, count_win=True
            )
            profit = payout - amount
            reveal = render_mines_reveal(game["mines"], game["opened"])
            text = (
                f"🏆 <b>ДЖЕКПОТ! Все безопасные клетки открыты!</b>\n"
                f"Игрок: <b>{safe_name}</b> | Мин: <b>{game['mines_count']}</b> | Множитель: <b>x{mult:.2f}</b>\n\n"
                f"{reveal}\n\n"
                f"💰 Выплата: <b>{payout} Lp</b> ({format_delta(profit)})\n"
                f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
            )
            await callback.answer(f"🏆 Джекпот! +{profit} Lp!")
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(text, reply_markup=None)
            return

        text, keyboard = format_mines_board(game)
        schedule_mines_timeout(bot, game, MINES_TIMEOUT)
        mult = calc_mines_multiplier(game["mines_count"], opened_count)
        if opened_count < MINES_MIN_CASHOUT_MOVES:
            left = MINES_MIN_CASHOUT_MOVES - opened_count
            await callback.answer(
                f"💎 Чисто! Открой ещё {left}, чтобы открыть вывод."
            )
        else:
            await callback.answer(f"💎 Чисто! Текущий множитель: x{mult:.2f}")
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(text, reply_markup=keyboard)
    finally:
        if game_id in state.active_mines:
            state.active_mines[game_id]["locked"] = False


@router.callback_query(F.data.startswith("mines_cashout:"))
async def cb_mines_cashout(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = state.active_mines.get(game_id)

    if not game or game["stage"] != "playing":
        await callback.answer("Эта игра уже завершена.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    if len(game["opened"]) < MINES_MIN_CASHOUT_MOVES:
        await callback.answer(
            f"Выводить выигрыш можно минимум со {MINES_MIN_CASHOUT_MOVES}-го хода!",
            show_alert=True,
        )
        return

    if game["locked"]:
        await callback.answer()
        return

    state.active_mines.pop(game_id, None)
    opened_count = len(game["opened"])
    amount = game["amount"]
    balance_before = game["balance_before"]
    mult = calc_mines_multiplier(game["mines_count"], opened_count)
    payout = round(amount * mult)
    new_balance = credit_payout_db(
        game["chat_id"], game["user_id"], game["user_name"], payout, count_win=True
    )
    profit = payout - amount
    reveal = render_mines_reveal(game["mines"], game["opened"])
    safe_name = html.escape(game["user_name"])

    text = (
        f"💰 <b>Выигрыш забран!</b>\n"
        f"Игрок: <b>{safe_name}</b> | Мин: <b>{game['mines_count']}</b> | "
        f"Открыто: <b>{opened_count}</b> | <b>x{mult:.2f}</b>\n\n"
        f"{reveal}\n\n"
        f"💰 Выплата: <b>{payout} Lp</b> ({format_delta(profit)})\n"
        f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
    )
    await callback.answer(f"💰 Забрал {payout} Lp!")
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.edit_text(text, reply_markup=None)


def roll_case_drop(
    drops: tuple[tuple[float, int, int], ...],
) -> tuple[int, bool]:
    roll = random.random()
    cumulative = 0.0
    for index, (chance, min_reward, max_reward) in enumerate(drops):
        cumulative += chance
        if roll < cumulative:
            return random.randint(min_reward, max_reward), index == len(drops) - 1

    _, min_reward, max_reward = drops[-1]
    return random.randint(min_reward, max_reward), True


def build_case_result(
    chat_id: int,
    user_id: int,
    name: str,
    username: str | None,
    case_kind: str,
    now_ts: float,
) -> str | None:
    title, emoji, price, drops = CASE_INFO[case_kind]
    reward, jackpot = roll_case_drop(drops)

    balance_before = apply_casino_round_db(
        chat_id=chat_id,
        user_id=user_id,
        name=name,
        username=username,
        price=price,
        payout=reward,
        cooldown_column="last_case",
        now_ts=now_ts,
    )
    if balance_before is None:
        return None

    net = reward - price
    balance_after = balance_before + net
    safe_name = html.escape(name)
    jackpot_line = "🔥 <b>ДЖЕКПОТ!</b>\n" if jackpot else ""

    return (
        f"{emoji} <b>{title} кейс</b>\n"
        f"Игрок: <b>{safe_name}</b> | Цена: <b>{price} Lp</b>\n\n"
        f"{jackpot_line}"
        f"🎁 Выпало: <b>{reward} Lp</b>\n"
        f"📊 Итог: <b>{format_delta(net)}</b>\n"
        f"Баланс: {balance_before} Lp → <b>{balance_after} Lp</b>"
    )


async def case_timeout_worker(bot: Bot, case_id: str, delay: int) -> None:
    await asyncio.sleep(delay)
    game = state.active_cases.pop(case_id, None)
    if not game or not game.get("message_id"):
        return

    with suppress(TelegramAPIError):
        await bot.edit_message_text(
            chat_id=game["chat_id"],
            message_id=game["message_id"],
            text="⌛ Время на выбор кейса истекло.",
            reply_markup=None,
        )


def schedule_case_timeout(bot: Bot, case_id: str, delay: int = CASE_SELECT_TIMEOUT) -> None:
    task = asyncio.create_task(case_timeout_worker(bot, case_id, delay))
    state.background_tasks.add(task)
    task.add_done_callback(state.background_tasks.discard)


@router.message(
    Command("case", "cases", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_case(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    now_ts = time.time()
    now_mono = time.monotonic()

    last_ts = get_stat_ts(chat_id, user.id, "last_case")
    elapsed = now_ts - last_ts
    if elapsed < CASE_COOLDOWN:
        await send_cooldown_reply(message, bot, "case", CASE_COOLDOWN - elapsed)
        return

    upsert_chat(chat_id, message.chat.title)
    cleanup_expired_roulettes(now_mono)
    cleanup_expired_mines(now_mono)
    cleanup_expired_towers(now_mono)

    if find_active_game(chat_id, user.id, only="case"):
        await send_temp_warn(
            message, bot, "case",
            "У тебя уже открыто меню кейсов. Нажми кнопку или отмени выбор.",
        )
        return

    reason = get_active_block_reason(chat_id, user.id, skip=("case",))
    if reason:
        await send_temp_warn(message, bot, "case", reason)
        return

    raw_arg = (command.args or "").strip().lower()
    if not raw_arg:
        case_id = secrets.token_hex(4)
        state.active_cases[case_id] = {
            "case_id": case_id,
            "chat_id": chat_id,
            "message_id": None,
            "user_id": user.id,
            "locked": False,
            "created_at": now_mono,
        }

        safe_name = html.escape(user.full_name)
        text = (
            f"📦 <b>Кейсы</b>\n"
            f"Игрок: <b>{safe_name}</b>\n\n"
            f"Выбери кейс — цена списывается сразу:\n"
            f"• 📦 Обычный — <b>{CASE_BASIC_PRICE} Lp</b>\n"
            f"• 💎 Элитный — <b>{CASE_PREMIUM_PRICE} Lp</b>\n\n"
            f"Быстрый запуск: <code>/case 1</code> или <code>/case 2</code>."
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"📦 Обычный ({CASE_BASIC_PRICE} Lp)",
                        callback_data=f"case_buy:{case_id}:basic",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"💎 Элитный ({CASE_PREMIUM_PRICE} Lp)",
                        callback_data=f"case_buy:{case_id}:premium",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="❌ Отмена",
                        callback_data=f"case_cancel:{case_id}",
                    )
                ],
            ]
        )
        sent = await message.reply(text, reply_markup=keyboard)
        if case_id in state.active_cases:
            state.active_cases[case_id]["message_id"] = sent.message_id
            schedule_case_timeout(bot, case_id, CASE_SELECT_TIMEOUT)
        return

    case_kind = {
        "1": "basic",
        str(CASE_BASIC_PRICE): "basic",
        "2": "premium",
        str(CASE_PREMIUM_PRICE): "premium",
    }.get(raw_arg)
    if case_kind is None:
        await send_temp_warn(
            message, bot, "case",
            f"Выбери кейс:\n"
            f"<code>/case {CASE_BASIC_PRICE}</code> — Обычный\n"
            f"<code>/case {CASE_PREMIUM_PRICE}</code> — Элитный",
        )
        return

    result = build_case_result(
        chat_id=chat_id,
        user_id=user.id,
        name=user.full_name,
        username=user.username,
        case_kind=case_kind,
        now_ts=now_ts,
    )
    if result is None:
        await send_temp_warn(
            message, bot, "case",
            f"Недостаточно ларпа для кейса. Твой баланс: "
            f"<b>{get_larp_level(chat_id, user.id)} Lp</b>.",
        )
        return

    clear_temp_warn(bot, "case", chat_id, user.id)

    await message.reply(result)


@router.callback_query(F.data.startswith("case_buy:"))
async def cb_case_buy(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    parts = callback.data.split(":")
    if len(parts) != 3:
        return
    _, case_id, case_kind = parts

    if case_kind not in CASE_INFO:
        return

    game = state.active_cases.get(case_id)
    if not game:
        await callback.answer("Время выбора кейса истекло.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твой кейс!", show_alert=True)
        return

    if game["locked"]:
        await callback.answer()
        return

    game["locked"] = True
    state.active_cases.pop(case_id, None)

    chat_id = game["chat_id"]
    user = callback.from_user

    if find_active_game(chat_id, user.id, skip=("case",)):
        await callback.answer(
            "Сначала закончи активную игру или скройся от погони!", show_alert=True
        )
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    "❌ Выбор кейса отменён: есть активная игра.", reply_markup=None
                )
        return

    result = build_case_result(
        chat_id=chat_id,
        user_id=user.id,
        name=user.full_name,
        username=user.username,
        case_kind=case_kind,
        now_ts=time.time(),
    )
    if result is None:
        await callback.answer("Недостаточно Lp для кейса!", show_alert=True)
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    "❌ Кейс не открыт: недостаточно ларпа для ставки.",
                    reply_markup=None,
                )
        return

    clear_temp_warn(bot, "case", chat_id, user.id)

    await callback.answer("Кейс открывается...")
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.edit_text(result, reply_markup=None)


@router.callback_query(F.data.startswith("case_cancel:"))
async def cb_case_cancel(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    case_id = callback.data.split(":", 1)[1]
    game = state.active_cases.get(case_id)

    if not game:
        await callback.answer("Этот выбор уже закрыт.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Отменить выбор может только его автор.", show_alert=True)
        return

    state.active_cases.pop(case_id, None)
    await callback.answer("Выбор кейса отменён.")
    if isinstance(callback.message, Message):
        safe_name = html.escape(callback.from_user.full_name)
        with suppress(TelegramAPIError):
            await callback.message.edit_text(
                f"❌ <b>{safe_name}</b> отменил выбор кейса.",
                reply_markup=None,
            )


def normalize_wheel_color(token: str) -> str | None:
    return WHEEL_COLOR_ALIASES.get(token.strip().lower().replace("ё", "е"))


def spin_wheel() -> tuple[str, list[str]]:
    sectors = list(WHEEL_SECTORS)
    random.shuffle(sectors)
    index = random.randrange(len(sectors))
    strip = [sectors[(index + offset) % len(sectors)] for offset in range(-2, 3)]
    return sectors[index], strip


def build_wheel_result(
    chat_id: int,
    user_id: int,
    name: str,
    username: str | None,
    bet: int,
    color: str,
    now_ts: float,
) -> str | None:
    winner, strip = spin_wheel()
    multiplier = WHEEL_COLORS[color][2] if winner == color else 0

    balance_before = apply_casino_round_db(
        chat_id=chat_id,
        user_id=user_id,
        name=name,
        username=username,
        price=bet,
        payout=bet * multiplier,
        cooldown_column="last_wheel",
        now_ts=now_ts,
    )
    if balance_before is None:
        return None

    payout = bet * multiplier
    net = payout - bet
    balance_after = balance_before + net
    safe_name = html.escape(name)

    color_name, color_emoji, color_mult = WHEEL_COLORS[color]
    winner_name, winner_emoji, _ = WHEEL_COLORS[winner]
    strip_text = " ".join(
        f"⟨{WHEEL_COLORS[sector][1]}⟩" if index == 2 else WHEEL_COLORS[sector][1]
        for index, sector in enumerate(strip)
    )

    if multiplier:
        outcome_line = (
            f"🏆 <b>Победа!</b> Выплата: <b>{payout} Lp</b> "
            f"({format_delta(net)})"
        )
    else:
        outcome_line = f"💀 <b>Не повезло!</b> Проигрыш: <b>-{bet} Lp</b>"

    return (
        f"🎡 <b>Цветная рулетка</b>\n"
        f"Игрок: <b>{safe_name}</b> | Ставка: <b>{bet} Lp</b>\n\n"
        f"🎯 Твой цвет: {color_emoji} <b>{color_name}</b> (x{color_mult})\n"
        f"🎲 Выпало: {winner_emoji} <b>{winner_name}</b>\n\n"
        f"{strip_text}\n\n"
        f"{outcome_line}\n"
        f"Баланс: {balance_before} Lp → <b>{balance_after} Lp</b>"
    )


@router.message(
    Command("wheel", "color", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_wheel(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    now_ts = time.time()
    now_mono = time.monotonic()

    last_ts = get_stat_ts(chat_id, user.id, "last_wheel")
    elapsed = now_ts - last_ts
    if elapsed < WHEEL_COOLDOWN:
        await send_cooldown_reply(message, bot, "wheel", WHEEL_COOLDOWN - elapsed)
        return

    upsert_chat(chat_id, message.chat.title)
    cleanup_expired_roulettes(now_mono)
    cleanup_expired_mines(now_mono)
    cleanup_expired_towers(now_mono)

    reason = get_active_block_reason(chat_id, user.id)
    if reason:
        await send_temp_warn(message, bot, "wheel", reason)
        return

    bet = None
    color = None
    invalid = False
    is_all = False
    tokens = (command.args or "").split()
    for token in tokens:
        if bet is None and not is_all and re.fullmatch(
            r"[+-]?\d+", token.replace("\u2212", "-"), re.ASCII
        ):
            bet = int(token.replace("\u2212", "-"))
            continue
        if bet is None and not is_all and token.lower() == "all":
            is_all = True
            continue
        parsed_color = normalize_wheel_color(token)
        if parsed_color and color is None:
            color = parsed_color
            continue
        invalid = True
        break

    if invalid or (bet is None and not is_all) or color is None or len(tokens) != 2:
        await send_temp_warn(
            message, bot, "wheel",
            f"Укажи ставку и цвет, например:\n"
            f"<code>/wheel 50 red</code>, <code>/wheel з 20</code> или <code>/wheel red all</code>\n"
            f"Цвета: 🔴 red, ⚫ black, 🟢 green.",
        )
        return

    user_level = get_larp_level(chat_id, user.id)
    if is_all:
        if user_level <= 0:
            await send_temp_warn(
                message, bot, "wheel",
                "Недостаточно ларпа для ставки. Твой баланс: <b>0 Lp</b>.",
            )
            return
        bet = user_level
    else:
        if bet < WHEEL_MIN_BET:
            await send_temp_warn(
                message, bot, "wheel",
                f"Минимальная ставка — <b>{WHEEL_MIN_BET} Lp</b>.",
            )
            return

        if bet > WHEEL_MAX_BET:
            await send_temp_warn(
                message, bot, "wheel",
                f"Максимальная ставка — <b>{WHEEL_MAX_BET} Lp</b>.",
            )
            return

        if user_level < bet:
            await send_temp_warn(
                message, bot, "wheel",
                f"Недостаточно ларпа для ставки. Твой баланс: <b>{user_level} Lp</b>.",
            )
            return

    result = build_wheel_result(
        chat_id=chat_id,
        user_id=user.id,
        name=user.full_name,
        username=user.username,
        bet=bet,
        color=color,
        now_ts=now_ts,
    )
    if result is None:
        await send_temp_warn(message, bot, "wheel", "Недостаточно ларпа для ставки.")
        return

    clear_temp_warn(bot, "wheel", chat_id, user.id)

    await message.reply(result)


@router.message(
    Command("dice", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_dice(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    key = (chat_id, user.id)
    now_ts = time.time()
    now_mono = time.monotonic()

    last_ts = get_stat_ts(chat_id, user.id, "last_dice")
    elapsed = now_ts - last_ts
    if elapsed < DICE_COOLDOWN:
        await send_cooldown_reply(message, bot, "dice", DICE_COOLDOWN - elapsed)
        return

    upsert_chat(chat_id, message.chat.title)
    cleanup_expired_roulettes(now_mono)
    cleanup_expired_mines(now_mono)
    cleanup_expired_towers(now_mono)

    if find_active_game(chat_id, user.id, only="dice"):
        await send_temp_warn(
            message, bot, "dice",
            "Ты уже бросаешь кости — дождись результата.",
        )
        return

    reason = get_active_block_reason(chat_id, user.id, skip=("dice",))
    if reason:
        await send_temp_warn(message, bot, "dice", reason)
        return

    tokens = (command.args or "").split()
    if not (2 <= len(tokens) <= 4):
        await send_temp_warn(
            message, bot, "dice",
            "Укажи от 1 до 3 чисел (1–6) и ставку в конце, например:\n"
            "<code>/dice 6 50</code> — 1 число (x4)\n"
            "<code>/dice 2 5 50</code> — 2 числа (x2.5)\n"
            "<code>/dice 1 2 3 50</code> — 3 числа (x1.8)",
        )
        return

    bet_token = tokens[-1]
    is_all = bet_token.lower() == "all"
    if not is_all and not re.fullmatch(r"\d+", bet_token, re.ASCII):
        await send_temp_warn(
            message, bot, "dice",
            "Ставка должна быть целым числом больше 0 или <code>all</code>.",
        )
        return

    chosen = []
    number_tokens = tokens[:-1]
    invalid_number = False
    duplicate_number = False
    for token in number_tokens:
        if not re.fullmatch(r"\d+", token, re.ASCII):
            invalid_number = True
            break
        value = int(token)
        if value < 1 or value > 6:
            invalid_number = True
            break
        if value in chosen:
            duplicate_number = True
            break
        chosen.append(value)

    if duplicate_number:
        await send_temp_warn(
            message, bot, "dice",
            "Числа не должны повторяться. Укажи разные числа от 1 до 6, например:\n"
            "<code>/dice 2 5 50</code>",
        )
        return

    if invalid_number or not chosen:
        await send_temp_warn(
            message, bot, "dice",
            "Числа должны быть целыми от 1 до 6, например:\n"
            "<code>/dice 2 5 50</code>",
        )
        return

    user_level = get_larp_level(chat_id, user.id)
    if is_all:
        if user_level <= 0:
            await send_temp_warn(
                message, bot, "dice",
                "Недостаточно ларпа для ставки. Твой баланс: <b>0 Lp</b>.",
            )
            return
        bet = user_level
    else:
        bet = int(bet_token)
        if bet < DICE_MIN_BET:
            await send_temp_warn(
                message, bot, "dice",
                f"Минимальная ставка — <b>{DICE_MIN_BET} Lp</b>.",
            )
            return

        if bet > DICE_MAX_BET:
            await send_temp_warn(
                message, bot, "dice",
                f"Максимальная ставка — <b>{DICE_MAX_BET} Lp</b>.",
            )
            return

        if user_level < bet:
            await send_temp_warn(
                message, bot, "dice",
                f"Недостаточно ларпа для ставки. Твой баланс: <b>{user_level} Lp</b>.",
            )
            return

    clear_temp_warn(bot, "dice", chat_id, user.id)

    state.active_dice.add(key)
    try:
        sent_dice = await message.reply_dice(emoji="🎲")
        rolled = sent_dice.dice.value
        await asyncio.sleep(DICE_ANIMATION_DELAY)

        mult = DICE_MULTIPLIERS[len(chosen)]
        payout = round(bet * mult) if rolled in chosen else 0
        balance_before = apply_casino_round_db(
            chat_id=chat_id,
            user_id=user.id,
            name=user.full_name,
            username=user.username,
            price=bet,
            payout=payout,
            cooldown_column="last_dice",
            now_ts=time.time(),
        )
        if balance_before is None:
            await send_temp_warn(message, bot, "dice", "Недостаточно ларпа для ставки.")
            return

        net = payout - bet
        balance_after = balance_before + net
        safe_name = html.escape(user.full_name)
        chosen_text = ", ".join(str(n) for n in chosen)
        if payout > 0:
            outcome_line = (
                f"🏆 <b>Победа!</b> Выплата: <b>{payout} Lp</b> "
                f"({format_delta(net)})"
            )
        else:
            outcome_line = f"💀 <b>Не повезло!</b> Проигрыш: <b>-{bet} Lp</b>"

        text = (
            f"🎲 <b>Кости</b>\n"
            f"Игрок: <b>{safe_name}</b> | Ставка: <b>{bet} Lp</b>\n\n"
            f"🎯 Твои числа: <b>{chosen_text}</b> (множитель <b>x{mult:g}</b>)\n"
            f"🎲 Выпало: <b>{rolled}</b>\n\n"
            f"{outcome_line}\n"
            f"Баланс: {balance_before} Lp → <b>{balance_after} Lp</b>"
        )
        await message.reply(text)
    finally:
        state.active_dice.discard(key)


def format_tower_mode_choice(game: dict) -> tuple[str, InlineKeyboardMarkup]:
    game_id = game["game_id"]
    safe_name = html.escape(game["user_name"])
    amount = game["amount"]
    lines = [
        f"<b>Выбор режима</b> | Игрок: <b>{safe_name}</b>",
        f"Ставка: <b>{amount} Lp</b>",
        f"Вывод выигрыша со {TOWER_MIN_CASHOUT_FLOOR}-го пройденного этажа.\n",
        "Выбери режим:",
    ]
    rows = []
    for mode_key in ("tower", "pyramid"):
        cfg = TOWER_MODES[mode_key]
        total_floors = len(cfg["doors"])
        min_mult = calc_tower_multiplier(mode_key, cfg["min_cashout_floor"])
        max_mult = calc_tower_multiplier(mode_key, total_floors)
        label = (
            f"{cfg['emoji']} {cfg['name']} "
            f"({total_floors} эт., x{min_mult:.2f}–x{max_mult:.2f})"
        )
        rows.append(
            [
                InlineKeyboardButton(
                    text=label,
                    callback_data=f"tower_mode:{game_id}:{mode_key}",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text="❌ Отмена",
                callback_data=f"tower_cancel:{game_id}",
            )
        ]
    )
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(
    Command("tower", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_tower(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    now_ts = time.time()
    now_mono = time.monotonic()

    last_ts = get_stat_ts(chat_id, user.id, "last_tower")
    elapsed = now_ts - last_ts
    if elapsed < TOWER_COOLDOWN:
        await send_cooldown_reply(message, bot, "tower", TOWER_COOLDOWN - elapsed)
        return

    upsert_chat(chat_id, message.chat.title)
    cleanup_expired_roulettes(now_mono)
    cleanup_expired_mines(now_mono)
    cleanup_expired_towers(now_mono)

    if find_active_game(chat_id, user.id, only="tower"):
        await send_temp_warn(
            message, bot, "tower",
            "У тебя уже идёт игра в башню. Заверши её сначала.",
        )
        return

    reason = get_active_block_reason(chat_id, user.id, skip=("tower",))
    if reason:
        await send_temp_warn(message, bot, "tower", reason)
        return

    raw_arg = (command.args or "").strip()
    is_all = raw_arg.lower() == "all"
    if not is_all and (not raw_arg.isdigit() or int(raw_arg) <= 0):
        await send_temp_warn(
            message, bot, "tower",
            f"Укажи ставку целым числом от <b>{TOWER_MIN_BET}</b> до <b>{TOWER_MAX_BET} Lp</b> или <code>all</code>, например:\n"
            f"<code>/tower 50</code> или <code>/tower all</code>",
        )
        return

    user_level = get_larp_level(chat_id, user.id)
    if is_all:
        if user_level <= 0:
            await send_temp_warn(
                message, bot, "tower",
                "Недостаточно ларпа для ставки. Твой баланс: <b>0 Lp</b>.",
            )
            return
        amount = user_level
    else:
        amount = int(raw_arg)
        if amount < TOWER_MIN_BET:
            await send_temp_warn(
                message, bot, "tower",
                f"Минимальная ставка в башне — <b>{TOWER_MIN_BET} Lp</b>.",
            )
            return

        if amount > TOWER_MAX_BET:
            await send_temp_warn(
                message, bot, "tower",
                f"Максимальная ставка в башне — <b>{TOWER_MAX_BET} Lp</b>.",
            )
            return

        if user_level < amount:
            await send_temp_warn(
                message, bot, "tower",
                f"Недостаточно ларпа для ставки. Твой баланс: <b>{user_level} Lp</b>.",
            )
            return

    clear_temp_warn(bot, "tower", chat_id, user.id)

    game_id = secrets.token_hex(4)
    game = {
        "game_id": game_id,
        "chat_id": chat_id,
        "message_id": None,
        "user_id": user.id,
        "user_name": user.full_name,
        "user_username": user.username,
        "amount": amount,
        "balance_before": user_level,
        "mode": "",
        "traps": [],
        "floor": 0,
        "opened": [],
        "stage": "choosing_mode",
        "locked": False,
        "action_token": "",
        "created_at": now_mono,
    }
    state.active_towers[game_id] = game

    text, keyboard = format_tower_mode_choice(game)
    sent = await message.reply(text, reply_markup=keyboard)
    if game_id in state.active_towers:
        state.active_towers[game_id]["message_id"] = sent.message_id
        schedule_tower_timeout(bot, state.active_towers[game_id], TOWER_TIMEOUT)


@router.callback_query(F.data.startswith("tower_mode:"))
async def cb_tower_mode(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    parts = callback.data.split(":")
    if len(parts) != 3:
        return
    game_id, mode = parts[1], parts[2]
    game = state.active_towers.get(game_id)

    if not game or game.get("stage") != "choosing_mode":
        await callback.answer("Эта игра уже неактуальна.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    if mode not in TOWER_MODES:
        await callback.answer()
        return

    if game["locked"]:
        await callback.answer()
        return

    chat_id = game["chat_id"]
    user_id = game["user_id"]
    now_ts = time.time()

    elapsed = now_ts - get_stat_ts(chat_id, user_id, "last_tower")
    if elapsed < TOWER_COOLDOWN:
        state.active_towers.pop(game_id, None)
        rem = format_remaining(TOWER_COOLDOWN - elapsed)
        await callback.answer(
            f"⏳ Снова играть в башню можно через {rem}", show_alert=True
        )
        if isinstance(callback.message, Message):
            await delete_message_safe(
                bot, callback.message.chat.id, callback.message.message_id
            )
        return

    if find_active_game(chat_id, user_id, skip=("tower",)):
        state.active_towers.pop(game_id, None)
        await callback.answer(
            "Сначала закончи активную игру или скройся от погони!", show_alert=True
        )
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    "❌ Игра в башню отменена.", reply_markup=None
                )
        return

    game["locked"] = True
    try:
        balance_before = start_game_db(
            chat_id=chat_id,
            user_id=user_id,
            name=callback.from_user.full_name,
            username=callback.from_user.username,
            amount=game["amount"],
            now_ts=now_ts,
            cooldown_col="last_tower",
        )
        if balance_before is None:
            state.active_towers.pop(game_id, None)
            await callback.answer("Недостаточно Lp для ставки!", show_alert=True)
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(
                        "❌ Игра отменена: недостаточно ларпа для ставки.",
                        reply_markup=None,
                    )
            return

        cfg = TOWER_MODES[mode]
        game["user_name"] = callback.from_user.full_name
        game["balance_before"] = balance_before
        game["mode"] = mode
        game["traps"] = [
            random.randrange(doors_count) for doors_count in cfg["doors"]
        ]
        game["opened"] = {}
        game["floor"] = 0
        game["stage"] = "playing"

        text, keyboard = format_tower_board(game)
        await callback.answer(f"{cfg['emoji']} Режим «{cfg['name']}» выбран!")
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(text, reply_markup=keyboard)
        schedule_tower_timeout(bot, game, TOWER_TIMEOUT)
    finally:
        if game_id in state.active_towers:
            state.active_towers[game_id]["locked"] = False


@router.callback_query(F.data.startswith("tower_cancel:"))
async def cb_tower_cancel(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = state.active_towers.get(game_id)

    if not game or game.get("stage") != "choosing_mode":
        await callback.answer("Эту игру уже нельзя отменить.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Отменить игру может только её автор.", show_alert=True)
        return

    state.active_towers.pop(game_id, None)
    await callback.answer("Игра отменена.")
    if isinstance(callback.message, Message):
        safe_name = html.escape(game["user_name"])
        with suppress(TelegramAPIError):
            await callback.message.edit_text(
                f"❌ <b>{safe_name}</b> отменил игру в башню.",
                reply_markup=None,
            )


@router.callback_query(F.data.startswith("tower_open:"))
async def cb_tower_open(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    parts = callback.data.split(":")
    if len(parts) != 4 or not parts[2].isdigit() or not parts[3].isdigit():
        return
    game_id = parts[1]
    floor = int(parts[2])
    door = int(parts[3])
    game = state.active_towers.get(game_id)

    if not game or game.get("stage") != "playing":
        await callback.answer("Эта игра уже завершена.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    if game["locked"]:
        await callback.answer()
        return

    mode = game.get("mode", "tower")
    cfg = TOWER_MODES.get(mode, TOWER_MODES["tower"])
    doors = cfg["doors"]
    total_floors = len(doors)
    current_floor = game["floor"] + 1
    if floor < current_floor:
        await callback.answer("Этот этаж уже пройден")
        return

    if floor > current_floor:
        await callback.answer("Сначала пройди текущий этаж")
        return

    if floor < 1 or floor > total_floors:
        await callback.answer()
        return

    doors_on_floor = doors[floor - 1]
    if door < 0 or door >= doors_on_floor:
        await callback.answer()
        return

    game["locked"] = True
    try:
        chat_id = game["chat_id"]
        amount = game["amount"]
        balance_before = game["balance_before"]
        safe_name = html.escape(game["user_name"])

        if door == game["traps"][floor - 1]:
            state.active_towers.pop(game_id, None)
            record_game_loss_db(chat_id, game["user_id"], amount)
            new_balance = get_larp_level(chat_id, game["user_id"])
            reveal = render_tower_reveal(game, exploded=(floor, door))
            text = (
                f"💥 <b>БАХ! Ты попал в ловушку на {floor}-м этаже!</b>\n"
                f"Игрок: <b>{safe_name}</b> | {cfg['emoji']} {cfg['name']} | "
                f"Ставка: <b>{amount} Lp</b> | "
                f"Пройдено этажей: <b>{game['floor']}/{total_floors}</b>\n\n"
                f"{reveal}\n\n"
                f"💸 Проигрыш: <b>-{amount} Lp</b>\n"
                f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
            )
            await callback.answer("💥 Ловушка!")
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(text, reply_markup=None)
            return

        game["opened"][floor] = door
        game["floor"] = floor

        if floor >= total_floors:
            state.active_towers.pop(game_id, None)
            mult = calc_tower_multiplier(mode, total_floors)
            payout = round(amount * mult)
            new_balance = credit_payout_db(
                chat_id, game["user_id"], game["user_name"], payout, count_win=True
            )
            profit = payout - amount
            reveal = render_tower_reveal(game)
            text = (
                f"🏆 <b>ДЖЕКПОТ! Все этажи пройдены ({total_floors}/{total_floors})!</b>\n"
                f"Игрок: <b>{safe_name}</b> | {cfg['emoji']} {cfg['name']} | "
                f"Ставка: <b>{amount} Lp</b> | "
                f"Множитель: <b>x{mult:.2f}</b>\n\n"
                f"{reveal}\n\n"
                f"💰 Выплата: <b>{payout} Lp</b> ({format_delta(profit)})\n"
                f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
            )
            await callback.answer(f"🏆 Джекпот! +{profit} Lp!")
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(text, reply_markup=None)
            return

        text, keyboard = format_tower_board(game)
        schedule_tower_timeout(bot, game, TOWER_TIMEOUT)
        await callback.answer(f"💎 Чисто! Этаж {floor} пройден")
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(text, reply_markup=keyboard)
    finally:
        if game_id in state.active_towers:
            state.active_towers[game_id]["locked"] = False


@router.callback_query(F.data.startswith("tower_cashout:"))
async def cb_tower_cashout(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = state.active_towers.get(game_id)

    if not game or game.get("stage") != "playing":
        await callback.answer("Эта игра уже завершена.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    mode = game.get("mode", "tower")
    cfg = TOWER_MODES.get(mode, TOWER_MODES["tower"])
    total_floors = len(cfg["doors"])
    min_cashout_floor = cfg.get("min_cashout_floor", TOWER_MIN_CASHOUT_FLOOR)

    if game["floor"] < min_cashout_floor:
        await callback.answer(
            f"Выводить выигрыш можно минимум после {min_cashout_floor}-го этажа!",
            show_alert=True,
        )
        return

    if game["locked"]:
        await callback.answer()
        return

    game["locked"] = True
    state.active_towers.pop(game_id, None)

    chat_id = game["chat_id"]
    amount = game["amount"]
    balance_before = game["balance_before"]
    passed = game["floor"]
    mult = calc_tower_multiplier(mode, passed)
    payout = round(amount * mult)
    new_balance = credit_payout_db(
        chat_id, game["user_id"], game["user_name"], payout, count_win=True
    )
    profit = payout - amount
    reveal = render_tower_reveal(game)
    safe_name = html.escape(game["user_name"])

    text = (
        f"💰 <b>Выигрыш забран!</b>\n"
        f"Игрок: <b>{safe_name}</b> | {cfg['emoji']} {cfg['name']} | "
        f"Ставка: <b>{amount} Lp</b> | "
        f"Этаж: <b>{passed}/{total_floors}</b> | <b>x{mult:.2f}</b>\n\n"
        f"{reveal}\n\n"
        f"💰 Выплата: <b>{payout} Lp</b> ({format_delta(profit)})\n"
        f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
    )
    await callback.answer(f"💰 Забрал {payout} Lp!")
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.edit_text(text, reply_markup=None)


@router.message(
    Command("rope", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_rope(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    now_ts = time.time()
    now_mono = time.monotonic()

    last_ts = get_stat_ts(chat_id, user.id, "last_rope")
    elapsed = now_ts - last_ts
    if elapsed < ROPE_COOLDOWN:
        await send_cooldown_reply(message, bot, "rope", ROPE_COOLDOWN - elapsed)
        return

    upsert_chat(chat_id, message.chat.title)
    cleanup_expired_roulettes(now_mono)
    cleanup_expired_mines(now_mono)
    cleanup_expired_towers(now_mono)

    if find_active_game(chat_id, user.id, only="rope"):
        await send_temp_warn(
            message, bot, "rope",
            "У тебя уже идёт игра в верёвку. Заверши её сначала.",
        )
        return

    reason = get_active_block_reason(chat_id, user.id, skip=("rope",))
    if reason:
        await send_temp_warn(message, bot, "rope", reason)
        return

    raw_arg = (command.args or "").strip()
    is_all = raw_arg.lower() == "all"
    if not is_all and (not raw_arg.isdigit() or int(raw_arg) <= 0):
        await send_temp_warn(
            message, bot, "rope",
            f"Укажи ставку целым числом от <b>{ROPE_MIN_BET}</b> до <b>{ROPE_MAX_BET} Lp</b> или <code>all</code>, например:\n"
            f"<code>/rope 50</code> или <code>/rope all</code>",
        )
        return

    user_level = get_larp_level(chat_id, user.id)
    if is_all:
        if user_level <= 0:
            await send_temp_warn(
                message, bot, "rope",
                "Недостаточно ларпа для ставки. Твой баланс: <b>0 Lp</b>.",
            )
            return
        amount = user_level
    else:
        amount = int(raw_arg)
        if amount < ROPE_MIN_BET:
            await send_temp_warn(
                message, bot, "rope",
                f"Минимальная ставка в верёвке — <b>{ROPE_MIN_BET} Lp</b>.",
            )
            return

        if amount > ROPE_MAX_BET:
            await send_temp_warn(
                message, bot, "rope",
                f"Максимальная ставка в верёвке — <b>{ROPE_MAX_BET} Lp</b>.",
            )
            return

        if user_level < amount:
            await send_temp_warn(
                message, bot, "rope",
                f"Недостаточно ларпа для ставки. Твой баланс: <b>{user_level} Lp</b>.",
            )
            return

    balance_before = start_game_db(
        chat_id=chat_id,
        user_id=user.id,
        name=user.full_name,
        username=user.username,
        amount=amount,
        now_ts=now_ts,
        cooldown_col="last_rope",
    )
    if balance_before is None:
        await send_temp_warn(message, bot, "rope", "Недостаточно ларпа для ставки.")
        return

    clear_temp_warn(bot, "rope", chat_id, user.id)

    game_id = secrets.token_hex(4)
    game = {
        "game_id": game_id,
        "chat_id": chat_id,
        "message_id": None,
        "user_id": user.id,
        "user_name": user.full_name,
        "user_username": user.username,
        "amount": amount,
        "balance_before": balance_before,
        "steps": 0,
        "locked": False,
        "action_token": "",
        "created_at": now_mono,
    }
    state.active_ropes[game_id] = game

    text, keyboard = format_rope_board(game)
    sent = await message.reply(text, reply_markup=keyboard)
    if game_id in state.active_ropes:
        state.active_ropes[game_id]["message_id"] = sent.message_id
        schedule_rope_timeout(bot, state.active_ropes[game_id], ROPE_TIMEOUT)


@router.callback_query(F.data.startswith("rope_climb:"))
async def cb_rope_climb(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = state.active_ropes.get(game_id)

    if not game:
        await callback.answer("Эта игра уже завершена.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    if game["locked"]:
        await callback.answer()
        return

    game["locked"] = True
    try:
        chat_id = game["chat_id"]
        amount = game["amount"]
        balance_before = game["balance_before"]
        steps = game["steps"]
        safe_name = html.escape(game["user_name"])

        if random.random() < ROPE_BREAK_CHANCE:
            state.active_ropes.pop(game_id, None)
            record_game_loss_db(chat_id, game["user_id"], amount)
            new_balance = get_larp_level(chat_id, game["user_id"])
            scale = render_rope_scale(steps, snapped=True)
            text = (
                f"💥 <b>Верёвка оборвалась!</b>\n"
                f"Игрок: <b>{safe_name}</b> | 🧗 Верёвка | "
                f"Ставка: <b>{amount} Lp</b> | Шагов: <b>{steps}</b>\n\n"
                f"{scale}\n\n"
                f"💸 Проигрыш: <b>-{amount} Lp</b>\n"
                f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
            )
            await callback.answer("💥 Верёвка оборвалась!")
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(text, reply_markup=None)
            return

        game["steps"] += 1
        text, keyboard = format_rope_board(game)
        schedule_rope_timeout(bot, game, ROPE_TIMEOUT)
        await callback.answer(
            f"🧗 Выше! x{calc_rope_multiplier(game['steps']):.2f}"
        )
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(text, reply_markup=keyboard)
    finally:
        if game_id in state.active_ropes:
            state.active_ropes[game_id]["locked"] = False


@router.callback_query(F.data.startswith("rope_cashout:"))
async def cb_rope_cashout(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = state.active_ropes.get(game_id)

    if not game:
        await callback.answer("Эта игра уже завершена.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    if game["steps"] < ROPE_MIN_CASHOUT_STEPS:
        await callback.answer(
            f"Выводить выигрыш можно минимум после {ROPE_MIN_CASHOUT_STEPS}-го шага!",
            show_alert=True,
        )
        return

    if game["locked"]:
        await callback.answer()
        return

    game["locked"] = True
    state.active_ropes.pop(game_id, None)

    chat_id = game["chat_id"]
    amount = game["amount"]
    balance_before = game["balance_before"]
    steps = game["steps"]
    mult = calc_rope_multiplier(steps)
    payout = round(amount * mult)
    new_balance = credit_payout_db(
        chat_id, game["user_id"], game["user_name"], payout, count_win=True
    )
    profit = payout - amount
    scale = render_rope_scale(steps)
    safe_name = html.escape(game["user_name"])

    text = (
        f"💰 <b>Выигрыш забран!</b>\n"
        f"Игрок: <b>{safe_name}</b> | 🧗 Верёвка | "
        f"Ставка: <b>{amount} Lp</b> | "
        f"Шагов: <b>{steps}</b> | <b>x{mult:.2f}</b>\n\n"
        f"{scale}\n\n"
        f"💰 Выплата: <b>{payout} Lp</b> ({format_delta(profit)})\n"
        f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
    )
    await callback.answer(f"💰 Забрал {payout} Lp!")
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.edit_text(text, reply_markup=None)
