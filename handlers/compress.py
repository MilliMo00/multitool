import asyncio
import io
import os

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from PIL import Image

from config import get_user_temp_dir
from keyboards.common import back_kb, menu_kb
from services.video_processing import compress_video, get_video_duration
from states.states import CompressStates

router = Router()

_COMPRESS_KB = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="🟢 Слабое — почти без потери качества",  callback_data="cmp_weak")],
        [InlineKeyboardButton(text="🟡 Среднее — баланс качества и размера",  callback_data="cmp_medium")],
        [InlineKeyboardButton(text="🔴 Сильное — максимально уменьшить",      callback_data="cmp_strong")],
        [InlineKeyboardButton(text="📦 До 20 МБ — точно уложить в 20 МБ",    callback_data="cmp_20mb")],
        [InlineKeyboardButton(text="⬅️ Назад",                                callback_data="main_menu")],
    ]
)

_LEVEL_LABELS = {
    "weak": "🟢 Слабое", "medium": "🟡 Среднее",
    "strong": "🔴 Сильное", "20mb": "📦 До 20 МБ",
}
_PHOTO_QUALITY = {"weak": 85, "medium": 70, "strong": 50}


@router.callback_query(F.data == "compress_menu")
async def cb_compress_menu(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(CompressStates.selecting_level)
    await callback.message.edit_text(
        "📦 Сжатие файлов\nВыберите уровень сжатия:",
        reply_markup=_COMPRESS_KB,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cmp_"))
async def cb_select_level(callback: CallbackQuery, state: FSMContext) -> None:
    level = callback.data[4:]
    await state.update_data(level=level)
    await state.set_state(CompressStates.waiting_file)
    await callback.message.edit_text(
        f"Уровень: {_LEVEL_LABELS.get(level, level)}\n"
        "Отправьте видео или фото для сжатия.",
        reply_markup=back_kb("compress_menu"),
    )
    await callback.answer()


@router.message(CompressStates.waiting_file, F.video)
async def compress_video_handler(message: Message, state: FSMContext) -> None:
    data  = await state.get_data()
    level = data.get("level", "medium")
    tmp   = get_user_temp_dir(message.from_user.id)
    inp   = str(tmp / "cmp_in.mp4")
    out   = str(tmp / "cmp_out.mp4")

    status = await message.answer("⏳ Сжимаю видео...")
    try:
        file = await message.bot.get_file(message.video.file_id)
        await message.bot.download_file(file.file_path, destination=inp)

        duration = await get_video_duration(inp) if level == "20mb" else 0.0
        ok = await compress_video(inp, out, level, duration)

        if ok and os.path.exists(out):
            size_mb = os.path.getsize(out) / (1024 ** 2)
            await status.delete()
            await message.answer_video(
                FSInputFile(out),
                caption=f"✅ Готово! Размер: {size_mb:.1f} МБ",
                reply_markup=menu_kb(),
            )
        else:
            await status.edit_text("❌ Ошибка сжатия.")
    except Exception as exc:
        await status.edit_text(f"❌ Ошибка: {exc}")
    finally:
        for p in (inp, out):
            if os.path.exists(p):
                os.remove(p)


@router.message(CompressStates.waiting_file, F.photo)
async def compress_photo_handler(message: Message, state: FSMContext) -> None:
    data  = await state.get_data()
    level = data.get("level", "medium")

    status = await message.answer("⏳ Сжимаю фото...")
    try:
        photo = message.photo[-1]
        file  = await message.bot.get_file(photo.file_id)
        buf   = await message.bot.download_file(file.file_path)
        raw   = buf.read()

        def _compress() -> bytes:
            img = Image.open(io.BytesIO(raw)).convert("RGB")
            out = io.BytesIO()
            if level in _PHOTO_QUALITY:
                img.save(out, format="JPEG", quality=_PHOTO_QUALITY[level])
            else:
                lo, hi = 10, 95
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    probe = io.BytesIO()
                    img.save(probe, format="JPEG", quality=mid)
                    if probe.tell() <= 20 * 1024 * 1024:
                        lo = mid
                    else:
                        hi = mid - 1
                img.save(out, format="JPEG", quality=lo)
            return out.getvalue()

        compressed = await asyncio.to_thread(_compress)
        kb = len(compressed) / 1024
        size_str = f"{kb/1024:.1f} МБ" if kb > 1024 else f"{kb:.0f} КБ"

        await status.delete()
        await message.answer_photo(
            BufferedInputFile(compressed, filename="compressed.jpg"),
            caption=f"✅ Готово! Размер: {size_str}",
            reply_markup=menu_kb(),
        )
    except Exception as exc:
        await status.edit_text(f"❌ Ошибка: {exc}")


@router.message(CompressStates.waiting_file)
async def handle_wrong_for_compress(message: Message) -> None:
    if not (message.video or message.photo):
        await message.answer("📦 Ожидаю видео или фото. /cancel — отмена.")
