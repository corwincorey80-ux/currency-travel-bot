"""FSM-состояния диалогов."""

from aiogram.fsm.state import State, StatesGroup


class NewTripStates(StatesGroup):
    waiting_for_country = State()
    waiting_for_home_currency = State()
    waiting_for_local_currency = State()
    waiting_for_budget = State()
    waiting_for_confirmation = State()


class ConvertStates(StatesGroup):
    waiting_for_from_currency = State()
    waiting_for_to_currency = State()
    waiting_for_amount = State()


class ExpenseStates(StatesGroup):
    waiting_for_amount = State()
    waiting_for_currency = State()
    waiting_for_category = State()
    waiting_for_description = State()
