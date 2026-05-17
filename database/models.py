from datetime import date, time, datetime, timedelta
import pytz
from config import settings
from database.db import fetchall, fetchone, fetchval, execute, get_pool

TZ = pytz.timezone(settings.TIMEZONE)


# ── Settings ──────────────────────────────────────────────────────────────────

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
    return await fetchval(
        "UPDATE services SET is_active = NOT is_active WHERE id=$1 RETURNING is_active",
        service_id,
    )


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
    return await fetchval("INSERT INTO work_days (date) VALUES ($1) RETURNING id", d)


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

    count = 0
    current = start_dt
    while current < end_dt:
        for barber in barbers:
            result = await execute(
                "INSERT INTO time_slots (work_day_id, barber_id, start_time) "
                "VALUES ($1, $2, $3) ON CONFLICT DO NOTHING",
                work_day_id, barber["id"], current.time(),
            )
            if result == "INSERT 0 1":
                count += 1
        current += timedelta(minutes=slot_interval)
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
    # Use naive local datetime: wd.date + ts.start_time is a PostgreSQL
    # "timestamp without time zone", so we must pass a naive datetime.
    now_naive = datetime.now(TZ).replace(tzinfo=None)
    cutoff = now_naive + timedelta(hours=24)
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
