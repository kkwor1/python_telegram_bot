from datetime import time
from aiogram.types import (
    InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove,
)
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
    action: str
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
        kb.append([
            InlineKeyboardButton(
                text=b["name"],
                callback_data=BarberCallback(barber_id=b["id"]).pack(),
            ),
            InlineKeyboardButton(
                text="👁 Профиль",
                callback_data=BarberProfileCallback(barber_id=b["id"]).pack(),
            ),
        ])
    kb.append([InlineKeyboardButton(text="🎲 Любой мастер", callback_data="any_barber")])
    kb.append([InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_booking")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def barbers_any_keyboard(barbers: list) -> InlineKeyboardMarkup:
    kb = []
    for b in barbers:
        kb.append([
            InlineKeyboardButton(
                text=b["name"],
                callback_data=BarberCallback(barber_id=b["id"]).pack(),
            ),
            InlineKeyboardButton(
                text="👁 Профиль",
                callback_data=BarberProfileCallback(barber_id=b["id"]).pack(),
            ),
        ])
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


def my_booking_keyboard(booking_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="❌ Отменить запись",
            callback_data=BookingActionCallback(action="cancel", booking_id=booking_id).pack(),
        )],
        [InlineKeyboardButton(text="🔙 Главное меню", callback_data="main_menu")],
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
