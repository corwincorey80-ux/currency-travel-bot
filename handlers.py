"""Обработчики команд и диалогов Telegram-бота."""

import logging
from decimal import Decimal

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from config import POPULAR_CURRENCIES
from current_api import CurrencyAPIError, convert_currency, get_exchange_rate
from database import (
    add_expense,
    create_trip,
    get_active_trip,
    get_or_create_user,
    get_trip_expenses,
    get_trip_summary,
    update_trip_balance,
)
from keyboards import (
    BTN_BALANCE,
    BTN_CANCEL,
    BTN_CONVERT,
    BTN_EXPENSE,
    BTN_HELP,
    BTN_HISTORY,
    BTN_NEW_TRIP,
    cancel_keyboard,
    category_keyboard,
    confirm_keyboard,
    currency_keyboard,
    expense_currency_keyboard,
    main_menu,
    skip_description_keyboard,
)
from money import MoneyError, format_money, from_minor, parse_amount, to_minor
from states import ConvertStates, ExpenseStates, NewTripStates

router = Router()
logger = logging.getLogger(__name__)

HELP_TEXT = (
    "Я финансовый помощник для путешествий.\n\n"
    "Возможности:\n"
    "• создать кошелёк поездки\n"
    "• конвертировать валюты через exchangerate.host\n"
    "• записывать расходы\n"
    "• показывать остаток в двух валютах\n\n"
    "Команды: /start /newtrip /convert /expense /balance /expenses /help /cancel"
)


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    user = message.from_user
    await get_or_create_user(user.id, user.username, user.first_name)
    name = user.first_name or "путешественник"
    await message.answer(
        f"Привет, {name}! Я финансовый помощник для путешествий.\n\n"
        "Я помогу:\n"
        "• создать кошелёк поездки;\n"
        "• конвертировать валюты;\n"
        "• записывать расходы;\n"
        "• показывать остаток средств.",
        reply_markup=main_menu(),
    )


@router.message(Command("help"))
@router.message(F.text == BTN_HELP)
async def cmd_help(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(HELP_TEXT, reply_markup=main_menu())


@router.message(Command("cancel"))
@router.message(F.text == BTN_CANCEL)
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Текущий ввод отменён.", reply_markup=main_menu())


@router.message(Command("newtrip"))
@router.message(F.text == BTN_NEW_TRIP)
async def start_new_trip(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(NewTripStates.waiting_for_country)
    await message.answer(
        "Введите страну или название поездки.",
        reply_markup=cancel_keyboard(),
    )


@router.message(NewTripStates.waiting_for_country)
async def trip_country(message: Message, state: FSMContext) -> None:
    country = (message.text or "").strip()
    if not country:
        await message.answer("Название не должно быть пустым.")
        return
    await state.update_data(country=country)
    await state.set_state(NewTripStates.waiting_for_home_currency)
    await message.answer(
        "Введите код вашей основной валюты, например RUB.",
        reply_markup=currency_keyboard(),
    )


@router.message(NewTripStates.waiting_for_home_currency)
async def trip_home_currency(message: Message, state: FSMContext) -> None:
    code = _read_currency(message.text)
    if code is None:
        await message.answer("Введите код валюты, например RUB или USD.")
        return
    await state.update_data(home_currency=code)
    await state.set_state(NewTripStates.waiting_for_local_currency)
    await message.answer(
        "Введите код валюты страны, например TRY.",
        reply_markup=currency_keyboard(),
    )


@router.message(NewTripStates.waiting_for_local_currency)
async def trip_local_currency(message: Message, state: FSMContext) -> None:
    code = _read_currency(message.text)
    if code is None:
        await message.answer("Введите код валюты, например TRY или EUR.")
        return
    await state.update_data(local_currency=code)
    await state.set_state(NewTripStates.waiting_for_budget)
    await message.answer(
        "Введите бюджет поездки в основной валюте.",
        reply_markup=cancel_keyboard(),
    )


@router.message(NewTripStates.waiting_for_budget)
async def trip_budget(message: Message, state: FSMContext) -> None:
    try:
        amount = parse_amount(message.text or "")
    except MoneyError as error:
        await message.answer(str(error))
        return

    data = await state.get_data()
    home = data["home_currency"]
    local = data["local_currency"]

    try:
        local_amount = convert_currency(amount, home, local)
        rate = get_exchange_rate(home, local)
    except CurrencyAPIError as error:
        await message.answer(str(error))
        return

    await state.update_data(
        budget=str(amount),
        budget_local=str(local_amount),
        rate=str(rate),
    )
    await state.set_state(NewTripStates.waiting_for_confirmation)
    await message.answer(
        "Проверьте данные поездки:\n\n"
        f"Поездка: {data['country']}\n"
        f"Основная валюта: {home}\n"
        f"Местная валюта: {local}\n"
        f"Бюджет: {format_money(amount, home)}\n"
        f"По текущему курсу: {format_money(local_amount, local)}\n"
        f"Курс: 1 {home} = {rate.quantize(Decimal('0.0001'))} {local}\n\n"
        "Если уже есть активная поездка, она будет завершена.",
        reply_markup=confirm_keyboard(),
    )


@router.callback_query(NewTripStates.waiting_for_confirmation, F.data == "trip_confirm")
async def trip_confirm(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    user = callback.from_user
    user_id = await get_or_create_user(user.id, user.username, user.first_name)
    budget = Decimal(data["budget"])
    trip = await create_trip(
        user_id=user_id,
        country=data["country"],
        home_currency=data["home_currency"],
        local_currency=data["local_currency"],
        initial_balance_minor=to_minor(budget),
    )
    await state.clear()
    logger.info("Создана поездка id=%s user_id=%s", trip["id"], user_id)
    await callback.message.answer(
        "Поездка создана: {country}\n"
        "Основная валюта: {home}\n"
        "Местная валюта: {local}\n"
        "Бюджет: {budget}\n"
        "По текущему курсу: {local_budget}".format(
            country=trip["country"],
            home=trip["home_currency"],
            local=trip["local_currency"],
            budget=format_money(budget, trip["home_currency"]),
            local_budget=format_money(
                Decimal(data["budget_local"]),
                trip["local_currency"],
            ),
        ),
        reply_markup=main_menu(),
    )
    await callback.answer()


@router.callback_query(NewTripStates.waiting_for_confirmation, F.data == "trip_cancel")
async def trip_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.answer("Создание поездки отменено.", reply_markup=main_menu())
    await callback.answer()


@router.message(Command("convert"))
@router.message(F.text == BTN_CONVERT)
async def start_convert(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(ConvertStates.waiting_for_from_currency)
    await message.answer(
        "Введите исходную валюту, например USD.",
        reply_markup=currency_keyboard(),
    )


@router.message(ConvertStates.waiting_for_from_currency)
async def convert_from(message: Message, state: FSMContext) -> None:
    code = _read_currency(message.text)
    if code is None:
        await message.answer("Введите код валюты, например USD.")
        return
    await state.update_data(from_currency=code)
    await state.set_state(ConvertStates.waiting_for_to_currency)
    await message.answer(
        "Введите целевую валюту, например RUB.",
        reply_markup=currency_keyboard(),
    )


@router.message(ConvertStates.waiting_for_to_currency)
async def convert_to(message: Message, state: FSMContext) -> None:
    code = _read_currency(message.text)
    if code is None:
        await message.answer("Введите код валюты, например RUB.")
        return
    await state.update_data(to_currency=code)
    await state.set_state(ConvertStates.waiting_for_amount)
    await message.answer("Введите сумму.", reply_markup=cancel_keyboard())


@router.message(ConvertStates.waiting_for_amount)
async def convert_amount(message: Message, state: FSMContext) -> None:
    try:
        amount = parse_amount(message.text or "")
    except MoneyError as error:
        await message.answer(str(error))
        return

    data = await state.get_data()
    from_currency = data["from_currency"]
    to_currency = data["to_currency"]

    try:
        result = convert_currency(amount, from_currency, to_currency)
        rate = get_exchange_rate(from_currency, to_currency)
    except CurrencyAPIError as error:
        await message.answer(str(error))
        return

    await state.clear()
    logger.info("Конвертация %s -> %s", from_currency, to_currency)
    await message.answer(
        f"{format_money(amount, from_currency)} = "
        f"{format_money(result, to_currency)}\n"
        f"Курс: 1 {from_currency} = {rate.quantize(Decimal('0.0001'))} {to_currency}",
        reply_markup=main_menu(),
    )


@router.message(Command("expense"))
@router.message(F.text == BTN_EXPENSE)
async def start_expense(message: Message, state: FSMContext) -> None:
    await state.clear()
    trip = await _require_active_trip(message)
    if trip is None:
        return
    await state.set_state(ExpenseStates.waiting_for_amount)
    await message.answer("Введите сумму расхода.", reply_markup=cancel_keyboard())


@router.message(ExpenseStates.waiting_for_amount)
async def expense_amount(message: Message, state: FSMContext) -> None:
    try:
        amount = parse_amount(message.text or "")
    except MoneyError as error:
        await message.answer(str(error))
        return

    trip = await _require_active_trip(message)
    if trip is None:
        await state.clear()
        return

    await state.update_data(amount=str(amount))
    await state.set_state(ExpenseStates.waiting_for_currency)
    await message.answer(
        "Выберите валюту расхода.",
        reply_markup=expense_currency_keyboard(
            trip["home_currency"],
            trip["local_currency"],
        ),
    )


@router.message(ExpenseStates.waiting_for_currency)
async def expense_currency(message: Message, state: FSMContext) -> None:
    trip = await _require_active_trip(message)
    if trip is None:
        await state.clear()
        return

    code = _read_currency(message.text)
    allowed = {trip["home_currency"].upper(), trip["local_currency"].upper()}
    if code is None or code not in allowed:
        await message.answer(
            f"Выберите валюту расхода: {', '.join(sorted(allowed))}."
        )
        return

    await state.update_data(currency=code)
    await state.set_state(ExpenseStates.waiting_for_category)
    await message.answer("Выберите категорию расхода.", reply_markup=category_keyboard())


@router.message(ExpenseStates.waiting_for_category)
async def expense_category(message: Message, state: FSMContext) -> None:
    category = (message.text or "").strip()
    allowed = {"Еда", "Транспорт", "Жильё", "Покупки", "Развлечения", "Другое"}
    if category not in allowed:
        await message.answer("Выберите категорию из списка кнопок.")
        return
    await state.update_data(category=category)
    await state.set_state(ExpenseStates.waiting_for_description)
    await message.answer(
        "Можете добавить описание или нажмите «Пропустить».",
        reply_markup=skip_description_keyboard(),
    )


@router.message(ExpenseStates.waiting_for_description)
async def expense_description(message: Message, state: FSMContext) -> None:
    trip = await _require_active_trip(message)
    if trip is None:
        await state.clear()
        return

    description = (message.text or "").strip()
    if description.lower() in {"пропустить", "skip", "-"}:
        description = None

    data = await state.get_data()
    amount = Decimal(data["amount"])
    currency = data["currency"]
    home = trip["home_currency"].upper()
    local = trip["local_currency"].upper()

    try:
        amount_home = convert_currency(amount, currency, home)
        amount_local = convert_currency(amount, currency, local)
    except CurrencyAPIError as error:
        await message.answer(str(error))
        return

    amount_home_minor = to_minor(amount_home)
    current_balance = int(trip["current_balance_minor"])
    if amount_home_minor > current_balance:
        await message.answer(
            "Недостаточно средств.\n"
            f"Расход: {format_money(amount_home, home)}\n"
            f"Остаток: {format_money(from_minor(current_balance), home)}",
            reply_markup=main_menu(),
        )
        await state.clear()
        return

    new_balance = current_balance - amount_home_minor
    await add_expense(
        trip_id=int(trip["id"]),
        amount_minor=to_minor(amount),
        currency=currency,
        amount_home_minor=amount_home_minor,
        amount_local_minor=to_minor(amount_local),
        category=data["category"],
        description=description,
    )
    await update_trip_balance(int(trip["id"]), new_balance)

    try:
        rate = get_exchange_rate(home, local)
        balance_local = from_minor(new_balance) * rate
    except CurrencyAPIError:
        balance_local = None

    await state.clear()
    logger.info("Добавлен расход trip_id=%s", trip["id"])
    text = (
        "Расход добавлен\n"
        f"Категория: {data['category']}\n"
        f"Сумма: {format_money(amount, currency)}\n"
        f"В основной валюте: {format_money(amount_home, home)}\n"
        f"Остаток: {format_money(from_minor(new_balance), home)}"
    )
    if balance_local is not None:
        text += f" / {format_money(balance_local, local)}"
    await message.answer(text, reply_markup=main_menu())


@router.message(Command("balance"))
@router.message(F.text == BTN_BALANCE)
async def show_balance(message: Message, state: FSMContext) -> None:
    await state.clear()
    trip = await _require_active_trip(message)
    if trip is None:
        return

    summary = await get_trip_summary(int(trip["id"]))
    home = trip["home_currency"]
    local = trip["local_currency"]

    try:
        rate = get_exchange_rate(home, local)
        current_local = summary["current_home"] * rate
        rate_text = f"1 {home} = {rate.quantize(Decimal('0.0001'))} {local}"
        local_text = format_money(current_local, local)
    except CurrencyAPIError as error:
        rate_text = str(error)
        local_text = "недоступно"

    await message.answer(
        f"Поездка: {trip['country']}\n"
        f"Основная валюта: {home}\n"
        f"Местная валюта: {local}\n"
        f"Начальный бюджет: {format_money(summary['initial_home'], home)}\n"
        f"Расходы: {format_money(summary['spent_home'], home)}\n"
        f"Остаток: {format_money(summary['current_home'], home)} / {local_text}\n"
        f"Курс: {rate_text}\n"
        f"Создана: {trip['created_at']}",
        reply_markup=main_menu(),
    )


@router.message(Command("expenses"))
@router.message(F.text == BTN_HISTORY)
async def show_expenses(message: Message, state: FSMContext) -> None:
    await state.clear()
    trip = await _require_active_trip(message)
    if trip is None:
        return

    expenses = await get_trip_expenses(int(trip["id"]), limit=10)
    if not expenses:
        await message.answer(
            "В этой поездке ещё нет расходов.",
            reply_markup=main_menu(),
        )
        return

    lines = ["Последние расходы:"]
    home = trip["home_currency"]
    for item in expenses:
        created = str(item["created_at"])[:19].replace("T", " ")
        desc = item["description"] or "—"
        lines.append(
            f"• {created} | {item['category']} | {desc}\n"
            f"  {format_money(from_minor(int(item['amount_minor'])), item['currency'])} "
            f"(= {format_money(from_minor(int(item['amount_home_minor'])), home)})"
        )
    await message.answer("\n".join(lines), reply_markup=main_menu())


@router.message()
async def fallback(message: Message, state: FSMContext) -> None:
    current = await state.get_state()
    if current is None:
        await message.answer(
            "Не удалось распознать команду. Используйте кнопки меню или /help.",
            reply_markup=main_menu(),
        )


async def _require_active_trip(message: Message) -> dict | None:
    user = message.from_user
    user_id = await get_or_create_user(user.id, user.username, user.first_name)
    trip = await get_active_trip(user_id)
    if trip is None:
        await message.answer(
            "У вас пока нет активной поездки. Используйте /newtrip.",
            reply_markup=main_menu(),
        )
        return None
    return trip


def _read_currency(text: str | None) -> str | None:
    if not text:
        return None
    code = text.strip().upper()
    if len(code) != 3 or not code.isalpha():
        return None
    # Полный список не храним в коде: неизвестные коды отклонит API.
    _ = POPULAR_CURRENCIES
    return code
