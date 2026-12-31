import html
import logging
import random
import time
from contextlib import suppress

from aiogram import Bot, F, Router
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    CallbackQuery,
    ChatMemberUpdated,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

import state
from config import (
    ADMIN_ID,
    IGNORED_USER_IDS,
    KIT_COOLDOWN,
    PM_COOLDOWN,
    RBAN_COOLDOWN,
    RBAN_ENABLED,
    SUGGEST_CHAT_ID,
    SUGGEST_COOLDOWN,
)
from db import (
    get_chat_members,
    is_chat_allowed,
    is_rban_enabled,
    remember_chat_member,
    remove_chat,
    remove_chat_member,
    set_rban_enabled,
    upsert_chat,
)
from utils import react_sleep, send_temp_warn

router = Router()

@router.my_chat_member(F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def on_my_chat_member(event: ChatMemberUpdated) -> None:
    status = event.new_chat_member.status
    if status in {ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR}:
        if is_chat_allowed(event.chat.id):
            upsert_chat(event.chat.id, event.chat.title)
    elif status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}:
        remove_chat(event.chat.id)


@router.chat_member(F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def on_chat_member(event: ChatMemberUpdated) -> None:
    if not is_chat_allowed(event.chat.id):
        return

    user = event.new_chat_member.user
    if user.is_bot or user.id in IGNORED_USER_IDS:
        return

    status = event.new_chat_member.status
    if status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED} or (
        status == ChatMemberStatus.RESTRICTED
        and not event.new_chat_member.is_member
    ):
        remove_chat_member(event.chat.id, user.id)
    else:
        remember_chat_member(
            event.chat.id,
            user.id,
            user.full_name,
            user.username,
            force=True,
        )


@router.message(
    Command("suggest", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_suggest(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    now = time.monotonic()

    if user.id in state.last_suggest and now - state.last_suggest[user.id] < SUGGEST_COOLDOWN:
        await react_sleep(message)
        return

    upsert_chat(message.chat.id, message.chat.title)

    idea = (command.args or "").strip()
    if not idea or len(idea) > 200:
        text = (
            "Напишите вашу идею сразу после команды, например:\n"
            "<code>/suggest Вы используете виндовс11</code>"
            if not idea
            else "Слишком длинное предложение (максимум 200 символов)."
        )
        await send_temp_warn(
            message, bot, "suggest",
            text,
            per_chat=False,
            delete_previous=False,
        )
        return

    author = html.escape(user.full_name)
    if user.username:
        author += f" (@{user.username})"
    chat_title = html.escape(message.chat.title or "Группа")
    safe_idea = html.escape(idea)

    admin_text = (
        f"💡 <b>Новое предложение события</b>\n"
        f"Чат: {chat_title}\n"
        f"От: {author}\n\n"
        f"«{safe_idea}»"
    )

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Сделал", callback_data="sug_done"),
                InlineKeyboardButton(text="❌ Отклонил", callback_data="sug_reject"),
            ]
        ]
    )

    target_chat = SUGGEST_CHAT_ID or ADMIN_ID
    try:
        await bot.send_message(target_chat, admin_text, reply_markup=keyboard)
    except TelegramAPIError as err:
        logging.error("Не удалось отправить предложение: %s", err)
        return

    state.last_suggest[user.id] = now
    await message.reply("✅ Спасибо! Идея отправлена админу.")


@router.callback_query(F.data.in_({"sug_done", "sug_reject"}))
async def cb_suggest_status(callback: CallbackQuery) -> None:
    if not callback.from_user or callback.from_user.id != ADMIN_ID:
        await callback.answer("Только админ может менять статус.", show_alert=True)
        return

    if not isinstance(callback.message, Message):
        await callback.answer()
        return

    if callback.data == "sug_done":
        status_line = "\n\n✅ <b>Статус: Сделано</b>"
        toast = "Отмечено: сделано"
    else:
        status_line = "\n\n❌ <b>Статус: Отклонено</b>"
        toast = "Отмечено: отклонено"

    await callback.answer(toast)
    with suppress(TelegramAPIError):
        await callback.message.edit_text(
            callback.message.html_text + status_line,
            reply_markup=None,
        )


@router.message(
    Command("kit", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_kit(message: Message) -> None:
    if not message.from_user or message.from_user.is_bot:
        return

    key = (message.chat.id, message.from_user.id)
    now = time.monotonic()
    if key in state.last_kit and now - state.last_kit[key] < KIT_COOLDOWN:
        await react_sleep(message)
        return
    state.last_kit[key] = now

    count = random.randint(2, 10)
    await message.reply(" ".join(["Мяу"] + ["мяу"] * (count - 1)))


@router.message(
    Command("zakkk", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_zakkk(message: Message) -> None:
    if not message.from_user or message.from_user.is_bot:
        return

    key = (message.chat.id, message.from_user.id)
    now = time.monotonic()
    if key in state.last_kit and now - state.last_kit[key] < KIT_COOLDOWN:
        await react_sleep(message)
        return
    state.last_kit[key] = now

    await message.reply("🥶")


@router.message(
    Command("rban", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_rban(message: Message, command: CommandObject, bot: Bot) -> None:
    chat_id = message.chat.id

    if message.from_user and message.from_user.id == ADMIN_ID:
        arg = (command.args or "").strip().lower()
        if arg in {"off", "выкл"}:
            upsert_chat(chat_id, message.chat.title)
            set_rban_enabled(chat_id, False)
            await message.reply(
                "🔇 Команда /rban выключена в этом чате. Включить: /rban on"
            )
            return
        if arg in {"on", "вкл"}:
            upsert_chat(chat_id, message.chat.title)
            set_rban_enabled(chat_id, True)
            await message.reply("✅ Команда /rban включена в этом чате.")
            return

    if not RBAN_ENABLED or not is_rban_enabled(chat_id):
        return

    now = time.monotonic()
    if chat_id in state.last_rban and now - state.last_rban[chat_id] < RBAN_COOLDOWN:
        await react_sleep(message)
        return

    upsert_chat(chat_id, message.chat.title)

    if chat_id not in state.rban_admins_seeded:
        state.rban_admins_seeded.add(chat_id)
        try:
            admins = await bot.get_chat_administrators(chat_id)
        except TelegramAPIError:
            admins = []
        for member in admins:
            user = member.user
            if user.is_bot or user.id in IGNORED_USER_IDS:
                continue
            remember_chat_member(
                chat_id,
                user.id,
                user.full_name,
                user.username,
                force=True,
            )

    members = get_chat_members(chat_id)
    if not members:
        await message.reply(
            "В базе чата пока пусто — пусть кто-нибудь напишет сообщение."
        )
        return

    random.shuffle(members)
    target_id = None
    target_name = None
    for user_id, name, _username in members[:15]:
        try:
            member = await bot.get_chat_member(chat_id, user_id)
        except TelegramBadRequest as err:
            err_msg = (err.message or "").lower()
            if any(
                marker in err_msg
                for marker in (
                    "user not found",
                    "participant_id_invalid",
                    "user_not_participant",
                )
            ):
                remove_chat_member(chat_id, user_id)
                continue
            target_id = user_id
            target_name = name
            break
        except TelegramAPIError:
            target_id = user_id
            target_name = name
            break

        member_user = member.user
        if (
            member_user.is_bot
            or member_user.id in IGNORED_USER_IDS
            or member.status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}
            or (
                member.status == ChatMemberStatus.RESTRICTED
                and not member.is_member
            )
        ):
            remove_chat_member(chat_id, user_id)
            continue

        fresh_name = member_user.full_name
        remember_chat_member(
            chat_id,
            user_id,
            fresh_name,
            member_user.username,
            force=True,
        )
        target_id = user_id
        target_name = fresh_name
        break

    if target_id is None or target_name is None:
        await message.reply(
            "Не удалось выбрать участника — попробуй ещё раз позже."
        )
        return

    state.last_rban[chat_id] = now
    mention = (
        f'<a href="tg://user?id={target_id}">'
        f"{html.escape(target_name)}</a>"
    )
    await message.reply(f"⚡ Боги выбрали {mention} в качестве жертвы!")


@router.message(F.chat.type == ChatType.PRIVATE)
async def block_private_messages(message: Message) -> None:
    if message.from_user:
        now = time.monotonic()
        uid = message.from_user.id
        if uid in state.last_pm_reply and now - state.last_pm_reply[uid] < PM_COOLDOWN:
            return
        state.last_pm_reply[uid] = now

    await message.answer(
        "Этот бот работает только в групповых чатах.\n"
        "Добавьте бота в группу, чтобы начать ларпить!"
    )
