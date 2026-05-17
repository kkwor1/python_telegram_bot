from aiogram import Router, Bot, F
from aiogram.types import CallbackQuery
from config import settings
from database import models
from keyboards.booking import BookingActionCallback, main_menu_keyboard, my_booking_keyboard
from utils.notifications import notify_user_booking_cancelled, format_date, format_weekday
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


@router.callback_query(BookingActionCallback.filter(F.action == "cancel"))
async def cb_cancel_my_booking(callback: CallbackQuery, callback_data: BookingActionCallback, bot: Bot) -> None:
    if callback_data.booking_id == 0:
        await callback.answer()
        return

    booking = await models.get_booking(callback_data.booking_id)
    if not booking or booking["user_id"] != callback.from_user.id:
        await callback.answer("Запись не найдена", show_alert=True)
        return

    cancelled = await models.cancel_booking(callback_data.booking_id)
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
