from aiogram import Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from keyboards.main_menu import get_main_menu

router = Router()

_WELCOME = "👋 Привет! Я бот для обработки медиафайлов.\nВыберите действие:"
_MENU    = "👋 Главное меню. Выберите действие:"


@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(_WELCOME, reply_markup=get_main_menu())


@router.message(Command("menu"))
async def cmd_menu(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(_MENU, reply_markup=get_main_menu())


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "ℹ️ Команды:\n"
        "/start — главное меню\n"
        "/menu — главное меню\n"
        "/cancel — отменить текущую операцию\n"
        "/help — эта справка\n\n"
        "Используйте кнопки меню для навигации."
    )


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("❌ Операция отменена.", reply_markup=get_main_menu())


@router.callback_query(lambda c: c.data == "main_menu")
async def cb_main_menu(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    try:
        # Работает для текстовых сообщений (меню навигации, "ожидаю файл" и т.д.)
        await callback.message.edit_text(_MENU, reply_markup=get_main_menu())
    except TelegramBadRequest:
        # Кнопка на медиа-сообщении (фото/видео/голосовое) — edit_text невозможен,
        # отправляем новое сообщение с меню
        await callback.message.answer(_MENU, reply_markup=get_main_menu())
    await callback.answer()
