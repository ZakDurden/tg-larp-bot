import asyncio
import logging
import time

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

import state
from config import BOT_TOKEN
from db import init_db
from handlers import routers
from middlewares import TrackMembersMiddleware, WhitelistMiddleware

logging.basicConfig(level=logging.INFO)
dp = Dispatcher()

dp.message.outer_middleware(WhitelistMiddleware())
dp.message.outer_middleware(TrackMembersMiddleware())
dp.callback_query.outer_middleware(WhitelistMiddleware())

dp.include_routers(*routers)


async def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("Переменная окружения BOT_TOKEN не задана")
    state.bot_start_time = time.monotonic()
    init_db()
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    await bot.delete_webhook(drop_pending_updates=True)
    logging.info("Бот запущен")
    await dp.start_polling(
        bot,
        allowed_updates=dp.resolve_used_update_types(),
    )


if __name__ == "__main__":
    asyncio.run(main())
