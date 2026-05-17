from datetime import date
from calendar import monthrange
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters.callback_data import CallbackData

MONTHS_RU = [
    "", "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
    "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
]
DAYS_RU = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


class CalendarCallback(CallbackData, prefix="cal"):
    action: str   # select | prev | next | ignore | back
    year: int
    month: int
    day: int


def build_calendar(
    year: int,
    month: int,
    available_dates: list[date],
) -> InlineKeyboardMarkup:
    kb = []

    kb.append([
        InlineKeyboardButton(
            text="◀",
            callback_data=CalendarCallback(action="prev", year=year, month=month, day=0).pack(),
        ),
        InlineKeyboardButton(
            text=f"{MONTHS_RU[month]} {year}",
            callback_data=CalendarCallback(action="ignore", year=year, month=month, day=0).pack(),
        ),
        InlineKeyboardButton(
            text="▶",
            callback_data=CalendarCallback(action="next", year=year, month=month, day=0).pack(),
        ),
    ])

    kb.append([
        InlineKeyboardButton(
            text=d,
            callback_data=CalendarCallback(action="ignore", year=year, month=month, day=0).pack(),
        )
        for d in DAYS_RU
    ])

    first_weekday, days_in_month = monthrange(year, month)
    today = date.today()

    row = [
        InlineKeyboardButton(
            text=" ",
            callback_data=CalendarCallback(action="ignore", year=year, month=month, day=0).pack(),
        )
    ] * first_weekday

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
