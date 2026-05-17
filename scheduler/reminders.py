from datetime import datetime, timedelta
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.date import DateTrigger
import pytz
from config import settings

TZ = pytz.timezone(settings.TIMEZONE)
scheduler = AsyncIOScheduler(timezone=TZ)


async def _send_reminder_job(
    bot_token: str,
    user_id: int,
    service_name: str,
    barber_name: str,
    time_str: str,
) -> None:
    from aiogram import Bot
    from utils.notifications import send_reminder
    bot = Bot(token=bot_token)
    try:
        await send_reminder(bot, user_id, service_name, barber_name, time_str)
    finally:
        await bot.session.close()


def schedule_reminder(
    booking_id: int,
    booking_datetime: datetime,
    user_id: int,
    service_name: str,
    barber_name: str,
    time_str: str,
) -> str | None:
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
    from datetime import date, time as dtime

    bookings = await get_active_bookings_for_reminder()
    restored = 0
    for bk in bookings:
        d: date = bk["date"]
        t: dtime = bk["start_time"]
        booking_datetime = TZ.localize(datetime.combine(d, t))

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
            restored += 1

    import logging
    logging.getLogger(__name__).info(f"Restored {restored} reminder(s) from DB")
