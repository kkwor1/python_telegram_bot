from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from database import models
from keyboards.admin import AdminCallback, barbers_list_keyboard, barber_edit_keyboard, back_admin_keyboard

router = Router()


class BarberStates(StatesGroup):
    add_name = State()
    add_photo = State()
    add_bio = State()
    edit_photo = State()
    edit_bio = State()


@router.callback_query(AdminCallback.filter(F.action == "barbers"))
async def cb_barbers(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    barbers = await models.get_all_barbers()
    await callback.message.edit_text(
        "👥 <b>Мастера</b>\n\nНажмите на мастера чтобы включить/выключить:",
        parse_mode="HTML",
        reply_markup=barbers_list_keyboard(barbers),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(F.action == "toggle_barber"))
async def cb_toggle_barber(callback: CallbackQuery, callback_data: AdminCallback) -> None:
    new_status = await models.toggle_barber(callback_data.item_id)
    status_text = "активирован ✅" if new_status else "деактивирован ❌"
    barbers = await models.get_all_barbers()
    await callback.message.edit_reply_markup(reply_markup=barbers_list_keyboard(barbers))
    await callback.answer(f"Мастер {status_text}")


@router.callback_query(AdminCallback.filter(F.action == "add_barber"))
async def cb_add_barber(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(BarberStates.add_name)
    await callback.message.edit_text(
        "👤 Введите имя нового мастера:",
        reply_markup=back_admin_keyboard(),
    )
    await callback.answer()


@router.message(BarberStates.add_name, F.text)
async def msg_add_barber_name(message: Message, state: FSMContext) -> None:
    name = message.text.strip()
    if not name:
        await message.answer("⚠️ Имя не может быть пустым.")
        return
    barber_id = await models.add_barber(name)
    await state.update_data(barber_id=barber_id, barber_name=name)
    await state.set_state(BarberStates.add_photo)
    await message.answer(
        f"✅ Мастер <b>{name}</b> создан!\n\n"
        f"🖼 Отправьте фото мастера или напишите /skip для пропуска:",
        parse_mode="HTML",
    )


@router.message(BarberStates.add_photo, F.photo)
async def msg_add_barber_photo(message: Message, state: FSMContext) -> None:
    file_id = message.photo[-1].file_id
    data = await state.get_data()
    await models.update_barber_photo(data["barber_id"], file_id)
    await state.set_state(BarberStates.add_bio)
    await message.answer("📝 Введите описание мастера или напишите /skip для пропуска:")


@router.message(BarberStates.add_photo, F.text)
async def msg_skip_barber_photo(message: Message, state: FSMContext) -> None:
    if message.text and message.text.strip() == "/skip":
        await state.set_state(BarberStates.add_bio)
        await message.answer("📝 Введите описание мастера или напишите /skip для пропуска:")


@router.message(BarberStates.add_bio, F.text)
async def msg_add_barber_bio(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    if message.text and message.text.strip() != "/skip":
        await models.update_barber_bio(data["barber_id"], message.text.strip())
    await state.clear()
    barbers = await models.get_all_barbers()
    await message.answer(
        f"✅ Мастер <b>{data['barber_name']}</b> полностью добавлен!\n\n👥 <b>Мастера:</b>",
        parse_mode="HTML",
        reply_markup=barbers_list_keyboard(barbers),
    )


@router.callback_query(AdminCallback.filter(F.action == "edit_barber"))
async def cb_edit_barber(callback: CallbackQuery, callback_data: AdminCallback) -> None:
    barber = await models.get_barber(callback_data.item_id)
    if not barber:
        await callback.answer("Мастер не найден", show_alert=True)
        return
    await callback.message.edit_text(
        f"✏️ Редактирование мастера <b>{barber['name']}</b>:",
        parse_mode="HTML",
        reply_markup=barber_edit_keyboard(callback_data.item_id),
    )
    await callback.answer()


@router.callback_query(AdminCallback.filter(F.action == "edit_photo"))
async def cb_edit_photo(callback: CallbackQuery, callback_data: AdminCallback, state: FSMContext) -> None:
    await state.set_state(BarberStates.edit_photo)
    await state.update_data(barber_id=callback_data.item_id)
    await callback.message.edit_text("🖼 Отправьте новое фото мастера:")
    await callback.answer()


@router.message(BarberStates.edit_photo, F.photo)
async def msg_edit_photo(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    await models.update_barber_photo(data["barber_id"], message.photo[-1].file_id)
    await state.clear()
    barber = await models.get_barber(data["barber_id"])
    await message.answer(
        f"✅ Фото мастера <b>{barber['name']}</b> обновлено!",
        parse_mode="HTML",
        reply_markup=barber_edit_keyboard(data["barber_id"]),
    )


@router.callback_query(AdminCallback.filter(F.action == "edit_bio"))
async def cb_edit_bio(callback: CallbackQuery, callback_data: AdminCallback, state: FSMContext) -> None:
    await state.set_state(BarberStates.edit_bio)
    await state.update_data(barber_id=callback_data.item_id)
    await callback.message.edit_text("📝 Введите новое описание мастера:")
    await callback.answer()


@router.message(BarberStates.edit_bio, F.text)
async def msg_edit_bio(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    await models.update_barber_bio(data["barber_id"], message.text.strip())
    await state.clear()
    barber = await models.get_barber(data["barber_id"])
    await message.answer(
        f"✅ Описание мастера <b>{barber['name']}</b> обновлено!",
        parse_mode="HTML",
        reply_markup=barber_edit_keyboard(data["barber_id"]),
    )
