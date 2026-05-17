from datetime import date, datetime, timedelta
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
import pytz
from config import settings
from database import models
from keyboards.admin import (
    AdminCallback, schedule_keyboard, open_days_keyboard,
    back_admin_keyboard,
)
from keyboards.calendar import build_calendar, CalendarCallback, get_prev_month, get_next_month

TZ = pytz.timezone(settings.TIMEZONE)
router = Router()


class ScheduleStates(StatesGroup):
    adding_day = State()
    updating_hours = State()


@router.callback_query(AdminCallback.filter(F.action == "schedule"))
async def cb_schedule(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(
        "📅 <b>Расписание</b>",
        parse_mode="HTML",
        reply_markup=schedule_keyboard(),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(F.action == "add_day"))
async def cb_add_day(callback: CallbackQuery, state: FSMContext) -> None:
    now = datetime.now(TZ)
    available = [now.date() + timedelta(days=i) for i in range(60)]
    await state.set_state(ScheduleStates.adding_day)
    await callback.message.edit_text(
        "📅 Выберите дату для добавления рабочего дня:",
        reply_markup=build_calendar(now.year, now.month, available),
    )
    await callback.answer()


@router.callback_query(ScheduleStates.adding_day, CalendarCallback.filter())
async def cb_add_day_calendar(callback: CallbackQuery, callback_data: CalendarCallback, state: FSMContext) -> None:
    if callback_data.action == "ignore":
        await callback.answer()
        return

    if callback_data.action in ("prev", "next"):
        y, m = (get_prev_month if callback_data.action == "prev" else get_next_month)(
            callback_data.year, callback_data.month
        )
        now = datetime.now(TZ)
        available = [now.date() + timedelta(days=i) for i in range(60)]
        await callback.message.edit_reply_markup(reply_markup=build_calendar(y, m, available))
        await callback.answer()
        return

    if callback_data.action == "back":
        await state.clear()
        await callback.message.edit_text(
            "📅 <b>Расписание</b>", parse_mode="HTML", reply_markup=schedule_keyboard()
        )
        await callback.answer()
        return

    if callback_data.action == "select":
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


@router.callback_query(AdminCallback.filter(F.action == "close_day"))
async def cb_close_day(callback: CallbackQuery) -> None:
    work_days = await models.get_open_work_days()
    if not work_days:
        await callback.message.edit_text(
            "📅 Нет открытых рабочих дней.", reply_markup=back_admin_keyboard()
        )
        await callback.answer()
        return
    await callback.message.edit_text(
        "🚫 Выберите день для закрытия:",
        reply_markup=open_days_keyboard(work_days, action="select_day_close"),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(F.action == "select_day_close"))
async def cb_select_day_close(callback: CallbackQuery, callback_data: AdminCallback) -> None:
    await models.close_work_day(callback_data.item_id)
    await callback.message.edit_text(
        "✅ День закрыт.",
        reply_markup=schedule_keyboard(),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(F.action == "view_day"))
async def cb_view_day(callback: CallbackQuery) -> None:
    work_days = await models.get_open_work_days()
    if not work_days:
        await callback.message.edit_text(
            "📅 Нет рабочих дней.", reply_markup=back_admin_keyboard()
        )
        await callback.answer()
        return
    await callback.message.edit_text(
        "📅 Выберите день для просмотра:",
        reply_markup=open_days_keyboard(work_days, action="select_day_view"),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(F.action == "select_day_view"))
async def cb_select_day_view(callback: CallbackQuery, callback_data: AdminCallback) -> None:
    from database.db import fetchone
    wd = await fetchone("SELECT date FROM work_days WHERE id=$1", callback_data.item_id)
    if wd:
        await _show_day_slots(callback, wd["date"])
    await callback.answer()


@router.callback_query(AdminCallback.filter(F.action == "settings"))
async def cb_settings(callback: CallbackQuery, state: FSMContext) -> None:
    work_start = await models.get_setting("work_start")
    work_end = await models.get_setting("work_end")
    interval = await models.get_setting("slot_interval")
    await state.set_state(ScheduleStates.updating_hours)
    await callback.message.edit_text(
        f"⚙️ <b>Настройки рабочих часов</b>\n\n"
        f"▶️ Начало: <b>{work_start}</b>\n"
        f"⏹ Конец: <b>{work_end}</b>\n"
        f"⏱ Интервал: <b>{interval} мин</b>\n\n"
        f"Отправьте новые часы в формате: <code>ЧЧ:ММ ЧЧ:ММ</code>\n"
        f"Например: <code>09:00 20:00</code>\n\n"
        f"Или /skip чтобы не менять.",
        parse_mode="HTML",
        reply_markup=back_admin_keyboard(),
    )
    await callback.answer()


@router.message(ScheduleStates.updating_hours, F.text)
async def msg_update_hours(message: Message, state: FSMContext) -> None:
    text = message.text.strip()
    if text == "/skip":
        await state.clear()
        await message.answer(
            "⚙️ <b>Настройки не изменены.</b>",
            parse_mode="HTML",
            reply_markup=schedule_keyboard(),
        )
        return
    parts = text.split()
    if len(parts) != 2:
        await message.answer(
            "⚠️ Формат: <code>ЧЧ:ММ ЧЧ:ММ</code> (например: <code>09:00 20:00</code>)",
            parse_mode="HTML",
        )
        return
    try:
        for p in parts:
            h, m = map(int, p.split(":"))
            if not (0 <= h <= 23 and 0 <= m <= 59):
                raise ValueError
    except (ValueError, AttributeError):
        await message.answer(
            "⚠️ Некорректный формат. Пример: <code>09:00 20:00</code>",
            parse_mode="HTML",
        )
        return

    await models.set_setting("work_start", parts[0])
    await models.set_setting("work_end", parts[1])
    await state.clear()
    await message.answer(
        f"✅ Рабочие часы обновлены: <b>{parts[0]} — {parts[1]}</b>",
        parse_mode="HTML",
        reply_markup=schedule_keyboard(),
    )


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
