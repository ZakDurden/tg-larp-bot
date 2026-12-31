import asyncio
import html
import os
import re
import time
from contextlib import suppress

from aiogram import Bot, F, Router
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramMigrateToChat,
    TelegramRetryAfter,
)
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

import state
from config import ADMIN_ID, DB_PATH
from db import (
    add_allowed_chat,
    add_event,
    adjust_larp,
    delete_event,
    get_all_events,
    get_all_chats,
    get_allowed_chats_info,
    get_events_count,
    get_stats,
    remove_allowed_chat,
    remove_chat,
    reset_user_timers,
    upsert_chat,
)
from utils import (
    cleanup_expired_confirmations,
    cleanup_expired_duels,
    cleanup_expired_mines,
    cleanup_expired_roulettes,
    cleanup_expired_towers,
    format_delta,
    format_uptime,
    resolve_target_user,
)

router = Router()

@router.message(
    Command("add", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_add(message: Message, command: CommandObject) -> None:
    raw_args = (command.args or "").strip()
    match = re.fullmatch(r'["«“\'](.+?)["»”\']\s+([+-]?\d+)', raw_args)
    if not match:
        await message.reply(
            "Неверный формат. Укажи текст в кавычках и количество Lp:\n"
            '<code>/add "Вы ишак" 30</code>'
        )
        return

    event_text = match.group(1).strip()
    bonus = int(match.group(2))

    if not event_text or len(event_text) > 200:
        await message.reply("Текст события должен быть от 1 до 200 символов.")
        return

    if bonus == 0:
        await message.reply("Бонус не может быть равен 0 Lp.")
        return

    total_events = add_event(event_text, bonus)
    safe_text = html.escape(event_text)
    delta = format_delta(bonus)
    await message.reply(
        f"✅ Событие добавлено!\n\n"
        f"🎲 <b>{safe_text}!</b> ({delta})\n"
        f"Всего событий в базе: <b>{total_events}</b>"
    )


@router.message(
    Command("events", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_events(message: Message) -> None:
    events = get_all_events()
    if not events:
        await message.reply("В базе пока нет событий.")
        return

    chunk_size = 50
    for start in range(0, len(events), chunk_size):
        chunk = events[start : start + chunk_size]
        lines = (
            [f"📋 <b>События ({len(events)}):</b>\n"]
            if start == 0
            else []
        )
        for ev_id, text, bonus in chunk:
            lines.append(
                f"<code>{ev_id}</code>| {html.escape(text)} ({format_delta(bonus)})"
            )
        await message.answer("\n".join(lines))


@router.message(
    Command("dele", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_del(message: Message, command: CommandObject) -> None:
    raw_id = (command.args or "").strip()
    if not raw_id.isdigit():
        await message.reply(
            "Укажи ID события из <code>/events</code>, например:\n"
            "<code>/dele 5</code>"
        )
        return

    deleted = delete_event(int(raw_id))
    if not deleted:
        await message.reply(f"Событие с ID <code>{raw_id}</code> не найдено.")
        return

    text, bonus = deleted
    remaining = get_events_count()
    await message.reply(
        f"🗑 Удалено событие <code>#{raw_id}</code>:\n"
        f"<b>{html.escape(text)}</b> ({format_delta(bonus)})\n"
        f"Осталось событий: <b>{remaining}</b>"
    )


@router.message(
    Command("lp", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_lp(message: Message, command: CommandObject) -> None:
    if not message.from_user:
        return

    if message.chat.type not in {ChatType.GROUP, ChatType.SUPERGROUP}:
        await message.reply("Эту команду нужно использовать в групповом чате.")
        return

    tokens = (command.args or "").split()
    delta = None
    for tok in tokens:
        if re.fullmatch(r"[+-]?\d+", tok) and delta is None:
            delta = int(tok)

    if delta is None or delta == 0:
        await message.reply(
            "Укажи количество Lp (с минусом, чтобы забрать):\n"
            "• Ответом на сообщение: <code>/lp -1108</code> или <code>/lp 500</code>\n"
            "• По юзернейму: <code>/lp @ник -1108</code>\n"
            "• Себе: <code>/lp 500</code>"
        )
        return

    target_id, target_name, target_username, err = resolve_target_user(
        message, command.args
    )
    if err:
        await message.reply(err)
        return

    if target_id is None or target_name is None:
        target_id = message.from_user.id
        target_name = message.from_user.full_name
        target_username = message.from_user.username

    upsert_chat(message.chat.id, message.chat.title)
    before, after = adjust_larp(
        chat_id=message.chat.id,
        user_id=target_id,
        name=target_name,
        username=target_username,
        delta=delta,
    )
    safe_name = html.escape(target_name)
    if delta > 0:
        header = f"➕ Админ начислил <b>{delta} Lp</b> игроку <b>{safe_name}</b>"
    else:
        header = f"➖ Админ забрал <b>{abs(delta)} Lp</b> у игрока <b>{safe_name}</b>"

    await message.reply(
        f"{header}\n"
        f"Баланс: {before} Lp → <b>{after} Lp</b> ({format_delta(delta)})"
    )


@router.message(
    Command("resett", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_resett(message: Message) -> None:
    uid = ADMIN_ID
    tuple_dicts = (
        state.last_profile,
        state.last_menu,
        state.last_menu_msg_id,
        state.last_boost,
        state.last_farm,
        state.last_dep,
        state.last_give,
        state.last_rr,
        state.last_cd_reply,
        state.last_cd_msg_id,
        state.last_kit,
    )

    if message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
        chat_id = message.chat.id
        reset_user_timers(uid, chat_id)
        key = (chat_id, uid)
        for d in tuple_dicts:
            d.pop(key, None)
        for store in (state._warn_last, state._warn_msg_id):
            for k in [
                k for k in store if k[2] == uid and k[1] in (chat_id, 0)
            ]:
                store.pop(k, None)
        for case_id in [
            case_id
            for case_id, game in state.active_cases.items()
            if game["chat_id"] == chat_id and game["user_id"] == uid
        ]:
            state.active_cases.pop(case_id, None)
        state.last_top.pop(chat_id, None)
        state.last_rban.pop(chat_id, None)
        scope_text = "в этом чате"
    else:
        reset_user_timers(uid, None)
        for d in tuple_dicts:
            for k in [k for k in d if k[1] == uid]:
                d.pop(k, None)
        for store in (state._warn_last, state._warn_msg_id):
            for k in [k for k in store if k[2] == uid]:
                store.pop(k, None)
        for case_id in [
            case_id for case_id, game in state.active_cases.items() if game["user_id"] == uid
        ]:
            state.active_cases.pop(case_id, None)
        scope_text = "во всех чатах"

    state.last_suggest.pop(uid, None)
    state.last_pm_reply.pop(uid, None)

    await message.reply(f"✅ Твои таймеры и кулдауны сброшены ({scope_text}).")


@router.message(
    Command("ping", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_ping(message: Message) -> None:
    t0 = time.perf_counter()
    sent = await message.reply("🏓 Измеряю...")
    api_ms = (time.perf_counter() - t0) * 1000

    t_db = time.perf_counter()
    get_stats()
    events_count = get_events_count()
    db_ms = (time.perf_counter() - t_db) * 1000

    now = time.monotonic()
    cleanup_expired_duels(now)
    cleanup_expired_roulettes(now)
    cleanup_expired_mines(now)
    cleanup_expired_towers(now)
    cleanup_expired_confirmations(now)
    uptime = format_uptime(now - state.bot_start_time)
    db_size_kb = os.path.getsize(DB_PATH) / 1024 if os.path.exists(DB_PATH) else 0.0

    text = (
        f"🏓 <b>Pong!</b>\n\n"
        f"Telegram API: <b>{api_ms:.0f} мс</b>\n"
        f"SQLite: <b>{db_ms:.1f} мс</b> ({db_size_kb:.1f} КБ)\n"
        f"Аптайм: <b>{uptime}</b>\n"
        f"Дуэлей: <b>{len(state.active_duels)}</b> | Рулеток: <b>{len(state.active_roulettes)}</b> | "
        f"Мин: <b>{len(state.active_mines)}</b> | 21: <b>{len(state.active_bj)}</b> | "
        f"Кейсов: <b>{len(state.active_cases)}</b> | Башен: <b>{len(state.active_towers)}</b> | "
        f"Верёвок: <b>{len(state.active_ropes)}</b> | "
        f"Костей: <b>{len(state.active_dice)}</b> | Событий: <b>{events_count}</b>\n"
        f"ID этого чата: <code>{message.chat.id}</code>"
    )
    with suppress(TelegramAPIError):
        await sent.edit_text(text)


@router.message(
    Command("allow", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_allow(message: Message, command: CommandObject) -> None:
    raw_arg = (command.args or "").strip()
    if raw_arg:
        if not re.fullmatch(r"-\d+", raw_arg):
            await message.reply(
                "Неверный формат ID. Укажи отрицательный ID группы, например:\n"
                "<code>/allow -1001234567890</code>"
            )
            return
        target_chat_id = int(raw_arg)
    elif message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
        target_chat_id = message.chat.id
    else:
        await message.reply(
            "Укажи ID группы (отрицательное число), например:\n"
            "<code>/allow -1001234567890</code>\n"
            "Или вызови <code>/allow</code> прямо в нужной группе."
        )
        return

    added = add_allowed_chat(target_chat_id)
    if (
        message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}
        and target_chat_id == message.chat.id
    ):
        upsert_chat(target_chat_id, message.chat.title)

    if added:
        await message.reply(
            f"✅ Группа <code>{target_chat_id}</code> добавлена в белый список."
        )
    else:
        await message.reply(
            f"ℹ️ Группа <code>{target_chat_id}</code> уже есть в белом списке."
        )


@router.message(
    Command("unallow", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_unallow(message: Message, command: CommandObject) -> None:
    raw_arg = (command.args or "").strip()
    if raw_arg:
        if not re.fullmatch(r"-\d+", raw_arg):
            await message.reply(
                "Неверный формат ID. Укажи отрицательный ID группы, например:\n"
                "<code>/unallow -1001234567890</code>"
            )
            return
        target_chat_id = int(raw_arg)
    elif message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
        target_chat_id = message.chat.id
    else:
        await message.reply(
            "Укажи ID группы (отрицательное число), например:\n"
            "<code>/unallow -1001234567890</code>\n"
            "Или вызови <code>/unallow</code> прямо в нужной группе."
        )
        return

    removed = remove_allowed_chat(target_chat_id)
    remove_chat(target_chat_id)

    if removed:
        await message.reply(
            f"🚫 Группа <code>{target_chat_id}</code> удалена из белого списка."
        )
    else:
        await message.reply(
            f"ℹ️ Группы <code>{target_chat_id}</code> не было в белом списке."
        )


@router.message(
    Command("allowed", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_allowed(message: Message) -> None:
    chats = get_allowed_chats_info()
    if not chats:
        await message.reply(
            "🔇 Белый список пуст — сейчас бот молчит во всех группах.\n"
            "Чтобы разрешить группу, используй <code>/allow</code>."
        )
        return

    lines = [f"✅ <b>Разрешённые группы ({len(chats)}):</b>\n"]
    for idx, (chat_id, title) in enumerate(chats, start=1):
        safe_title = html.escape(title) if title else "ещё без названия"
        lines.append(f"{idx}. {safe_title} — <code>{chat_id}</code>")
    await message.reply("\n".join(lines))



async def _check_chat_alive(bot: Bot, chat_id: int) -> tuple[str, str]:
    for attempt in range(2):
        try:
            member = await bot.get_chat_member(chat_id, bot.id)
            if member.status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}:
                return "dead", f"статус: {member.status.value}"
            return "alive", ""
        except TelegramRetryAfter as err:
            if attempt == 0:
                await asyncio.sleep(err.retry_after + 0.5)
                continue
            return "error", f"флуд-лимит ({err.retry_after} сек.)"
        except TelegramForbiddenError:
            return "dead", "бота удалили или заблокировали"
        except TelegramMigrateToChat:
            return "dead", "группа переехала в супергруппу (старый ID)"
        except TelegramBadRequest as err:
            msg = (err.message or "").lower()
            dead_markers = (
                "chat not found",
                "bot is not a member",
                "group chat was upgraded",
                "chat_id is empty",
                "supergroup chat was deactivated",
                "group chat was deactivated",
            )
            if any(marker in msg for marker in dead_markers):
                return "dead", err.message or "чат не найден"
            return "error", err.message or "ошибка запроса"
        except TelegramAPIError as err:
            return "error", str(err)
    return "error", "не удалось проверить"


@router.message(
    Command("cleanstats", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_cleanstats(message: Message, bot: Bot) -> None:
    if state.cleanstats_lock.locked():
        await message.reply("⏳ Очистка уже запущена, дождись завершения.")
        return

    chats = get_all_chats()
    if not chats:
        await message.reply("Таблица групп пуста — чистить нечего.")
        return

    async with state.cleanstats_lock:
        status_msg = await message.reply(
            f"🧹 Проверяю группы (<b>{len(chats)}</b>)..."
        )

        removed = []
        errors = []
        alive_count = 0

        for chat_id, title in chats:
            chat_state, reason = await _check_chat_alive(bot, chat_id)
            if chat_state == "dead":
                remove_chat(chat_id)
                removed.append((chat_id, title, reason))
            elif chat_state == "alive":
                alive_count += 1
            else:
                errors.append((chat_id, title, reason))
            await asyncio.sleep(0.1)

        lines = [
            "🧹 <b>Очистка /stats завершена</b>\n",
            f"Проверено: <b>{len(chats)}</b>",
            f"Живых: <b>{alive_count}</b>",
            f"Удалено мёртвых: <b>{len(removed)}</b>",
        ]

        if removed:
            lines.append("\n<b>Удалённые группы:</b>")
            max_show = 25
            for idx, (cid, title, reason) in enumerate(removed[:max_show], start=1):
                safe_title = html.escape(title)
                safe_reason = html.escape(reason)
                lines.append(
                    f"{idx}. {safe_title} — <code>{cid}</code> <i>({safe_reason})</i>"
                )
            if len(removed) > max_show:
                lines.append(f"<i>...и ещё {len(removed) - max_show}</i>")

        if errors:
            lines.append(f"\n⚠️ <b>Пропущено из-за ошибок ({len(errors)}):</b>")
            for cid, title, reason in errors[:10]:
                lines.append(
                    f"• {html.escape(title)} (<code>{cid}</code>): "
                    f"<i>{html.escape(reason)}</i>"
                )

        try:
            await status_msg.edit_text("\n".join(lines))
        except TelegramAPIError:
            await message.answer("\n".join(lines))


@router.message(
    Command("stats", ignore_case=True),
    F.chat.type == ChatType.PRIVATE,
    F.from_user.id == ADMIN_ID,
)
async def cmd_stats(message: Message) -> None:
    chats, total_users = get_stats()

    lines = [
        "📊 <b>Статистика бота</b>\n",
        f"Активных групп: <b>{len(chats)}</b>",
        f"Уникальных ларперов: <b>{total_users}</b>",
    ]

    if chats:
        lines.append("\n<b>Список групп:</b>")
        max_show = 30
        for index, (title, players) in enumerate(chats[:max_show], start=1):
            safe_title = html.escape(title)
            lines.append(f"{index}. {safe_title} — {players} чел.")
        if len(chats) > max_show:
            lines.append(f"<i>...и ещё {len(chats) - max_show}</i>")

    await message.answer("\n".join(lines))
