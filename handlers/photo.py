import asyncio
from typing import Any

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InputMediaPhoto,
    Message,
)

from config import get_user_temp_dir
from database import get_user_settings, save_user_settings
from keyboards.common import back_kb, menu_kb
from keyboards.photo_menu import get_photo_menu
from keyboards.settings import get_settings_keyboard
from services.photo_effects import uniqualize_photo
from states.states import PhotoStates

router = Router()

_mg_buffer: dict[str, dict[str, Any]] = {}
_mg_tasks:  dict[str, asyncio.Task]   = {}


# ─── navigation ──────────────────────────────────────────────────────────────

@router.callback_query(F.data == "photo_menu")
async def cb_photo_menu(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(
        "🖼 Уникализатор фото\nВыберите режим:",
        reply_markup=get_photo_menu(),
    )
    await callback.answer()


@router.callback_query(F.data == "single_photo")
async def cb_single_photo(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(PhotoStates.waiting_single_photo)
    await callback.message.edit_text(
        "📷 Отправьте одно фото для уникализации.\n"
        "Применяются ваши глобальные настройки эффектов.",
        reply_markup=back_kb("photo_menu"),
    )
    await callback.answer()


@router.callback_query(F.data == "album_photo")
async def cb_album_photo(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(PhotoStates.waiting_album)
    await callback.message.edit_text(
        "🗂 Отправьте до 30 фото одним альбомом.\n"
        "Бот обработает все фото и вернёт пачкой.",
        reply_markup=back_kb("photo_menu"),
    )
    await callback.answer()


@router.callback_query(F.data == "photo_settings")
async def cb_photo_settings(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    settings = await get_user_settings(callback.from_user.id)
    await callback.message.edit_text(
        "⚙️ Глобальные настройки эффектов",
        reply_markup=get_settings_keyboard(settings),
    )
    await callback.answer()


# ─── settings toggles ────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("toggle_"))
async def cb_toggle_effect(callback: CallbackQuery) -> None:
    key = callback.data[7:]
    settings = await get_user_settings(callback.from_user.id)
    settings[key] = not settings.get(key, False)
    await save_user_settings(callback.from_user.id, settings)
    await callback.message.edit_reply_markup(reply_markup=get_settings_keyboard(settings))
    await callback.answer()


@router.callback_query(F.data.startswith("fmt_"))
async def cb_set_format(callback: CallbackQuery) -> None:
    fmt = callback.data[4:]
    settings = await get_user_settings(callback.from_user.id)
    settings["format"] = fmt
    await save_user_settings(callback.from_user.id, settings)
    await callback.message.edit_reply_markup(reply_markup=get_settings_keyboard(settings))
    await callback.answer(f"Формат: {fmt}")


@router.callback_query(F.data.startswith("copies_"))
async def cb_set_copies(callback: CallbackQuery) -> None:
    copies = int(callback.data[7:])
    settings = await get_user_settings(callback.from_user.id)
    settings["copies"] = copies
    await save_user_settings(callback.from_user.id, settings)
    await callback.message.edit_reply_markup(reply_markup=get_settings_keyboard(settings))
    await callback.answer(f"Копий: {copies}")


@router.callback_query(F.data == "do_uniqualize")
async def cb_do_uniqualize(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(PhotoStates.waiting_single_photo)
    await callback.message.edit_text(
        "📷 Отправьте фото — применю сохранённые настройки.",
        reply_markup=back_kb("photo_settings"),
    )
    await callback.answer()


# ─── single photo ─────────────────────────────────────────────────────────────

@router.message(PhotoStates.waiting_single_photo, F.photo)
async def handle_single_photo(message: Message, state: FSMContext) -> None:
    if message.media_group_id:
        await _buffer_media_group(message)
        return

    status = await message.answer("⏳ Обрабатываю фото...")
    try:
        settings = await get_user_settings(message.from_user.id)
        raw = await _download_photo(message)
        results = await asyncio.to_thread(uniqualize_photo, raw, settings)
        await status.delete()
        await _send_photo_results(message, results, settings.get("format", "JPEG"))
    except Exception as exc:
        await status.edit_text(f"❌ Ошибка: {exc}")


@router.message(PhotoStates.waiting_single_photo)
async def handle_wrong_single(message: Message) -> None:
    if not message.photo:
        await message.answer("📷 Ожидаю фото. /cancel — отмена.")


# ─── album ────────────────────────────────────────────────────────────────────

@router.message(PhotoStates.waiting_album, F.photo)
async def handle_album_photo(message: Message) -> None:
    await _buffer_media_group(message)


@router.message(PhotoStates.waiting_album)
async def handle_wrong_album(message: Message) -> None:
    if not message.photo:
        await message.answer("🗂 Ожидаю фотографии (альбом). /cancel — отмена.")


async def _buffer_media_group(message: Message) -> None:
    gid = message.media_group_id or f"single_{message.message_id}"
    if gid not in _mg_buffer:
        _mg_buffer[gid] = {
            "messages": [],
            "user_id":  message.from_user.id,
            "chat_id":  message.chat.id,
            "bot":      message.bot,
        }
    _mg_buffer[gid]["messages"].append(message)

    if gid in _mg_tasks:
        _mg_tasks[gid].cancel()

    async def _delayed() -> None:
        await asyncio.sleep(1.0)
        await _process_media_group(gid)

    _mg_tasks[gid] = asyncio.create_task(_delayed())


async def _process_media_group(gid: str) -> None:
    data = _mg_buffer.pop(gid, None)
    _mg_tasks.pop(gid, None)
    if not data:
        return

    bot      = data["bot"]
    chat_id  = data["chat_id"]
    user_id  = data["user_id"]
    messages = data["messages"][:30]

    status = await bot.send_message(chat_id, f"⏳ Обрабатываю {len(messages)} фото...")
    try:
        settings = await get_user_settings(user_id)
        fmt = settings.get("format", "JPEG")
        ext = "jpg" if fmt == "JPEG" else "png"
        all_results: list[bytes] = []

        for msg in messages:
            raw = await _download_photo_from_msg(bot, msg)
            results = await asyncio.to_thread(uniqualize_photo, raw, settings)
            all_results.extend(results)

        await bot.delete_message(chat_id, status.message_id)

        for chunk_start in range(0, len(all_results), 10):
            chunk = all_results[chunk_start : chunk_start + 10]
            media = [
                InputMediaPhoto(
                    media=BufferedInputFile(d, filename=f"photo_{chunk_start+i+1}.{ext}"),
                    caption="✅ Готово!" if chunk_start == 0 and i == 0 else None,
                )
                for i, d in enumerate(chunk)
            ]
            await bot.send_media_group(chat_id, media)

        # Menu button after album — separate message since media_group has no reply_markup
        await bot.send_message(chat_id, "Что дальше?", reply_markup=menu_kb())

    except Exception as exc:
        await bot.edit_message_text(f"❌ Ошибка: {exc}", chat_id, status.message_id)


# ─── helpers ─────────────────────────────────────────────────────────────────

async def _download_photo(message: Message) -> bytes:
    photo = message.photo[-1]
    file  = await message.bot.get_file(photo.file_id)
    buf   = await message.bot.download_file(file.file_path)
    return buf.read()


async def _download_photo_from_msg(bot: Any, message: Message) -> bytes:
    photo = message.photo[-1]
    file  = await bot.get_file(photo.file_id)
    buf   = await bot.download_file(file.file_path)
    return buf.read()


async def _send_photo_results(message: Message, results: list[bytes], fmt: str) -> None:
    ext = "jpg" if fmt == "JPEG" else "png"
    if len(results) == 1:
        # Single photo: menu button sits on the caption
        await message.answer_photo(
            BufferedInputFile(results[0], filename=f"unique.{ext}"),
            caption="✅ Готово!",
            reply_markup=menu_kb(),
        )
        return
    # Multiple copies: media_group + separate menu message
    media = [
        InputMediaPhoto(
            media=BufferedInputFile(d, filename=f"unique_{i+1}.{ext}"),
            caption="✅ Готово!" if i == 0 else None,
        )
        for i, d in enumerate(results)
    ]
    await message.answer_media_group(media)
    await message.answer("Что дальше?", reply_markup=menu_kb())
