import os

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from config import get_user_temp_dir
from keyboards.common import back_kb, menu_kb
from services.audio_processing import segments_to_srt, transcribe_audio
from states.states import TranscribeStates

router = Router()

_LANGUAGES: list[tuple[str, str]] = [
    ("auto", "🌐 Авто"),
    ("ru",   "🇷🇺 Русский"),
    ("en",   "🇬🇧 English"),
    ("de",   "🇩🇪 Deutsch"),
    ("fr",   "🇫🇷 Français"),
    ("es",   "🇪🇸 Español"),
    ("it",   "🇮🇹 Italiano"),
    ("pt",   "🇵🇹 Português"),
    ("zh",   "🇨🇳 中文"),
    ("ja",   "🇯🇵 日本語"),
    ("tr",   "🇹🇷 Türkçe"),
    ("uk",   "🇺🇦 Українська"),
]
_LANG_MAP = dict(_LANGUAGES)


def _lang_keyboard() -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(_LANGUAGES), 3):
        rows.append([
            InlineKeyboardButton(text=name, callback_data=f"lng_{code}")
            for code, name in _LANGUAGES[i : i + 3]
        ])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "transcribe_menu")
async def cb_transcribe_menu(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(TranscribeStates.selecting_language)
    await callback.message.edit_text(
        "🎙️ Транскрипция видео в текст\n\n"
        "Выберите язык речи или оставьте «Авто».\n"
        "Указание языка вручную повышает точность распознавания.\n"
        "Если не уверены — выберите «Авто».",
        reply_markup=_lang_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("lng_"))
async def cb_select_language(callback: CallbackQuery, state: FSMContext) -> None:
    lang = callback.data[4:]
    await state.update_data(language=lang)
    await state.set_state(TranscribeStates.waiting_media)
    await callback.message.edit_text(
        f"🎙️ Язык: {_LANG_MAP.get(lang, lang)}\n\n"
        "Отправьте видео или аудиофайл для транскрипции.\n"
        "⚠️ Обработка может занять несколько минут.",
        reply_markup=back_kb("transcribe_menu"),
    )
    await callback.answer()


async def _do_transcription(
    message: Message, state: FSMContext, file_id: str, ext: str
) -> None:
    data     = await state.get_data()
    language = data.get("language", "auto")
    lang_arg = None if language == "auto" else language
    tmp      = get_user_temp_dir(message.from_user.id)
    inp      = str(tmp / f"transcribe_in.{ext}")

    status = await message.answer("⏳ Транскрибирую... Это может занять несколько минут.")
    try:
        file = await message.bot.get_file(file_id)
        await message.bot.download_file(file.file_path, destination=inp)

        text, segments = await transcribe_audio(inp, lang_arg)
        await status.delete()

        if not text.strip():
            await message.answer("⚠️ Речь не распознана.", reply_markup=menu_kb())
            return

        # Send text (split if long)
        chunks = [text[i : i + 4096] for i in range(0, len(text), 4096)]
        for i, chunk in enumerate(chunks):
            prefix = "📝 Транскрипция:\n\n" if i == 0 else ""
            # Menu button on the last text chunk
            kb = menu_kb() if (i == len(chunks) - 1 and not segments) else None
            await message.answer(prefix + chunk, reply_markup=kb)

        # Send SRT — menu button on the document
        if segments:
            srt = segments_to_srt(segments)
            await message.answer_document(
                BufferedInputFile(srt.encode("utf-8"), filename="subtitles.srt"),
                caption="📄 Субтитры (.srt)",
                reply_markup=menu_kb(),
            )

    except Exception as exc:
        await status.edit_text(f"❌ Ошибка транскрипции: {exc}")
    finally:
        if os.path.exists(inp):
            os.remove(inp)


@router.message(TranscribeStates.waiting_media, F.video)
async def transcribe_video(message: Message, state: FSMContext) -> None:
    await _do_transcription(message, state, message.video.file_id, "mp4")


@router.message(TranscribeStates.waiting_media, F.audio)
async def transcribe_audio_msg(message: Message, state: FSMContext) -> None:
    mt  = message.audio.mime_type or ""
    ext = "ogg" if "ogg" in mt else ("wav" if "wav" in mt else "mp3")
    await _do_transcription(message, state, message.audio.file_id, ext)


@router.message(TranscribeStates.waiting_media, F.voice)
async def transcribe_voice(message: Message, state: FSMContext) -> None:
    await _do_transcription(message, state, message.voice.file_id, "ogg")


@router.message(TranscribeStates.waiting_media, F.document)
async def transcribe_document(message: Message, state: FSMContext) -> None:
    fname = message.document.file_name or ""
    ext   = fname.rsplit(".", 1)[-1].lower() if "." in fname else "mp4"
    await _do_transcription(message, state, message.document.file_id, ext)


@router.message(TranscribeStates.waiting_media)
async def handle_wrong_for_transcribe(message: Message) -> None:
    if not (message.video or message.audio or message.voice or message.document):
        await message.answer("🎙️ Ожидаю видео или аудио. /cancel — отмена.")
