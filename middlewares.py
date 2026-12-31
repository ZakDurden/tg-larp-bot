from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.enums import ChatType
from aiogram.types import CallbackQuery, Message, TelegramObject

from config import ADMIN_ID, IGNORED_USER_IDS, SUGGEST_CHAT_ID
from db import is_chat_allowed, remember_chat_member

class WhitelistMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if isinstance(event, Message):
            if event.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
                if not is_chat_allowed(event.chat.id):
                    is_admin_cmd = False
                    if event.from_user and event.from_user.id == ADMIN_ID:
                        raw_text = (event.text or "").strip()
                        if raw_text.startswith("/"):
                            cmd_token = raw_text.split(maxsplit=1)[0].lower()
                            cmd_name = cmd_token.split("@", maxsplit=1)[0]
                            if cmd_name in {"/allow", "/unallow", "/allowed", "/ping"}:
                                is_admin_cmd = True
                    if not is_admin_cmd:
                        return None
        elif isinstance(event, CallbackQuery):
            msg = event.message
            if msg and msg.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
                if not is_chat_allowed(msg.chat.id):
                    is_suggest_btn = (
                        bool(SUGGEST_CHAT_ID)
                        and msg.chat.id == SUGGEST_CHAT_ID
                        and event.data in {"sug_done", "sug_reject"}
                    )
                    if not is_suggest_btn:
                        return None

        return await handler(event, data)


class TrackMembersMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if isinstance(event, Message):
            if event.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
                user = event.from_user
                if (
                    user
                    and not user.is_bot
                    and user.id not in IGNORED_USER_IDS
                    and not event.sender_chat
                ):
                    remember_chat_member(
                        event.chat.id, user.id, user.full_name, user.username
                    )
        return await handler(event, data)
