from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from config import settings
from keyboards.admin import admin_main_keyboard, AdminCallback

router = Router()


def is_admin(user_id: int) -> bool:
    return user_id == settings.ADMIN_ID


@router.message(Command("admin"))
async def cmd_admin(message: Message) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("❌ Доступ запрещён.")
        return
    await message.answer(
        "⚙️ <b>Админ-панель</b>",
        parse_mode="HTML",
        reply_markup=admin_main_keyboard(),
    )


@router.callback_query(lambda c: c.data == "admin_panel")
async def cb_admin_panel(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("❌ Доступ запрещён", show_alert=True)
        return
    await callback.message.edit_text(
        "⚙️ <b>Админ-панель</b>",
        parse_mode="HTML",
        reply_markup=admin_main_keyboard(),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(F.action == "back_admin"))
async def cb_back_admin(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(
        "⚙️ <b>Админ-панель</b>",
        parse_mode="HTML",
        reply_markup=admin_main_keyboard(),
    )
    await callback.answer()
