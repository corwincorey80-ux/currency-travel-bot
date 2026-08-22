"""Клавиатуры Telegram-бота."""

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from config import POPULAR_CURRENCIES

BTN_NEW_TRIP = "✈️ Новая поездка"
BTN_CONVERT = "💱 Конвертировать"
BTN_EXPENSE = "💸 Добавить расход"
BTN_BALANCE = "💰 Мой баланс"
BTN_HISTORY = "📋 История расходов"
BTN_HELP = "ℹ️ Помощь"
BTN_CANCEL = "❌ Отмена"


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_NEW_TRIP), KeyboardButton(text=BTN_CONVERT)],
            [KeyboardButton(text=BTN_EXPENSE), KeyboardButton(text=BTN_BALANCE)],
            [KeyboardButton(text=BTN_HISTORY), KeyboardButton(text=BTN_HELP)],
        ],
        resize_keyboard=True,
    )


def cancel_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=BTN_CANCEL)]],
        resize_keyboard=True,
    )


def currency_keyboard(extra: list[str] | None = None) -> ReplyKeyboardMarkup:
    codes = list(POPULAR_CURRENCIES)
    if extra:
        for code in extra:
            code = code.upper()
            if code and code not in codes:
                codes.insert(0, code)

    rows: list[list[KeyboardButton]] = []
    row: list[KeyboardButton] = []
    for index, code in enumerate(codes, start=1):
        row.append(KeyboardButton(text=code))
        if index % 3 == 0:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([KeyboardButton(text=BTN_CANCEL)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def expense_currency_keyboard(home: str, local: str) -> ReplyKeyboardMarkup:
    buttons = [KeyboardButton(text=home.upper())]
    if local.upper() != home.upper():
        buttons.append(KeyboardButton(text=local.upper()))
    return ReplyKeyboardMarkup(
        keyboard=[buttons, [KeyboardButton(text=BTN_CANCEL)]],
        resize_keyboard=True,
    )


def category_keyboard() -> ReplyKeyboardMarkup:
    categories = [
        "Еда",
        "Транспорт",
        "Жильё",
        "Покупки",
        "Развлечения",
        "Другое",
    ]
    rows = [
        [KeyboardButton(text=categories[0]), KeyboardButton(text=categories[1])],
        [KeyboardButton(text=categories[2]), KeyboardButton(text=categories[3])],
        [KeyboardButton(text=categories[4]), KeyboardButton(text=categories[5])],
        [KeyboardButton(text=BTN_CANCEL)],
    ]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Создать", callback_data="trip_confirm"),
                InlineKeyboardButton(text="❌ Отмена", callback_data="trip_cancel"),
            ]
        ]
    )


def skip_description_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Пропустить")],
            [KeyboardButton(text=BTN_CANCEL)],
        ],
        resize_keyboard=True,
    )
