from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message, CallbackQuery
from config import settings
from database.models import upsert_user
from keyboards.booking import main_menu_keyboard

router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await upsert_user(
        telegram_id=message.from_user.id,
        username=message.from_user.username,
        full_name=message.from_user.full_name,
    )
    is_admin = message.from_user.id == settings.ADMIN_ID
    await message.answer(
        "👋 <b>Добро пожаловать!</b>\n\n"
        "Вы можете записаться к нашему мастеру или посмотреть свою запись.",
        parse_mode="HTML",
        reply_markup=main_menu_keyboard(is_admin=is_admin),
    )


@router.callback_query(lambda c: c.data == "main_menu")
async def cb_main_menu(callback: CallbackQuery) -> None:
    is_admin = callback.from_user.id == settings.ADMIN_ID
    await callback.message.edit_text(
        "👋 <b>Главное меню</b>",
        parse_mode="HTML",
        reply_markup=main_menu_keyboard(is_admin=is_admin),
    )
    await callback.answer()
