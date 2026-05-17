from datetime import date, time, datetime, timedelta
from aiogram import Router, F, Bot
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, ReplyKeyboardRemove
import pytz

from config import settings
from database import models
from keyboards.booking import (
    ServiceCallback, BarberCallback, BarberProfileCallback, TimeSlotCallback,
    services_keyboard, barbers_keyboard, barbers_any_keyboard,
    time_slots_keyboard, time_slots_any_keyboard,
    phone_keyboard, main_menu_keyboard,
)
from keyboards.calendar import build_calendar, CalendarCallback, get_prev_month, get_next_month
from utils.notifications import (
    notify_admin_new_booking, notify_channel_new_booking, notify_user_booking_confirmed,
)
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
            f"⚠️ У вас уже есть активная запись:\n\n"
            f"📅 <b>{d.strftime('%d.%m.%Y')}</b> в <b>{t.strftime('%H:%M')}</b>\n"
            f"✂️ Мастер: {existing['barber_name']}\n\n"
            f"Чтобы записаться снова, сначала отмените текущую запись.",
            parse_mode="HTML",
            reply_markup=main_menu_keyboard(callback.from_user.id == settings.ADMIN_ID),
        )
        await callback.answer()
        return

    services = await models.get_active_services()
    if not services:
        await callback.message.edit_text(
            "❌ Услуги пока не добавлены. Попробуйте позже.",
            reply_markup=main_menu_keyboard(callback.from_user.id == settings.ADMIN_ID),
        )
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

@router.callback_query(BookingStates.choose_service, ServiceCallback.filter())
async def cb_choose_service(callback: CallbackQuery, callback_data: ServiceCallback, state: FSMContext) -> None:
    service = await models.get_service(callback_data.service_id)
    if not service:
        await callback.answer("Услуга не найдена", show_alert=True)
        return

    await state.update_data(service_id=callback_data.service_id, service_name=service["name"])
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

@router.callback_query(BarberProfileCallback.filter())
async def cb_barber_profile(callback: CallbackQuery, callback_data: BarberProfileCallback) -> None:
    barber = await models.get_barber(callback_data.barber_id)
    if not barber:
        await callback.answer("Мастер не найден", show_alert=True)
        return

    caption = f"<b>{barber['name']}</b>"
    if barber["bio"]:
        caption += f"\n\n{barber['bio']}"

    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    back_kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🔙 К выбору мастера", callback_data="back_to_barbers")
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
    barbers = await models.get_active_barbers()
    await state.set_state(BookingStates.choose_barber)
    await callback.message.answer(
        "✂️ <b>Выберите мастера:</b>",
        parse_mode="HTML",
        reply_markup=barbers_keyboard(barbers),
    )
    await callback.answer()


# ── Any barber flow ────────────────────────────────────────────────────────────

@router.callback_query(BookingStates.choose_barber, lambda c: c.data == "any_barber")
async def cb_any_barber(callback: CallbackQuery, state: FSMContext) -> None:
    available_dates = await models.get_available_dates_any_barber()
    if not available_dates:
        await callback.message.edit_text(
            "❌ Нет доступных дат для записи.",
            reply_markup=main_menu_keyboard(callback.from_user.id == settings.ADMIN_ID),
        )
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
async def cb_calendar_any(callback: CallbackQuery, callback_data: CalendarCallback, state: FSMContext) -> None:
    if callback_data.action == "ignore":
        await callback.answer()
        return

    if callback_data.action in ("prev", "next"):
        y, m = (get_prev_month if callback_data.action == "prev" else get_next_month)(
            callback_data.year, callback_data.month
        )
        available_dates = await models.get_available_dates_any_barber()
        await callback.message.edit_reply_markup(reply_markup=build_calendar(y, m, available_dates))
        await callback.answer()
        return

    if callback_data.action == "back":
        barbers = await models.get_active_barbers()
        await state.set_state(BookingStates.choose_barber)
        await callback.message.edit_text(
            "✂️ <b>Выберите мастера:</b>",
            parse_mode="HTML",
            reply_markup=barbers_keyboard(barbers),
        )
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


@router.callback_query(BookingStates.choose_time_any, TimeSlotCallback.filter())
async def cb_choose_time_any(callback: CallbackQuery, callback_data: TimeSlotCallback, state: FSMContext) -> None:
    chosen_time = time(callback_data.hour, callback_data.minute)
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


@router.callback_query(BookingStates.choose_barber_any, BarberCallback.filter())
async def cb_choose_barber_any(callback: CallbackQuery, callback_data: BarberCallback, state: FSMContext) -> None:
    barber = await models.get_barber(callback_data.barber_id)
    state_data = await state.get_data()
    chosen_date = date.fromisoformat(state_data["chosen_date"])
    chosen_time = time(*map(int, state_data["chosen_time"].split(":")))

    slot = await models.get_slot_by_barber_date_time(callback_data.barber_id, chosen_date, chosen_time)
    if not slot or slot["is_booked"]:
        await callback.answer("Этот слот уже занят", show_alert=True)
        return

    await state.update_data(
        barber_id=callback_data.barber_id,
        barber_name=barber["name"],
        slot_id=slot["id"],
    )
    await state.set_state(BookingStates.enter_name)
    await callback.message.edit_text("👤 <b>Введите ваше имя:</b>", parse_mode="HTML")
    await callback.answer()


# ── Specific barber flow ───────────────────────────────────────────────────────

@router.callback_query(BookingStates.choose_barber, BarberCallback.filter())
async def cb_choose_barber(callback: CallbackQuery, callback_data: BarberCallback, state: FSMContext) -> None:
    barber = await models.get_barber(callback_data.barber_id)
    await state.update_data(barber_id=callback_data.barber_id, barber_name=barber["name"])

    available_dates = await models.get_available_dates_for_barber(callback_data.barber_id)
    if not available_dates:
        await callback.message.edit_text(
            f"😔 У мастера <b>{barber['name']}</b> нет доступных дат.\n"
            f"Пожалуйста, выберите другого мастера.",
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
async def cb_calendar(callback: CallbackQuery, callback_data: CalendarCallback, state: FSMContext) -> None:
    state_data = await state.get_data()
    barber_id = state_data["barber_id"]

    if callback_data.action == "ignore":
        await callback.answer()
        return

    if callback_data.action in ("prev", "next"):
        y, m = (get_prev_month if callback_data.action == "prev" else get_next_month)(
            callback_data.year, callback_data.month
        )
        available_dates = await models.get_available_dates_for_barber(barber_id)
        await callback.message.edit_reply_markup(reply_markup=build_calendar(y, m, available_dates))
        await callback.answer()
        return

    if callback_data.action == "back":
        barbers = await models.get_active_barbers()
        await state.set_state(BookingStates.choose_barber)
        await callback.message.edit_text(
            "✂️ <b>Выберите мастера:</b>",
            parse_mode="HTML",
            reply_markup=barbers_keyboard(barbers),
        )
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


@router.callback_query(BookingStates.choose_time, TimeSlotCallback.filter())
async def cb_choose_time(callback: CallbackQuery, callback_data: TimeSlotCallback, state: FSMContext) -> None:
    slot = await models.get_slot(callback_data.slot_id)
    if not slot or slot["is_booked"]:
        await callback.answer("Этот слот уже занят", show_alert=True)
        return

    t = time(callback_data.hour, callback_data.minute)
    await state.update_data(slot_id=callback_data.slot_id, chosen_time=t.strftime("%H:%M"))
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
    await _process_phone(message, state, message.contact.phone_number)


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

    summary = (
        f"📋 <b>Проверьте данные записи:</b>\n\n"
        f"💈 Услуга: <b>{data['service_name']}</b>\n"
        f"✂️ Мастер: <b>{data['barber_name']}</b>\n"
        f"📅 Дата: <b>{chosen_date.strftime('%d.%m.%Y')}</b>\n"
        f"🕐 Время: <b>{data['chosen_time']}</b>\n"
        f"👤 Имя: <b>{data['client_name']}</b>\n"
        f"📞 Телефон: <b>{phone}</b>"
    )
    await state.set_state(BookingStates.confirm)

    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Подтвердить", callback_data="booking_confirm"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_booking"),
    ]])
    await message.answer(summary, parse_mode="HTML", reply_markup=ReplyKeyboardRemove())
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
            "❌ К сожалению, этот слот уже был занят. Пожалуйста, выберите другое время.",
            reply_markup=main_menu_keyboard(callback.from_user.id == settings.ADMIN_ID),
        )
        await callback.answer()
        return

    booking = await models.get_booking(booking_id)
    d = booking["date"]
    t = booking["start_time"]
    booking_datetime = TZ.localize(datetime.combine(d, t))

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
