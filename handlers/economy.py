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
    BJ_COOLDOWN,
    BOOST_COOLDOWN,
    CASE_COOLDOWN,
    CONFIRM_EXPIRE_SECONDS,
    DICE_COOLDOWN,
    FARM_COOLDOWN,
    FARM_LEVELS,
    FARM_MAX_HOURS,
    FARM_MAX_LEVEL,
    GIVE_COOLDOWN,
    LARP_BOOSTER2_CHANCE,
    LARP_BOOSTER2_MULT,
    LARP_BOOSTER2_PRICE,
    LARP_BOOSTER_CHANCE,
    LARP_BOOSTER_MULT,
    LARP_BOOSTER_PRICE,
    LARP_COOLDOWN,
    LARP_EXTRA_CHANCE,
    LARP_MAX_GAIN,
    LARP_MIN_GAIN,
    MINES_COOLDOWN,
    PROFILE_COOLDOWN,
    ROB_COOLDOWN,
    ROPE_COOLDOWN,
    TOP_COOLDOWN,
    TOWER_COOLDOWN,
    WARN_DELETE_AFTER,
    WHEEL_COOLDOWN,
)
from db import (
    add_larp,
    buy_larp_booster_db,
    buy_or_upgrade_farm_db,
    calc_farm_income,
    claim_farm_db,
    get_farm_state,
    get_larp_booster_level,
    get_larp_booster_price,
    get_larp_level,
    get_larp_state,
    get_top_larpers,
    get_user_profile,
    get_user_rank,
    roll_event,
    transfer_larp,
    upsert_chat,
)
from utils import (
    cleanup_expired_confirmations,
    cleanup_expired_mines,
    cleanup_expired_roulettes,
    cleanup_expired_towers,
    find_active_game,
    format_cd_status,
    format_delta,
    format_remaining,
    get_active_block_reason,
    has_pending_confirmation,
    react_sleep,
    resolve_target_user,
    schedule_confirm_timeout,
    schedule_delete,
    schedule_delete_by_id,
    send_cooldown_reply,
    send_temp_warn,
)

router = Router()

@router.message(
    Command("profile", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_profile(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    requester = message.from_user
    chat_id = message.chat.id
    key = (chat_id, requester.id)
    now_mono = time.monotonic()

    if key in state.last_profile and now_mono - state.last_profile[key] < PROFILE_COOLDOWN:
        await send_cooldown_reply(
            message, bot, "profile", PROFILE_COOLDOWN - (now_mono - state.last_profile[key])
        )
        return
    state.last_profile[key] = now_mono

    upsert_chat(chat_id, message.chat.title)

    target_id, _, _, err = resolve_target_user(message, command.args)
    if err:
        warn_msg = await message.reply(err)
        schedule_delete(warn_msg, WARN_DELETE_AFTER)
        return

    is_self = target_id is None or target_id == requester.id
    if target_id is None:
        target_id = requester.id

    profile = get_user_profile(chat_id, target_id)
    if not profile:
        if is_self:
            await message.reply("Ты ещё ни разу не ларпил в этом чате. Пропиши /larp!")
        else:
            await message.reply("Этот игрок ещё ни разу не ларпил в этом чате.")
        return

    now_ts = time.time()
    total_games = profile["games_won"] + profile["games_lost"]
    if total_games > 0:
        winrate = round((profile["games_won"] / total_games) * 100)
        games_line = (
            f"<b>{profile['games_won']}</b> побед / <b>{profile['games_lost']}</b> пораж. "
            f"({winrate}%)"
        )
    else:
        games_line = "пока нет игр"

    booster_level = profile["booster_level"]
    if booster_level >= 2:
        booster_status = (
            f"макс. уровень 2 "
            f"(шанс {round(LARP_BOOSTER2_CHANCE * 100)}% на x{LARP_BOOSTER2_MULT})"
        )
    elif booster_level == 1:
        booster_status = (
            f"уровень 1 (шанс {round(LARP_BOOSTER_CHANCE * 100)}% на x{LARP_BOOSTER_MULT}) "
            f"— можно улучшить до x{LARP_BOOSTER2_MULT} за {LARP_BOOSTER2_PRICE} Lp"
        )
    else:
        booster_status = (
            f"не куплен (<code>/boost</code> — {LARP_BOOSTER_PRICE} Lp)"
        )

    farm_level = profile["farm_level"]
    if farm_level <= 0 or farm_level not in FARM_LEVELS:
        farm_line = (
            f"• Ферма: <b>не куплена "
            f"(<code>/farm</code> — {FARM_LEVELS[1]['price']} Lp)</b>"
        )
    else:
        farm_rate = FARM_LEVELS[farm_level]["rate"]
        farm_claimable, farm_max_cap, _, _ = calc_farm_income(
            farm_level, profile["farm_last_claim"], now_ts
        )
        farm_line = (
            f"• Ферма: <b>ур. {farm_level}/{FARM_MAX_LEVEL} "
            f"({farm_rate} Lp/ч, накоплено "
            f"{farm_claimable}/{farm_max_cap} Lp)</b>"
        )

    larp_cd_text = (
        "✅ готов (бонусный)"
        if profile["extra_larp"]
        else format_cd_status(profile["last_larp"], LARP_COOLDOWN, now_ts)
    )

    safe_name = html.escape(profile["name"])
    text = (
        f"👤 <b>Профиль: {safe_name}</b>\n\n"
        f"💰 Баланс: <b>{profile['level']} Lp</b> "
        f"(топ <b>#{profile['rank']}</b> из {profile['total_players']})\n"
        f"• Рекорд баланса: <b>{profile['max_level']} Lp</b>\n"
        f"• Утрачено ларпа: <b>{profile['total_lost']} Lp</b>\n"
        f"• Усилитель /larp: <b>{booster_status}</b>\n"
        f"{farm_line}\n\n"
        f"📊 <b>Статистика:</b>\n"
        f"• Прописано /larp: <b>{profile['larp_count']}</b>\n"
        f"• Игры: {games_line}\n"
        f"• Ограбления: <b>{profile['robs_success']}</b> удачн. / "
        f"<b>{profile['robs_failed']}</b> провал. "
        f"(украдено <b>{profile['stolen_total']} Lp</b>)\n\n"
        f"⏳ <b>Таймеры:</b>\n"
        f"• /larp: {larp_cd_text}\n"
        f"• /rob: {format_cd_status(profile['last_rob'], ROB_COOLDOWN, now_ts)}\n"
        f"• /mines: {format_cd_status(profile['last_mines'], MINES_COOLDOWN, now_ts)}\n"
        f"• /bj: {format_cd_status(profile['last_bj'], BJ_COOLDOWN, now_ts)}\n"
        f"• /case: {format_cd_status(profile['last_case'], CASE_COOLDOWN, now_ts)}\n"
        f"• /wheel: {format_cd_status(profile['last_wheel'], WHEEL_COOLDOWN, now_ts)}\n"
        f"• /dice: {format_cd_status(profile['last_dice'], DICE_COOLDOWN, now_ts)}\n"
        f"• /tower: {format_cd_status(profile['last_tower'], TOWER_COOLDOWN, now_ts)}\n"
        f"• /rope: {format_cd_status(profile['last_rope'], ROPE_COOLDOWN, now_ts)}"
    )

    prev_profile_id = state.last_profile_msg_id.pop(key, None)
    if prev_profile_id:
        schedule_delete_by_id(bot, chat_id, prev_profile_id)

    sent = await message.reply(text)
    state.last_profile_msg_id[key] = sent.message_id


@router.message(
    Command("larp", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
@router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    lambda message: bool(message.text) and message.text.strip().lower() == "ларп",
)
async def cmd_larp(message: Message, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    now_ts = time.time()

    last_ts, has_extra = get_larp_state(chat_id, user.id)
    elapsed = now_ts - last_ts
    on_cooldown = elapsed < LARP_COOLDOWN

    if on_cooldown and not has_extra:
        await send_cooldown_reply(message, bot, "larp", LARP_COOLDOWN - elapsed)
        return

    upsert_chat(chat_id, message.chat.title)
    display_name = user.full_name
    booster_level = get_larp_booster_level(chat_id, user.id)
    if booster_level >= 2:
        booster_chance = LARP_BOOSTER2_CHANCE
        booster_mult = LARP_BOOSTER2_MULT
    elif booster_level == 1:
        booster_chance = LARP_BOOSTER_CHANCE
        booster_mult = LARP_BOOSTER_MULT
    else:
        booster_chance = 0.0
        booster_mult = 1

    used_extra = on_cooldown and has_extra
    got_extra = (not used_extra) and (random.random() < LARP_EXTRA_CHANCE)
    next_extra_flag = 1 if got_extra else 0

    footer_line = (
        "🍀 <b>Удача! Можешь поларпить ещё раз</b>"
        if got_extra
        else "Следующая попытка через час."
    )

    event = roll_event()
    if event:
        gain = event["bonus"]
        boosted = (
            gain > 0
            and booster_level > 0
            and random.random() < booster_chance
        )
        if boosted:
            gain *= booster_mult

        new_level = add_larp(
            chat_id,
            user.id,
            display_name,
            user.username,
            gain,
            now_ts,
            extra_larp=next_extra_flag,
        )
        rank, _ = get_user_rank(chat_id, user.id)
        delta = format_delta(gain)
        boost_tag = f" ⚡ <b>x{booster_mult} усилитель!</b>" if boosted else ""
        safe_event_text = html.escape(event["text"])
        text = (
            f"🎲 <b>{safe_event_text}!</b> ({delta}){boost_tag}\n"
            f"Уровень ларпа: <b>{new_level} Lp</b>\n"
            f"Место в топе: <b>#{rank}</b>\n"
            f"{footer_line}"
        )
    else:
        gain = random.randint(LARP_MIN_GAIN, LARP_MAX_GAIN)
        boosted = (
            booster_level > 0 and random.random() < booster_chance
        )
        if boosted:
            gain *= booster_mult

        new_level = add_larp(
            chat_id,
            user.id,
            display_name,
            user.username,
            gain,
            now_ts,
            extra_larp=next_extra_flag,
        )
        rank, _ = get_user_rank(chat_id, user.id)
        delta = format_delta(gain)
        boost_tag = f" ⚡ <b>x{booster_mult} усилитель!</b>" if boosted else ""
        text = (
            f"Вы ларпите, уровень ларпа <b>{new_level} Lp</b> ({delta}){boost_tag}\n"
            f"Место в топе: <b>#{rank}</b>\n"
            f"{footer_line}"
        )

    await message.reply(text)


def format_booster_card(
    chat_id: int, user_id: int, user_name: str
) -> tuple[str, InlineKeyboardMarkup | None]:
    safe_name = html.escape(user_name)
    chance_pct = round(LARP_BOOSTER_CHANCE * 100)
    chance2_pct = round(LARP_BOOSTER2_CHANCE * 100)
    level = get_larp_booster_level(chat_id, user_id)
    balance = get_larp_level(chat_id, user_id)

    if level >= 2:
        text = (
            f"⚡ <b>Ларп-усилитель</b> | Игрок: <b>{safe_name}</b>\n\n"
            f"Статус: ✅ <b>Максимальный уровень 2</b>\n"
            f"Эффект: с шансом <b>{chance2_pct}%</b> утраивает "
            f"(<b>x{LARP_BOOSTER2_MULT}</b>) награду за <code>/larp</code>."
        )
        return text, None

    if level == 1:
        text = (
            f"⚡ <b>Ларп-усилитель</b> | Игрок: <b>{safe_name}</b>\n\n"
            f"Статус: ✅ <b>Уровень 1 активирован</b>\n"
            f"Текущий эффект: с шансом <b>{chance_pct}%</b> удваивает "
            f"(<b>x{LARP_BOOSTER_MULT}</b>) награду за <code>/larp</code>.\n\n"
            f"Следующий уровень: с шансом <b>{chance2_pct}%</b> утраивает "
            f"(<b>x{LARP_BOOSTER2_MULT}</b>) награду.\n"
            f"💰 Цена улучшения: <b>{LARP_BOOSTER2_PRICE} Lp</b>\n"
            f"👛 Твой баланс: <b>{balance} Lp</b>"
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"⚡ Улучшить до x{LARP_BOOSTER2_MULT} за {LARP_BOOSTER2_PRICE} Lp",
                        callback_data=f"boost_buy:{user_id}",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="❌ Закрыть",
                        callback_data=f"boost_close:{user_id}",
                    )
                ],
            ]
        )
        return text, keyboard

    text = (
        f"⚡ <b>Ларп-усилитель</b> | Игрок: <b>{safe_name}</b>\n\n"
        f"Эффект: после покупки при каждом <code>/larp</code> есть шанс "
        f"<b>{chance_pct}%</b> получить <b>x{LARP_BOOSTER_MULT} Lp</b>.\n"
        f"Действует постоянно в этом чате.\n\n"
        f"💰 Цена: <b>{LARP_BOOSTER_PRICE} Lp</b>\n"
        f"👛 Твой баланс: <b>{balance} Lp</b>"
    )
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"⚡ Купить за {LARP_BOOSTER_PRICE} Lp",
                    callback_data=f"boost_buy:{user_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="❌ Закрыть",
                    callback_data=f"boost_close:{user_id}",
                )
            ],
        ]
    )
    return text, keyboard


@router.message(
    Command("boost", "booster", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_boost(message: Message, command: CommandObject) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    key = (chat_id, user.id)
    now = time.monotonic()

    if key in state.last_boost and now - state.last_boost[key] < BOOST_COOLDOWN:
        await react_sleep(message)
        return
    state.last_boost[key] = now

    upsert_chat(chat_id, message.chat.title)

    raw_arg = (command.args or "").strip().lower()
    if raw_arg in {"buy", "купить"}:
        if find_active_game(chat_id, user.id):
            warn_msg = await message.reply(
                "Сначала закончи активную игру или скройся от погони!"
            )
            schedule_delete(warn_msg, WARN_DELETE_AFTER)
            return

        old_level = get_larp_booster_level(chat_id, user.id)
        required_price = get_larp_booster_price(old_level)
        status, balance = buy_larp_booster_db(
            chat_id=chat_id,
            user_id=user.id,
            name=user.full_name,
            username=user.username,
        )
        safe_name = html.escape(user.full_name)
        if status == "already_max":
            await message.reply(
                f"⚡ <b>{safe_name}</b>, у тебя уже максимальный уровень усилителя "
                f"(x{LARP_BOOSTER2_MULT})!"
            )
        elif status == "insufficient_funds":
            warn_msg = await message.reply(
                f"Недостаточно ларпа для покупки/улучшения усилителя. "
                f"Нужно <b>{required_price} Lp</b>, твой баланс: <b>{balance} Lp</b>."
            )
            schedule_delete(warn_msg, WARN_DELETE_AFTER)
        else:
            before = balance + required_price
            if old_level == 0:
                chance_pct = round(LARP_BOOSTER_CHANCE * 100)
                await message.reply(
                    f"⚡ <b>{safe_name}</b> купил <b>ларп-усилитель</b> (уровень 1)!\n"
                    f"Теперь при каждом <code>/larp</code> есть шанс <b>{chance_pct}%</b> "
                    f"получить <b>x{LARP_BOOSTER_MULT} Lp</b>.\n"
                    f"Баланс: {before} Lp → <b>{balance} Lp</b>"
                )
            else:
                chance2_pct = round(LARP_BOOSTER2_CHANCE * 100)
                await message.reply(
                    f"⚡ <b>{safe_name}</b> улучшил <b>ларп-усилитель</b> до уровня 2!\n"
                    f"Теперь при каждом <code>/larp</code> есть шанс <b>{chance2_pct}%</b> "
                    f"получить <b>x{LARP_BOOSTER2_MULT} Lp</b>.\n"
                    f"Баланс: {before} Lp → <b>{balance} Lp</b>"
                )
        return

    text, keyboard = format_booster_card(chat_id, user.id, user.full_name)
    await message.reply(text, reply_markup=keyboard)


@router.callback_query(F.data.startswith("boost_buy:"))
async def cb_boost_buy(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data or not isinstance(callback.message, Message):
        return

    try:
        owner_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        return

    if callback.from_user.id != owner_id:
        await callback.answer("Это не твоё окно покупки! Пропиши /boost", show_alert=True)
        return

    chat_id = callback.message.chat.id
    user = callback.from_user

    if find_active_game(chat_id, user.id):
        await callback.answer(
            "Сначала закончи активную игру или скройся от погони!", show_alert=True
        )
        return

    old_level = get_larp_booster_level(chat_id, user.id)
    required_price = get_larp_booster_price(old_level)
    status, balance = buy_larp_booster_db(
        chat_id=chat_id,
        user_id=user.id,
        name=user.full_name,
        username=user.username,
    )
    safe_name = html.escape(user.full_name)

    if status == "already_max":
        await callback.answer("Усилитель уже максимального уровня!", show_alert=True)
        max_text, _ = format_booster_card(chat_id, user.id, user.full_name)
        with suppress(TelegramAPIError):
            await callback.message.edit_text(max_text, reply_markup=None)
        return

    if status == "insufficient_funds":
        await callback.answer(
            f"Недостаточно Lp! Нужно {required_price} Lp, у тебя {balance} Lp.",
            show_alert=True,
        )
        return

    before = balance + required_price
    if old_level == 0:
        chance_pct = round(LARP_BOOSTER_CHANCE * 100)
        await callback.answer("⚡ Усилитель куплен!")
        with suppress(TelegramAPIError):
            await callback.message.edit_text(
                f"⚡ <b>{safe_name}</b> купил <b>ларп-усилитель</b> (уровень 1)!\n"
                f"Теперь при каждом <code>/larp</code> есть шанс <b>{chance_pct}%</b> "
                f"получить <b>x{LARP_BOOSTER_MULT} Lp</b>.\n"
                f"Баланс: {before} Lp → <b>{balance} Lp</b>",
                reply_markup=None,
            )
    else:
        chance2_pct = round(LARP_BOOSTER2_CHANCE * 100)
        await callback.answer("⚡ Усилитель улучшен до x3!")
        with suppress(TelegramAPIError):
            await callback.message.edit_text(
                f"⚡ <b>{safe_name}</b> улучшил <b>ларп-усилитель</b> до уровня 2!\n"
                f"Теперь при каждом <code>/larp</code> есть шанс <b>{chance2_pct}%</b> "
                f"получить <b>x{LARP_BOOSTER2_MULT} Lp</b>.\n"
                f"Баланс: {before} Lp → <b>{balance} Lp</b>",
                reply_markup=None,
            )


@router.callback_query(F.data.startswith("boost_close:"))
async def cb_boost_close(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    try:
        owner_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        return

    if callback.from_user.id != owner_id:
        await callback.answer("Закрыть окно может только его автор.", show_alert=True)
        return

    await callback.answer()
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.delete()


def format_farm_card(
    chat_id: int, user_id: int, user_name: str
) -> tuple[str, InlineKeyboardMarkup]:
    safe_name = html.escape(user_name)
    balance = get_larp_level(chat_id, user_id)
    level, last_claim = get_farm_state(chat_id, user_id)
    now_ts = time.time()

    if level <= 0 or level not in FARM_LEVELS:
        start_rate = FARM_LEVELS[1]["rate"]
        start_cap = start_rate * FARM_MAX_HOURS
        start_price = FARM_LEVELS[1]["price"]
        max_rate = FARM_LEVELS[FARM_MAX_LEVEL]["rate"]
        max_cap = max_rate * FARM_MAX_HOURS
        text = (
            f"🌾 <b>Ферма</b> | Игрок: <b>{safe_name}</b>\n\n"
            "Пассивный доход: ферма сама накапливает Lp, пока ты занят делами.\n"
            f"• Старт: <b>{start_rate} Lp/ч</b> "
            f"(макс. <b>{start_cap} Lp</b> за {FARM_MAX_HOURS} ч)\n"
            f"• Улучшение до {FARM_MAX_LEVEL}-го ур.: "
            f"<b>{max_rate} Lp/ч</b> (<b>{max_cap} Lp/день</b>)\n"
            "• Накопленные Lp нельзя украсть через <code>/rob</code> до сбора\n"
            "• Усилитель <code>/boost</code> на ферму не влияет\n\n"
            f"💰 Цена: <b>{start_price} Lp</b>\n"
            f"👛 Твой баланс: <b>{balance} Lp</b>"
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"🌾 Купить за {start_price} Lp",
                        callback_data=f"farm_buy:{user_id}",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="❌ Закрыть",
                        callback_data=f"farm_close:{user_id}",
                    )
                ],
            ]
        )
        return text, keyboard

    rate = FARM_LEVELS[level]["rate"]
    claimable, max_cap, _, _ = calc_farm_income(
        level, last_claim, now_ts
    )

    claim_label = (
        f"💰 Забрать {claimable} Lp"
        if claimable > 0
        else "🔄 Проверить (0 Lp)"
    )
    rows = [
        [
            InlineKeyboardButton(
                text=claim_label,
                callback_data=f"farm_claim:{user_id}",
            )
        ]
    ]

    if level >= FARM_MAX_LEVEL:
        text = (
            f"🌾 <b>Ферма</b> | Игрок: <b>{safe_name}</b>\n\n"
            f"Статус: ✅ <b>Максимальный уровень {FARM_MAX_LEVEL}</b>\n"
            f"Доход: <b>{rate} Lp/ч</b>\n"
            f"📦 Накоплено: <b>{claimable}/{max_cap} Lp</b>\n"
            f"👛 Твой баланс: <b>{balance} Lp</b>"
        )
    else:
        next_level = level + 1
        next_rate = FARM_LEVELS[next_level]["rate"]
        next_cap = next_rate * FARM_MAX_HOURS
        price = FARM_LEVELS[next_level]["price"]
        auto_note = ""
        if claimable > 0:
            auto_note = (
                f"\n💰 Накопленные <b>{claimable} Lp</b> автоматически "
                "зачислятся при улучшении."
            )
        text = (
            f"🌾 <b>Ферма</b> | Игрок: <b>{safe_name}</b>\n\n"
            f"• Уровень: <b>{level}/{FARM_MAX_LEVEL}</b>\n"
            f"• Доход: <b>{rate} Lp/ч</b>\n"
            f"• Накоплено: <b>{claimable}/{max_cap} Lp</b>\n"
            f"• Твой баланс: <b>{balance} Lp</b>\n\n"
            f"⬆️ Следующий уровень ({next_level}):\n"
            f"• Доход: <b>{next_rate} Lp/ч</b> "
            f"(макс. <b>{next_cap} Lp/день</b>)\n"
            f"• Цена: <b>{price} Lp</b>"
            f"{auto_note}"
        )
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"⬆️ Улучшить до {next_level} ур. ({price} Lp)",
                    callback_data=f"farm_buy:{user_id}",
                )
            ]
        )

    rows.append(
        [
            InlineKeyboardButton(
                text="❌ Закрыть",
                callback_data=f"farm_close:{user_id}",
            )
        ]
    )
    keyboard = InlineKeyboardMarkup(inline_keyboard=rows)
    return text, keyboard


@router.message(
    Command("farm", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_farm(message: Message) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    key = (chat_id, user.id)
    now = time.monotonic()

    if key in state.last_farm and now - state.last_farm[key] < FARM_COOLDOWN:
        await react_sleep(message)
        return
    state.last_farm[key] = now

    upsert_chat(chat_id, message.chat.title)

    text, keyboard = format_farm_card(chat_id, user.id, user.full_name)
    await message.reply(text, reply_markup=keyboard)


@router.callback_query(F.data.startswith("farm_claim:"))
async def cb_farm_claim(callback: CallbackQuery) -> None:
    if (
        not callback.from_user
        or not callback.data
        or not isinstance(callback.message, Message)
    ):
        return

    try:
        owner_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        return

    if callback.from_user.id != owner_id:
        await callback.answer(
            "Это не твоя ферма! Пропиши /farm", show_alert=True
        )
        return

    chat_id = callback.message.chat.id
    user = callback.from_user

    if find_active_game(chat_id, user.id):
        await callback.answer(
            "Сначала закончи активную игру или скройся от погони!", show_alert=True
        )
        return

    status, claimed, _, after_balance, next_lp_in_sec = (
        claim_farm_db(
            chat_id,
            user.id,
            user.full_name,
            user.username,
            time.time(),
        )
    )

    if status == "not_owned":
        await callback.answer("У тебя ещё нет фермы!", show_alert=True)
        text, keyboard = format_farm_card(chat_id, user.id, user.full_name)
        with suppress(TelegramAPIError):
            await callback.message.edit_text(text, reply_markup=keyboard)
        return

    if status == "nothing":
        await callback.answer(
            f"⏳ Следующий 1 Lp через {format_remaining(next_lp_in_sec)}",
            show_alert=True,
        )
        text, keyboard = format_farm_card(chat_id, user.id, user.full_name)
        with suppress(TelegramAPIError):
            await callback.message.edit_text(text, reply_markup=keyboard)
        return

    await callback.answer(
        f"💰 Собрано +{claimed} Lp! Баланс: {after_balance} Lp",
        show_alert=True,
    )
    text, keyboard = format_farm_card(chat_id, user.id, user.full_name)
    with suppress(TelegramAPIError):
        await callback.message.edit_text(text, reply_markup=keyboard)


@router.callback_query(F.data.startswith("farm_buy:"))
async def cb_farm_buy(callback: CallbackQuery) -> None:
    if (
        not callback.from_user
        or not callback.data
        or not isinstance(callback.message, Message)
    ):
        return

    try:
        owner_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        return

    if callback.from_user.id != owner_id:
        await callback.answer(
            "Это не твоя ферма! Пропиши /farm", show_alert=True
        )
        return

    chat_id = callback.message.chat.id
    user = callback.from_user

    if find_active_game(chat_id, user.id):
        await callback.answer(
            "Сначала закончи активную игру или скройся от погони!", show_alert=True
        )
        return

    status, old_level, new_level, auto_claimed, before_balance, after_balance = (
        buy_or_upgrade_farm_db(
            chat_id,
            user.id,
            user.full_name,
            user.username,
            time.time(),
        )
    )

    if status == "already_max":
        await callback.answer(
            "У фермы уже максимальный уровень!", show_alert=True
        )
        text, keyboard = format_farm_card(chat_id, user.id, user.full_name)
        with suppress(TelegramAPIError):
            await callback.message.edit_text(text, reply_markup=keyboard)
        return

    if status == "insufficient_funds":
        price = FARM_LEVELS[new_level]["price"]
        alert_text = (
            f"Недостаточно Lp! Нужно {price} Lp, "
            f"твой баланс: {before_balance} Lp."
        )
        if auto_claimed > 0:
            alert_text += (
                f" Накоплено {auto_claimed} Lp — с автосбором всего "
                f"{before_balance + auto_claimed} Lp."
            )
        await callback.answer(alert_text, show_alert=True)
        return

    if old_level == 0:
        await callback.answer("🌾 Ферма куплена!", show_alert=True)
        summary = (
            f"🌾 <b>Ферма куплена!</b> "
            f"Баланс: {before_balance} Lp → <b>{after_balance} Lp</b>"
        )
    else:
        await callback.answer(
            f"⬆️ Ферма улучшена до {new_level} ур.!", show_alert=True
        )
        summary = (
            f"⬆️ <b>Ферма улучшена до {new_level} ур.!</b> "
            f"Баланс: {before_balance} Lp → <b>{after_balance} Lp</b>"
        )
    if auto_claimed > 0:
        summary += f" (автосбор: +{auto_claimed} Lp перед улучшением)"

    text, keyboard = format_farm_card(chat_id, user.id, user.full_name)
    with suppress(TelegramAPIError):
        await callback.message.edit_text(
            f"{summary}\n\n{text}", reply_markup=keyboard
        )


@router.callback_query(F.data.startswith("farm_close:"))
async def cb_farm_close(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    try:
        owner_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        return

    if callback.from_user.id != owner_id:
        await callback.answer(
            "Это не твоя ферма! Пропиши /farm", show_alert=True
        )
        return

    await callback.answer()
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.delete()


@router.message(
    Command("give", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_give(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    sender = message.from_user
    chat_id = message.chat.id
    key = (chat_id, sender.id)
    now = time.monotonic()

    if key in state.last_give and now - state.last_give[key] < GIVE_COOLDOWN:
        await react_sleep(message)
        return

    upsert_chat(chat_id, message.chat.title)

    cleanup_expired_roulettes(now)
    cleanup_expired_mines(now)
    cleanup_expired_towers(now)
    cleanup_expired_confirmations(now)

    reason = get_active_block_reason(
        chat_id, sender.id, skip=("case",), style="give"
    )
    if reason:
        await send_temp_warn(
            message, bot, "give",
            delete_previous=False,
            text=reason,
        )
        return

    tokens = (command.args or "").split()
    amount = None
    is_all = False
    for tok in tokens:
        if tok.lower() == "all" and amount is None:
            is_all = True
        elif tok.isdigit() and amount is None and not is_all:
            amount = int(tok)

    receiver_id, receiver_name, receiver_username, err = resolve_target_user(
        message, command.args
    )
    if err:
        await send_temp_warn(message, bot, "give", delete_previous=False, text=err)
        return

    if receiver_id is None or receiver_name is None or (not is_all and (amount is None or amount <= 0)):
        await send_temp_warn(
            message, bot, "give",
            delete_previous=False,
            text="Ответь на сообщение игрока и напиши <code>/give 10</code> (или <code>/give all</code>)\n"
            "или укажи юзернейм: <code>/give @ник 10</code>.",
        )
        return

    if receiver_id == sender.id:
        await send_temp_warn(
            message, bot, "give",
            delete_previous=False,
            text="Нельзя передать ларп самому себе.",
        )
        return

    sender_level = get_larp_level(chat_id, sender.id)

    if is_all:
        if sender_level <= 0:
            await send_temp_warn(
                message, bot, "give",
                delete_previous=False,
                text=f"Недостаточно ларпа для перевода. Твой баланс: <b>{sender_level} Lp</b>.",
            )
            return

        if has_pending_confirmation(chat_id, sender.id):
            await send_temp_warn(
                message, bot, "give",
                delete_previous=False,
                text="У тебя уже есть неподтверждённый запрос. Подтверди или отмени его выше.",
            )
            return

        conf_id = secrets.token_hex(4)
        state.pending_all_confirmations[conf_id] = {
            "type": "give",
            "chat_id": chat_id,
            "message_id": None,
            "user_id": sender.id,
            "user_name": sender.full_name,
            "user_username": sender.username,
            "receiver_id": receiver_id,
            "receiver_name": receiver_name,
            "receiver_username": receiver_username,
            "created_at": now,
        }
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="✅ Да, передать всё",
                        callback_data=f"all_confirm_yes:{conf_id}",
                    ),
                    InlineKeyboardButton(
                        text="❌ Отмена",
                        callback_data=f"all_confirm_no:{conf_id}",
                    ),
                ]
            ]
        )
        safe_sender = html.escape(sender.full_name)
        safe_receiver = html.escape(receiver_name)
        sent = await message.reply(
            f"⚠️ <b>{safe_sender}</b>, ты уверен, что хочешь передать "
            f"<b>весь баланс ({sender_level} Lp)</b> игроку <b>{safe_receiver}</b>?",
            reply_markup=keyboard,
        )
        if conf_id in state.pending_all_confirmations:
            state.pending_all_confirmations[conf_id]["message_id"] = sent.message_id
            schedule_confirm_timeout(bot, conf_id, CONFIRM_EXPIRE_SECONDS)
        return

    if amount is None or sender_level < amount:
        await send_temp_warn(
            message, bot, "give",
            delete_previous=False,
            text=f"Недостаточно ларпа для перевода. Твой баланс: <b>{sender_level} Lp</b>.",
        )
        return

    result = transfer_larp(
        chat_id=chat_id,
        sender_id=sender.id,
        sender_name=sender.full_name,
        sender_username=sender.username,
        receiver_id=receiver_id,
        receiver_name=receiver_name,
        receiver_username=receiver_username,
        amount=amount,
    )
    if result is None:
        await send_temp_warn(
            message, bot, "give",
            delete_previous=False,
            text="Недостаточно ларпа для перевода.",
        )
        return

    new_sender_level, new_receiver_level = result
    sender_before = new_sender_level + amount
    receiver_before = new_receiver_level - amount

    state.last_give[key] = now

    safe_sender = html.escape(sender.full_name)
    safe_receiver = html.escape(receiver_name)
    await message.reply(
        f"💸 <b>{safe_sender}</b> передал <b>{amount} Lp</b> игроку <b>{safe_receiver}</b>!\n\n"
        f"📤 {safe_sender}: {sender_before} Lp → <b>{new_sender_level} Lp</b>\n"
        f"📥 {safe_receiver}: {receiver_before} Lp → <b>{new_receiver_level} Lp</b>"
    )


@router.message(
    Command("topLarp", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_top_larp(message: Message, bot: Bot) -> None:
    now = time.monotonic()
    chat_id = message.chat.id

    if chat_id in state.last_top and now - state.last_top[chat_id] < TOP_COOLDOWN:
        await send_cooldown_reply(
            message, bot, "top", TOP_COOLDOWN - (now - state.last_top[chat_id])
        )
        return
    state.last_top[chat_id] = now

    upsert_chat(chat_id, message.chat.title)

    prev_top_id = state.last_top_msg_id.pop(chat_id, None)
    if prev_top_id:
        schedule_delete_by_id(bot, chat_id, prev_top_id)

    top_users = get_top_larpers(chat_id, limit=10)

    if not top_users:
        sent = await message.answer("В этой группе ещё никто не ларпил. Пропишите /larp!")
        state.last_top_msg_id[chat_id] = sent.message_id
        return

    lines = ["🏆 <b>Топ-10 ларперов чата:</b>\n"]

    for index, (name, level) in enumerate(top_users, start=1):
        safe_name = html.escape(name)
        lines.append(f"{index}| {safe_name} — <b>{level} Lp</b>")

    sent = await message.answer("\n".join(lines))
    state.last_top_msg_id[chat_id] = sent.message_id
