"""Точка входа Telegram-бота — финансового помощника для путешествий."""

import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from config import TELEGRAM_BOT_TOKEN, require_settings
from database import init_database
from handlers import router


async def main() -> None:
    require_settings()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger = logging.getLogger(__name__)

    await init_database()

    bot = Bot(token=TELEGRAM_BOT_TOKEN)
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher.include_router(router)

    # Удаляем webhook, чтобы polling работал стабильно.
    await bot.delete_webhook(drop_pending_updates=True)
    logger.info("Бот запущен. Long polling активен.")
    await dispatcher.start_polling(bot)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())
