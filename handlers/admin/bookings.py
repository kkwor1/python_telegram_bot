from datetime import date
from aiogram import Router, F, Bot
from aiogram.types import CallbackQuery
from aiogram.fsm.context import FSMContext
import pytz
from config import settings
from database import models
from database.db import fetchone
from keyboards.admin import (
    AdminCallback, bookings_admin_keyboard, bookings_list_keyboard,
    confirm_cancel_keyboard, back_admin_keyboard, bookings_date_keyboard,
)
from utils.notifications import notify_user_booking_cancelled, format_date
from scheduler.reminders import cancel_reminder

TZ = pytz.timezone(settings.TIMEZONE)
router = Router()


@router.callback_query(AdminCallback.filter(F.action == "bookings"))
async def cb_bookings(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(
        "📋 <b>Записи клиентов</b>",
        parse_mode="HTML",
        reply_markup=bookings_admin_keyboard(),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(F.action == "bookings_date"))
async def cb_bookings_date(callback: CallbackQuery) -> None:
    work_days = await models.get_open_work_days()
    if not work_days:
        await callback.message.edit_text(
            "📅 Нет рабочих дней.", reply_markup=back_admin_keyboard()
        )
        await callback.answer()
        return
    await callback.message.edit_text(
        "📅 Выберите дату:",
        reply_markup=bookings_date_keyboard(work_days),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(F.action == "select_day_bookings"))
async def cb_bookings_show(callback: CallbackQuery, callback_data: AdminCallback) -> None:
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


@router.callback_query(AdminCallback.filter(F.action == "cancel_bk"))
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
        f"📅 {format_date(d)} в {t.strftime('%H:%M')}\n"
        f"✂️ {booking['barber_name']}",
        parse_mode="HTML",
        reply_markup=confirm_cancel_keyboard(callback_data.item_id),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(F.action == "confirm_cancel_bk"))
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
        f"✅ Запись <b>{booking['client_name']}</b> отменена. Клиент уведомлён.",
        parse_mode="HTML",
        reply_markup=bookings_admin_keyboard(),
    )
    await callback.answer()
