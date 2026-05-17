from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from database import models
from keyboards.admin import AdminCallback, services_list_keyboard, back_admin_keyboard

router = Router()


class ServiceStates(StatesGroup):
    add_name = State()


@router.callback_query(AdminCallback.filter(F.action == "services"))
async def cb_services(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    services = await models.get_all_services()
    await callback.message.edit_text(
        "💈 <b>Услуги</b>\n\nНажмите на услугу чтобы включить/выключить:",
        parse_mode="HTML",
        reply_markup=services_list_keyboard(services),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(F.action == "toggle_service"))
async def cb_toggle_service(callback: CallbackQuery, callback_data: AdminCallback) -> None:
    new_status = await models.toggle_service(callback_data.item_id)
    status_text = "активирована ✅" if new_status else "деактивирована ❌"
    services = await models.get_all_services()
    await callback.message.edit_reply_markup(reply_markup=services_list_keyboard(services))
    await callback.answer(f"Услуга {status_text}")


@router.callback_query(AdminCallback.filter(F.action == "add_service"))
async def cb_add_service(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ServiceStates.add_name)
    await callback.message.edit_text(
        "💈 Введите название новой услуги:",
        reply_markup=back_admin_keyboard(),
    )
    await callback.answer()


@router.message(ServiceStates.add_name, F.text)
async def msg_add_service_name(message: Message, state: FSMContext) -> None:
    name = message.text.strip()
    if not name:
        await message.answer("⚠️ Название не может быть пустым.")
        return
    await models.add_service(name)
    await state.clear()
    services = await models.get_all_services()
    await message.answer(
        f"✅ Услуга <b>{name}</b> добавлена!\n\n💈 <b>Услуги:</b>",
        parse_mode="HTML",
        reply_markup=services_list_keyboard(services),
    )
