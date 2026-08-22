"""Загрузка настроек и секретов из .env."""

import os
import sys

from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
EXCHANGE_RATE_API_KEY = (
    os.getenv("EXCHANGE_RATE_API_KEY")
    or os.getenv("ACCESS_KEY")
    or ""
).strip()

API_BASE_URL = "https://api.exchangerate.host"
DATABASE_PATH = "travel_bot.db"

# Популярные валюты для кнопок. Полный список проверяется через API.
POPULAR_CURRENCIES = (
    "RUB",
    "USD",
    "EUR",
    "GBP",
    "CNY",
    "TRY",
    "AED",
    "THB",
    "KZT",
    "GEL",
)


def require_settings() -> None:
    """Проверяет обязательные переменные. Значения ключей не печатает."""
    missing = []
    if not TELEGRAM_BOT_TOKEN or TELEGRAM_BOT_TOKEN.startswith("your_"):
        missing.append(
            "Не найден TELEGRAM_BOT_TOKEN. Добавьте токен BotFather в файл .env"
        )
    if not EXCHANGE_RATE_API_KEY or EXCHANGE_RATE_API_KEY.startswith("your_"):
        missing.append(
            "Не найден EXCHANGE_RATE_API_KEY. Добавьте ключ exchangerate.host в файл .env"
        )
    if missing:
        for message in missing:
            print(message)
        sys.exit(1)
