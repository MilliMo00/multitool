import os

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from config import get_user_temp_dir
from keyboards.common import back_kb, menu_kb
from services.audio_processing import mp3_to_voice
from states.states import AudioStates

router = Router()


@router.callback_query(F.data == "mp3_to_voice")
async def cb_mp3_to_voice(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AudioStates.waiting_mp3)
    await callback.message.edit_text(
        "🎵 МП3 → Голосовое сообщение\n\n"
        "Отправьте файл .mp3 — верну его как голосовое сообщение Telegram.",
        reply_markup=back_kb("main_menu"),
    )
    await callback.answer()


async def _convert_and_send(message: Message, file_id: str, in_ext: str) -> None:
    tmp    = get_user_temp_dir(message.from_user.id)
    inp    = str(tmp / f"voice_in.{in_ext}")
    out    = str(tmp / "voice_out.ogg")
    status = await message.answer("⏳ Конвертирую...")
    try:
        file = await message.bot.get_file(file_id)
        await message.bot.download_file(file.file_path, destination=inp)
        ok = await mp3_to_voice(inp, out)
        if ok and os.path.exists(out):
            with open(out, "rb") as f:
                voice_bytes = f.read()
            await status.delete()
            await message.answer_voice(
                BufferedInputFile(voice_bytes, filename="voice.ogg"),
                caption="✅ Готово!",
                reply_markup=menu_kb(),
            )
        else:
            await status.edit_text("❌ Ошибка конвертации.")
    except Exception as exc:
        await status.edit_text(f"❌ Ошибка: {exc}")
    finally:
        for p in (inp, out):
            if os.path.exists(p):
                os.remove(p)


@router.message(AudioStates.waiting_mp3, F.document)
async def handle_mp3_document(message: Message, state: FSMContext) -> None:
    doc = message.document
    is_mp3 = (doc.file_name or "").lower().endswith(".mp3") or \
             (doc.mime_type or "") == "audio/mpeg"
    if not is_mp3:
        await message.answer("❌ Пожалуйста, отправьте файл в формате MP3.")
        return
    await _convert_and_send(message, doc.file_id, "mp3")


@router.message(AudioStates.waiting_mp3, F.audio)
async def handle_mp3_audio(message: Message, state: FSMContext) -> None:
    ext = "mp3" if (message.audio.mime_type or "") == "audio/mpeg" else "ogg"
    await _convert_and_send(message, message.audio.file_id, ext)


@router.message(AudioStates.waiting_mp3)
async def handle_wrong_for_mp3(message: Message) -> None:
    if not (message.document or message.audio):
        await message.answer("🎵 Ожидаю MP3-файл. /cancel — отмена.")
