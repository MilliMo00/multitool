from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

EFFECTS: list[tuple[str, str]] = [
    ("color",   "🎨 Цвет/тон"),
    ("stripes", "〰️ Полосы"),
    ("sunflare","☀️ Солн.блик"),
    ("vignette","🎬 Виньетка"),
    ("geometry","📐 Геометрия"),
    ("noise",   "🌫 Шум"),
    ("glare",   "✨ Блики"),
    ("blur",    "🌀 Размытие"),
    ("chroma",  "🔴 Хром.сдвиг"),
    ("flip",    "🔄 Отразить"),
]


def get_settings_keyboard(settings: dict) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []

    # 2-column effects grid
    for i in range(0, len(EFFECTS), 2):
        row = []
        for key, label in EFFECTS[i : i + 2]:
            mark = "✅" if settings.get(key) else "❌"
            row.append(
                InlineKeyboardButton(
                    text=f"{label} {mark}",
                    callback_data=f"toggle_{key}",
                )
            )
        rows.append(row)

    # Format switcher
    fmt = settings.get("format", "JPEG")
    rows.append([
        InlineKeyboardButton(
            text=f"{'✅ ' if fmt == 'JPEG' else ''}JPEG",
            callback_data="fmt_JPEG",
        ),
        InlineKeyboardButton(
            text=f"{'✅ ' if fmt == 'PNG' else ''}PNG",
            callback_data="fmt_PNG",
        ),
    ])

    # Copies switcher
    copies = settings.get("copies", 1)
    rows.append([
        InlineKeyboardButton(
            text=f"{'✅ ' if copies == n else ''}{n}",
            callback_data=f"copies_{n}",
        )
        for n in (1, 2, 3, 5)
    ])

    rows.append([InlineKeyboardButton(text="✨ Уникализировать", callback_data="do_uniqualize")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад в меню", callback_data="photo_menu")])

    return InlineKeyboardMarkup(inline_keyboard=rows)
