from aiogram import Bot
from config import settings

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
    from keyboards.booking import my_booking_keyboard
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
