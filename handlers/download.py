import os

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from config import get_user_temp_dir
from keyboards.common import back_kb, menu_kb
from services.downloader import download_video
from states.states import DownloadStates

router = Router()

_2GB = 2 * 1024 ** 3

_DOWNLOAD_KB = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="▶️ YouTube",   callback_data="dl_youtube")],
        [InlineKeyboardButton(text="🎵 TikTok",    callback_data="dl_tiktok")],
        [InlineKeyboardButton(text="📸 Instagram", callback_data="dl_instagram")],
        [InlineKeyboardButton(text="📌 Pinterest", callback_data="dl_pinterest")],
        [InlineKeyboardButton(text="⬅️ Назад",     callback_data="main_menu")],
    ]
)

_PLATFORM_NAMES = {
    "youtube":   "YouTube",
    "tiktok":    "TikTok",
    "instagram": "Instagram",
    "pinterest": "Pinterest",
}


@router.callback_query(F.data == "download_menu")
async def cb_download_menu(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(DownloadStates.selecting_platform)
    await callback.message.edit_text(
        "📥 Скачать с социальных сетей\nВыберите платформу:",
        reply_markup=_DOWNLOAD_KB,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("dl_"))
async def cb_select_platform(callback: CallbackQuery, state: FSMContext) -> None:
    platform = callback.data[3:]
    await state.update_data(platform=platform)
    await state.set_state(DownloadStates.waiting_url)
    await callback.message.edit_text(
        f"📥 {_PLATFORM_NAMES.get(platform, platform)}\n"
        "Отправьте ссылку на видео.",
        reply_markup=back_kb("download_menu"),
    )
    await callback.answer()


@router.message(DownloadStates.waiting_url, F.text)
async def handle_download_url(message: Message, state: FSMContext) -> None:
    url = (message.text or "").strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        await message.answer("❌ Неверная ссылка. Отправьте корректный URL.")
        return

    data     = await state.get_data()
    platform = data.get("platform", "")
    tmp      = get_user_temp_dir(message.from_user.id)

    status = await message.answer("⏳ Скачиваю видео...")
    path: str | None = None
    try:
        path = await download_video(url, str(tmp), platform)

        if not path or not os.path.exists(path):
            await status.edit_text("❌ Не удалось скачать видео.")
            return

        if os.path.getsize(path) > _2GB:
            await status.edit_text("❌ Файл слишком большой (>2 ГБ).")
            return

        await status.edit_text("⏳ Отправляю видео...")
        await message.answer_video(
            FSInputFile(path),
            caption="✅ Готово!",
            reply_markup=menu_kb(),
        )
        await status.delete()

    except Exception as exc:
        await status.edit_text(f"❌ Ошибка: {exc}")
    finally:
        if path and os.path.exists(path):
            os.remove(path)


@router.message(DownloadStates.waiting_url)
async def handle_wrong_for_download(message: Message) -> None:
    if not message.text:
        await message.answer("🔗 Ожидаю текстовую ссылку. /cancel — отмена.")
