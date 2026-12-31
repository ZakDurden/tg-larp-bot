import asyncio
import time
from contextlib import suppress

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message, ReactionTypeEmoji

import state
from config import (
    BJ_COOLDOWN,
    BOOST_COOLDOWN,
    CASE_COOLDOWN,
    CD_TEXT_COOLDOWN,
    CONFIRM_EXPIRE_SECONDS,
    DEP_COOLDOWN,
    DEP_EXPIRE_SECONDS,
    DICE_COOLDOWN,
    FARM_COOLDOWN,
    LARP_COOLDOWN,
    MENU_COOLDOWN_LABELS,
    MINES_COOLDOWN,
    MINES_TIMEOUT,
    PROFILE_COOLDOWN,
    ROB_CHASE_TIMEOUT,
    ROB_COOLDOWN,
    ROPE_COOLDOWN,
    RR_COOLDOWN,
    RR_EXPIRE_SECONDS,
    TOP_COOLDOWN,
    TOWER_COOLDOWN,
    TOWER_TIMEOUT,
    WARN_DELETE_AFTER,
    WARN_REPEAT_SECONDS,
    WHEEL_COOLDOWN,
)
from db import (
    find_user_by_username,
    format_remaining,
    get_larp_state,
    get_stat_ts,
)

def format_delta(amount: int) -> str:
    if amount > 0:
        return f"+{amount} Lp"
    return f"{amount} Lp"




def format_cd_status(last_ts: float, cooldown: int, now_ts: float) -> str:
    elapsed = now_ts - last_ts
    if elapsed >= cooldown:
        return "✅"
    return f"{format_remaining(cooldown - elapsed)}"


def format_uptime(seconds: float) -> str:
    total = int(seconds)
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    mins, secs = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days} дн.")
    if hours:
        parts.append(f"{hours} ч.")
    if mins:
        parts.append(f"{mins} мин.")
    parts.append(f"{secs} сек.")
    return " ".join(parts)


async def delete_message_safe(bot: Bot, chat_id: int, message_id: int) -> None:
    with suppress(TelegramAPIError):
        await bot.delete_message(chat_id, message_id)


def schedule_delete_by_id(bot: Bot, chat_id: int, message_id: int) -> None:
    task = asyncio.create_task(delete_message_safe(bot, chat_id, message_id))
    state.background_tasks.add(task)
    task.add_done_callback(state.background_tasks.discard)


async def delete_later(msg: Message, delay: int) -> None:
    await asyncio.sleep(delay)
    with suppress(TelegramAPIError):
        await msg.delete()


def schedule_delete(msg: Message, delay: int) -> None:
    task = asyncio.create_task(delete_later(msg, delay))
    state.background_tasks.add(task)
    task.add_done_callback(state.background_tasks.discard)




def _warn_key(message: Message, scope: str, per_chat: bool = True) -> tuple:
    chat_id = message.chat.id if per_chat else 0
    return scope, chat_id, message.from_user.id


async def send_temp_warn(
    message: Message,
    bot: Bot,
    scope: str,
    text: str,
    *,
    per_chat: bool = True,
    delete_previous: bool = True,
    now: float | None = None,
) -> None:
    key = _warn_key(message, scope, per_chat)
    now = time.monotonic() if now is None else now
    last = state._warn_last.get(key)
    if last is not None and now - last < WARN_REPEAT_SECONDS:
        return
    state._warn_last[key] = now
    if delete_previous:
        prev_id = state._warn_msg_id.pop(key, None)
        if prev_id:
            schedule_delete_by_id(bot, message.chat.id, prev_id)
    warn_msg = await message.reply(text)
    if delete_previous:
        state._warn_msg_id[key] = warn_msg.message_id
    schedule_delete(warn_msg, WARN_DELETE_AFTER)


def clear_temp_warn(bot: Bot, scope: str, chat_id: int, user_id: int) -> None:
    key = (scope, chat_id, user_id)
    state._warn_last.pop(key, None)
    prev_id = state._warn_msg_id.pop(key, None)
    if prev_id:
        schedule_delete_by_id(bot, chat_id, prev_id)


async def react_sleep(message: Message) -> None:
    with suppress(TelegramAPIError):
        await message.react([ReactionTypeEmoji(emoji="😴")])


async def send_cooldown_reply(
    message: Message,
    bot: Bot,
    target: str,
    remaining: float,
) -> None:
    if not message.from_user:
        await react_sleep(message)
        return

    chat_id = message.chat.id
    user_key = (chat_id, message.from_user.id)
    now = time.monotonic()

    if user_key in state.last_cd_reply and now - state.last_cd_reply[user_key] < CD_TEXT_COOLDOWN:
        await react_sleep(message)
        return

    state.last_cd_reply[user_key] = now
    prev_id = state.last_cd_msg_id.pop(user_key, None)
    if prev_id:
        schedule_delete_by_id(bot, chat_id, prev_id)

    label = MENU_COOLDOWN_LABELS.get(target, "Команда на кулдауне, осталось")
    sent = await message.reply(f"⏳ {label} <b>{format_remaining(remaining)}</b>")
    state.last_cd_msg_id[user_key] = sent.message_id


def get_cooldown_remaining(target: str, chat_id: int, user_id: int) -> float:
    key = (chat_id, user_id)
    now_ts = time.time()
    now_mono = time.monotonic()

    if target == "larp":
        last_ts, has_extra = get_larp_state(chat_id, user_id)
        if has_extra:
            return 0.0
        return max(0.0, LARP_COOLDOWN - (now_ts - last_ts))

    db_based = {
        "rob": ("last_rob", ROB_COOLDOWN),
        "mines": ("last_mines", MINES_COOLDOWN),
        "bj": ("last_bj", BJ_COOLDOWN),
        "case": ("last_case", CASE_COOLDOWN),
        "wheel": ("last_wheel", WHEEL_COOLDOWN),
        "dice": ("last_dice", DICE_COOLDOWN),
        "tower": ("last_tower", TOWER_COOLDOWN),
        "rope": ("last_rope", ROPE_COOLDOWN),
    }
    if target in db_based:
        column, cooldown = db_based[target]
        return max(0.0, cooldown - (now_ts - get_stat_ts(chat_id, user_id, column)))

    mono_based = {
        "profile": (state.last_profile.get(key), PROFILE_COOLDOWN),
        "top": (state.last_top.get(chat_id), TOP_COOLDOWN),
        "boost": (state.last_boost.get(key), BOOST_COOLDOWN),
        "farm": (state.last_farm.get(key), FARM_COOLDOWN),
        "duel": (state.last_dep.get(key), DEP_COOLDOWN),
        "rr": (state.last_rr.get(key), RR_COOLDOWN),
    }
    if target in mono_based:
        last, cooldown = mono_based[target]
        if last is None:
            return 0.0
        return max(0.0, cooldown - (now_mono - last))

    return 0.0


def cleanup_expired_duels(now: float) -> None:
    expired = [
        duel_id
        for duel_id, duel in state.active_duels.items()
        if now - duel["created_at"] >= DEP_EXPIRE_SECONDS
    ]
    for duel_id in expired:
        state.active_duels.pop(duel_id, None)


def cleanup_expired_roulettes(now: float) -> None:
    expired = [
        game_id
        for game_id, game in state.active_roulettes.items()
        if game["stage"] != "playing" and now - game["created_at"] >= RR_EXPIRE_SECONDS
    ]
    for game_id in expired:
        state.active_roulettes.pop(game_id, None)


def cleanup_expired_mines(now: float) -> None:
    expired = [
        game_id
        for game_id, game in state.active_mines.items()
        if game["stage"] == "choosing_mines" and now - game["created_at"] >= MINES_TIMEOUT
    ]
    for game_id in expired:
        state.active_mines.pop(game_id, None)


def cleanup_expired_towers(now: float) -> None:
    expired = [
        game_id
        for game_id, game in state.active_towers.items()
        if game["stage"] == "choosing_mode" and now - game["created_at"] >= TOWER_TIMEOUT
    ]
    for game_id in expired:
        state.active_towers.pop(game_id, None)


def cleanup_expired_confirmations(now: float) -> None:
    expired = [
        conf_id
        for conf_id, conf in state.pending_all_confirmations.items()
        if now - conf["created_at"] >= CONFIRM_EXPIRE_SECONDS
    ]
    for conf_id in expired:
        state.pending_all_confirmations.pop(conf_id, None)


def has_pending_confirmation(chat_id: int, user_id: int) -> bool:
    return any(
        c["chat_id"] == chat_id and c["user_id"] == user_id
        for c in state.pending_all_confirmations.values()
    )


async def confirm_timeout_worker(bot: Bot, conf_id: str, delay: int) -> None:
    await asyncio.sleep(delay)
    conf = state.pending_all_confirmations.pop(conf_id, None)
    if not conf or not conf.get("message_id"):
        return

    with suppress(TelegramAPIError):
        await bot.edit_message_text(
            chat_id=conf["chat_id"],
            message_id=conf["message_id"],
            text="⌛ Время на подтверждение истекло.",
            reply_markup=None,
        )


def schedule_confirm_timeout(bot: Bot, conf_id: str, delay: int) -> None:
    task = asyncio.create_task(confirm_timeout_worker(bot, conf_id, delay))
    state.background_tasks.add(task)
    task.add_done_callback(state.background_tasks.discard)


ACTIVE_GAME_ORDER = (
    "roulette",
    "mines",
    "bj",
    "case",
    "tower",
    "rope",
    "dice",
    "chase",
)

BLOCK_TEXTS = {
    "command": {
        "roulette": "Сначала закончи игру в русскую рулетку.",
        "mines": "Сначала закончи игру в мины.",
        "bj": "Сначала закончи игру в очко.",
        "case": "Сначала заверши выбор кейса.",
        "tower": "Сначала закончи игру в башню.",
        "rope": "Сначала закончи игру в верёвку.",
        "dice": "Сначала дождись броска костей.",
        "chase": "Сначала скройся от погони после ограбления!",
    },
    "give": {
        "roulette": "Нельзя переводить ларп, пока ты участвуешь в русской рулетке.",
        "mines": "Нельзя переводить ларп, пока ты играешь в мины.",
        "bj": "Нельзя переводить ларп, пока ты играешь в очко.",
        "tower": "Нельзя переводить ларп, пока ты играешь в башню.",
        "rope": "Нельзя переводить ларп, пока ты лезешь по верёвке.",
        "dice": "Нельзя переводить ларп, пока бросаются кости.",
        "chase": "Нельзя переводить ларп, пока за тобой идёт погоня!",
    },
    "victim": {
        "roulette": "Этот игрок сейчас играет в русскую рулетку — подожди окончания игры.",
        "mines": "Этот игрок сейчас играет в мины — подожди окончания игры.",
        "bj": "Этот игрок сейчас играет в очко — подожди окончания игры.",
        "case": "Этот игрок сейчас выбирает кейс — подожди, пока он закончит.",
        "tower": "Этот игрок сейчас проходит башню — подожди окончания игры.",
        "rope": "Этот игрок сейчас лезет по верёвке — подожди окончания игры.",
        "dice": "Этот игрок сейчас бросает кости — подожди окончания броска.",
    },
}


def find_active_game(
    chat_id: int,
    user_id: int,
    skip: tuple[str, ...] = (),
    only: str | None = None,
) -> str | None:
    checks = {
        "roulette": lambda: any(
            game["chat_id"] == chat_id
            and (
                game["creator_id"] == user_id
                or any(p["id"] == user_id for p in game["players"])
            )
            for game in state.active_roulettes.values()
        ),
        "mines": lambda: any(
            game["chat_id"] == chat_id and game["user_id"] == user_id
            for game in state.active_mines.values()
        ),
        "bj": lambda: any(
            game["chat_id"] == chat_id and game["user_id"] == user_id
            for game in state.active_bj.values()
        ),
        "case": lambda: any(
            game["chat_id"] == chat_id and game["user_id"] == user_id
            for game in state.active_cases.values()
        ),
        "tower": lambda: any(
            game["chat_id"] == chat_id and game["user_id"] == user_id
            for game in state.active_towers.values()
        ),
        "rope": lambda: any(
            game["chat_id"] == chat_id and game["user_id"] == user_id
            for game in state.active_ropes.values()
        ),
        "dice": lambda: (chat_id, user_id) in state.active_dice,
        "chase": lambda: any(
            chase["chat_id"] == chat_id
            and chase["robber_id"] == user_id
            and time.monotonic() - chase["created_at"] < ROB_CHASE_TIMEOUT
            for chase in state.active_chases.values()
        ),
    }
    for key in (only,) if only else ACTIVE_GAME_ORDER:
        if key not in skip and checks[key]():
            return key
    return None


def get_active_block_reason(
    chat_id: int,
    user_id: int,
    *,
    skip: tuple[str, ...] = (),
    style: str = "command",
) -> str | None:
    game = find_active_game(chat_id, user_id, skip)
    if game is None:
        return None
    if style == "exclaim":
        return BLOCK_TEXTS["command"][game].rstrip(".!") + "!"
    return BLOCK_TEXTS[style][game]


async def rob_chase_timeout_worker(bot: Bot, chase_id: str, delay: int) -> None:
    await asyncio.sleep(delay)
    chase = state.active_chases.pop(chase_id, None)
    if not chase or not chase.get("message_id"):
        return

    with suppress(TelegramAPIError):
        await bot.edit_message_text(
            chat_id=chase["chat_id"],
            message_id=chase["message_id"],
            text=chase["base_text"] + "\n\n💨 <i>Вор успешно скрылся с добычей.</i>",
            reply_markup=None,
        )


def schedule_rob_chase_timeout(bot: Bot, chase_id: str, delay: int) -> None:
    task = asyncio.create_task(rob_chase_timeout_worker(bot, chase_id, delay))
    state.background_tasks.add(task)
    task.add_done_callback(state.background_tasks.discard)


def resolve_target_user(
    message: Message,
    command_args: str | None,
) -> tuple[int | None, str | None, str | None, str | None]:
    chat_id = message.chat.id
    tokens = (command_args or "").split()
    mention_username = None
    for tok in tokens:
        if tok.startswith("@") and len(tok) > 1:
            mention_username = tok[1:]
            break

    reply = message.reply_to_message
    if reply and reply.from_user and not reply.forum_topic_created:
        target = reply.from_user
        if target.is_bot:
            return None, None, None, "Нельзя взаимодействовать с ботами."
        return target.id, target.full_name, target.username, None

    for entity in message.entities or []:
        if entity.type == "text_mention" and entity.user:
            target = entity.user
            if target.is_bot:
                return None, None, None, "Нельзя взаимодействовать с ботами."
            return target.id, target.full_name, target.username, None

    if mention_username:
        found = find_user_by_username(chat_id, mention_username)
        if not found:
            return (
                None,
                None,
                None,
                "Не нашёл этого игрока в базе чата. Ответь на его сообщение командой.",
            )
        return found[0], found[1], mention_username, None

    return None, None, None, None
