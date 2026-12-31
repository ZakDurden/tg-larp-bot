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
    CASE_BASIC_PRICE,
    CASE_PREMIUM_PRICE,
    DICE_COOLDOWN,
    DICE_MAX_BET,
    DICE_MIN_BET,
    FARM_LEVELS,
    FARM_MAX_HOURS,
    FARM_MAX_LEVEL,
    LARP_BOOSTER2_CHANCE,
    LARP_BOOSTER2_MULT,
    LARP_BOOSTER2_PRICE,
    LARP_BOOSTER_CHANCE,
    LARP_BOOSTER_MULT,
    LARP_BOOSTER_PRICE,
    MENU_COOLDOWN,
    MENU_COOLDOWN_LABELS,
    MINES_GRID_DIM,
    MINES_OPTIONS,
    TOWER_MIN_CASHOUT_FLOOR,
    TOWER_MODES,
    WHEEL_COLORS,
    WHEEL_MAX_BET,
    WHEEL_MIN_BET,
)
from db import (
    calc_farm_income,
    get_farm_state,
    get_larp_booster_level,
    upsert_chat,
)
from handlers.casino import (
    calc_tower_multiplier,
    cmd_bj,
    cmd_case,
    cmd_mines,
    cmd_rope,
    cmd_tower,
    cmd_wheel,
)
from handlers.economy import (
    cmd_boost,
    cmd_farm,
    cmd_larp,
    cmd_profile,
    cmd_top_larp,
)
from handlers.pvp import (
    cmd_dep,
    cmd_rr,
    cmd_rob,
)
from utils import (
    format_remaining,
    get_cooldown_remaining,
    schedule_delete_by_id,
    send_cooldown_reply,
)

router = Router()

def menu_button(label: str, user_id: int, action: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=label, callback_data=f"mn:{user_id}:{action}")


def build_menu_screen(
    action: str, user_id: int, args: list[str], chat_id: int | None = None
) -> tuple[str, InlineKeyboardMarkup]:
    def button(label: str, target: str) -> InlineKeyboardButton:
        return menu_button(label, user_id, target)

    if action == "casino":
        mines_variants = "/".join(map(str, MINES_OPTIONS))
        tower_cfg = TOWER_MODES["tower"]
        pyramid_cfg = TOWER_MODES["pyramid"]
        tower_max = calc_tower_multiplier("tower", len(tower_cfg["doors"]))
        pyramid_max = calc_tower_multiplier("pyramid", len(pyramid_cfg["doors"]))
        text = (
            "🎰 <b>Казино</b>\n\n"
            f"• Мины — поле {MINES_GRID_DIM}×{MINES_GRID_DIM}, мины {mines_variants}\n"
            "• Очко (21) — дилер добирает до 17\n"
            f"• Кейсы — от {CASE_BASIC_PRICE} Lp\n"
            f"• Цветная рулетка — ставки {WHEEL_MIN_BET}–{WHEEL_MAX_BET} Lp\n"
            f"• Башня ({len(tower_cfg['doors'])} эт.) и Пирамида ({len(pyramid_cfg['doors'])} эт.) — "
            f"до x{tower_max:.2f} / x{pyramid_max:.2f}, вывод со {TOWER_MIN_CASHOUT_FLOOR}-го этажа\n"
            "• Верёвка — бесконечный подъём, обрыв 30%\n"
            "• Кости — угадай 1–3 числа (x4 / x2.5 / x1.8)\n\n"
            "Выбери игру:"
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [button("💣 Мины", "bets:mines")],
                [button("🃏 Очко (21)", "bets:bj")],
                [button("📦 Кейсы", "cases")],
                [button("🎡 Цветная рулетка", "colors")],
                [button("🗼 Башня", "bets:tower")],
                [button("🧗 Верёвка", "bets:rope")],
                [button("🎲 Кости", "dice")],
                [button("⬅️ Назад", "main")],
            ]
        )
        return text, keyboard

    if action == "pvp":
        text = (
            "⚔️ <b>PvP</b>\n\n"
            "• Дуэль 1 на 1 — ставки от 25 Lp\n"
            "• Русская рулетка — 2–4 игрока\n"
            "• Ограбить случайного — <code>/rob random</code>\n\n"
            "Конкретного игрока: ответь на его сообщение <code>/rob</code>.\n"
            "Перевести ларп: <code>/give @ник 50</code>."
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [button("🎲 Дуэль 1 на 1", "bets:duel")],
                [button("🔫 Русская рулетка", "bets:rr")],
                [button("🦹 Ограбить случайного", "do:rob")],
                [button("⬅️ Назад", "main")],
            ]
        )
        return text, keyboard

    if action == "bets":
        game = args[0] if args else ""
        if game in ("mines", "bj", "tower", "rope"):
            if game == "mines":
                title = "💣 <b>Мины</b>"
            elif game == "tower":
                title = "🗼 <b>Башня</b>"
            elif game == "rope":
                title = "🧗 <b>Верёвка</b>"
            else:
                title = "🃏 <b>Очко (21)</b>"
            hint = "Выбери ставку (или укажи свою от 1 Lp / all командой):"
            bets = (10, 25, 50, 100)
            back = "casino"
        elif game == "duel":
            title = "🎲 <b>Дуэль 1 на 1</b>"
            hint = "Выбери ставку:"
            bets = (25, 50, 100)
            back = "pvp"
        elif game == "rr":
            title = "🔫 <b>Русская рулетка</b>"
            hint = "Выбери ставку:"
            bets = (25, 50, 100)
            back = "pvp"
        else:
            return build_menu_screen("main", user_id, [], chat_id)

        rows = [
            [button(f"{bet} Lp", f"do:{game}:{bet}") for bet in bets]
        ]
        if game in ("duel", "mines", "bj", "tower", "rope"):
            rows.append([button("Ва-банк", f"do:{game}:all")])
        rows.append([button("⬅️ Назад", back)])
        return f"{title}\n\n{hint}", InlineKeyboardMarkup(inline_keyboard=rows)

    if action == "cases":
        text = "📦 <b>Кейсы</b>\n\nВыбери кейс:"
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [button(f"📦 Обычный ({CASE_BASIC_PRICE} Lp)", "do:case:basic")],
                [button(f"💎 Элитный ({CASE_PREMIUM_PRICE} Lp)", "do:case:premium")],
                [button("⬅️ Назад", "casino")],
            ]
        )
        return text, keyboard

    if action == "colors":
        text = "🎡 <b>Цветная рулетка</b>\n\nСначала выбери цвет:"
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [button("🔴 Красный x2", "wheelbet:red")],
                [button("⚫ Чёрный x2", "wheelbet:black")],
                [button("🟢 Зелёный x10", "wheelbet:green")],
                [button("⬅️ Назад", "casino")],
            ]
        )
        return text, keyboard

    if action == "wheelbet":
        color = args[0] if args else ""
        if color not in WHEEL_COLORS:
            return build_menu_screen("main", user_id, [], chat_id)

        color_name, color_emoji, color_mult = WHEEL_COLORS[color]
        text = (
            f"🎡 <b>Цветная рулетка</b>\n"
            f"Цвет: {color_emoji} <b>{color_name}</b> (x{color_mult})\n\n"
            f"Выбери ставку (или укажи свою от 1 Lp / all командой):"
        )
        rows = [
            [
                button(f"{bet} Lp", f"do:wheel:{color}:{bet}")
                for bet in (10, 25, 50, 100)
            ],
            [button("Ва-банк", f"do:wheel:{color}:all")],
            [button("⬅️ Назад", "colors")],
        ]
        return text, InlineKeyboardMarkup(inline_keyboard=rows)

    if action == "dice":
        text = (
            "🎲 <b>Кости</b>\n\n"
            "Команда: <code>/dice &lt;числа 1–6&gt; &lt;ставка&gt;</code>\n"
            "Укажи от 1 до 3 разных чисел, ставка — в конце.\n\n"
            "Множители:\n"
            "• 1 число — <b>x4</b>\n"
            "• 2 числа — <b>x2.5</b>\n"
            "• 3 числа — <b>x1.8</b>\n\n"
            f"Ставки: <b>{DICE_MIN_BET}–{DICE_MAX_BET} Lp</b>, кулдаун {DICE_COOLDOWN // 60} мин.\n"
            "Пример: <code>/dice 2 5 50</code> или <code>/dice 6 all</code>"
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[[button("⬅️ Назад", "casino")]]
        )
        return text, keyboard

    if action == "booster":
        chance_pct = round(LARP_BOOSTER_CHANCE * 100)
        chance2_pct = round(LARP_BOOSTER2_CHANCE * 100)
        booster_level = (
            get_larp_booster_level(chat_id, user_id)
            if chat_id is not None
            else 0
        )
        if booster_level >= 2:
            text = (
                "⚡ <b>Ларп-усилитель</b>\n\n"
                "Статус: <b>Максимальный уровень 2</b>\n"
                f"С шансом <b>{chance2_pct}%</b> утраивает "
                f"(<b>x{LARP_BOOSTER2_MULT}</b>) награду за <code>/larp</code>.\n"
                "Проверить статус можно командой <code>/boost</code>."
            )
            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[[button("⬅️ Назад", "main")]]
            )
            return text, keyboard

        if booster_level == 1:
            text = (
                "⚡ <b>Ларп-усилитель</b>\n\n"
                "Статус: ✅ <b>Уровень 1 активирован</b>\n"
                f"Текущий эффект: с шансом <b>{chance_pct}%</b> удваивает "
                f"(<b>x{LARP_BOOSTER_MULT}</b>) награду за <code>/larp</code>.\n\n"
                f"Улучшение до уровня 2: с шансом <b>{chance2_pct}%</b> утраивает "
                f"(<b>x{LARP_BOOSTER2_MULT}</b>) награду.\n"
                f"Цена улучшения: <b>{LARP_BOOSTER2_PRICE} Lp</b>.\n"
                "Проверить статус можно командой <code>/boost</code>."
            )
            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        button(
                            f"⚡ Улучшить до x{LARP_BOOSTER2_MULT} за {LARP_BOOSTER2_PRICE} Lp",
                            "do:boost:buy",
                        )
                    ],
                    [button("⬅️ Назад", "main")],
                ]
            )
            return text, keyboard

        text = (
            "⚡ <b>Ларп-усилитель</b>\n\n"
            f"С шансом <b>{chance_pct}%</b> удваивает (<b>x{LARP_BOOSTER_MULT}</b>) "
            f"награду за <code>/larp</code>.\n"
            f"Цена: <b>{LARP_BOOSTER_PRICE} Lp</b> (навсегда в этом чате).\n"
            f"Проверить статус можно командой <code>/boost</code>."
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [button(f"⚡ Купить ({LARP_BOOSTER_PRICE} Lp)", "do:boost:buy")],
                [button("⬅️ Назад", "main")],
            ]
        )
        return text, keyboard

    if action == "farm":
        start_rate = FARM_LEVELS[1]["rate"]
        start_price = FARM_LEVELS[1]["price"]
        max_rate = FARM_LEVELS[FARM_MAX_LEVEL]["rate"]
        max_cap = max_rate * FARM_MAX_HOURS
        text = (
            "🌾 <b>Ферма</b>\n\n"
            f"• Пассивный доход: 4 уровня — от <b>{start_rate} Lp/ч</b> "
            f"до <b>{max_rate} Lp/ч</b>.\n"
            f"• Накопление идёт до <b>{FARM_MAX_HOURS} ч</b> "
            f"(максимум <b>{max_cap} Lp</b> в день на "
            f"{FARM_MAX_LEVEL} ур.).\n"
            "• Накопленные Lp нельзя украсть через <code>/rob</code> до сбора.\n"
            "• Усилитель <code>/boost</code> на ферму не влияет.\n"
        )
        if chat_id is not None:
            farm_level, farm_last_claim = get_farm_state(chat_id, user_id)
            if farm_level <= 0 or farm_level not in FARM_LEVELS:
                text += (
                    f"\nСтатус: не куплена (цена <b>{start_price} Lp</b>)"
                )
            else:
                farm_rate = FARM_LEVELS[farm_level]["rate"]
                farm_claimable, farm_max_cap, _, _ = calc_farm_income(
                    farm_level, farm_last_claim, time.time()
                )
                text += (
                    f"\nСтатус: <b>ур. {farm_level}/{FARM_MAX_LEVEL}</b> "
                    f"({farm_rate} Lp/ч)\n"
                    f"📦 Накоплено: <b>{farm_claimable}/{farm_max_cap} Lp</b>"
                )
        text += (
            "\n\nОткрыть карточку: <code>/farm</code> "
            "или кнопкой ниже."
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [button("🌾 Открыть ферму", "do:farm")],
                [button("⬅️ Назад", "main")],
            ]
        )
        return text, keyboard

    if action == "suggest":
        text = (
            "💡 <b>Предложить идею</b>\n\n"
            "Отправь команду:\n"
            "<code>/suggest Твоя идея события</code>\n\n"
            "Идея уйдёт админам с кнопками статуса."
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[[button("⬅️ Назад", "main")]]
        )
        return text, keyboard

    if action == "main":
        text = "🎮 <b>Меню Larp</b>\n\nВыбери действие:"
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [button("🌱 Ларпить", "do:larp")],
                [
                    button("👤 Профиль", "do:profile"),
                    button("🏆 Топ-10", "do:top"),
                ],
                [
                    button("🎰 Казино", "casino"),
                    button("⚔️ PvP", "pvp"),
                ],
                [
                    button("⚡ Усилитель", "booster"),
                    button("🌾 Ферма", "farm"),
                ],
                [button("💡 Предложить идею", "suggest")],
            ]
        )
        return text, keyboard

    return build_menu_screen("main", user_id, [], chat_id)


async def menu_launch(callback: CallbackQuery, bot: Bot, args: list[str]) -> None:
    if not callback.from_user or not isinstance(callback.message, Message):
        await callback.answer()
        return

    menu_message = callback.message
    user_message = menu_message.model_copy(
        update={"from_user": callback.from_user}
    )
    target = args[0] if args else ""
    payload = args[1:]

    remaining = get_cooldown_remaining(
        target, menu_message.chat.id, callback.from_user.id
    )
    if remaining > 0:
        label = MENU_COOLDOWN_LABELS.get(target, "Команда на кулдауне, осталось")
        await callback.answer(f"⏳ {label} {format_remaining(remaining)}")
        return

    await callback.answer()

    if target == "larp":
        await cmd_larp(user_message, bot)
    elif target == "profile":
        await cmd_profile(user_message, CommandObject(args=""), bot)
    elif target == "top":
        await cmd_top_larp(user_message, bot)
    elif target == "boost":
        arg = payload[0] if payload else ""
        await cmd_boost(user_message, CommandObject(args=arg))
    elif target == "farm":
        await cmd_farm(user_message)
    elif target == "mines" and payload:
        await cmd_mines(user_message, CommandObject(args=payload[0]), bot)
    elif target == "bj" and payload:
        await cmd_bj(user_message, CommandObject(args=payload[0]), bot)
    elif target == "tower" and payload:
        await cmd_tower(user_message, CommandObject(args=payload[0]), bot)
    elif target == "rope" and payload:
        await cmd_rope(user_message, CommandObject(args=payload[0]), bot)
    elif target == "case" and payload and payload[0] in ("basic", "premium"):
        await cmd_case(
            user_message,
            CommandObject(args="1" if payload[0] == "basic" else "2"),
            bot,
        )
    elif target == "wheel" and len(payload) >= 2:
        await cmd_wheel(
            user_message,
            CommandObject(args=f"{payload[1]} {payload[0]}"),
            bot,
        )
    elif target == "duel" and payload:
        await cmd_dep(user_message, CommandObject(args=payload[0]), bot)
    elif target == "rr" and payload:
        await cmd_rr(user_message, CommandObject(args=payload[0]), bot)
    elif target == "rob":
        await cmd_rob(user_message, CommandObject(args="random"), bot)
    else:
        return

    menu_key = (menu_message.chat.id, callback.from_user.id)
    if state.last_menu_msg_id.get(menu_key) == menu_message.message_id:
        state.last_menu_msg_id.pop(menu_key, None)

    with suppress(TelegramAPIError):
        await menu_message.delete()


@router.message(
    Command("menu", "commands", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_menu(message: Message, bot: Bot) -> None:
    if not message.from_user:
        return

    chat_id = message.chat.id
    key = (chat_id, message.from_user.id)
    now = time.monotonic()

    if key in state.last_menu and now - state.last_menu[key] < MENU_COOLDOWN:
        await send_cooldown_reply(
            message, bot, "menu", MENU_COOLDOWN - (now - state.last_menu[key])
        )
        return
    state.last_menu[key] = now

    upsert_chat(chat_id, message.chat.title)

    prev_id = state.last_menu_msg_id.pop(key, None)
    if prev_id:
        schedule_delete_by_id(bot, chat_id, prev_id)

    text, keyboard = build_menu_screen("main", message.from_user.id, [], chat_id)
    sent = await message.answer(text, reply_markup=keyboard)
    state.last_menu_msg_id[key] = sent.message_id


@router.callback_query(F.data.startswith("mn:"))
async def cb_menu(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    parts = callback.data.split(":")
    if len(parts) < 3 or parts[0] != "mn":
        return

    try:
        owner_id = int(parts[1])
    except ValueError:
        return

    if callback.from_user.id != owner_id:
        await callback.answer("Открой своё меню через /menu", show_alert=True)
        return

    action = parts[2]
    args = parts[3:]

    if action == "do":
        await menu_launch(callback, bot, args)
        return

    menu_chat_id = (
        callback.message.chat.id
        if isinstance(callback.message, Message)
        else None
    )
    text, keyboard = build_menu_screen(action, owner_id, args, menu_chat_id)
    await callback.answer()
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.edit_text(text, reply_markup=keyboard)
