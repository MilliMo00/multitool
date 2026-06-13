from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def get_photo_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📷 Одиночное фото", callback_data="single_photo")],
            [InlineKeyboardButton(text="🗂 Альбом (до 30 фото)", callback_data="album_photo")],
            [InlineKeyboardButton(text="⚙️ Глобальные настройки", callback_data="photo_settings")],
            [InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="main_menu")],
        ]
    )
