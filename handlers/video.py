import os

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import get_user_temp_dir
from keyboards.common import back_kb, menu_kb
from services.video_processing import convert_to_video_note, uniqualize_video
from states.states import VideoNoteStates, VideoStates

router = Router()

_2GB = 2 * 1024 ** 3

_QUALITY_KB = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="⚡️ 480p — самая высокая скорость", callback_data="vq_480p")],
        [InlineKeyboardButton(text="🟢 720p — оптимально (рекомендуем)", callback_data="vq_720p")],
        [InlineKeyboardButton(text="🔵 1080p — высокое качество",         callback_data="vq_1080p")],
        [InlineKeyboardButton(text="💎 Оригинал — без понижения",          callback_data="vq_original")],
        [InlineKeyboardButton(text="⬅️ Назад",                             callback_data="main_menu")],
    ]
)

_QUALITY_LABELS = {
    "480p": "480p", "720p": "720p", "1080p": "1080p", "original": "Оригинал"
}


# ─── video uniqualization ─────────────────────────────────────────────────────

@router.callback_query(F.data == "video_menu")
async def cb_video_menu(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(VideoStates.selecting_quality)
    await callback.message.edit_text(
        "🎬 Уникализация видео\n\n"
        "ℹ️ Качество — это верхний предел: если ваше видео ниже выбранного, "
        "бот НЕ увеличивает его, а уникализирует в исходном качестве. "
        "Чем выше разрешение — тем дольше обработка.\n\n"
        "Выберите качество вывода:",
        reply_markup=_QUALITY_KB,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("vq_"))
async def cb_select_quality(callback: CallbackQuery, state: FSMContext) -> None:
    quality = callback.data[3:]
    await state.update_data(quality=quality)
    await state.set_state(VideoStates.waiting_video)
    await callback.message.edit_text(
        f"📹 Качество: {_QUALITY_LABELS.get(quality, quality)}\n"
        "Отправьте видео для уникализации.",
        reply_markup=back_kb("video_menu"),
    )
    await callback.answer()


@router.message(VideoStates.waiting_video, F.video)
async def handle_video_uniqualize(message: Message, state: FSMContext) -> None:
    if message.video.file_size and message.video.file_size > _2GB:
        await message.answer("❌ Файл слишком большой (>2 ГБ).")
        return

    data    = await state.get_data()
    quality = data.get("quality", "720p")
    tmp     = get_user_temp_dir(message.from_user.id)
    inp     = str(tmp / "uniq_in.mp4")
    out     = str(tmp / "uniq_out.mp4")

    status = await message.answer("⏳ Скачиваю видео...")
    try:
        file = await message.bot.get_file(message.video.file_id)
        await message.bot.download_file(file.file_path, destination=inp)
        await status.edit_text("⏳ Уникализирую видео...")
        ok = await uniqualize_video(inp, out, quality)
        if ok and os.path.exists(out):
            await status.delete()
            await message.answer_video(
                FSInputFile(out),
                caption="✅ Готово!",
                reply_markup=menu_kb(),
            )
        else:
            await status.edit_text("❌ Ошибка обработки видео.")
    except Exception as exc:
        await status.edit_text(f"❌ Ошибка: {exc}")
    finally:
        for p in (inp, out):
            if os.path.exists(p):
                os.remove(p)


@router.message(VideoStates.waiting_video)
async def handle_wrong_for_video(message: Message) -> None:
    if not message.video:
        await message.answer("📹 Ожидаю видеофайл. /cancel — отмена.")


# ─── video note ───────────────────────────────────────────────────────────────

@router.callback_query(F.data == "video_note")
async def cb_video_note(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(VideoNoteStates.waiting_video)
    await callback.message.edit_text(
        "🔄 Видео в кружок\n\n"
        "Отправьте видео. Бот обрежет его до квадрата и сделает кружок (до 60 сек).",
        reply_markup=back_kb("main_menu"),
    )
    await callback.answer()


@router.message(VideoNoteStates.waiting_video, F.video)
async def handle_video_note(message: Message, state: FSMContext) -> None:
    tmp    = get_user_temp_dir(message.from_user.id)
    inp    = str(tmp / "note_in.mp4")
    out    = str(tmp / "note_out.mp4")
    status = await message.answer("⏳ Конвертирую в кружок...")
    try:
        file = await message.bot.get_file(message.video.file_id)
        await message.bot.download_file(file.file_path, destination=inp)
        ok = await convert_to_video_note(inp, out)
        if ok and os.path.exists(out):
            await status.delete()
            await message.answer_video_note(FSInputFile(out))
            # video_note не поддерживает reply_markup — отдельное сообщение
            await message.answer("Что дальше?", reply_markup=menu_kb())
        else:
            await status.edit_text("❌ Ошибка конвертации.")
    except Exception as exc:
        await status.edit_text(f"❌ Ошибка: {exc}")
    finally:
        for p in (inp, out):
            if os.path.exists(p):
                os.remove(p)


@router.message(VideoNoteStates.waiting_video)
async def handle_wrong_for_note(message: Message) -> None:
    if not message.video:
        await message.answer("📹 Ожидаю видеофайл для кружка. /cancel — отмена.")
