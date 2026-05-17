# Barbershop Bot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a production-ready Telegram booking bot for barbershops with admin panel, FSM flows, PostgreSQL, and APScheduler reminders.

**Architecture:** Modular aiogram 3.x with separate Router per domain (booking, admin submodules). asyncpg for raw SQL queries. APScheduler AsyncIOScheduler for reminders, restored from DB on restart.

**Tech Stack:** Python 3.11+, aiogram 3.15, asyncpg 0.29, APScheduler 3.10, pydantic-settings 2.2, pytz

---

## Task 1: Project scaffolding + config

**Files:**
- Create: `requirements.txt`
- Create: `.env.example`
- Create: `config.py`
- Create: `database/__init__.py`
- Create: `handlers/__init__.py`
- Create: `handlers/admin/__init__.py`
- Create: `keyboards/__init__.py`
- Create: `scheduler/__init__.py`
- Create: `utils/__init__.py`

- [ ] **Step 1: Create requirements.txt**

```
aiogram==3.15.0
asyncpg==0.29.0
APScheduler==3.10.4
pydantic-settings==2.2.1
python-dotenv==1.0.1
pytz==2024.1
```

- [ ] **Step 2: Create .env.example**

```env
BOT_TOKEN=your_bot_token_here
ADMIN_ID=123456789
CHANNEL_ID=-100xxxxxxxxxx
DATABASE_URL=postgresql://user:password@localhost:5432/barbershop
TIMEZONE=Asia/Bishkek
WORK_START=09:00
WORK_END=18:00
SLOT_INTERVAL=60
```

- [ ] **Step 3: Create config.py**

```python
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    BOT_TOKEN: str
    ADMIN_ID: int
    CHANNEL_ID: int
    DATABASE_URL: str
    TIMEZONE: str = "Asia/Bishkek"
    WORK_START: str = "09:00"
    WORK_END: str = "18:00"
    SLOT_INTERVAL: int = 60


settings = Settings()
```

- [ ] **Step 4: Create all empty __init__.py files**

Create empty files:
- `database/__init__.py`
- `handlers/__init__.py`
- `handlers/admin/__init__.py`
- `keyboards/__init__.py`
- `scheduler/__init__.py`
- `utils/__init__.py`

- [ ] **Step 5: Install dependencies**

```bash
pip install -r requirements.txt
```

- [ ] **Step 6: Commit**

```bash
git init
git add .
git commit -m "feat: project scaffolding and config"
```

---

## Task 2: Database migration SQL

**Files:**
- Create: `migrations/init.sql`

- [ ] **Step 1: Create migrations/init.sql**

```sql
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

INSERT INTO settings (key, value) VALUES
    ('work_start', '09:00'),
    ('work_end', '18:00'),
    ('slot_interval', '60')
ON CONFLICT (key) DO NOTHING;

CREATE TABLE IF NOT EXISTS users (
    telegram_id BIGINT PRIMARY KEY,
    username    TEXT,
    full_name   TEXT,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS services (
    id        SERIAL PRIMARY KEY,
    name      TEXT NOT NULL,
    is_active BOOLEAN DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS barbers (
    id            SERIAL PRIMARY KEY,
    name          TEXT NOT NULL,
    photo_file_id TEXT,
    bio           TEXT,
    is_active     BOOLEAN DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS work_days (
    id        SERIAL PRIMARY KEY,
    date      DATE UNIQUE NOT NULL,
    is_closed BOOLEAN DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS time_slots (
    id          SERIAL PRIMARY KEY,
    work_day_id INTEGER REFERENCES work_days(id) ON DELETE CASCADE,
    barber_id   INTEGER REFERENCES barbers(id) ON DELETE CASCADE,
    start_time  TIME NOT NULL,
    is_booked   BOOLEAN DEFAULT FALSE,
    UNIQUE (work_day_id, barber_id, start_time)
);

CREATE TABLE IF NOT EXISTS bookings (
    id              SERIAL PRIMARY KEY,
    user_id         BIGINT REFERENCES users(telegram_id),
    slot_id         INTEGER REFERENCES time_slots(id),
    service_id      INTEGER REFERENCES services(id),
    barber_id       INTEGER REFERENCES barbers(id),
    client_name     TEXT NOT NULL,
    phone           TEXT NOT NULL,
    status          TEXT DEFAULT 'active',
    reminder_job_id TEXT,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);
```

- [ ] **Step 2: Apply migration (requires running PostgreSQL)**

```bash
createdb barbershop
psql -d barbershop -f migrations/init.sql
```

Expected: tables created without errors.

- [ ] **Step 3: Commit**

```bash
git add migrations/
git commit -m "feat: database migrations"
```

---

## Task 3: Database connection pool and helpers

**Files:**
- Create: `database/db.py`

- [ ] **Step 1: Create database/db.py**

```python
import asyncpg
from config import settings

_pool: asyncpg.Pool | None = None


async def create_pool() -> None:
    global _pool
    _pool = await asyncpg.create_pool(settings.DATABASE_URL)


async def close_pool() -> None:
    if _pool:
        await _pool.close()


def get_pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("DB pool not initialised — call create_pool() first")
    return _pool


async def fetchall(query: str, *args) -> list[asyncpg.Record]:
    async with get_pool().acquire() as conn:
        return await conn.fetch(query, *args)


async def fetchone(query: str, *args) -> asyncpg.Record | None:
    async with get_pool().acquire() as conn:
        return await conn.fetchrow(query, *args)


async def fetchval(query: str, *args):
    async with get_pool().acquire() as conn:
        return await conn.fetchval(query, *args)


async def execute(query: str, *args) -> str:
    async with get_pool().acquire() as conn:
        return await conn.execute(query, *args)


async def execute_transaction(queries: list[tuple[str, list]]) -> None:
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            for query, args in queries:
                await conn.execute(query, *args)
```

- [ ] **Step 2: Commit**

```bash
git add database/db.py
git commit -m "feat: database connection pool helpers"
```

---

## Task 4: Database CRUD models

**Files:**
- Create: `database/models.py`

- [ ] **Step 1: Create database/models.py**

```python
from datetime import date, time, datetime, timedelta
import pytz
from config import settings
from database.db import fetchall, fetchone, fetchval, execute, execute_transaction

TZ = pytz.timezone(settings.TIMEZONE)


# ── Settings ─────────────────────────────────────────────────────────────────

async def get_setting(key: str) -> str | None:
    return await fetchval("SELECT value FROM settings WHERE key=$1", key)


async def set_setting(key: str, value: str) -> None:
    await execute(
        "INSERT INTO settings (key, value) VALUES ($1, $2) "
        "ON CONFLICT (key) DO UPDATE SET value=$2",
        key, value,
    )


# ── Users ─────────────────────────────────────────────────────────────────────

async def upsert_user(telegram_id: int, username: str | None, full_name: str) -> None:
    await execute(
        "INSERT INTO users (telegram_id, username, full_name) VALUES ($1, $2, $3) "
        "ON CONFLICT (telegram_id) DO UPDATE SET username=$2, full_name=$3",
        telegram_id, username, full_name,
    )


# ── Services ──────────────────────────────────────────────────────────────────

async def get_active_services() -> list:
    return await fetchall("SELECT * FROM services WHERE is_active=TRUE ORDER BY id")


async def get_all_services() -> list:
    return await fetchall("SELECT * FROM services ORDER BY id")


async def add_service(name: str) -> int:
    return await fetchval("INSERT INTO services (name) VALUES ($1) RETURNING id", name)


async def toggle_service(service_id: int) -> bool:
    new_val = await fetchval(
        "UPDATE services SET is_active = NOT is_active WHERE id=$1 RETURNING is_active",
        service_id,
    )
    return new_val


async def get_service(service_id: int):
    return await fetchone("SELECT * FROM services WHERE id=$1", service_id)


# ── Barbers ───────────────────────────────────────────────────────────────────

async def get_active_barbers() -> list:
    return await fetchall("SELECT * FROM barbers WHERE is_active=TRUE ORDER BY id")


async def get_all_barbers() -> list:
    return await fetchall("SELECT * FROM barbers ORDER BY id")


async def add_barber(name: str) -> int:
    return await fetchval("INSERT INTO barbers (name) VALUES ($1) RETURNING id", name)


async def update_barber_photo(barber_id: int, photo_file_id: str) -> None:
    await execute("UPDATE barbers SET photo_file_id=$2 WHERE id=$1", barber_id, photo_file_id)


async def update_barber_bio(barber_id: int, bio: str) -> None:
    await execute("UPDATE barbers SET bio=$2 WHERE id=$1", barber_id, bio)


async def toggle_barber(barber_id: int) -> bool:
    return await fetchval(
        "UPDATE barbers SET is_active = NOT is_active WHERE id=$1 RETURNING is_active",
        barber_id,
    )


async def get_barber(barber_id: int):
    return await fetchone("SELECT * FROM barbers WHERE id=$1", barber_id)


# ── Work days ─────────────────────────────────────────────────────────────────

async def add_work_day(d: date) -> int | None:
    existing = await fetchval("SELECT id FROM work_days WHERE date=$1", d)
    if existing:
        return None
    return await fetchval(
        "INSERT INTO work_days (date) VALUES ($1) RETURNING id", d
    )


async def get_work_day(d: date):
    return await fetchone("SELECT * FROM work_days WHERE date=$1", d)


async def get_open_work_days() -> list:
    today = datetime.now(TZ).date()
    return await fetchall(
        "SELECT * FROM work_days WHERE date >= $1 AND is_closed=FALSE ORDER BY date",
        today,
    )


async def close_work_day(day_id: int) -> None:
    await execute("UPDATE work_days SET is_closed=TRUE WHERE id=$1", day_id)


# ── Time slots ────────────────────────────────────────────────────────────────

async def generate_slots_for_day(work_day_id: int, day_date: date) -> int:
    work_start = await get_setting("work_start") or "09:00"
    work_end = await get_setting("work_end") or "18:00"
    slot_interval = int(await get_setting("slot_interval") or "60")
    barbers = await get_active_barbers()

    start_h, start_m = map(int, work_start.split(":"))
    end_h, end_m = map(int, work_end.split(":"))

    start_dt = datetime(2000, 1, 1, start_h, start_m)
    end_dt = datetime(2000, 1, 1, end_h, end_m)

    slots = []
    current = start_dt
    while current < end_dt:
        for barber in barbers:
            slots.append((work_day_id, barber["id"], current.time()))
        current += timedelta(minutes=slot_interval)

    count = 0
    for work_day_id_, barber_id, start_time in slots:
        result = await execute(
            "INSERT INTO time_slots (work_day_id, barber_id, start_time) "
            "VALUES ($1, $2, $3) ON CONFLICT DO NOTHING",
            work_day_id_, barber_id, start_time,
        )
        if result == "INSERT 0 1":
            count += 1
    return count


async def get_available_dates_for_barber(barber_id: int) -> list[date]:
    today = datetime.now(TZ).date()
    rows = await fetchall(
        """
        SELECT DISTINCT wd.date
        FROM time_slots ts
        JOIN work_days wd ON wd.id = ts.work_day_id
        WHERE ts.barber_id=$1
          AND ts.is_booked=FALSE
          AND wd.is_closed=FALSE
          AND wd.date >= $2
        ORDER BY wd.date
        """,
        barber_id, today,
    )
    return [r["date"] for r in rows]


async def get_available_dates_any_barber() -> list[date]:
    today = datetime.now(TZ).date()
    rows = await fetchall(
        """
        SELECT DISTINCT wd.date
        FROM time_slots ts
        JOIN work_days wd ON wd.id = ts.work_day_id
        WHERE ts.is_booked=FALSE
          AND wd.is_closed=FALSE
          AND wd.date >= $1
        ORDER BY wd.date
        """,
        today,
    )
    return [r["date"] for r in rows]


async def get_free_slots_for_barber_date(barber_id: int, d: date) -> list:
    return await fetchall(
        """
        SELECT ts.id, ts.start_time
        FROM time_slots ts
        JOIN work_days wd ON wd.id = ts.work_day_id
        WHERE ts.barber_id=$1
          AND wd.date=$2
          AND ts.is_booked=FALSE
          AND wd.is_closed=FALSE
        ORDER BY ts.start_time
        """,
        barber_id, d,
    )


async def get_free_slots_for_date_any_barber(d: date) -> list:
    return await fetchall(
        """
        SELECT DISTINCT ts.start_time
        FROM time_slots ts
        JOIN work_days wd ON wd.id = ts.work_day_id
        WHERE wd.date=$1
          AND ts.is_booked=FALSE
          AND wd.is_closed=FALSE
        ORDER BY ts.start_time
        """,
        d,
    )


async def get_free_barbers_for_date_time(d: date, t: time) -> list:
    return await fetchall(
        """
        SELECT b.id, b.name, b.photo_file_id, b.bio, ts.id as slot_id
        FROM time_slots ts
        JOIN barbers b ON b.id = ts.barber_id
        JOIN work_days wd ON wd.id = ts.work_day_id
        WHERE wd.date=$1
          AND ts.start_time=$2
          AND ts.is_booked=FALSE
          AND wd.is_closed=FALSE
        ORDER BY b.name
        """,
        d, t,
    )


async def get_slot(slot_id: int):
    return await fetchone("SELECT * FROM time_slots WHERE id=$1", slot_id)


async def get_slot_by_barber_date_time(barber_id: int, d: date, t: time):
    return await fetchone(
        """
        SELECT ts.*
        FROM time_slots ts
        JOIN work_days wd ON wd.id = ts.work_day_id
        WHERE ts.barber_id=$1 AND wd.date=$2 AND ts.start_time=$3
        """,
        barber_id, d, t,
    )


async def get_all_slots_for_day(d: date) -> list:
    return await fetchall(
        """
        SELECT ts.id, ts.start_time, ts.is_booked,
               b.name as barber_name,
               bk.client_name, bk.phone, s.name as service_name
        FROM time_slots ts
        JOIN work_days wd ON wd.id = ts.work_day_id
        JOIN barbers b ON b.id = ts.barber_id
        LEFT JOIN bookings bk ON bk.slot_id = ts.id AND bk.status='active'
        LEFT JOIN services s ON s.id = bk.service_id
        WHERE wd.date=$1
        ORDER BY ts.start_time, b.name
        """,
        d,
    )


# ── Bookings ──────────────────────────────────────────────────────────────────

async def get_active_booking_for_user(user_id: int):
    return await fetchone(
        """
        SELECT bk.*, ts.start_time, wd.date,
               b.name as barber_name, s.name as service_name
        FROM bookings bk
        JOIN time_slots ts ON ts.id = bk.slot_id
        JOIN work_days wd ON wd.id = ts.work_day_id
        JOIN barbers b ON b.id = bk.barber_id
        JOIN services s ON s.id = bk.service_id
        WHERE bk.user_id=$1 AND bk.status='active'
        """,
        user_id,
    )


async def create_booking(
    user_id: int,
    slot_id: int,
    service_id: int,
    barber_id: int,
    client_name: str,
    phone: str,
) -> int | None:
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            updated = await conn.fetchval(
                "UPDATE time_slots SET is_booked=TRUE WHERE id=$1 AND is_booked=FALSE RETURNING id",
                slot_id,
            )
            if updated is None:
                return None
            booking_id = await conn.fetchval(
                """
                INSERT INTO bookings
                    (user_id, slot_id, service_id, barber_id, client_name, phone)
                VALUES ($1, $2, $3, $4, $5, $6)
                RETURNING id
                """,
                user_id, slot_id, service_id, barber_id, client_name, phone,
            )
            return booking_id


async def cancel_booking(booking_id: int) -> bool:
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            slot_id = await conn.fetchval(
                "UPDATE bookings SET status='cancelled' WHERE id=$1 AND status='active' RETURNING slot_id",
                booking_id,
            )
            if slot_id is None:
                return False
            await conn.execute(
                "UPDATE time_slots SET is_booked=FALSE WHERE id=$1", slot_id
            )
            return True


async def set_booking_reminder_job(booking_id: int, job_id: str) -> None:
    await execute(
        "UPDATE bookings SET reminder_job_id=$2 WHERE id=$1", booking_id, job_id
    )


async def get_booking(booking_id: int):
    return await fetchone(
        """
        SELECT bk.*, ts.start_time, wd.date,
               b.name as barber_name, s.name as service_name
        FROM bookings bk
        JOIN time_slots ts ON ts.id = bk.slot_id
        JOIN work_days wd ON wd.id = ts.work_day_id
        JOIN barbers b ON b.id = bk.barber_id
        JOIN services s ON s.id = bk.service_id
        WHERE bk.id=$1
        """,
        booking_id,
    )


async def get_bookings_for_date(d: date) -> list:
    return await fetchall(
        """
        SELECT bk.id, bk.client_name, bk.phone, bk.user_id,
               ts.start_time, b.name as barber_name, s.name as service_name
        FROM bookings bk
        JOIN time_slots ts ON ts.id = bk.slot_id
        JOIN work_days wd ON wd.id = ts.work_day_id
        JOIN barbers b ON b.id = bk.barber_id
        JOIN services s ON s.id = bk.service_id
        WHERE wd.date=$1 AND bk.status='active'
        ORDER BY ts.start_time
        """,
        d,
    )


async def get_active_bookings_for_reminder() -> list:
    now = datetime.now(TZ)
    cutoff = now + timedelta(hours=24)
    return await fetchall(
        """
        SELECT bk.id, bk.user_id, bk.client_name, bk.reminder_job_id,
               ts.start_time, wd.date, s.name as service_name, b.name as barber_name
        FROM bookings bk
        JOIN time_slots ts ON ts.id = bk.slot_id
        JOIN work_days wd ON wd.id = ts.work_day_id
        JOIN barbers b ON b.id = bk.barber_id
        JOIN services s ON s.id = bk.service_id
        WHERE bk.status='active'
          AND (wd.date + ts.start_time) > $1
        """,
        cutoff,
    )
```

- [ ] **Step 2: Commit**

```bash
git add database/models.py
git commit -m "feat: database CRUD models"
```

---

## Task 5: Inline calendar keyboard

**Files:**
- Create: `keyboards/calendar.py`

- [ ] **Step 1: Create keyboards/calendar.py**

```python
from datetime import date, timedelta
from calendar import monthrange
import pytz
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters.callback_data import CallbackData
from config import settings

TZ = pytz.timezone(settings.TIMEZONE)

MONTHS_RU = [
    "", "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
    "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
]
DAYS_RU = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


class CalendarCallback(CallbackData, prefix="cal"):
    action: str   # select | prev | next | ignore
    year: int
    month: int
    day: int


def build_calendar(
    year: int,
    month: int,
    available_dates: list[date],
    prefix: str = "cal",
) -> InlineKeyboardMarkup:
    kb = []

    # Header: month + year
    kb.append([
        InlineKeyboardButton(
            text=f"◀",
            callback_data=CalendarCallback(action="prev", year=year, month=month, day=0).pack(),
        ),
        InlineKeyboardButton(
            text=f"{MONTHS_RU[month]} {year}",
            callback_data=CalendarCallback(action="ignore", year=year, month=month, day=0).pack(),
        ),
        InlineKeyboardButton(
            text=f"▶",
            callback_data=CalendarCallback(action="next", year=year, month=month, day=0).pack(),
        ),
    ])

    # Day-of-week headers
    kb.append([
        InlineKeyboardButton(
            text=d,
            callback_data=CalendarCallback(action="ignore", year=year, month=month, day=0).pack(),
        )
        for d in DAYS_RU
    ])

    # Days grid
    first_weekday, days_in_month = monthrange(year, month)
    row = [
        InlineKeyboardButton(
            text=" ",
            callback_data=CalendarCallback(action="ignore", year=year, month=month, day=0).pack(),
        )
    ] * first_weekday

    today = date.today()

    for day in range(1, days_in_month + 1):
        d = date(year, month, day)
        if d in available_dates and d >= today:
            text = f"✅{day}"
            action = "select"
        else:
            text = str(day)
            action = "ignore"

        row.append(
            InlineKeyboardButton(
                text=text,
                callback_data=CalendarCallback(action=action, year=year, month=month, day=day).pack(),
            )
        )

        if len(row) == 7:
            kb.append(row)
            row = []

    if row:
        while len(row) < 7:
            row.append(
                InlineKeyboardButton(
                    text=" ",
                    callback_data=CalendarCallback(action="ignore", year=year, month=month, day=0).pack(),
                )
            )
        kb.append(row)

    kb.append([
        InlineKeyboardButton(
            text="🔙 Назад",
            callback_data=CalendarCallback(action="back", year=year, month=month, day=0).pack(),
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=kb)


def get_prev_month(year: int, month: int) -> tuple[int, int]:
    if month == 1:
        return year - 1, 12
    return year, month - 1


def get_next_month(year: int, month: int) -> tuple[int, int]:
    if month == 12:
        return year + 1, 1
    return year, month + 1
```

- [ ] **Step 2: Commit**

```bash
git add keyboards/calendar.py
git commit -m "feat: inline calendar keyboard"
```

---

## Task 6: Booking and main menu keyboards

**Files:**
- Create: `keyboards/booking.py`

- [ ] **Step 1: Create keyboards/booking.py**

```python
from datetime import time
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from aiogram.filters.callback_data import CallbackData


class ServiceCallback(CallbackData, prefix="svc"):
    service_id: int


class BarberCallback(CallbackData, prefix="brb"):
    barber_id: int


class BarberProfileCallback(CallbackData, prefix="brb_profile"):
    barber_id: int


class TimeSlotCallback(CallbackData, prefix="slot"):
    slot_id: int
    hour: int
    minute: int


class BookingActionCallback(CallbackData, prefix="bk_action"):
    action: str   # confirm | cancel
    booking_id: int = 0


def services_keyboard(services: list) -> InlineKeyboardMarkup:
    kb = [
        [InlineKeyboardButton(
            text=s["name"],
            callback_data=ServiceCallback(service_id=s["id"]).pack(),
        )]
        for s in services
    ]
    kb.append([InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_booking")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def barbers_keyboard(barbers: list) -> InlineKeyboardMarkup:
    kb = []
    for b in barbers:
        row = [
            InlineKeyboardButton(
                text=b["name"],
                callback_data=BarberCallback(barber_id=b["id"]).pack(),
            ),
            InlineKeyboardButton(
                text="👁 Профиль",
                callback_data=BarberProfileCallback(barber_id=b["id"]).pack(),
            ),
        ]
        kb.append(row)
    kb.append([InlineKeyboardButton(text="🎲 Любой мастер", callback_data="any_barber")])
    kb.append([InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_booking")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def barbers_any_keyboard(barbers: list) -> InlineKeyboardMarkup:
    kb = []
    for b in barbers:
        row = [
            InlineKeyboardButton(
                text=b["name"],
                callback_data=BarberCallback(barber_id=b["id"]).pack(),
            ),
            InlineKeyboardButton(
                text="👁 Профиль",
                callback_data=BarberProfileCallback(barber_id=b["id"]).pack(),
            ),
        ]
        kb.append(row)
    kb.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_time_any")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def time_slots_keyboard(slots: list) -> InlineKeyboardMarkup:
    kb = []
    row = []
    for slot in slots:
        t: time = slot["start_time"]
        row.append(InlineKeyboardButton(
            text=f"{t.hour:02d}:{t.minute:02d}",
            callback_data=TimeSlotCallback(
                slot_id=slot["id"], hour=t.hour, minute=t.minute
            ).pack(),
        ))
        if len(row) == 3:
            kb.append(row)
            row = []
    if row:
        kb.append(row)
    kb.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_date")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def time_slots_any_keyboard(slots: list) -> InlineKeyboardMarkup:
    kb = []
    row = []
    for slot in slots:
        t: time = slot["start_time"]
        row.append(InlineKeyboardButton(
            text=f"{t.hour:02d}:{t.minute:02d}",
            callback_data=TimeSlotCallback(
                slot_id=0, hour=t.hour, minute=t.minute
            ).pack(),
        ))
        if len(row) == 3:
            kb.append(row)
            row = []
    if row:
        kb.append(row)
    kb.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_date_any")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def confirm_keyboard(booking_id: int = 0) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="✅ Подтвердить",
                callback_data=BookingActionCallback(action="confirm", booking_id=booking_id).pack(),
            ),
            InlineKeyboardButton(
                text="❌ Отмена",
                callback_data=BookingActionCallback(action="cancel", booking_id=booking_id).pack(),
            ),
        ]
    ])


def my_booking_keyboard(booking_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="❌ Отменить запись",
            callback_data=BookingActionCallback(action="cancel", booking_id=booking_id).pack(),
        )]
    ])


def main_menu_keyboard(is_admin: bool = False) -> InlineKeyboardMarkup:
    kb = [
        [InlineKeyboardButton(text="📅 Записаться", callback_data="start_booking")],
        [InlineKeyboardButton(text="📋 Моя запись", callback_data="my_booking")],
    ]
    if is_admin:
        kb.append([InlineKeyboardButton(text="⚙️ Админ-панель", callback_data="admin_panel")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def phone_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 Поделиться контактом", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def remove_reply_keyboard() -> ReplyKeyboardMarkup:
    from aiogram.types import ReplyKeyboardRemove
    return ReplyKeyboardRemove()
```

- [ ] **Step 2: Commit**

```bash
git add keyboards/booking.py
git commit -m "feat: booking keyboards"
```

---

## Task 7: Admin keyboards

**Files:**
- Create: `keyboards/admin.py`

- [ ] **Step 1: Create keyboards/admin.py**

```python
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters.callback_data import CallbackData


class AdminCallback(CallbackData, prefix="adm"):
    action: str
    item_id: int = 0


def admin_main_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👥 Мастера", callback_data=AdminCallback(action="barbers").pack())],
        [InlineKeyboardButton(text="💈 Услуги", callback_data=AdminCallback(action="services").pack())],
        [InlineKeyboardButton(text="📅 Расписание", callback_data=AdminCallback(action="schedule").pack())],
        [InlineKeyboardButton(text="📋 Записи", callback_data=AdminCallback(action="bookings").pack())],
        [InlineKeyboardButton(text="⚙️ Настройки", callback_data=AdminCallback(action="settings").pack())],
        [InlineKeyboardButton(text="🔙 Главное меню", callback_data="main_menu")],
    ])


def services_list_keyboard(services: list) -> InlineKeyboardMarkup:
    kb = []
    for s in services:
        status = "✅" if s["is_active"] else "❌"
        kb.append([InlineKeyboardButton(
            text=f"{status} {s['name']}",
            callback_data=AdminCallback(action="toggle_service", item_id=s["id"]).pack(),
        )])
    kb.append([InlineKeyboardButton(text="➕ Добавить услугу", callback_data=AdminCallback(action="add_service").pack())])
    kb.append([InlineKeyboardButton(text="🔙 Назад", callback_data=AdminCallback(action="back_admin").pack())])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def barbers_list_keyboard(barbers: list) -> InlineKeyboardMarkup:
    kb = []
    for b in barbers:
        status = "✅" if b["is_active"] else "❌"
        kb.append([
            InlineKeyboardButton(
                text=f"{status} {b['name']}",
                callback_data=AdminCallback(action="toggle_barber", item_id=b["id"]).pack(),
            ),
            InlineKeyboardButton(
                text="✏️ Профиль",
                callback_data=AdminCallback(action="edit_barber", item_id=b["id"]).pack(),
            ),
        ])
    kb.append([InlineKeyboardButton(text="➕ Добавить мастера", callback_data=AdminCallback(action="add_barber").pack())])
    kb.append([InlineKeyboardButton(text="🔙 Назад", callback_data=AdminCallback(action="back_admin").pack())])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def barber_edit_keyboard(barber_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🖼 Изменить фото", callback_data=AdminCallback(action="edit_photo", item_id=barber_id).pack())],
        [InlineKeyboardButton(text="📝 Изменить описание", callback_data=AdminCallback(action="edit_bio", item_id=barber_id).pack())],
        [InlineKeyboardButton(text="🔙 Назад", callback_data=AdminCallback(action="barbers").pack())],
    ])


def schedule_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить рабочий день", callback_data=AdminCallback(action="add_day").pack())],
        [InlineKeyboardButton(text="🚫 Закрыть день", callback_data=AdminCallback(action="close_day").pack())],
        [InlineKeyboardButton(text="👀 Просмотр дня", callback_data=AdminCallback(action="view_day").pack())],
        [InlineKeyboardButton(text="🔙 Назад", callback_data=AdminCallback(action="back_admin").pack())],
    ])


def open_days_keyboard(work_days: list) -> InlineKeyboardMarkup:
    kb = []
    for wd in work_days:
        kb.append([InlineKeyboardButton(
            text=str(wd["date"]),
            callback_data=AdminCallback(action="select_day_close", item_id=wd["id"]).pack(),
        )])
    kb.append([InlineKeyboardButton(text="🔙 Назад", callback_data=AdminCallback(action="schedule").pack())])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def view_day_select_keyboard(work_days: list) -> InlineKeyboardMarkup:
    kb = []
    for wd in work_days:
        kb.append([InlineKeyboardButton(
            text=str(wd["date"]),
            callback_data=AdminCallback(action="select_day_view", item_id=wd["id"]).pack(),
        )])
    kb.append([InlineKeyboardButton(text="🔙 Назад", callback_data=AdminCallback(action="schedule").pack())])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def bookings_admin_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Записи на дату", callback_data=AdminCallback(action="bookings_date").pack())],
        [InlineKeyboardButton(text="❌ Отменить запись", callback_data=AdminCallback(action="cancel_booking_admin").pack())],
        [InlineKeyboardButton(text="🔙 Назад", callback_data=AdminCallback(action="back_admin").pack())],
    ])


def bookings_list_keyboard(bookings: list) -> InlineKeyboardMarkup:
    kb = []
    for bk in bookings:
        t = bk["start_time"]
        kb.append([InlineKeyboardButton(
            text=f"❌ {t.strftime('%H:%M')} — {bk['client_name']}",
            callback_data=AdminCallback(action="cancel_bk", item_id=bk["id"]).pack(),
        )])
    kb.append([InlineKeyboardButton(text="🔙 Назад", callback_data=AdminCallback(action="bookings").pack())])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def back_admin_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 В админ-панель", callback_data=AdminCallback(action="back_admin").pack())]
    ])


def confirm_cancel_keyboard(booking_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Да, отменить", callback_data=AdminCallback(action="confirm_cancel_bk", item_id=booking_id).pack()),
            InlineKeyboardButton(text="🔙 Нет", callback_data=AdminCallback(action="bookings").pack()),
        ]
    ])
```

- [ ] **Step 2: Commit**

```bash
git add keyboards/admin.py
git commit -m "feat: admin keyboards"
```

---

## Task 8: Notifications utility

**Files:**
- Create: `utils/notifications.py`

- [ ] **Step 1: Create utils/notifications.py**

```python
from aiogram import Bot
from config import settings
from keyboards.booking import my_booking_keyboard


MONTHS_RU = [
    "", "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]

WEEKDAYS_RU = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]


def format_date(d) -> str:
    return f"{d.day} {MONTHS_RU[d.month]} {d.year}"


def format_weekday(d) -> str:
    return WEEKDAYS_RU[d.weekday()]


async def notify_admin_new_booking(bot: Bot, booking: dict) -> None:
    d = booking["date"]
    t = booking["start_time"]
    text = (
        f"🆕 <b>Новая запись!</b>\n\n"
        f"👤 Клиент: {booking['client_name']}\n"
        f"📞 Телефон: {booking['phone']}\n"
        f"💈 Услуга: {booking['service_name']}\n"
        f"✂️ Мастер: {booking['barber_name']}\n"
        f"📅 Дата: {format_date(d)} ({format_weekday(d)})\n"
        f"🕐 Время: {t.strftime('%H:%M')}"
    )
    from keyboards.admin import AdminCallback
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="❌ Отменить запись",
            callback_data=AdminCallback(action="cancel_bk", item_id=booking["id"]).pack(),
        )
    ]])
    await bot.send_message(settings.ADMIN_ID, text, parse_mode="HTML", reply_markup=kb)


async def notify_channel_new_booking(bot: Bot, booking: dict) -> None:
    d = booking["date"]
    t = booking["start_time"]
    text = (
        f"✅ <b>Новая запись</b>\n\n"
        f"💈 Услуга: {booking['service_name']}\n"
        f"✂️ Мастер: {booking['barber_name']}\n"
        f"📅 {format_date(d)} — {t.strftime('%H:%M')}"
    )
    try:
        await bot.send_message(settings.CHANNEL_ID, text, parse_mode="HTML")
    except Exception:
        pass


async def notify_user_booking_confirmed(bot: Bot, user_id: int, booking: dict) -> None:
    d = booking["date"]
    t = booking["start_time"]
    text = (
        f"✅ <b>Запись подтверждена!</b>\n\n"
        f"💈 <b>Услуга:</b> {booking['service_name']}\n"
        f"✂️ <b>Мастер:</b> {booking['barber_name']}\n"
        f"📅 <b>Дата:</b> {format_date(d)} ({format_weekday(d)})\n"
        f"🕐 <b>Время:</b> {t.strftime('%H:%M')}\n\n"
        f"Ждём вас! Если планы изменились — отмените запись ниже."
    )
    await bot.send_message(
        user_id, text, parse_mode="HTML",
        reply_markup=my_booking_keyboard(booking["id"]),
    )


async def notify_user_booking_cancelled(bot: Bot, user_id: int, booking: dict) -> None:
    d = booking["date"]
    t = booking["start_time"]
    text = (
        f"❌ <b>Ваша запись отменена</b>\n\n"
        f"📅 {format_date(d)} — {t.strftime('%H:%M')}\n"
        f"✂️ Мастер: {booking['barber_name']}\n\n"
        f"Приносим извинения. Вы можете записаться заново."
    )
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="📅 Записаться снова", callback_data="start_booking")
    ]])
    try:
        await bot.send_message(user_id, text, parse_mode="HTML", reply_markup=kb)
    except Exception:
        pass


async def send_reminder(bot: Bot, user_id: int, service_name: str, barber_name: str, time_str: str) -> None:
    text = (
        f"⏰ Напоминаем, что вы записаны на <b>{service_name}</b> "
        f"завтра в <b>{time_str}</b> у мастера <b>{barber_name}</b>.\n"
        f"Ждём вас! ✂️"
    )
    try:
        await bot.send_message(user_id, text, parse_mode="HTML")
    except Exception:
        pass
```

- [ ] **Step 2: Commit**

```bash
git add utils/notifications.py
git commit -m "feat: notifications utility"
```

---

## Task 9: APScheduler reminders

**Files:**
- Create: `scheduler/reminders.py`

- [ ] **Step 1: Create scheduler/reminders.py**

```python
from datetime import datetime, timedelta
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.date import DateTrigger
import pytz
from config import settings

TZ = pytz.timezone(settings.TIMEZONE)
scheduler = AsyncIOScheduler(timezone=TZ)


async def _send_reminder_job(bot_token: str, user_id: int, service_name: str, barber_name: str, time_str: str) -> None:
    from aiogram import Bot
    bot = Bot(token=bot_token)
    from utils.notifications import send_reminder
    await send_reminder(bot, user_id, service_name, barber_name, time_str)
    await bot.session.close()


def schedule_reminder(booking_id: int, booking_datetime: datetime, user_id: int, service_name: str, barber_name: str, time_str: str) -> str | None:
    now = datetime.now(TZ)
    reminder_dt = booking_datetime - timedelta(hours=24)

    if reminder_dt <= now:
        return None

    job_id = f"reminder_{booking_id}"

    scheduler.add_job(
        _send_reminder_job,
        trigger=DateTrigger(run_date=reminder_dt, timezone=TZ),
        id=job_id,
        replace_existing=True,
        args=[settings.BOT_TOKEN, user_id, service_name, barber_name, time_str],
    )
    return job_id


def cancel_reminder(job_id: str) -> None:
    try:
        scheduler.remove_job(job_id)
    except Exception:
        pass


async def restore_reminders() -> None:
    from database.models import get_active_bookings_for_reminder, set_booking_reminder_job
    from datetime import date, time

    bookings = await get_active_bookings_for_reminder()
    for bk in bookings:
        d: date = bk["date"]
        t: time = bk["start_time"]
        booking_datetime = datetime.combine(d, t)
        booking_datetime = TZ.localize(booking_datetime)

        job_id = schedule_reminder(
            booking_id=bk["id"],
            booking_datetime=booking_datetime,
            user_id=bk["user_id"],
            service_name=bk["service_name"],
            barber_name=bk["barber_name"],
            time_str=t.strftime("%H:%M"),
        )
        if job_id and job_id != bk.get("reminder_job_id"):
            await set_booking_reminder_job(bk["id"], job_id)
```

- [ ] **Step 2: Commit**

```bash
git add scheduler/reminders.py
git commit -m "feat: APScheduler reminders"
```

---

## Task 10: Start handler

**Files:**
- Create: `handlers/start.py`

- [ ] **Step 1: Create handlers/start.py**

```python
from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message, CallbackQuery
from config import settings
from database.models import upsert_user
from keyboards.booking import main_menu_keyboard

router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await upsert_user(
        telegram_id=message.from_user.id,
        username=message.from_user.username,
        full_name=message.from_user.full_name,
    )
    is_admin = message.from_user.id == settings.ADMIN_ID
    await message.answer(
        "👋 <b>Добро пожаловать!</b>\n\n"
        "Вы можете записаться к нашему мастеру или посмотреть свою запись.",
        parse_mode="HTML",
        reply_markup=main_menu_keyboard(is_admin=is_admin),
    )


@router.callback_query(lambda c: c.data == "main_menu")
async def cb_main_menu(callback: CallbackQuery) -> None:
    is_admin = callback.from_user.id == settings.ADMIN_ID
    await callback.message.edit_text(
        "👋 <b>Главное меню</b>",
        parse_mode="HTML",
        reply_markup=main_menu_keyboard(is_admin=is_admin),
    )
    await callback.answer()
```

- [ ] **Step 2: Commit**

```bash
git add handlers/start.py
git commit -m "feat: start handler"
```

---

## Task 11: Booking FSM handler

**Files:**
- Create: `handlers/booking.py`

- [ ] **Step 1: Create handlers/booking.py**

```python
from datetime import date, time, datetime, timedelta
from aiogram import Router, F, Bot
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, ReplyKeyboardRemove
import pytz

from config import settings
from database import models
from keyboards.booking import (
    services_keyboard, barbers_keyboard, barbers_any_keyboard,
    time_slots_keyboard, time_slots_any_keyboard, confirm_keyboard,
    phone_keyboard, main_menu_keyboard,
)
from keyboards.calendar import build_calendar, CalendarCallback, get_prev_month, get_next_month
from utils.notifications import notify_admin_new_booking, notify_channel_new_booking, notify_user_booking_confirmed
from scheduler.reminders import schedule_reminder
from database.models import set_booking_reminder_job

TZ = pytz.timezone(settings.TIMEZONE)
router = Router()


class BookingStates(StatesGroup):
    choose_service = State()
    choose_barber = State()
    choose_date = State()
    choose_time = State()
    choose_barber_any = State()
    choose_date_any = State()
    choose_time_any = State()
    enter_name = State()
    enter_phone = State()
    confirm = State()


# ── Entry point ───────────────────────────────────────────────────────────────

@router.callback_query(lambda c: c.data == "start_booking")
async def cb_start_booking(callback: CallbackQuery, state: FSMContext) -> None:
    existing = await models.get_active_booking_for_user(callback.from_user.id)
    if existing:
        d = existing["date"]
        t = existing["start_time"]
        await callback.message.edit_text(
            f"⚠️ У вас уже есть активная запись:\n"
            f"📅 {d.day}.{d.month}.{d.year} в {t.strftime('%H:%M')}\n\n"
            f"Чтобы записаться снова, сначала отмените текущую запись.",
            parse_mode="HTML",
            reply_markup=main_menu_keyboard(callback.from_user.id == settings.ADMIN_ID),
        )
        await callback.answer()
        return

    services = await models.get_active_services()
    if not services:
        await callback.message.edit_text("❌ Услуги пока не добавлены. Попробуйте позже.")
        await callback.answer()
        return

    await state.set_state(BookingStates.choose_service)
    await callback.message.edit_text(
        "💈 <b>Выберите услугу:</b>",
        parse_mode="HTML",
        reply_markup=services_keyboard(services),
    )
    await callback.answer()


# ── Service chosen ─────────────────────────────────────────────────────────────

@router.callback_query(BookingStates.choose_service, lambda c: c.data.startswith("svc:"))
async def cb_choose_service(callback: CallbackQuery, state: FSMContext) -> None:
    from keyboards.booking import ServiceCallback
    data = ServiceCallback.unpack(callback.data)
    service = await models.get_service(data.service_id)
    if not service:
        await callback.answer("Услуга не найдена", show_alert=True)
        return

    await state.update_data(service_id=data.service_id, service_name=service["name"])
    barbers = await models.get_active_barbers()
    if not barbers:
        await callback.message.edit_text("❌ Мастера пока не добавлены.")
        await callback.answer()
        return

    await state.set_state(BookingStates.choose_barber)
    await callback.message.edit_text(
        f"💈 Услуга: <b>{service['name']}</b>\n\n✂️ <b>Выберите мастера:</b>",
        parse_mode="HTML",
        reply_markup=barbers_keyboard(barbers),
    )
    await callback.answer()


# ── Barber profile view ────────────────────────────────────────────────────────

@router.callback_query(lambda c: c.data.startswith("brb_profile:"))
async def cb_barber_profile(callback: CallbackQuery, state: FSMContext) -> None:
    from keyboards.booking import BarberProfileCallback
    data = BarberProfileCallback.unpack(callback.data)
    barber = await models.get_barber(data.barber_id)
    if not barber:
        await callback.answer("Мастер не найден", show_alert=True)
        return

    caption = f"<b>{barber['name']}</b>"
    if barber["bio"]:
        caption += f"\n\n{barber['bio']}"

    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    back_kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🔙 Назад к выбору мастера", callback_data="back_to_barbers")
    ]])

    if barber["photo_file_id"]:
        await callback.message.answer_photo(
            photo=barber["photo_file_id"],
            caption=caption,
            parse_mode="HTML",
            reply_markup=back_kb,
        )
    else:
        await callback.message.answer(caption, parse_mode="HTML", reply_markup=back_kb)
    await callback.answer()


@router.callback_query(lambda c: c.data == "back_to_barbers")
async def cb_back_to_barbers(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    barbers = await models.get_active_barbers()
    await state.set_state(BookingStates.choose_barber)
    await callback.message.answer(
        f"✂️ <b>Выберите мастера:</b>",
        parse_mode="HTML",
        reply_markup=barbers_keyboard(barbers),
    )
    await callback.answer()


# ── Any barber flow ────────────────────────────────────────────────────────────

@router.callback_query(BookingStates.choose_barber, lambda c: c.data == "any_barber")
async def cb_any_barber(callback: CallbackQuery, state: FSMContext) -> None:
    available_dates = await models.get_available_dates_any_barber()
    if not available_dates:
        await callback.message.edit_text("❌ Нет доступных дат.")
        await callback.answer()
        return

    now = datetime.now(TZ)
    await state.update_data(any_barber=True)
    await state.set_state(BookingStates.choose_date_any)
    await callback.message.edit_text(
        "📅 <b>Выберите дату:</b>",
        parse_mode="HTML",
        reply_markup=build_calendar(now.year, now.month, available_dates),
    )
    await callback.answer()


@router.callback_query(BookingStates.choose_date_any, CalendarCallback.filter())
async def cb_calendar_any(callback: CallbackQuery, state: FSMContext, callback_data: CalendarCallback) -> None:
    if callback_data.action == "ignore":
        await callback.answer()
        return
    if callback_data.action in ("prev", "next"):
        y, m = (get_prev_month if callback_data.action == "prev" else get_next_month)(callback_data.year, callback_data.month)
        available_dates = await models.get_available_dates_any_barber()
        await callback.message.edit_reply_markup(reply_markup=build_calendar(y, m, available_dates))
        await callback.answer()
        return
    if callback_data.action == "back":
        barbers = await models.get_active_barbers()
        await state.set_state(BookingStates.choose_barber)
        await callback.message.edit_text("✂️ <b>Выберите мастера:</b>", parse_mode="HTML", reply_markup=barbers_keyboard(barbers))
        await callback.answer()
        return
    if callback_data.action == "select":
        chosen_date = date(callback_data.year, callback_data.month, callback_data.day)
        await state.update_data(chosen_date=chosen_date.isoformat())
        slots = await models.get_free_slots_for_date_any_barber(chosen_date)
        if not slots:
            await callback.answer("На эту дату нет свободных слотов", show_alert=True)
            return
        await state.set_state(BookingStates.choose_time_any)
        await callback.message.edit_text(
            f"📅 Дата: <b>{chosen_date.strftime('%d.%m.%Y')}</b>\n\n🕐 <b>Выберите время:</b>",
            parse_mode="HTML",
            reply_markup=time_slots_any_keyboard(slots),
        )
        await callback.answer()


@router.callback_query(BookingStates.choose_time_any, lambda c: c.data.startswith("slot:"))
async def cb_choose_time_any(callback: CallbackQuery, state: FSMContext) -> None:
    from keyboards.booking import TimeSlotCallback
    data = TimeSlotCallback.unpack(callback.data)
    chosen_time = time(data.hour, data.minute)
    state_data = await state.get_data()
    chosen_date = date.fromisoformat(state_data["chosen_date"])

    await state.update_data(chosen_time=chosen_time.strftime("%H:%M"))

    barbers = await models.get_free_barbers_for_date_time(chosen_date, chosen_time)
    if not barbers:
        await callback.answer("Нет свободных мастеров на это время", show_alert=True)
        return

    await state.set_state(BookingStates.choose_barber_any)
    await callback.message.edit_text(
        f"🕐 Время: <b>{chosen_time.strftime('%H:%M')}</b>\n\n✂️ <b>Выберите мастера:</b>",
        parse_mode="HTML",
        reply_markup=barbers_any_keyboard(barbers),
    )
    await callback.answer()


@router.callback_query(BookingStates.choose_barber_any, lambda c: c.data.startswith("brb:"))
async def cb_choose_barber_any(callback: CallbackQuery, state: FSMContext) -> None:
    from keyboards.booking import BarberCallback
    data = BarberCallback.unpack(callback.data)
    barber = await models.get_barber(data.barber_id)
    state_data = await state.get_data()
    chosen_date = date.fromisoformat(state_data["chosen_date"])
    chosen_time = time(*map(int, state_data["chosen_time"].split(":")))

    slot = await models.get_slot_by_barber_date_time(data.barber_id, chosen_date, chosen_time)
    if not slot or slot["is_booked"]:
        await callback.answer("Этот слот уже занят", show_alert=True)
        return

    await state.update_data(barber_id=data.barber_id, barber_name=barber["name"], slot_id=slot["id"])
    await state.set_state(BookingStates.enter_name)
    await callback.message.edit_text(
        "👤 <b>Введите ваше имя:</b>",
        parse_mode="HTML",
    )
    await callback.answer()


# ── Specific barber flow ───────────────────────────────────────────────────────

@router.callback_query(BookingStates.choose_barber, lambda c: c.data.startswith("brb:"))
async def cb_choose_barber(callback: CallbackQuery, state: FSMContext) -> None:
    from keyboards.booking import BarberCallback
    data = BarberCallback.unpack(callback.data)
    barber = await models.get_barber(data.barber_id)

    await state.update_data(barber_id=data.barber_id, barber_name=barber["name"])
    available_dates = await models.get_available_dates_for_barber(data.barber_id)
    if not available_dates:
        await callback.message.edit_text(
            f"😔 У мастера <b>{barber['name']}</b> нет доступных дат.\nПожалуйста, выберите другого мастера.",
            parse_mode="HTML",
            reply_markup=barbers_keyboard(await models.get_active_barbers()),
        )
        await callback.answer()
        return

    now = datetime.now(TZ)
    await state.set_state(BookingStates.choose_date)
    await callback.message.edit_text(
        f"✂️ Мастер: <b>{barber['name']}</b>\n\n📅 <b>Выберите дату:</b>",
        parse_mode="HTML",
        reply_markup=build_calendar(now.year, now.month, available_dates),
    )
    await callback.answer()


@router.callback_query(BookingStates.choose_date, CalendarCallback.filter())
async def cb_calendar(callback: CallbackQuery, state: FSMContext, callback_data: CalendarCallback) -> None:
    state_data = await state.get_data()
    barber_id = state_data["barber_id"]

    if callback_data.action == "ignore":
        await callback.answer()
        return
    if callback_data.action in ("prev", "next"):
        y, m = (get_prev_month if callback_data.action == "prev" else get_next_month)(callback_data.year, callback_data.month)
        available_dates = await models.get_available_dates_for_barber(barber_id)
        await callback.message.edit_reply_markup(reply_markup=build_calendar(y, m, available_dates))
        await callback.answer()
        return
    if callback_data.action == "back":
        barbers = await models.get_active_barbers()
        await state.set_state(BookingStates.choose_barber)
        await callback.message.edit_text("✂️ <b>Выберите мастера:</b>", parse_mode="HTML", reply_markup=barbers_keyboard(barbers))
        await callback.answer()
        return
    if callback_data.action == "select":
        chosen_date = date(callback_data.year, callback_data.month, callback_data.day)
        await state.update_data(chosen_date=chosen_date.isoformat())
        slots = await models.get_free_slots_for_barber_date(barber_id, chosen_date)
        if not slots:
            await callback.answer("На эту дату нет свободных слотов", show_alert=True)
            return
        await state.set_state(BookingStates.choose_time)
        await callback.message.edit_text(
            f"📅 Дата: <b>{chosen_date.strftime('%d.%m.%Y')}</b>\n\n🕐 <b>Выберите время:</b>",
            parse_mode="HTML",
            reply_markup=time_slots_keyboard(slots),
        )
        await callback.answer()


@router.callback_query(BookingStates.choose_time, lambda c: c.data.startswith("slot:"))
async def cb_choose_time(callback: CallbackQuery, state: FSMContext) -> None:
    from keyboards.booking import TimeSlotCallback
    data = TimeSlotCallback.unpack(callback.data)
    slot = await models.get_slot(data.slot_id)
    if not slot or slot["is_booked"]:
        await callback.answer("Этот слот уже занят", show_alert=True)
        return

    t = time(data.hour, data.minute)
    await state.update_data(slot_id=data.slot_id, chosen_time=t.strftime("%H:%M"))
    await state.set_state(BookingStates.enter_name)
    await callback.message.edit_text("👤 <b>Введите ваше имя:</b>", parse_mode="HTML")
    await callback.answer()


# ── Name and phone ─────────────────────────────────────────────────────────────

@router.message(BookingStates.enter_name)
async def msg_enter_name(message: Message, state: FSMContext) -> None:
    name = message.text.strip() if message.text else ""
    if not name or len(name) < 2:
        await message.answer("⚠️ Пожалуйста, введите корректное имя (минимум 2 символа).")
        return
    await state.update_data(client_name=name)
    await state.set_state(BookingStates.enter_phone)
    await message.answer(
        "📞 <b>Введите номер телефона</b> или нажмите кнопку ниже:",
        parse_mode="HTML",
        reply_markup=phone_keyboard(),
    )


@router.message(BookingStates.enter_phone, F.contact)
async def msg_phone_contact(message: Message, state: FSMContext) -> None:
    phone = message.contact.phone_number
    await _process_phone(message, state, phone)


@router.message(BookingStates.enter_phone, F.text)
async def msg_phone_text(message: Message, state: FSMContext) -> None:
    phone = message.text.strip()
    if len(phone) < 7:
        await message.answer("⚠️ Введите корректный номер телефона.")
        return
    await _process_phone(message, state, phone)


async def _process_phone(message: Message, state: FSMContext, phone: str) -> None:
    await state.update_data(phone=phone)
    data = await state.get_data()
    chosen_date = date.fromisoformat(data["chosen_date"])

    text = (
        f"📋 <b>Проверьте данные записи:</b>\n\n"
        f"💈 Услуга: <b>{data['service_name']}</b>\n"
        f"✂️ Мастер: <b>{data['barber_name']}</b>\n"
        f"📅 Дата: <b>{chosen_date.strftime('%d.%m.%Y')}</b>\n"
        f"🕐 Время: <b>{data['chosen_time']}</b>\n"
        f"👤 Имя: <b>{data['client_name']}</b>\n"
        f"📞 Телефон: <b>{phone}</b>"
    )
    await state.set_state(BookingStates.confirm)
    await message.answer(text, parse_mode="HTML", reply_markup=ReplyKeyboardRemove())
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Подтвердить", callback_data="booking_confirm"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_booking"),
    ]])
    await message.answer("Всё верно?", reply_markup=kb)


# ── Confirm / Cancel ───────────────────────────────────────────────────────────

@router.callback_query(BookingStates.confirm, lambda c: c.data == "booking_confirm")
async def cb_confirm_booking(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    await state.clear()

    booking_id = await models.create_booking(
        user_id=callback.from_user.id,
        slot_id=data["slot_id"],
        service_id=data["service_id"],
        barber_id=data["barber_id"],
        client_name=data["client_name"],
        phone=data["phone"],
    )

    if booking_id is None:
        await callback.message.edit_text(
            "❌ К сожалению, этот слот уже был занят. Попробуйте выбрать другое время.",
            reply_markup=main_menu_keyboard(callback.from_user.id == settings.ADMIN_ID),
        )
        await callback.answer()
        return

    booking = await models.get_booking(booking_id)
    d = booking["date"]
    t = booking["start_time"]
    booking_datetime = TZ.localize(datetime.combine(d, t))

    from scheduler.reminders import schedule_reminder
    job_id = schedule_reminder(
        booking_id=booking_id,
        booking_datetime=booking_datetime,
        user_id=callback.from_user.id,
        service_name=booking["service_name"],
        barber_name=booking["barber_name"],
        time_str=t.strftime("%H:%M"),
    )
    if job_id:
        await set_booking_reminder_job(booking_id, job_id)

    await notify_user_booking_confirmed(bot, callback.from_user.id, booking)
    await notify_admin_new_booking(bot, booking)
    await notify_channel_new_booking(bot, booking)

    await callback.message.delete()
    await callback.answer()


@router.callback_query(lambda c: c.data == "cancel_booking")
async def cb_cancel_booking_flow(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(
        "❌ Запись отменена.",
        reply_markup=main_menu_keyboard(callback.from_user.id == settings.ADMIN_ID),
    )
    await callback.answer()
```

- [ ] **Step 2: Commit**

```bash
git add handlers/booking.py
git commit -m "feat: booking FSM handler"
```

---

## Task 12: My booking handler

**Files:**
- Create: `handlers/my_booking.py`

- [ ] **Step 1: Create handlers/my_booking.py**

```python
from aiogram import Router, Bot
from aiogram.types import CallbackQuery
from config import settings
from database import models
from keyboards.booking import main_menu_keyboard, my_booking_keyboard
from utils.notifications import format_date, format_weekday
from scheduler.reminders import cancel_reminder

router = Router()


@router.callback_query(lambda c: c.data == "my_booking")
async def cb_my_booking(callback: CallbackQuery) -> None:
    booking = await models.get_active_booking_for_user(callback.from_user.id)
    if not booking:
        await callback.message.edit_text(
            "📋 У вас нет активных записей.",
            reply_markup=main_menu_keyboard(callback.from_user.id == settings.ADMIN_ID),
        )
        await callback.answer()
        return

    d = booking["date"]
    t = booking["start_time"]
    text = (
        f"📋 <b>Ваша запись:</b>\n\n"
        f"💈 Услуга: <b>{booking['service_name']}</b>\n"
        f"✂️ Мастер: <b>{booking['barber_name']}</b>\n"
        f"📅 Дата: <b>{format_date(d)} ({format_weekday(d)})</b>\n"
        f"🕐 Время: <b>{t.strftime('%H:%M')}</b>\n"
        f"👤 Имя: <b>{booking['client_name']}</b>\n"
        f"📞 Телефон: <b>{booking['phone']}</b>"
    )
    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=my_booking_keyboard(booking["id"]),
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("bk_action:") and "cancel" in c.data)
async def cb_cancel_my_booking(callback: CallbackQuery, bot: Bot) -> None:
    from keyboards.booking import BookingActionCallback
    data = BookingActionCallback.unpack(callback.data)

    if data.action != "cancel" or data.booking_id == 0:
        await callback.answer()
        return

    booking = await models.get_booking(data.booking_id)
    if not booking or booking["user_id"] != callback.from_user.id:
        await callback.answer("Запись не найдена", show_alert=True)
        return

    cancelled = await models.cancel_booking(data.booking_id)
    if not cancelled:
        await callback.answer("Не удалось отменить запись", show_alert=True)
        return

    if booking.get("reminder_job_id"):
        cancel_reminder(booking["reminder_job_id"])

    await callback.message.edit_text(
        "✅ Ваша запись отменена.",
        reply_markup=main_menu_keyboard(callback.from_user.id == settings.ADMIN_ID),
    )
    await callback.answer()
```

- [ ] **Step 2: Commit**

```bash
git add handlers/my_booking.py
git commit -m "feat: my booking handler"
```

---

## Task 13: Admin main handler

**Files:**
- Create: `handlers/admin/main.py`

- [ ] **Step 1: Create handlers/admin/main.py**

```python
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from config import settings
from keyboards.admin import admin_main_keyboard, AdminCallback

router = Router()


def is_admin(user_id: int) -> bool:
    return user_id == settings.ADMIN_ID


@router.message(Command("admin"))
async def cmd_admin(message: Message) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("❌ Доступ запрещён.")
        return
    await message.answer("⚙️ <b>Админ-панель</b>", parse_mode="HTML", reply_markup=admin_main_keyboard())


@router.callback_query(lambda c: c.data == "admin_panel")
async def cb_admin_panel(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Доступ запрещён", show_alert=True)
        return
    await callback.message.edit_text(
        "⚙️ <b>Админ-панель</b>", parse_mode="HTML", reply_markup=admin_main_keyboard()
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(lambda c: c.action == "back_admin"))
async def cb_back_admin(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(
        "⚙️ <b>Админ-панель</b>", parse_mode="HTML", reply_markup=admin_main_keyboard()
    )
    await callback.answer()
```

- [ ] **Step 2: Commit**

```bash
git add handlers/admin/main.py
git commit -m "feat: admin main handler"
```

---

## Task 14: Admin services handler

**Files:**
- Create: `handlers/admin/services.py`

- [ ] **Step 1: Create handlers/admin/services.py**

```python
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from database import models
from keyboards.admin import AdminCallback, services_list_keyboard, back_admin_keyboard

router = Router()


class ServiceStates(StatesGroup):
    add_name = State()


@router.callback_query(AdminCallback.filter(lambda c: c.action == "services"))
async def cb_services(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    services = await models.get_all_services()
    await callback.message.edit_text(
        "💈 <b>Услуги</b>\n\nНажмите на услугу, чтобы включить/выключить:",
        parse_mode="HTML",
        reply_markup=services_list_keyboard(services),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(lambda c: c.action == "toggle_service"))
async def cb_toggle_service(callback: CallbackQuery, callback_data: AdminCallback) -> None:
    new_status = await models.toggle_service(callback_data.item_id)
    status_text = "активирована ✅" if new_status else "деактивирована ❌"
    services = await models.get_all_services()
    await callback.message.edit_reply_markup(reply_markup=services_list_keyboard(services))
    await callback.answer(f"Услуга {status_text}")


@router.callback_query(AdminCallback.filter(lambda c: c.action == "add_service"))
async def cb_add_service(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ServiceStates.add_name)
    await callback.message.edit_text(
        "💈 Введите название новой услуги:",
        reply_markup=back_admin_keyboard(),
    )
    await callback.answer()


@router.message(ServiceStates.add_name, F.text)
async def msg_add_service_name(message: Message, state: FSMContext) -> None:
    name = message.text.strip()
    if not name:
        await message.answer("⚠️ Название не может быть пустым.")
        return
    await models.add_service(name)
    await state.clear()
    services = await models.get_all_services()
    await message.answer(
        f"✅ Услуга <b>{name}</b> добавлена!\n\n💈 <b>Услуги:</b>",
        parse_mode="HTML",
        reply_markup=services_list_keyboard(services),
    )
```

- [ ] **Step 2: Commit**

```bash
git add handlers/admin/services.py
git commit -m "feat: admin services handler"
```

---

## Task 15: Admin barbers handler

**Files:**
- Create: `handlers/admin/barbers.py`

- [ ] **Step 1: Create handlers/admin/barbers.py**

```python
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from database import models
from keyboards.admin import AdminCallback, barbers_list_keyboard, barber_edit_keyboard, back_admin_keyboard

router = Router()


class BarberStates(StatesGroup):
    add_name = State()
    add_photo = State()
    add_bio = State()
    edit_photo = State()
    edit_bio = State()


@router.callback_query(AdminCallback.filter(lambda c: c.action == "barbers"))
async def cb_barbers(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    barbers = await models.get_all_barbers()
    await callback.message.edit_text(
        "👥 <b>Мастера</b>",
        parse_mode="HTML",
        reply_markup=barbers_list_keyboard(barbers),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(lambda c: c.action == "toggle_barber"))
async def cb_toggle_barber(callback: CallbackQuery, callback_data: AdminCallback) -> None:
    new_status = await models.toggle_barber(callback_data.item_id)
    status_text = "активирован ✅" if new_status else "деактивирован ❌"
    barbers = await models.get_all_barbers()
    await callback.message.edit_reply_markup(reply_markup=barbers_list_keyboard(barbers))
    await callback.answer(f"Мастер {status_text}")


@router.callback_query(AdminCallback.filter(lambda c: c.action == "add_barber"))
async def cb_add_barber(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(BarberStates.add_name)
    await callback.message.edit_text("👤 Введите имя нового мастера:", reply_markup=back_admin_keyboard())
    await callback.answer()


@router.message(BarberStates.add_name, F.text)
async def msg_add_barber_name(message: Message, state: FSMContext) -> None:
    name = message.text.strip()
    barber_id = await models.add_barber(name)
    await state.update_data(barber_id=barber_id, barber_name=name)
    await state.set_state(BarberStates.add_photo)
    await message.answer(
        f"✅ Мастер <b>{name}</b> создан!\n\n🖼 Теперь отправьте фото мастера (или /skip для пропуска):",
        parse_mode="HTML",
    )


@router.message(BarberStates.add_photo, F.photo)
async def msg_add_barber_photo(message: Message, state: FSMContext) -> None:
    file_id = message.photo[-1].file_id
    data = await state.get_data()
    await models.update_barber_photo(data["barber_id"], file_id)
    await state.set_state(BarberStates.add_bio)
    await message.answer("📝 Введите описание мастера (или /skip для пропуска):")


@router.message(BarberStates.add_photo, F.text)
async def msg_skip_barber_photo(message: Message, state: FSMContext) -> None:
    if message.text and message.text.strip() == "/skip":
        await state.set_state(BarberStates.add_bio)
        await message.answer("📝 Введите описание мастера (или /skip для пропуска):")


@router.message(BarberStates.add_bio, F.text)
async def msg_add_barber_bio(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    if message.text and message.text.strip() != "/skip":
        await models.update_barber_bio(data["barber_id"], message.text.strip())
    await state.clear()
    barbers = await models.get_all_barbers()
    await message.answer(
        f"✅ Мастер <b>{data['barber_name']}</b> добавлен!\n\n👥 <b>Мастера:</b>",
        parse_mode="HTML",
        reply_markup=barbers_list_keyboard(barbers),
    )


@router.callback_query(AdminCallback.filter(lambda c: c.action == "edit_barber"))
async def cb_edit_barber(callback: CallbackQuery, callback_data: AdminCallback) -> None:
    barber = await models.get_barber(callback_data.item_id)
    await callback.message.edit_text(
        f"✏️ Редактирование мастера <b>{barber['name']}</b>:",
        parse_mode="HTML",
        reply_markup=barber_edit_keyboard(callback_data.item_id),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(lambda c: c.action == "edit_photo"))
async def cb_edit_photo(callback: CallbackQuery, callback_data: AdminCallback, state: FSMContext) -> None:
    await state.set_state(BarberStates.edit_photo)
    await state.update_data(barber_id=callback_data.item_id)
    await callback.message.edit_text("🖼 Отправьте новое фото мастера:")
    await callback.answer()


@router.message(BarberStates.edit_photo, F.photo)
async def msg_edit_photo(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    await models.update_barber_photo(data["barber_id"], message.photo[-1].file_id)
    await state.clear()
    barber = await models.get_barber(data["barber_id"])
    await message.answer(
        f"✅ Фото мастера <b>{barber['name']}</b> обновлено!",
        parse_mode="HTML",
        reply_markup=barber_edit_keyboard(data["barber_id"]),
    )


@router.callback_query(AdminCallback.filter(lambda c: c.action == "edit_bio"))
async def cb_edit_bio(callback: CallbackQuery, callback_data: AdminCallback, state: FSMContext) -> None:
    await state.set_state(BarberStates.edit_bio)
    await state.update_data(barber_id=callback_data.item_id)
    await callback.message.edit_text("📝 Введите новое описание мастера:")
    await callback.answer()


@router.message(BarberStates.edit_bio, F.text)
async def msg_edit_bio(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    await models.update_barber_bio(data["barber_id"], message.text.strip())
    await state.clear()
    barber = await models.get_barber(data["barber_id"])
    await message.answer(
        f"✅ Описание мастера <b>{barber['name']}</b> обновлено!",
        parse_mode="HTML",
        reply_markup=barber_edit_keyboard(data["barber_id"]),
    )
```

- [ ] **Step 2: Commit**

```bash
git add handlers/admin/barbers.py
git commit -m "feat: admin barbers handler"
```

---

## Task 16: Admin schedule handler

**Files:**
- Create: `handlers/admin/schedule.py`

- [ ] **Step 1: Create handlers/admin/schedule.py**

```python
from datetime import date, datetime
from aiogram import Router
from aiogram.types import CallbackQuery
from aiogram.fsm.context import FSMContext
import pytz
from config import settings
from database import models
from keyboards.admin import (
    AdminCallback, schedule_keyboard, open_days_keyboard,
    view_day_select_keyboard, back_admin_keyboard,
)
from keyboards.calendar import build_calendar, CalendarCallback, get_prev_month, get_next_month

TZ = pytz.timezone(settings.TIMEZONE)
router = Router()


@router.callback_query(AdminCallback.filter(lambda c: c.action == "schedule"))
async def cb_schedule(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(
        "📅 <b>Расписание</b>",
        parse_mode="HTML",
        reply_markup=schedule_keyboard(),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(lambda c: c.action == "add_day"))
async def cb_add_day(callback: CallbackQuery, state: FSMContext) -> None:
    now = datetime.now(TZ)
    # Show calendar with all dates available (admin can add any future date)
    from datetime import timedelta
    available = [now.date() + timedelta(days=i) for i in range(60)]
    await state.update_data(adding_day=True)
    await callback.message.edit_text(
        "📅 Выберите дату для добавления рабочего дня:",
        reply_markup=build_calendar(now.year, now.month, available),
    )
    await callback.answer()


@router.callback_query(CalendarCallback.filter(), lambda c: True)
async def cb_admin_calendar(callback: CallbackQuery, state: FSMContext, callback_data: CalendarCallback) -> None:
    data = await state.get_data()
    if not data.get("adding_day") and not data.get("viewing_day"):
        return  # not admin calendar context

    if callback_data.action == "ignore":
        await callback.answer()
        return
    if callback_data.action in ("prev", "next"):
        y, m = (get_prev_month if callback_data.action == "prev" else get_next_month)(callback_data.year, callback_data.month)
        now = datetime.now(TZ)
        from datetime import timedelta
        available = [now.date() + timedelta(days=i) for i in range(60)]
        await callback.message.edit_reply_markup(reply_markup=build_calendar(y, m, available))
        await callback.answer()
        return
    if callback_data.action == "back":
        await state.clear()
        await callback.message.edit_text("📅 <b>Расписание</b>", parse_mode="HTML", reply_markup=schedule_keyboard())
        await callback.answer()
        return
    if callback_data.action == "select" and data.get("adding_day"):
        chosen_date = date(callback_data.year, callback_data.month, callback_data.day)
        work_day_id = await models.add_work_day(chosen_date)
        if work_day_id is None:
            await callback.answer("⚠️ Этот день уже добавлен", show_alert=True)
            return
        count = await models.generate_slots_for_day(work_day_id, chosen_date)
        await state.clear()
        await callback.message.edit_text(
            f"✅ Рабочий день <b>{chosen_date}</b> добавлен!\n"
            f"Создано слотов: <b>{count}</b>",
            parse_mode="HTML",
            reply_markup=schedule_keyboard(),
        )
        await callback.answer()
    if callback_data.action == "select" and data.get("viewing_day"):
        chosen_date = date(callback_data.year, callback_data.month, callback_data.day)
        await _show_day_slots(callback, chosen_date)
        await state.clear()
        await callback.answer()


@router.callback_query(AdminCallback.filter(lambda c: c.action == "close_day"))
async def cb_close_day(callback: CallbackQuery) -> None:
    work_days = await models.get_open_work_days()
    if not work_days:
        await callback.message.edit_text("📅 Нет открытых рабочих дней.", reply_markup=back_admin_keyboard())
        await callback.answer()
        return
    await callback.message.edit_text(
        "🚫 Выберите день для закрытия:",
        reply_markup=open_days_keyboard(work_days),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(lambda c: c.action == "select_day_close"))
async def cb_select_day_close(callback: CallbackQuery, callback_data: AdminCallback) -> None:
    await models.close_work_day(callback_data.item_id)
    await callback.message.edit_text(
        "✅ День закрыт.",
        reply_markup=schedule_keyboard(),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(lambda c: c.action == "view_day"))
async def cb_view_day(callback: CallbackQuery, state: FSMContext) -> None:
    work_days = await models.get_open_work_days()
    if not work_days:
        await callback.message.edit_text("📅 Нет рабочих дней.", reply_markup=back_admin_keyboard())
        await callback.answer()
        return
    await callback.message.edit_text(
        "📅 Выберите день для просмотра:",
        reply_markup=view_day_select_keyboard(work_days),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(lambda c: c.action == "select_day_view"))
async def cb_select_day_view(callback: CallbackQuery, callback_data: AdminCallback) -> None:
    from database.db import fetchone
    wd = await fetchone("SELECT date FROM work_days WHERE id=$1", callback_data.item_id)
    if wd:
        await _show_day_slots(callback, wd["date"])
    await callback.answer()


@router.callback_query(AdminCallback.filter(lambda c: c.action == "settings"))
async def cb_settings(callback: CallbackQuery) -> None:
    work_start = await models.get_setting("work_start")
    work_end = await models.get_setting("work_end")
    interval = await models.get_setting("slot_interval")
    await callback.message.edit_text(
        f"⚙️ <b>Настройки рабочих часов</b>\n\n"
        f"▶️ Начало: <b>{work_start}</b>\n"
        f"⏹ Конец: <b>{work_end}</b>\n"
        f"⏱ Интервал: <b>{interval} мин</b>\n\n"
        f"Отправьте в формате: <code>НН:ММ НН:ММ</code>\n"
        f"Например: <code>09:00 20:00</code>",
        parse_mode="HTML",
        reply_markup=back_admin_keyboard(),
    )
    await callback.answer()


async def _show_day_slots(callback: CallbackQuery, d: date) -> None:
    slots = await models.get_all_slots_for_day(d)
    if not slots:
        await callback.message.edit_text(
            f"📅 {d} — нет слотов.",
            reply_markup=schedule_keyboard(),
        )
        return

    lines = [f"📅 <b>Расписание на {d}:</b>\n"]
    for s in slots:
        t = s["start_time"]
        if s["is_booked"]:
            lines.append(
                f"🔴 {t.strftime('%H:%M')} — {s['barber_name']}: "
                f"{s['client_name']} ({s['phone']}) — {s['service_name']}"
            )
        else:
            lines.append(f"🟢 {t.strftime('%H:%M')} — {s['barber_name']}: свободно")

    await callback.message.edit_text(
        "\n".join(lines),
        parse_mode="HTML",
        reply_markup=schedule_keyboard(),
    )
```

- [ ] **Step 2: Commit**

```bash
git add handlers/admin/schedule.py
git commit -m "feat: admin schedule handler"
```

---

## Task 17: Admin bookings handler

**Files:**
- Create: `handlers/admin/bookings.py`

- [ ] **Step 1: Create handlers/admin/bookings.py**

```python
from datetime import date, datetime
from aiogram import Router, Bot
from aiogram.types import CallbackQuery
from aiogram.fsm.context import FSMContext
import pytz
from config import settings
from database import models
from keyboards.admin import (
    AdminCallback, bookings_admin_keyboard, bookings_list_keyboard,
    confirm_cancel_keyboard, back_admin_keyboard, open_days_keyboard,
)
from utils.notifications import notify_user_booking_cancelled, format_date
from scheduler.reminders import cancel_reminder

TZ = pytz.timezone(settings.TIMEZONE)
router = Router()


@router.callback_query(AdminCallback.filter(lambda c: c.action == "bookings"))
async def cb_bookings(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(
        "📋 <b>Записи клиентов</b>",
        parse_mode="HTML",
        reply_markup=bookings_admin_keyboard(),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(lambda c: c.action == "bookings_date"))
async def cb_bookings_date(callback: CallbackQuery) -> None:
    work_days = await models.get_open_work_days()
    if not work_days:
        await callback.message.edit_text("📅 Нет рабочих дней.", reply_markup=back_admin_keyboard())
        await callback.answer()
        return
    await callback.message.edit_text(
        "📅 Выберите дату:",
        reply_markup=open_days_keyboard(work_days),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(lambda c: c.action == "cancel_booking_admin"))
async def cb_cancel_booking_select_date(callback: CallbackQuery) -> None:
    work_days = await models.get_open_work_days()
    if not work_days:
        await callback.message.edit_text("📅 Нет рабочих дней.", reply_markup=back_admin_keyboard())
        await callback.answer()
        return
    await callback.message.edit_text(
        "📅 Выберите дату для отмены записи:",
        reply_markup=open_days_keyboard(work_days),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(lambda c: c.action == "select_day_close"))
async def cb_bookings_show(callback: CallbackQuery, callback_data: AdminCallback) -> None:
    from database.db import fetchone
    wd = await fetchone("SELECT date FROM work_days WHERE id=$1", callback_data.item_id)
    if not wd:
        await callback.answer()
        return
    d: date = wd["date"]
    bookings = await models.get_bookings_for_date(d)
    if not bookings:
        await callback.message.edit_text(
            f"📋 На <b>{format_date(d)}</b> записей нет.",
            parse_mode="HTML",
            reply_markup=bookings_admin_keyboard(),
        )
        await callback.answer()
        return

    lines = [f"📋 <b>Записи на {format_date(d)}:</b>\n"]
    for bk in bookings:
        t = bk["start_time"]
        lines.append(
            f"🕐 {t.strftime('%H:%M')} — <b>{bk['client_name']}</b> "
            f"({bk['phone']}) — {bk['service_name']} / {bk['barber_name']}"
        )

    await callback.message.edit_text(
        "\n".join(lines),
        parse_mode="HTML",
        reply_markup=bookings_list_keyboard(bookings),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(lambda c: c.action == "cancel_bk"))
async def cb_confirm_cancel(callback: CallbackQuery, callback_data: AdminCallback) -> None:
    booking = await models.get_booking(callback_data.item_id)
    if not booking:
        await callback.answer("Запись не найдена", show_alert=True)
        return
    d = booking["date"]
    t = booking["start_time"]
    await callback.message.edit_text(
        f"❓ Отменить запись?\n\n"
        f"👤 {booking['client_name']}\n"
        f"📅 {format_date(d)} {t.strftime('%H:%M')}\n"
        f"✂️ {booking['barber_name']}",
        parse_mode="HTML",
        reply_markup=confirm_cancel_keyboard(callback_data.item_id),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(lambda c: c.action == "confirm_cancel_bk"))
async def cb_do_cancel(callback: CallbackQuery, callback_data: AdminCallback, bot: Bot) -> None:
    booking = await models.get_booking(callback_data.item_id)
    if not booking:
        await callback.answer("Запись не найдена", show_alert=True)
        return

    cancelled = await models.cancel_booking(callback_data.item_id)
    if not cancelled:
        await callback.answer("Не удалось отменить", show_alert=True)
        return

    if booking.get("reminder_job_id"):
        cancel_reminder(booking["reminder_job_id"])

    await notify_user_booking_cancelled(bot, booking["user_id"], booking)

    await callback.message.edit_text(
        f"✅ Запись {booking['client_name']} отменена. Клиент уведомлён.",
        reply_markup=bookings_admin_keyboard(),
    )
    await callback.answer()
```

- [ ] **Step 2: Commit**

```bash
git add handlers/admin/bookings.py
git commit -m "feat: admin bookings handler"
```

---

## Task 18: Bot entry point

**Files:**
- Create: `bot.py`

- [ ] **Step 1: Create bot.py**

```python
import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from config import settings
from database.db import create_pool, close_pool
from scheduler.reminders import scheduler, restore_reminders

from handlers.start import router as start_router
from handlers.booking import router as booking_router
from handlers.my_booking import router as my_booking_router
from handlers.admin.main import router as admin_main_router
from handlers.admin.services import router as admin_services_router
from handlers.admin.barbers import router as admin_barbers_router
from handlers.admin.schedule import router as admin_schedule_router
from handlers.admin.bookings import router as admin_bookings_router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main() -> None:
    bot = Bot(
        token=settings.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    dp.include_router(start_router)
    dp.include_router(booking_router)
    dp.include_router(my_booking_router)
    dp.include_router(admin_main_router)
    dp.include_router(admin_services_router)
    dp.include_router(admin_barbers_router)
    dp.include_router(admin_schedule_router)
    dp.include_router(admin_bookings_router)

    await create_pool()
    logger.info("Database pool created")

    scheduler.start()
    await restore_reminders()
    logger.info("Scheduler started, reminders restored")

    try:
        logger.info("Bot started")
        await dp.start_polling(bot)
    finally:
        scheduler.shutdown()
        await close_pool()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 2: Commit**

```bash
git add bot.py
git commit -m "feat: bot entry point"
```

---

## Task 19: README

**Files:**
- Create: `README.md`

- [ ] **Step 1: Create README.md**

```markdown
# Barbershop Telegram Bot

Telegram-бот для онлайн-записи в барбершоп/парикмахерскую/салон красоты.

## Быстрый старт

### 1. Клонировать репозиторий
```bash
git clone <repo-url>
cd barbershop_bot
```

### 2. Виртуальное окружение
```bash
python -m venv venv
source venv/bin/activate      # Linux/Mac
venv\Scripts\activate         # Windows
```

### 3. Установить зависимости
```bash
pip install -r requirements.txt
```

### 4. Настроить переменные окружения
```bash
cp .env.example .env
```
Заполните `.env`:
- `BOT_TOKEN` — токен от @BotFather
- `ADMIN_ID` — ваш Telegram user ID
- `CHANNEL_ID` — ID канала (бот должен быть администратором)
- `DATABASE_URL` — строка подключения к PostgreSQL

### 5. Создать базу данных
```bash
createdb barbershop
psql -d barbershop -f migrations/init.sql
```

### 6. Запустить бота
```bash
python bot.py
```

## Команды бота

| Команда | Описание |
|---|---|
| `/start` | Главное меню |
| `/admin` | Админ-панель (только для администратора) |

## Структура проекта

```
bot.py              — точка входа
config.py           — конфигурация
database/           — подключение и CRUD
handlers/           — обработчики сообщений и callback
keyboards/          — inline и reply клавиатуры
scheduler/          — APScheduler напоминания
utils/              — вспомогательные функции
migrations/         — SQL миграции
```
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "docs: add README"
```

---

## Self-Review

**Spec coverage check:**
- ✅ Booking flow: service → barber → date → time → name → phone → confirm
- ✅ "Any barber" branch with time-first flow
- ✅ Barber profile (photo + bio) accessible from barber selection
- ✅ Inline calendar with available dates only
- ✅ 1 active booking per user enforced
- ✅ Slot freed on cancellation (transactional)
- ✅ Admin panel: services, barbers, schedule, bookings, settings
- ✅ Auto-generate slots from work_start/work_end/interval settings
- ✅ Close day functionality
- ✅ View day schedule with booking details
- ✅ Cancel booking from admin with client notification
- ✅ APScheduler reminders 24h before
- ✅ Reminder not scheduled if < 24h to visit
- ✅ Reminders restored from DB on bot restart
- ✅ Notifications to admin on new booking
- ✅ Channel message on new booking
- ✅ HTML formatting throughout
- ✅ FSM states for all flows
- ✅ Timezone: Asia/Bishkek
