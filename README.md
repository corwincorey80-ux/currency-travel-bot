# Currency Travel Bot

Telegram-бот — финансовый помощник для путешествий. Конвертирует валюты через [exchangerate.host](https://exchangerate.host), хранит поездки и расходы в SQLite, показывает остаток в основной и местной валютах.

## Возможности

- `/start` — регистрация и главное меню
- `/newtrip` — создать поездку и кошелёк
- `/convert` — конвертация валют
- `/expense` — добавить расход
- `/balance` — остаток в двух валютах
- `/expenses` — история расходов
- `/help`, `/cancel`

## Структура

```text
currency-travel-bot/
├── bot.py            # точка входа, polling
├── config.py         # загрузка .env
├── current_api.py    # клиент exchangerate.host
├── database.py       # SQLite / aiosqlite
├── handlers.py       # команды и FSM-сценарии
├── keyboards.py      # клавиатуры
├── money.py          # Decimal и минорные единицы
├── states.py         # FSM-состояния
├── requirements.txt
├── .env              # секреты (не в Git)
├── .env.example
├── .gitignore
└── README.md
```

## Настройка .env

```env
TELEGRAM_BOT_TOKEN=токен_от_BotFather
EXCHANGE_RATE_API_KEY=ключ_exchangerate_host
```

1. Токен бота: [@BotFather](https://t.me/BotFather) → `/newbot`
2. Ключ валют: [https://exchangerate.host](https://exchangerate.host)

Ключ exchangerate.host уже можно взять из `currency_converter/.env` (та же переменная `EXCHANGE_RATE_API_KEY`).

Никогда не публикуйте `.env` и не вставляйте токены в код или README.

## Установка и запуск

### Windows

```bat
cd currency-travel-bot
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python bot.py
```

### macOS / Linux

```bash
cd currency-travel-bot
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python bot.py
```

Окно терминала должно оставаться открытым — polling работает, пока запущен процесс.

## Как получить токен Telegram

1. Откройте [@BotFather](https://t.me/BotFather)
2. Команда `/newbot`
3. Задайте имя и username бота
4. Скопируйте токен в `.env` как `TELEGRAM_BOT_TOKEN=...`

## Архитектура

- `current_api.py` — только HTTP к exchangerate.host (`/live`, `/convert`), без aiogram
- `database.py` — пользователи, поездки, расходы; деньги в минорных единицах
- `handlers.py` — сценарии FSM через aiogram 3
- `bot.py` — запуск polling

Конвертация использует `Decimal`. Округление только при выводе.

## Безопасность

- секреты только в `.env`
- `.env` в `.gitignore`
- в логах нет токенов и ключей
- пользователю не показываются traceback и URL с `access_key`

## Типичные ошибки

| Сообщение | Что сделать |
| --- | --- |
| Не найден TELEGRAM_BOT_TOKEN | Добавьте токен BotFather в `.env` |
| Не найден EXCHANGE_RATE_API_KEY | Добавьте ключ exchangerate.host в `.env` |
| API-ключ недействителен | Проверьте ключ в кабинете exchangerate.host |
| Нет активной поездки | Создайте поездку через /newtrip |
| Недостаточно средств | Уменьшите расход или увеличьте бюджет |

## Публикация на GitHub

Репозиторий можно назвать `currency-travel-bot`. Перед push проверьте:

```bash
git status
```

Убедитесь, что `.env`, `venv/` и `*.db` не отслеживаются.
