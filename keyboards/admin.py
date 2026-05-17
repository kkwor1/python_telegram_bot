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
    kb.append([InlineKeyboardButton(
        text="➕ Добавить услугу",
        callback_data=AdminCallback(action="add_service").pack(),
    )])
    kb.append([InlineKeyboardButton(
        text="🔙 Назад",
        callback_data=AdminCallback(action="back_admin").pack(),
    )])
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
    kb.append([InlineKeyboardButton(
        text="➕ Добавить мастера",
        callback_data=AdminCallback(action="add_barber").pack(),
    )])
    kb.append([InlineKeyboardButton(
        text="🔙 Назад",
        callback_data=AdminCallback(action="back_admin").pack(),
    )])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def barber_edit_keyboard(barber_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🖼 Изменить фото",
            callback_data=AdminCallback(action="edit_photo", item_id=barber_id).pack(),
        )],
        [InlineKeyboardButton(
            text="📝 Изменить описание",
            callback_data=AdminCallback(action="edit_bio", item_id=barber_id).pack(),
        )],
        [InlineKeyboardButton(
            text="🔙 К списку мастеров",
            callback_data=AdminCallback(action="barbers").pack(),
        )],
    ])


def schedule_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="➕ Добавить рабочий день",
            callback_data=AdminCallback(action="add_day").pack(),
        )],
        [InlineKeyboardButton(
            text="🚫 Закрыть день",
            callback_data=AdminCallback(action="close_day").pack(),
        )],
        [InlineKeyboardButton(
            text="👀 Просмотр дня",
            callback_data=AdminCallback(action="view_day").pack(),
        )],
        [InlineKeyboardButton(
            text="🔙 Назад",
            callback_data=AdminCallback(action="back_admin").pack(),
        )],
    ])


def open_days_keyboard(work_days: list, action: str = "select_day_close") -> InlineKeyboardMarkup:
    kb = []
    for wd in work_days:
        kb.append([InlineKeyboardButton(
            text=str(wd["date"]),
            callback_data=AdminCallback(action=action, item_id=wd["id"]).pack(),
        )])
    kb.append([InlineKeyboardButton(
        text="🔙 Назад",
        callback_data=AdminCallback(action="schedule").pack(),
    )])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def bookings_date_keyboard(work_days: list) -> InlineKeyboardMarkup:
    kb = []
    for wd in work_days:
        kb.append([InlineKeyboardButton(
            text=str(wd["date"]),
            callback_data=AdminCallback(action="select_day_bookings", item_id=wd["id"]).pack(),
        )])
    kb.append([InlineKeyboardButton(
        text="🔙 Назад",
        callback_data=AdminCallback(action="bookings").pack(),
    )])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def bookings_admin_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="📋 Записи на дату",
            callback_data=AdminCallback(action="bookings_date").pack(),
        )],
        [InlineKeyboardButton(
            text="🔙 Назад",
            callback_data=AdminCallback(action="back_admin").pack(),
        )],
    ])


def bookings_list_keyboard(bookings: list) -> InlineKeyboardMarkup:
    kb = []
    for bk in bookings:
        t = bk["start_time"]
        kb.append([InlineKeyboardButton(
            text=f"❌ {t.strftime('%H:%M')} — {bk['client_name']}",
            callback_data=AdminCallback(action="cancel_bk", item_id=bk["id"]).pack(),
        )])
    kb.append([InlineKeyboardButton(
        text="🔙 Назад",
        callback_data=AdminCallback(action="bookings").pack(),
    )])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def back_admin_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🔙 В админ-панель",
            callback_data=AdminCallback(action="back_admin").pack(),
        )]
    ])


def confirm_cancel_keyboard(booking_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="✅ Да, отменить",
                callback_data=AdminCallback(action="confirm_cancel_bk", item_id=booking_id).pack(),
            ),
            InlineKeyboardButton(
                text="🔙 Нет",
                callback_data=AdminCallback(action="bookings").pack(),
            ),
        ]
    ])
