import os
import re

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, Message

from config import get_user_temp_dir
from keyboards.common import back_kb, menu_kb
from services.gdrive_downloader import download_gdrive_pdf, get_file_size_mb
from states.states import GDriveStates

router = Router()

_2GB = 2 * 1024 ** 3

_INTRO = (
    "📄 Отправьте ссылку на файл Google Drive.\n\n"
    "Поддерживаются форматы:\n"
    "• https://drive.google.com/file/d/FILE_ID/view\n"
    "• https://drive.google.com/open?id=FILE_ID\n"
    "• https://docs.google.com/document/d/FILE_ID/...\n"
    "• https://docs.google.com/spreadsheets/d/FILE_ID/...\n"
    "• https://docs.google.com/presentation/d/FILE_ID/..."
)


@router.callback_query(F.data == "gdrive_menu")
async def cb_gdrive_menu(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(GDriveStates.waiting_url)
    await callback.message.edit_text(_INTRO, reply_markup=back_kb("main_menu"))
    await callback.answer()


@router.message(GDriveStates.waiting_url, F.text)
async def handle_gdrive_url(message: Message, state: FSMContext) -> None:
    url = (message.text or "").strip()

    if "drive.google.com" not in url and "docs.google.com" not in url:
        await message.answer(
            "❌ Ссылка не распознана. Отправьте ссылку на Google Drive или Google Docs."
        )
        return

    tmp = get_user_temp_dir(message.from_user.id)
    status = await message.answer("⏳ Пытаюсь скачать файл, это может занять до 30 секунд...")

    path: str | None = None
    try:
        result, path = await download_gdrive_pdf(url, tmp, message.from_user.id)

        if result == "bad_url":
            await status.edit_text(
                "❌ Не удалось извлечь ID файла. Проверьте ссылку."
            )
            return

        if result == "all_failed":
            await status.edit_text(
                "❌ Не удалось скачать файл. Google Drive блокирует скачивание "
                "этого документа. Попробуйте попросить владельца изменить доступ "
                "на «Может скачивать»."
            )
            return

        if not path or not os.path.exists(path):
            await status.edit_text("❌ Файл не найден после скачивания.")
            return

        size_bytes = os.path.getsize(path)

        if size_bytes > _2GB:
            await status.edit_text(
                "❌ Файл слишком большой для отправки через Telegram (макс. 2 ГБ)."
            )
            return

        size_mb = get_file_size_mb(path)
        if size_mb > 50:
            await status.edit_text(
                f"⚠️ Файл большой ({size_mb:.1f} МБ), отправляю..."
            )

        filename = _extract_filename(url, path)
        await message.answer_document(
            FSInputFile(path, filename=filename),
            caption="✅ Готово!",
            reply_markup=menu_kb(),
        )
        await status.delete()

    except Exception as exc:
        await status.edit_text(f"❌ Ошибка: {exc}")
    finally:
        if path and os.path.exists(path):
            os.remove(path)


@router.message(GDriveStates.waiting_url)
async def handle_wrong_for_gdrive(message: Message) -> None:
    if not message.text:
        await message.answer("🔗 Ожидаю текстовую ссылку на Google Drive.")


def _extract_filename(url: str, path: str) -> str:
    m = re.search(r"/([^/?#]+\.pdf)", url, re.IGNORECASE)
    if m:
        return m.group(1)
    return os.path.basename(path) or "document.pdf"
