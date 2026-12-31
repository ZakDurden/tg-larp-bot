import asyncio
import html
import random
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
    CONFIRM_EXPIRE_SECONDS,
    DEP_COOLDOWN,
    DEP_EXPIRE_SECONDS,
    ROB_CHASE_CATCH_CHANCE,
    ROB_CHASE_TIMEOUT,
    ROB_COOLDOWN,
    ROB_MIN_BALANCE,
    RR_COOLDOWN,
    RR_EXPIRE_SECONDS,
    RR_SHOT_CHANCE,
    RR_TURN_TIMEOUT,
)
from db import (
    get_larp_level,
    get_random_rob_targets,
    get_stat_ts,
    rob_attempt,
    settle_duel,
    settle_rob_chase_caught,
    settle_roulette,
    transfer_larp,
    upsert_chat,
)
from utils import (
    cleanup_expired_confirmations,
    cleanup_expired_duels,
    cleanup_expired_mines,
    cleanup_expired_roulettes,
    cleanup_expired_towers,
    clear_temp_warn,
    find_active_game,
    get_active_block_reason,
    has_pending_confirmation,
    resolve_target_user,
    schedule_confirm_timeout,
    schedule_rob_chase_timeout,
    send_cooldown_reply,
    send_temp_warn,
)

router = Router()

def format_rr_lobby(game: dict, note: str = "") -> tuple[str, InlineKeyboardMarkup]:
    joined = len(game["players"])
    total = game["max_players"]
    amount = game["amount"]
    win_gain = amount * (total - 1)

    lines = [
        f"🔫 <b>Русская рулетка</b> на <b>{amount} Lp</b> ({joined}/{total})",
        f"Выигрыш выжившего: <b>+{win_gain} Lp</b>\n",
        "<b>Участники:</b>",
    ]
    for idx, p in enumerate(game["players"], start=1):
        lines.append(f"{idx}| {html.escape(p['name'])}")

    if note:
        lines.append(f"\n<i>{note}</i>")

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔫 Вступить",
                    callback_data=f"rr_join:{game['game_id']}",
                ),
                InlineKeyboardButton(
                    text="❌ Отменить",
                    callback_data=f"rr_cancel:{game['game_id']}",
                ),
            ]
        ]
    )
    return "\n".join(lines), keyboard


def format_rr_turn(game: dict, event_line: str = "") -> tuple[str, InlineKeyboardMarkup]:
    amount = game["amount"]
    win_gain = amount * (len(game["players"]) - 1)
    current = game["players"][game["turn_idx"]]

    lines = [
        f"🔫 <b>Русская рулетка</b> | Ставка: <b>{amount} Lp</b> | Выигрыш: <b>+{win_gain} Lp</b>\n",
        "<b>Игроки:</b>",
    ]
    for idx, p in enumerate(game["players"], start=1):
        safe_name = html.escape(p["name"])
        if p["alive"]:
            lines.append(f"{idx}| ❤️ {safe_name}")
        else:
            lines.append(f"{idx}| 💀 <s>{safe_name}</s>")

    if event_line:
        lines.append(f"\n{event_line}")

    safe_turn = html.escape(current["name"])
    lines.append(f"\n🎯 Очередь стрелять: <b>{safe_turn}</b>")

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"🔫 Выстрелить ({current['name'][:20]})",
                    callback_data=f"rr_shoot:{game['game_id']}",
                )
            ]
        ]
    )
    return "\n".join(lines), keyboard


def next_alive_index(players: list[dict], current_idx: int) -> int:
    total = len(players)
    for step in range(1, total + 1):
        idx = (current_idx + step) % total
        if players[idx]["alive"]:
            return idx
    return current_idx


async def rr_turn_timeout_worker(
    bot: Bot, game_id: str, turn_token: str, delay: int
) -> None:
    await asyncio.sleep(delay)
    game = state.active_roulettes.get(game_id)
    if (
        not game
        or game.get("stage") != "playing"
        or game.get("turn_token") != turn_token
    ):
        return

    game["turn_token"] = "locked"
    await execute_rr_shot(bot, game, auto=True)


def schedule_rr_turn_timeout(bot: Bot, game: dict) -> None:
    token = secrets.token_hex(4)
    game["turn_token"] = token
    task = asyncio.create_task(
        rr_turn_timeout_worker(bot, game["game_id"], token, RR_TURN_TIMEOUT)
    )
    state.background_tasks.add(task)
    task.add_done_callback(state.background_tasks.discard)


async def execute_rr_shot(bot: Bot, game: dict, auto: bool = False) -> None:
    chat_id = game["chat_id"]
    message_id = game.get("message_id")
    if not message_id:
        state.active_roulettes.pop(game["game_id"], None)
        return

    game["shots"] = game.get("shots", 0) + 1
    shooter = game["players"][game["turn_idx"]]
    safe_shooter = html.escape(shooter["name"])
    prefix = "⏰ <i>Время вышло — спуск нажат автоматически!</i>\n" if auto else ""

    if random.random() < RR_SHOT_CHANCE:
        shooter["alive"] = False
        event_line = f"{prefix}💥 <b>БАХ! {safe_shooter} выбывает из игры!</b>"
        alive = [p for p in game["players"] if p["alive"]]

        if len(alive) <= 1:
            state.active_roulettes.pop(game["game_id"], None)
            winner = alive[0]
            losers = [p for p in game["players"] if not p["alive"]]
            amount = game["amount"]

            (w_before, w_after), loser_stats = settle_roulette(
                chat_id, winner, losers, amount
            )

            safe_winner = html.escape(winner["name"])
            lines = [
                f"🔫 <b>Итоги русской рулетки (ставка {amount} Lp):</b>\n",
                f"{event_line}\n",
                f"🏆 Выжил и победил <b>{safe_winner}</b> ({w_before} Lp → <b>{w_after} Lp</b>)",
            ]
            for l_name, l_before, l_after in loser_stats:
                lines.append(
                    f"💀 Проиграл <b>{html.escape(l_name)}</b> ({l_before} Lp → <b>{l_after} Lp</b>)"
                )
            lines.append(f"\n🎯 Всего выстрелов: <b>{game['shots']}</b>")

            with suppress(TelegramAPIError):
                await bot.edit_message_text(
                    chat_id=chat_id,
                    message_id=message_id,
                    text="\n".join(lines),
                    reply_markup=None,
                )
            return

        game["turn_idx"] = next_alive_index(game["players"], game["turn_idx"])
        text, keyboard = format_rr_turn(game, event_line)
        schedule_rr_turn_timeout(bot, game)
        with suppress(TelegramAPIError):
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=text,
                reply_markup=keyboard,
            )
    else:
        event_line = f"{prefix}💨 <i>Щелчок! <b>{safe_shooter}</b> остался в живых.</i>"
        game["turn_idx"] = next_alive_index(game["players"], game["turn_idx"])
        text, keyboard = format_rr_turn(game, event_line)
        schedule_rr_turn_timeout(bot, game)
        with suppress(TelegramAPIError):
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=text,
                reply_markup=keyboard,
            )



@router.message(
    Command("rob", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_rob(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    robber = message.from_user
    chat_id = message.chat.id
    now_ts = time.time()
    now_mono = time.monotonic()

    last_ts = get_stat_ts(chat_id, robber.id, "last_rob")
    elapsed = now_ts - last_ts
    if elapsed < ROB_COOLDOWN:
        await send_cooldown_reply(message, bot, "rob", ROB_COOLDOWN - elapsed)
        return

    upsert_chat(chat_id, message.chat.title)
    cleanup_expired_roulettes(now_mono)
    cleanup_expired_mines(now_mono)
    cleanup_expired_towers(now_mono)

    reason = get_active_block_reason(chat_id, robber.id, skip=("chase",))
    if reason:
        await send_temp_warn(message, bot, "rob", reason)
        return

    robber_level = get_larp_level(chat_id, robber.id)
    if robber_level < ROB_MIN_BALANCE:
        await send_temp_warn(
            message, bot, "rob",
            f"Чтобы грабить, нужно минимум <b>{ROB_MIN_BALANCE} Lp</b>. "
            f"Твой баланс: <b>{robber_level} Lp</b>.",
        )
        return

    raw_args = (command.args or "").strip()
    victim_id = None
    victim_name = None
    victim_username = None

    if raw_args.lower() == "random":
        candidates = [
            row
            for row in get_random_rob_targets(chat_id, robber.id, now_ts)
            if not find_active_game(chat_id, row[0], skip=("chase",))
        ]
        if not candidates:
            await send_temp_warn(
                message, bot, "rob",
                f"Сейчас в чате нет подходящих целей для ограбления "
                f"(нужен баланс от <b>{ROB_MIN_BALANCE} Lp</b> и отсутствие защиты).",
            )
            return
        victim_id, victim_name, victim_username = random.choice(candidates)
    else:
        victim_id, victim_name, victim_username, err = resolve_target_user(
            message, command.args
        )
        if err:
            await send_temp_warn(message, bot, "rob", err)
            return

    if victim_id is None or victim_name is None:
        await send_temp_warn(
            message, bot, "rob",
            "Ответь на сообщение игрока командой <code>/rob</code>,\n"
            "укажи юзернейм: <code>/rob @ник</code>\n"
            "или выбери случайную цель: <code>/rob random</code>.",
        )
        return

    if victim_id == robber.id:
        await send_temp_warn(message, bot, "rob", "Нельзя ограбить самого себя.")
        return

    reason = get_active_block_reason(
        chat_id, victim_id, skip=("chase",), style="victim"
    )
    if reason:
        await send_temp_warn(message, bot, "rob", reason)
        return

    outcome = rob_attempt(
        chat_id=chat_id,
        robber_id=robber.id,
        robber_name=robber.full_name,
        robber_username=robber.username,
        victim_id=victim_id,
        victim_name=victim_name,
        victim_username=victim_username,
        now_ts=now_ts,
    )
    if outcome["error"]:
        await send_temp_warn(message, bot, "rob", outcome["error"])
        return

    clear_temp_warn(bot, "rob", chat_id, robber.id)

    safe_robber = html.escape(robber.full_name)
    safe_victim = html.escape(victim_name)
    victim_mention = f'<a href="tg://user?id={victim_id}">{safe_victim}</a>'
    chance_pct = outcome["chance_pct"]

    if outcome["success"]:
        stolen = outcome["stolen"]
        base_text = (
            f"🦹 <b>{safe_robber}</b> успешно ограбил <b>{victim_mention}</b> "
            f"и унёс <b>{stolen} Lp</b>! <i>(шанс {chance_pct}%)</i>\n\n"
            f"💰 {safe_robber}: {outcome['robber_before']} Lp → <b>{outcome['robber_after']} Lp</b>\n"
            f"💸 {safe_victim}: {outcome['victim_before']} Lp → <b>{outcome['victim_after']} Lp</b>"
        )
        chase_id = secrets.token_hex(4)
        catch_pct = round(ROB_CHASE_CATCH_CHANCE * 100)
        chase_hint = (
            f"\n\n<i>🚨 У жертвы есть {ROB_CHASE_TIMEOUT} сек., "
            f"чтобы попробовать поймать вора (шанс {catch_pct}%)!</i>"
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🚨 Поймать с поличным",
                        callback_data=f"rob_chase:{chase_id}",
                    )
                ]
            ]
        )
        state.active_chases[chase_id] = {
            "chase_id": chase_id,
            "chat_id": chat_id,
            "message_id": None,
            "robber_id": robber.id,
            "robber_name": robber.full_name,
            "victim_id": victim_id,
            "victim_name": victim_name,
            "stolen": stolen,
            "base_text": base_text,
            "created_at": time.monotonic(),
        }
        sent = await message.reply(base_text + chase_hint, reply_markup=keyboard)
        if chase_id in state.active_chases:
            state.active_chases[chase_id]["message_id"] = sent.message_id
            schedule_rob_chase_timeout(bot, chase_id, ROB_CHASE_TIMEOUT)
    else:
        fine = outcome["fine"]
        victim_comp = outcome["victim_comp"]
        text = (
            f"🚓 <b>{safe_robber}</b> попытался ограбить <b>{victim_mention}</b>, "
            f"но спалился! <i>(шанс был {chance_pct}%)</i>\n\n"
            f"Штраф: <b>-{fine} Lp</b> (жертве досталось <b>+{victim_comp} Lp</b>)\n"
            f"💸 {safe_robber}: {outcome['robber_before']} Lp → <b>{outcome['robber_after']} Lp</b>\n"
            f"🛡 {safe_victim}: {outcome['victim_before']} Lp → <b>{outcome['victim_after']} Lp</b>"
        )
        await message.reply(text)


@router.callback_query(F.data.startswith("rob_chase:"))
async def cb_rob_chase(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    chase_id = callback.data.split(":", 1)[1]
    chase = state.active_chases.get(chase_id)
    now = time.monotonic()

    if not chase or now - chase["created_at"] >= ROB_CHASE_TIMEOUT:
        state.active_chases.pop(chase_id, None)
        await callback.answer("Поздно — вор уже успел скрыться!", show_alert=True)
        return

    if callback.from_user.id != chase["victim_id"]:
        await callback.answer(
            "Поймать вора может только жертва ограбления!", show_alert=True
        )
        return

    chase = state.active_chases.pop(chase_id, None)
    if not chase:
        await callback.answer("Погоня уже завершена.", show_alert=True)
        return

    safe_robber = html.escape(chase["robber_name"])
    safe_victim = html.escape(chase["victim_name"])

    if random.random() < ROB_CHASE_CATCH_CHANCE:
        returned, robber_after, victim_after = settle_rob_chase_caught(
            chat_id=chase["chat_id"],
            robber_id=chase["robber_id"],
            victim_id=chase["victim_id"],
            stolen=chase["stolen"],
        )
        result_text = (
            f"{chase['base_text']}\n\n"
            f"🚨 <b>Погоня удалась!</b> <b>{safe_victim}</b> поймал вора с поличным!\n"
            f"Добычу отобрали, жертве удалось вернуть <b>{returned} Lp</b> из {chase['stolen']} Lp.\n"
            f"💸 {safe_robber}: <b>{robber_after} Lp</b>\n"
            f"🛡 {safe_victim}: <b>{victim_after} Lp</b>"
        )
        await callback.answer("Ты поймал вора с поличным!")
    else:
        result_text = (
            f"{chase['base_text']}\n\n"
            f"🏃 <b>{safe_victim}</b> бросился в погоню, "
            f"но <b>{safe_robber}</b> сумел оторваться и скрылся с добычей!"
        )
        await callback.answer("Вор сумел сбежать!")

    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.edit_text(result_text, reply_markup=None)


@router.message(
    Command("duel", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_dep(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    key = (chat_id, user.id)
    now = time.monotonic()

    cleanup_expired_duels(now)
    cleanup_expired_roulettes(now)
    cleanup_expired_mines(now)
    cleanup_expired_towers(now)
    cleanup_expired_confirmations(now)

    if key in state.last_dep and now - state.last_dep[key] < DEP_COOLDOWN:
        await send_cooldown_reply(
            message, bot, "duel", DEP_COOLDOWN - (now - state.last_dep[key])
        )
        return

    upsert_chat(chat_id, message.chat.title)

    reason = get_active_block_reason(chat_id, user.id, skip=("case",))
    if reason:
        await send_temp_warn(
            message, bot, "dep",
            delete_previous=False,
            text=reason,
        )
        return

    has_active = any(
        d["chat_id"] == chat_id and d["creator_id"] == user.id
        for d in state.active_duels.values()
    )
    if has_active:
        await send_temp_warn(
            message, bot, "dep",
            delete_previous=False,
            text="У тебя уже есть активный вызов. Дождись соперника или отмени его.",
        )
        return

    raw_arg = (command.args or "").strip()
    is_all = raw_arg.lower() == "all"

    if not is_all and (not raw_arg.isdigit() or int(raw_arg) <= 0):
        await send_temp_warn(
            message, bot, "dep",
            delete_previous=False,
            text="Укажи ставку целым числом больше 0 или <code>all</code>, например:\n"
            "<code>/duel 10</code> или <code>/duel all</code>",
        )
        return

    user_level = get_larp_level(chat_id, user.id)

    if is_all:
        if user_level <= 0:
            await send_temp_warn(
                message, bot, "dep",
                delete_previous=False,
                text=f"Недостаточно ларпа для ставки. Твой баланс: <b>{user_level} Lp</b>.",
            )
            return

        if has_pending_confirmation(chat_id, user.id):
            await send_temp_warn(
                message, bot, "dep",
                delete_previous=False,
                text="У тебя уже есть неподтверждённый запрос. Подтверди или отмени его выше.",
            )
            return

        conf_id = secrets.token_hex(4)
        state.pending_all_confirmations[conf_id] = {
            "type": "dep",
            "chat_id": chat_id,
            "message_id": None,
            "user_id": user.id,
            "user_name": user.full_name,
            "created_at": now,
        }
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="✅ Да, поставить всё",
                        callback_data=f"all_confirm_yes:{conf_id}",
                    ),
                    InlineKeyboardButton(
                        text="❌ Отмена",
                        callback_data=f"all_confirm_no:{conf_id}",
                    ),
                ]
            ]
        )
        safe_name = html.escape(user.full_name)
        sent = await message.reply(
            f"⚠️ <b>{safe_name}</b>, ты уверен, что хочешь кинуть вызов "
            f"на <b>весь баланс ({user_level} Lp)</b>?",
            reply_markup=keyboard,
        )
        if conf_id in state.pending_all_confirmations:
            state.pending_all_confirmations[conf_id]["message_id"] = sent.message_id
            schedule_confirm_timeout(bot, conf_id, CONFIRM_EXPIRE_SECONDS)
        return

    amount = int(raw_arg)
    if user_level < amount:
        await send_temp_warn(
            message, bot, "dep",
            delete_previous=False,
            text=f"Недостаточно ларпа для ставки. Твой баланс: <b>{user_level} Lp</b>.",
        )
        return

    duel_id = secrets.token_hex(4)
    state.active_duels[duel_id] = {
        "chat_id": chat_id,
        "creator_id": user.id,
        "creator_name": user.full_name,
        "amount": amount,
        "created_at": now,
    }

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Принять",
                    callback_data=f"dep_accept:{duel_id}",
                ),
                InlineKeyboardButton(
                    text="❌ Отменить",
                    callback_data=f"dep_cancel:{duel_id}",
                ),
            ]
        ]
    )

    safe_name = html.escape(user.full_name)
    await message.answer(
        f"🎲 <b>{safe_name}</b> кинул вызов на <b>{amount} Lp</b>!",
        reply_markup=keyboard,
    )


@router.callback_query(F.data.startswith("all_confirm_yes:"))
async def cb_all_confirm_yes(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    conf_id = callback.data.split(":", 1)[1]
    conf = state.pending_all_confirmations.get(conf_id)
    now = time.monotonic()

    if not conf or now - conf["created_at"] >= CONFIRM_EXPIRE_SECONDS:
        state.pending_all_confirmations.pop(conf_id, None)
        await callback.answer("Время на подтверждение истекло.", show_alert=True)
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    "⌛ Время на подтверждение истекло.", reply_markup=None
                )
        return

    if callback.from_user.id != conf["user_id"]:
        await callback.answer(
            "Подтвердить действие может только автор команды!", show_alert=True
        )
        return

    state.pending_all_confirmations.pop(conf_id, None)
    chat_id = conf["chat_id"]
    user_id = conf["user_id"]
    key = (chat_id, user_id)

    cleanup_expired_roulettes(now)
    cleanup_expired_mines(now)
    cleanup_expired_towers(now)

    reason = get_active_block_reason(
        chat_id, user_id, skip=("case",), style="exclaim"
    )
    if reason:
        game = find_active_game(chat_id, user_id, skip=("case",))
        cancel_texts = {
            "roulette": "❌ Отменено: ты участвуешь в русской рулетке.",
            "mines": "❌ Отменено: у тебя уже открыта игра в мины.",
            "bj": "❌ Отменено: у тебя уже открыта игра в очко.",
            "tower": "❌ Отменено: у тебя уже идёт игра в башню.",
            "rope": "❌ Отменено: у тебя уже идёт игра в верёвку.",
            "dice": "❌ Отменено: сейчас бросаются кости.",
            "chase": "❌ Отменено: за тобой идёт погоня!",
        }
        await callback.answer(reason, show_alert=True)
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    cancel_texts[game], reply_markup=None
                )
        return

    amount = get_larp_level(chat_id, user_id)
    if amount <= 0:
        await callback.answer("На балансе недостаточно Lp.", show_alert=True)
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    f"❌ Отменено: на балансе недостаточно ларпа ({amount} Lp).",
                    reply_markup=None,
                )
        return

    if conf["type"] == "dep":
        cleanup_expired_duels(now)
        has_active = any(
            d["chat_id"] == chat_id and d["creator_id"] == user_id
            for d in state.active_duels.values()
        )
        if has_active:
            await callback.answer("У тебя уже есть активный вызов!", show_alert=True)
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(
                        "❌ Отменено: у тебя уже есть активный вызов.", reply_markup=None
                    )
            return

        duel_id = secrets.token_hex(4)
        state.active_duels[duel_id] = {
            "chat_id": chat_id,
            "creator_id": user_id,
            "creator_name": conf["user_name"],
            "amount": amount,
            "created_at": now,
        }

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="✅ Принять",
                        callback_data=f"dep_accept:{duel_id}",
                    ),
                    InlineKeyboardButton(
                        text="❌ Отменить",
                        callback_data=f"dep_cancel:{duel_id}",
                    ),
                ]
            ]
        )
        safe_name = html.escape(conf["user_name"])
        await callback.answer("Вызов на весь баланс создан!")
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    f"🎲 <b>{safe_name}</b> кинул вызов на <b>{amount} Lp</b> (ва-банк)!",
                    reply_markup=keyboard,
                )

    elif conf["type"] == "give":
        result = transfer_larp(
            chat_id=chat_id,
            sender_id=user_id,
            sender_name=conf["user_name"],
            sender_username=conf["user_username"],
            receiver_id=conf["receiver_id"],
            receiver_name=conf["receiver_name"],
            receiver_username=conf["receiver_username"],
            amount=amount,
        )
        if result is None:
            await callback.answer("Недостаточно ларпа для перевода.", show_alert=True)
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(
                        "❌ Отменено: недостаточно ларпа для перевода.",
                        reply_markup=None,
                    )
            return

        new_sender_level, new_receiver_level = result
        sender_before = new_sender_level + amount
        receiver_before = new_receiver_level - amount
        state.last_give[key] = now

        safe_sender = html.escape(conf["user_name"])
        safe_receiver = html.escape(conf["receiver_name"])
        await callback.answer("Перевод выполнен!")
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    f"💸 <b>{safe_sender}</b> передал <b>{amount} Lp</b> игроку <b>{safe_receiver}</b>!\n\n"
                    f"📤 {safe_sender}: {sender_before} Lp → <b>{new_sender_level} Lp</b>\n"
                    f"📥 {safe_receiver}: {receiver_before} Lp → <b>{new_receiver_level} Lp</b>",
                    reply_markup=None,
                )


@router.callback_query(F.data.startswith("all_confirm_no:"))
async def cb_all_confirm_no(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    conf_id = callback.data.split(":", 1)[1]
    conf = state.pending_all_confirmations.get(conf_id)

    if not conf:
        await callback.answer("Запрос уже закрыт.", show_alert=True)
        return

    if callback.from_user.id != conf["user_id"]:
        await callback.answer(
            "Отменить действие может только автор команды!", show_alert=True
        )
        return

    state.pending_all_confirmations.pop(conf_id, None)
    await callback.answer("Отменено.")
    if isinstance(callback.message, Message):
        safe_name = html.escape(conf["user_name"])
        with suppress(TelegramAPIError):
            await callback.message.edit_text(
                f"❌ <b>{safe_name}</b> передумал ставить/передавать весь баланс.",
                reply_markup=None,
            )


@router.callback_query(F.data.startswith("dep_accept:"))
async def cb_dep_accept(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    duel_id = callback.data.split(":", 1)[1]
    duel = state.active_duels.get(duel_id)
    now = time.monotonic()

    if not duel or now - duel["created_at"] >= DEP_EXPIRE_SECONDS:
        state.active_duels.pop(duel_id, None)
        await callback.answer("Этот вызов уже неактуален.", show_alert=True)
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text("⌛ Вызов истёк.")
        return

    acceptor = callback.from_user
    if acceptor.id == duel["creator_id"]:
        await callback.answer("Нельзя принять собственный вызов!", show_alert=True)
        return

    chat_id = duel["chat_id"]
    reason = get_active_block_reason(
        chat_id, acceptor.id, skip=("case",), style="exclaim"
    )
    if reason:
        await callback.answer(reason, show_alert=True)
        return

    amount = duel["amount"]

    acceptor_level = get_larp_level(chat_id, acceptor.id)
    if acceptor_level < amount:
        await callback.answer(
            f"Недостаточно ларпа! У тебя {acceptor_level} Lp, а нужно минимум {amount} Lp.",
            show_alert=True,
        )
        return

    creator_level = get_larp_level(chat_id, duel["creator_id"])
    if creator_level < amount:
        state.active_duels.pop(duel_id, None)
        await callback.answer("У автора вызова уже не хватает ларпа.", show_alert=True)
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    "❌ Вызов отменён: у автора недостаточно ларпа."
                )
        return

    state.active_duels.pop(duel_id, None)
    state.last_dep[(chat_id, duel["creator_id"])] = now

    players = [
        (duel["creator_id"], duel["creator_name"]),
        (acceptor.id, acceptor.full_name),
    ]
    winner, loser = random.sample(players, 2)
    winner_id, winner_name = winner
    loser_id, loser_name = loser

    winner_level, loser_level = settle_duel(
        chat_id, winner_id, winner_name, loser_id, loser_name, amount
    )
    winner_before = winner_level - amount
    loser_before = loser_level + amount

    safe_winner = html.escape(winner_name)
    safe_loser = html.escape(loser_name)
    result_text = (
        f"🎰 <b>Итоги дуэли на {amount} Lp:</b>\n\n"
        f"🏆 Победил <b>{safe_winner}</b> ({winner_before} Lp → <b>{winner_level} Lp</b>)\n"
        f"💀 Проиграл <b>{safe_loser}</b> ({loser_before} Lp → <b>{loser_level} Lp</b>)"
    )

    await callback.answer()
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.edit_text(result_text)


@router.callback_query(F.data.startswith("dep_cancel:"))
async def cb_dep_cancel(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    duel_id = callback.data.split(":", 1)[1]
    duel = state.active_duels.get(duel_id)

    if not duel:
        await callback.answer("Этот вызов уже закрыт.", show_alert=True)
        return

    if callback.from_user.id != duel["creator_id"]:
        await callback.answer("Отменить вызов может только его автор.", show_alert=True)
        return

    state.active_duels.pop(duel_id, None)
    await callback.answer("Вызов отменён.")

    if isinstance(callback.message, Message):
        safe_name = html.escape(duel["creator_name"])
        with suppress(TelegramAPIError):
            await callback.message.edit_text(
                f"❌ <b>{safe_name}</b> отменил вызов на {duel['amount']} Lp."
            )


@router.message(
    Command("rr", "roulette", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_rr(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    key = (chat_id, user.id)
    now = time.monotonic()

    cleanup_expired_roulettes(now)
    cleanup_expired_mines(now)
    cleanup_expired_towers(now)

    if key in state.last_rr and now - state.last_rr[key] < RR_COOLDOWN:
        await send_cooldown_reply(
            message, bot, "rr", RR_COOLDOWN - (now - state.last_rr[key])
        )
        return

    upsert_chat(chat_id, message.chat.title)

    if find_active_game(chat_id, user.id, only="roulette"):
        await send_temp_warn(
            message, bot, "rr",
            delete_previous=False,
            text="Ты уже участвуешь в русской рулетке в этом чате.",
        )
        return

    reason = get_active_block_reason(chat_id, user.id, skip=("roulette", "case"))
    if reason:
        await send_temp_warn(
            message, bot, "rr",
            delete_previous=False,
            text=reason,
        )
        return

    raw_arg = (command.args or "").strip()
    if not raw_arg.isdigit() or int(raw_arg) <= 0:
        await send_temp_warn(
            message, bot, "rr",
            delete_previous=False,
            text="Укажи ставку целым числом больше 0, например:\n"
            "<code>/rr 10</code>",
        )
        return

    amount = int(raw_arg)
    user_level = get_larp_level(chat_id, user.id)
    if user_level < amount:
        await send_temp_warn(
            message, bot, "rr",
            delete_previous=False,
            text=f"Недостаточно ларпа для ставки. Твой баланс: <b>{user_level} Lp</b>.",
        )
        return

    game_id = secrets.token_hex(4)
    state.active_roulettes[game_id] = {
        "game_id": game_id,
        "chat_id": chat_id,
        "message_id": None,
        "creator_id": user.id,
        "creator_name": user.full_name,
        "amount": amount,
        "stage": "choosing_size",
        "max_players": 0,
        "players": [{"id": user.id, "name": user.full_name, "alive": True}],
        "turn_idx": 0,
        "turn_token": "",
        "shots": 0,
        "created_at": now,
    }

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="2 игрока",
                    callback_data=f"rr_size:{game_id}:2",
                ),
                InlineKeyboardButton(
                    text="3 игрока",
                    callback_data=f"rr_size:{game_id}:3",
                ),
                InlineKeyboardButton(
                    text="4 игрока",
                    callback_data=f"rr_size:{game_id}:4",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="❌ Отменить",
                    callback_data=f"rr_cancel:{game_id}",
                )
            ],
        ]
    )

    safe_name = html.escape(user.full_name)
    sent = await message.answer(
        f"🔫 <b>{safe_name}</b> запускает русскую рулетку на <b>{amount} Lp</b>!\n"
        f"Выберите количество игроков:",
        reply_markup=keyboard,
    )
    state.active_roulettes[game_id]["message_id"] = sent.message_id


@router.callback_query(F.data.startswith("rr_size:"))
async def cb_rr_size(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    parts = callback.data.split(":")
    if len(parts) != 3:
        return
    game_id, size_str = parts[1], parts[2]
    game = state.active_roulettes.get(game_id)
    now = time.monotonic()

    if not game or now - game["created_at"] >= RR_EXPIRE_SECONDS:
        state.active_roulettes.pop(game_id, None)
        await callback.answer("Эта игра уже неактуальна.", show_alert=True)
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text("⌛ Время ожидания истекло.")
        return

    if callback.from_user.id != game["creator_id"]:
        await callback.answer(
            "Выбрать количество игроков может только создатель игры.", show_alert=True
        )
        return

    if game["stage"] != "choosing_size" or size_str not in {"2", "3", "4"}:
        await callback.answer()
        return

    game["max_players"] = int(size_str)
    game["stage"] = "recruiting"
    game["created_at"] = now

    text, keyboard = format_rr_lobby(game)
    await callback.answer()
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.edit_text(text, reply_markup=keyboard)


@router.callback_query(F.data.startswith("rr_join:"))
async def cb_rr_join(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = state.active_roulettes.get(game_id)
    now = time.monotonic()

    if not game or game["stage"] != "recruiting" or now - game["created_at"] >= RR_EXPIRE_SECONDS:
        if game and game.get("stage") != "playing":
            state.active_roulettes.pop(game_id, None)
        await callback.answer("Набор в эту игру уже закрыт.", show_alert=True)
        if isinstance(callback.message, Message) and not game:
            with suppress(TelegramAPIError):
                await callback.message.edit_text("⌛ Набор игроков истёк.")
        return

    joiner = callback.from_user
    if any(p["id"] == joiner.id for p in game["players"]):
        await callback.answer("Ты уже в списке участников!", show_alert=True)
        return

    chat_id = game["chat_id"]
    if find_active_game(chat_id, joiner.id, only="roulette"):
        await callback.answer(
            "Ты уже участвуешь в другой русской рулетке!", show_alert=True
        )
        return

    reason = get_active_block_reason(
        chat_id, joiner.id, skip=("roulette", "case"), style="exclaim"
    )
    if reason:
        await callback.answer(reason, show_alert=True)
        return

    amount = game["amount"]
    joiner_level = get_larp_level(chat_id, joiner.id)
    if joiner_level < amount:
        await callback.answer(
            f"Недостаточно ларпа! У тебя {joiner_level} Lp, а нужно минимум {amount} Lp.",
            show_alert=True,
        )
        return

    game["players"].append({"id": joiner.id, "name": joiner.full_name, "alive": True})

    if len(game["players"]) < game["max_players"]:
        text, keyboard = format_rr_lobby(game)
        await callback.answer("Ты в игре!")
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(text, reply_markup=keyboard)
        return

    valid_players = []
    dropped_names = []
    for p in game["players"]:
        if get_larp_level(chat_id, p["id"]) >= amount:
            valid_players.append(p)
        else:
            dropped_names.append(html.escape(p["name"]))

    if len(valid_players) < game["max_players"]:
        game["players"] = valid_players
        if not valid_players:
            state.active_roulettes.pop(game_id, None)
            await callback.answer("Игра отменена: у игроков не хватило ларпа.", show_alert=True)
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(
                        "❌ Игра отменена: у участников недостаточно ларпа."
                    )
            return

        note = f"Выбыли из-за нехватки ларпа: {', '.join(dropped_names)}"
        text, keyboard = format_rr_lobby(game, note=note)
        await callback.answer("Не у всех участников хватило баланса.", show_alert=True)
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(text, reply_markup=keyboard)
        return

    game["stage"] = "playing"
    game["turn_idx"] = 0
    state.last_rr[(chat_id, game["creator_id"])] = now
    text, keyboard = format_rr_turn(game)
    schedule_rr_turn_timeout(bot, game)

    await callback.answer("Игра начинается!")
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.edit_text(text, reply_markup=keyboard)


@router.callback_query(F.data.startswith("rr_shoot:"))
async def cb_rr_shoot(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = state.active_roulettes.get(game_id)

    if not game or game.get("stage") != "playing":
        await callback.answer("Эта игра уже завершена.", show_alert=True)
        return

    current_player = game["players"][game["turn_idx"]]
    if callback.from_user.id != current_player["id"]:
        await callback.answer(
            f"Сейчас очередь игрока {current_player['name']}!", show_alert=True
        )
        return

    if game.get("turn_token") == "locked":
        await callback.answer()
        return

    game["turn_token"] = "locked"
    await callback.answer()
    await execute_rr_shot(bot, game, auto=False)


@router.callback_query(F.data.startswith("rr_cancel:"))
async def cb_rr_cancel(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = state.active_roulettes.get(game_id)

    if not game or game.get("stage") == "playing":
        await callback.answer("Эту игру уже нельзя отменить.", show_alert=True)
        return

    if callback.from_user.id != game["creator_id"]:
        await callback.answer("Отменить игру может только её создатель.", show_alert=True)
        return

    state.active_roulettes.pop(game_id, None)
    await callback.answer("Игра отменена.")

    if isinstance(callback.message, Message):
        safe_name = html.escape(game["creator_name"])
        with suppress(TelegramAPIError):
            await callback.message.edit_text(
                f"❌ <b>{safe_name}</b> отменил русскую рулетку на {game['amount']} Lp."
            )
