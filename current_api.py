"""Клиент валютного API exchangerate.host."""

from decimal import Decimal, InvalidOperation
from typing import Any

import requests
from requests.exceptions import ConnectionError, RequestException, Timeout

from config import API_BASE_URL, EXCHANGE_RATE_API_KEY


class CurrencyAPIError(Exception):
    """Понятная ошибка валютного API без секретов в тексте."""


def get_exchange_rate(from_currency: str, to_currency: str) -> Decimal:
    """Возвращает курс: сколько единиц to_currency за 1 from_currency."""
    from_currency = _normalize_code(from_currency)
    to_currency = _normalize_code(to_currency)

    if from_currency == to_currency:
        return Decimal("1")

    # Сначала пробуем /convert, затем fallback через /live.
    try:
        return _convert_via_endpoint(Decimal("1"), from_currency, to_currency)
    except CurrencyAPIError:
        rates = _get_live_rates(from_currency)
        return _rate_from_map(rates, from_currency, to_currency)


def convert_currency(
    amount: Decimal,
    from_currency: str,
    to_currency: str,
) -> Decimal:
    """Конвертирует сумму. Промежуточные значения не округляются."""
    if not isinstance(amount, Decimal):
        try:
            amount = Decimal(str(amount))
        except (InvalidOperation, ValueError) as error:
            raise CurrencyAPIError("Сумма должна быть числом.") from error

    if amount <= 0:
        raise CurrencyAPIError("Сумма должна быть больше нуля.")

    from_currency = _normalize_code(from_currency)
    to_currency = _normalize_code(to_currency)

    if from_currency == to_currency:
        return amount

    try:
        return _convert_via_endpoint(amount, from_currency, to_currency)
    except CurrencyAPIError:
        rate = get_exchange_rate(from_currency, to_currency)
        return amount * rate


def get_supported_currencies() -> dict[str, str]:
    """Возвращает словарь код → название. При недоступности /list — пустой dict."""
    data = _request_json(
        f"{API_BASE_URL}/list",
        {"access_key": EXCHANGE_RATE_API_KEY},
    )
    currencies = data.get("currencies")
    if isinstance(currencies, dict) and currencies:
        return {str(code).upper(): str(name) for code, name in currencies.items()}
    return {}


def _convert_via_endpoint(
    amount: Decimal,
    from_currency: str,
    to_currency: str,
) -> Decimal:
    """Конвертация через /convert, если endpoint доступен на тарифе."""
    data = _request_json(
        f"{API_BASE_URL}/convert",
        {
            "access_key": EXCHANGE_RATE_API_KEY,
            "from": from_currency,
            "to": to_currency,
            "amount": str(amount),
        },
    )
    result = data.get("result")
    if result is None and isinstance(data.get("info"), dict):
        quote = data["info"].get("quote")
        if quote is not None:
            return amount * _to_decimal(quote)
    if result is None:
        raise CurrencyAPIError("В ответе API нет результата конвертации.")
    return _to_decimal(result)


def _get_live_rates(source: str) -> dict[str, Decimal]:
    """Загружает курсы через /live и нормализует quotes → rates."""
    data = _request_json(
        f"{API_BASE_URL}/live",
        {
            "access_key": EXCHANGE_RATE_API_KEY,
            "source": source,
        },
    )

    actual_source = str(data.get("source") or source).upper()
    rates: dict[str, Decimal] = {actual_source: Decimal("1")}

    raw_rates = data.get("rates")
    if isinstance(raw_rates, dict) and raw_rates:
        for code, value in raw_rates.items():
            rates[str(code).upper()] = _to_decimal(value)
        return rates

    quotes = data.get("quotes")
    if not isinstance(quotes, dict) or not quotes:
        raise CurrencyAPIError("В ответе API нет курсов (quotes / rates).")

    for pair, value in quotes.items():
        pair = str(pair).upper()
        if pair.startswith(actual_source) and len(pair) >= len(actual_source) + 3:
            code = pair[len(actual_source):]
        elif len(pair) == 6:
            code = pair[3:]
        else:
            continue
        rates[code] = _to_decimal(value)

    # Если тариф отдал другую базу, пересчитаем к запрошенной.
    if actual_source != source:
        if source not in rates:
            raise CurrencyAPIError(
                f"Валюта {source} отсутствует в ответе API или недоступна на тарифе."
            )
        pivot = rates[source]
        if pivot <= 0:
            raise CurrencyAPIError(f"Некорректный курс для валюты {source}.")
        rebased = {
            code: (value / pivot) for code, value in rates.items()
        }
        rebased[actual_source] = Decimal("1") / pivot
        rebased[source] = Decimal("1")
        return rebased

    return rates


def _rate_from_map(
    rates: dict[str, Decimal],
    from_currency: str,
    to_currency: str,
) -> Decimal:
    """Кросс-курс: amount / rates[from] * rates[to] при общей базе."""
    if from_currency not in rates:
        raise CurrencyAPIError(
            f"Валюта {from_currency} отсутствует в списке доступных валют."
        )
    if to_currency not in rates:
        raise CurrencyAPIError(
            f"Валюта {to_currency} отсутствует в списке доступных валют."
        )
    from_rate = rates[from_currency]
    to_rate = rates[to_currency]
    if from_rate <= 0:
        raise CurrencyAPIError(f"Некорректный курс для валюты {from_currency}.")
    return to_rate / from_rate


def _request_json(url: str, params: dict[str, Any]) -> dict:
    """GET-запрос с проверкой HTTP и поля success. Ключ в ошибках не светится."""
    if not EXCHANGE_RATE_API_KEY:
        raise CurrencyAPIError(
            "Не найден EXCHANGE_RATE_API_KEY. Добавьте ключ в файл .env."
        )

    try:
        response = requests.get(url, params=params, timeout=10)
    except Timeout as error:
        raise CurrencyAPIError(
            "Превышено время ожидания ответа exchangerate.host."
        ) from error
    except ConnectionError as error:
        raise CurrencyAPIError(
            "Нет подключения к интернету или сервер exchangerate.host недоступен."
        ) from error
    except RequestException as error:
        raise CurrencyAPIError(
            "Не удалось выполнить запрос к валютному API."
        ) from error

    if response.status_code == 401:
        raise CurrencyAPIError(
            "API-ключ exchangerate.host недействителен. Проверьте .env."
        )
    if response.status_code == 429:
        raise CurrencyAPIError(
            "Превышен лимит запросов exchangerate.host. Повторите позже."
        )
    if response.status_code != 200:
        raise CurrencyAPIError(
            f"Сервер exchangerate.host вернул HTTP-статус {response.status_code}."
        )

    try:
        data = response.json()
    except ValueError as error:
        raise CurrencyAPIError("Ответ валютного API не является корректным JSON.") from error

    if not isinstance(data, dict):
        raise CurrencyAPIError("Неожиданная структура ответа валютного API.")

    if data.get("success") is False:
        error_info = data.get("error")
        info = ""
        code = ""
        if isinstance(error_info, dict):
            info = str(error_info.get("info", "") or error_info.get("type", ""))
            code = str(error_info.get("code", ""))
        lowered = info.lower()
        if "invalid access_key" in lowered or code in {"101", "102"}:
            raise CurrencyAPIError(
                "API-ключ exchangerate.host недействителен. Проверьте .env."
            )
        if "rate limit" in lowered or code == "104":
            raise CurrencyAPIError(
                "Превышен лимит запросов exchangerate.host. Повторите позже."
            )
        if "not_supported" in lowered or "function" in lowered:
            raise CurrencyAPIError(
                "Нужная функция API недоступна на вашем тарифе exchangerate.host."
            )
        raise CurrencyAPIError(
            "Валютный API вернуло ошибку. Проверьте ключ, тариф и коды валют."
        )

    return data


def _normalize_code(code: str) -> str:
    if not isinstance(code, str) or not code.strip():
        raise CurrencyAPIError("Валютный код не должен быть пустым.")
    return code.strip().upper()


def _to_decimal(value: Any) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as error:
        raise CurrencyAPIError("API вернуло нечисловое значение курса.") from error
