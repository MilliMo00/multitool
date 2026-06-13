from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def get_main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🖼 Уникализатор фото", callback_data="photo_menu")],
            [InlineKeyboardButton(text="🎬 Уникализировать видео", callback_data="video_menu")],
            [
                InlineKeyboardButton(text="🎵 МП3 → ГС", callback_data="mp3_to_voice"),
                InlineKeyboardButton(text="🔄 Видео в кружок", callback_data="video_note"),
            ],
            [InlineKeyboardButton(text="📦 Сжатие", callback_data="compress_menu")],
            [InlineKeyboardButton(text="📝 Импорт субтитров", callback_data="transcribe_menu")],
            [InlineKeyboardButton(text="📥 Скачать с соц. сетей", callback_data="download_menu")],
            [InlineKeyboardButton(text="📄 Скачать PDF с Google Drive", callback_data="gdrive_menu")],
        ]
    )
