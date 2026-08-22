"""Работа с SQLite через aiosqlite."""

from datetime import datetime, timezone

import aiosqlite

from config import DATABASE_PATH
from money import from_minor


async def init_database(path: str = DATABASE_PATH) -> None:
    """Создаёт таблицы, если их ещё нет."""
    async with aiosqlite.connect(path) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER UNIQUE NOT NULL,
                username TEXT,
                first_name TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS trips (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                country TEXT NOT NULL,
                home_currency TEXT NOT NULL,
                local_currency TEXT NOT NULL,
                initial_balance_minor INTEGER NOT NULL,
                current_balance_minor INTEGER NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trip_id INTEGER NOT NULL,
                amount_minor INTEGER NOT NULL,
                currency TEXT NOT NULL,
                amount_home_minor INTEGER NOT NULL,
                amount_local_minor INTEGER NOT NULL,
                category TEXT,
                description TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (trip_id) REFERENCES trips(id)
            )
            """
        )
        await db.commit()


async def get_or_create_user(
    telegram_id: int,
    username: str | None,
    first_name: str | None,
    path: str = DATABASE_PATH,
) -> int:
    """Возвращает внутренний id пользователя, создавая запись при необходимости."""
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT id FROM users WHERE telegram_id = ?",
            (telegram_id,),
        )
        row = await cursor.fetchone()
        if row:
            return int(row["id"])

        now = _now_iso()
        cursor = await db.execute(
            """
            INSERT INTO users (telegram_id, username, first_name, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (telegram_id, username, first_name, now),
        )
        await db.commit()
        return int(cursor.lastrowid)


async def finish_active_trip(user_id: int, path: str = DATABASE_PATH) -> None:
    """Завершает текущую активную поездку пользователя."""
    async with aiosqlite.connect(path) as db:
        await db.execute(
            "UPDATE trips SET is_active = 0 WHERE user_id = ? AND is_active = 1",
            (user_id,),
        )
        await db.commit()


async def create_trip(
    user_id: int,
    country: str,
    home_currency: str,
    local_currency: str,
    initial_balance_minor: int,
    path: str = DATABASE_PATH,
) -> dict:
    """Создаёт новую активную поездку."""
    await finish_active_trip(user_id, path)
    now = _now_iso()
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            INSERT INTO trips (
                user_id, country, home_currency, local_currency,
                initial_balance_minor, current_balance_minor, is_active, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                user_id,
                country,
                home_currency.upper(),
                local_currency.upper(),
                initial_balance_minor,
                initial_balance_minor,
                now,
            ),
        )
        await db.commit()
        trip_id = int(cursor.lastrowid)
        cursor = await db.execute("SELECT * FROM trips WHERE id = ?", (trip_id,))
        row = await cursor.fetchone()
        return dict(row)


async def get_active_trip(user_id: int, path: str = DATABASE_PATH) -> dict | None:
    """Возвращает активную поездку пользователя или None."""
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT * FROM trips
            WHERE user_id = ? AND is_active = 1
            ORDER BY id DESC
            LIMIT 1
            """,
            (user_id,),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None


async def update_trip_balance(
    trip_id: int,
    new_balance_minor: int,
    path: str = DATABASE_PATH,
) -> None:
    """Обновляет текущий баланс поездки в минорных единицах."""
    async with aiosqlite.connect(path) as db:
        await db.execute(
            "UPDATE trips SET current_balance_minor = ? WHERE id = ?",
            (new_balance_minor, trip_id),
        )
        await db.commit()


async def add_expense(
    trip_id: int,
    amount_minor: int,
    currency: str,
    amount_home_minor: int,
    amount_local_minor: int,
    category: str,
    description: str | None,
    path: str = DATABASE_PATH,
) -> dict:
    """Добавляет расход и возвращает сохранённую запись."""
    now = _now_iso()
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            INSERT INTO expenses (
                trip_id, amount_minor, currency, amount_home_minor,
                amount_local_minor, category, description, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                trip_id,
                amount_minor,
                currency.upper(),
                amount_home_minor,
                amount_local_minor,
                category,
                description,
                now,
            ),
        )
        await db.commit()
        expense_id = int(cursor.lastrowid)
        cursor = await db.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,))
        row = await cursor.fetchone()
        return dict(row)


async def get_trip_expenses(
    trip_id: int,
    limit: int = 10,
    path: str = DATABASE_PATH,
) -> list[dict]:
    """Последние расходы поездки."""
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT * FROM expenses
            WHERE trip_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (trip_id, limit),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def get_trip_summary(trip_id: int, path: str = DATABASE_PATH) -> dict:
    """Сводка по поездке: бюджет, расходы, остаток."""
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM trips WHERE id = ?", (trip_id,))
        trip = await cursor.fetchone()
        if not trip:
            raise ValueError("Поездка не найдена.")

        cursor = await db.execute(
            """
            SELECT
                COALESCE(SUM(amount_home_minor), 0) AS spent_home,
                COALESCE(SUM(amount_local_minor), 0) AS spent_local,
                COUNT(*) AS expense_count
            FROM expenses
            WHERE trip_id = ?
            """,
            (trip_id,),
        )
        totals = await cursor.fetchone()

    trip_data = dict(trip)
    spent_home = int(totals["spent_home"])
    spent_local = int(totals["spent_local"])
    return {
        "trip": trip_data,
        "spent_home": from_minor(spent_home),
        "spent_local": from_minor(spent_local),
        "expense_count": int(totals["expense_count"]),
        "initial_home": from_minor(int(trip_data["initial_balance_minor"])),
        "current_home": from_minor(int(trip_data["current_balance_minor"])),
    }


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
