"""Вспомогательные функции для денег: Decimal и минорные единицы."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


class MoneyError(Exception):
    """Ошибка разбора или проверки денежной суммы."""


def parse_amount(text: str) -> Decimal:
    """Разбирает сумму из текста пользователя в Decimal."""
    if not isinstance(text, str) or not text.strip():
        raise MoneyError("Введите сумму числом, например 100 или 15.50.")

    normalized = text.strip().replace(" ", "").replace(",", ".")
    try:
        amount = Decimal(normalized)
    except (InvalidOperation, ValueError) as error:
        raise MoneyError("Введите сумму числом, например 100 или 15.50.") from error

    if amount <= 0:
        raise MoneyError("Сумма должна быть больше нуля.")
    return amount


def to_minor(amount: Decimal) -> int:
    """100.50 -> 10050 (копейки/центы)."""
    quantized = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return int(quantized * 100)


def from_minor(minor: int) -> Decimal:
    """10050 -> Decimal('100.50')."""
    return (Decimal(minor) / Decimal(100)).quantize(Decimal("0.01"))


def format_money(amount: Decimal | int | float, currency: str) -> str:
    """Форматирует сумму для вывода пользователю."""
    if not isinstance(amount, Decimal):
        amount = Decimal(str(amount))
    amount = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    currency = currency.upper()
    # Пробел как разделитель тысяч для читаемости.
    text = f"{amount:,.2f}".replace(",", " ")
    return f"{text} {currency}"
