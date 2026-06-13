import asyncio
import html

from aiogram import F, Router
from aiogram.exceptions import TelegramForbiddenError, TelegramBadRequest
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from config import SUPER_ADMIN_ID
from database import (
    add_admin,
    get_all_admins,
    get_all_user_ids,
    get_broadcasts,
    get_stats,
    is_admin,
    remove_admin,
    save_broadcast,
    strip_html,
)
from keyboards.common import menu_kb
from states.states import AdminStates

router = Router()

_PAGE_SIZE = 5


# ─── keyboards ────────────────────────────────────────────────────────────────

def _admin_main_kb(user_id: int) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="📊 Статистика",       callback_data="adm_stats")],
        [InlineKeyboardButton(text="📢 Рассылка",         callback_data="adm_broadcast")],
        [InlineKeyboardButton(text="📜 История рассылок", callback_data="adm_history_0")],
    ]
    if user_id == SUPER_ADMIN_ID:
        rows.append([InlineKeyboardButton(text="👥 Управление админами", callback_data="adm_admins")])
    rows.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _back_admin_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="adm_panel")],
    ])


def _broadcast_confirm_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Отправить", callback_data="adm_broadcast_confirm"),
            InlineKeyboardButton(text="❌ Отмена",    callback_data="adm_panel"),
        ],
    ])


def _history_kb(offset: int, total: int) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    nav: list[InlineKeyboardButton] = []
    if offset > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"adm_history_{offset - _PAGE_SIZE}"))
    nav.append(InlineKeyboardButton(text=f"{offset // _PAGE_SIZE + 1}/{(total - 1) // _PAGE_SIZE + 1}", callback_data="noop"))
    if offset + _PAGE_SIZE < total:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"adm_history_{offset + _PAGE_SIZE}"))
    if nav:
        rows.append(nav)
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="adm_panel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _admins_kb(admins: list[dict], caller_id: int) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for a in admins:
        name = a["first_name"] or f"ID {a['user_id']}"
        if a["username"]:
            name += f" (@{a['username']})"
        rows.append([
            InlineKeyboardButton(text=f"👤 {name}", callback_data="noop"),
            InlineKeyboardButton(text="❌",          callback_data=f"adm_del_{a['user_id']}"),
        ])
    rows.append([InlineKeyboardButton(text="➕ Добавить админа", callback_data="adm_add")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад",          callback_data="adm_panel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ─── helpers ──────────────────────────────────────────────────────────────────

async def _require_admin(message_or_callback) -> bool:
    uid = message_or_callback.from_user.id
    return await is_admin(uid)


def _stats_text(s: dict) -> str:
    return (
        "📊 <b>Статистика бота</b>\n\n"
        f"👥 Всего пользователей: <b>{s['total']}</b>\n\n"
        f"🟢 Активных сегодня: <b>{s['active_today']}</b>\n"
        f"🟢 Активных за неделю: <b>{s['active_week']}</b>\n"
        f"🟢 Активных за месяц: <b>{s['active_month']}</b>\n\n"
        f"🆕 Новых сегодня: <b>{s['new_today']}</b>\n"
        f"🆕 Новых за неделю: <b>{s['new_week']}</b>\n"
        f"🆕 Новых за месяц: <b>{s['new_month']}</b>\n\n"
        f"📢 Всего рассылок: <b>{s['total_broadcasts']}</b>"
    )


# ─── entry points ─────────────────────────────────────────────────────────────

@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext) -> None:
    if not await is_admin(message.from_user.id):
        return
    await state.clear()
    await message.answer(
        "🔐 <b>Админ-панель</b>",
        reply_markup=_admin_main_kb(message.from_user.id),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "adm_panel")
async def cb_adm_panel(callback: CallbackQuery, state: FSMContext) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа.", show_alert=True)
        return
    await state.clear()
    try:
        await callback.message.edit_text(
            "🔐 <b>Админ-панель</b>",
            reply_markup=_admin_main_kb(callback.from_user.id),
            parse_mode="HTML",
        )
    except TelegramBadRequest:
        await callback.message.answer(
            "🔐 <b>Админ-панель</b>",
            reply_markup=_admin_main_kb(callback.from_user.id),
            parse_mode="HTML",
        )
    await callback.answer()


# ─── statistics ───────────────────────────────────────────────────────────────

@router.callback_query(F.data == "adm_stats")
async def cb_adm_stats(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа.", show_alert=True)
        return
    s = await get_stats()
    try:
        await callback.message.edit_text(
            _stats_text(s),
            reply_markup=_back_admin_kb(),
            parse_mode="HTML",
        )
    except TelegramBadRequest:
        await callback.message.answer(
            _stats_text(s),
            reply_markup=_back_admin_kb(),
            parse_mode="HTML",
        )
    await callback.answer()


# ─── broadcast compose ────────────────────────────────────────────────────────

@router.callback_query(F.data == "adm_broadcast")
async def cb_adm_broadcast(callback: CallbackQuery, state: FSMContext) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа.", show_alert=True)
        return
    await state.set_state(AdminStates.composing_broadcast)
    try:
        await callback.message.edit_text(
            "📢 <b>Рассылка</b>\n\n"
            "Отправьте сообщение для рассылки.\n"
            "Поддерживаются: текст с форматированием, фото с подписью.\n\n"
            "Для отмены — /cancel",
            reply_markup=_back_admin_kb(),
            parse_mode="HTML",
        )
    except TelegramBadRequest:
        await callback.message.answer(
            "📢 <b>Рассылка</b>\n\n"
            "Отправьте сообщение для рассылки.\n"
            "Поддерживаются: текст с форматированием, фото с подписью.\n\n"
            "Для отмены — /cancel",
            reply_markup=_back_admin_kb(),
            parse_mode="HTML",
        )
    await callback.answer()


@router.message(AdminStates.composing_broadcast, F.photo)
async def compose_broadcast_photo(message: Message, state: FSMContext) -> None:
    from aiogram.utils.text_decorations import html_decoration
    photo_id     = message.photo[-1].file_id
    caption_html = html_decoration.unparse(
        message.caption or "", message.caption_entities or []
    )
    await state.update_data(text=caption_html, photo_file_id=photo_id)
    await state.set_state(AdminStates.confirming_broadcast)

    preview_label = "📷 <b>Предпросмотр рассылки:</b>"
    if caption_html:
        preview_label += f"\n\n{caption_html}"
    else:
        preview_label += " (фото без подписи)"

    await message.answer_photo(
        photo_id,
        caption=caption_html or None,
        parse_mode="HTML",
    )
    await message.answer(
        preview_label + "\n\n❓ Отправить эту рассылку всем пользователям?",
        reply_markup=_broadcast_confirm_kb(),
        parse_mode="HTML",
    )


@router.message(AdminStates.composing_broadcast, F.text)
async def compose_broadcast_text(message: Message, state: FSMContext) -> None:
    from aiogram.utils.text_decorations import html_decoration
    text_html = html_decoration.unparse(message.text or "", message.entities or [])
    await state.update_data(text=text_html, photo_file_id=None)
    await state.set_state(AdminStates.confirming_broadcast)
    await message.answer(
        f"📝 <b>Предпросмотр рассылки:</b>\n\n{text_html}\n\n"
        "❓ Отправить эту рассылку всем пользователям?",
        reply_markup=_broadcast_confirm_kb(),
        parse_mode="HTML",
    )


# ─── broadcast send ───────────────────────────────────────────────────────────

@router.callback_query(F.data == "adm_broadcast_confirm")
async def cb_broadcast_confirm(callback: CallbackQuery, state: FSMContext) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа.", show_alert=True)
        return

    data         = await state.get_data()
    text         = data.get("text") or ""
    photo_file_id = data.get("photo_file_id")
    await state.clear()

    user_ids = await get_all_user_ids()
    total    = len(user_ids)

    status = await callback.message.edit_text(
        f"📤 Рассылка запущена...\n0 / {total}",
        parse_mode="HTML",
    )
    await callback.answer()

    sent = 0
    failed = 0
    bot = callback.message.bot

    for i, uid in enumerate(user_ids, 1):
        try:
            if photo_file_id:
                await bot.send_photo(uid, photo_file_id, caption=text or None, parse_mode="HTML")
            else:
                await bot.send_message(uid, text, parse_mode="HTML")
            sent += 1
        except (TelegramForbiddenError, TelegramBadRequest):
            failed += 1
        except Exception:
            failed += 1

        if i % 20 == 0:
            try:
                await status.edit_text(f"📤 Рассылка...\n{i} / {total}", parse_mode="HTML")
            except Exception:
                pass

        await asyncio.sleep(0.05)

    await save_broadcast(
        sender_id=callback.from_user.id,
        text=text or None,
        photo_file_id=photo_file_id,
        recipients_count=sent,
        total_users=total,
    )

    await status.edit_text(
        f"✅ <b>Рассылка завершена!</b>\n\n"
        f"👥 Всего пользователей: {total}\n"
        f"✅ Доставлено: {sent}\n"
        f"❌ Ошибок (бот заблокирован): {failed}",
        reply_markup=_admin_main_kb(callback.from_user.id),
        parse_mode="HTML",
    )


# ─── broadcast history ────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("adm_history_"))
async def cb_adm_history(callback: CallbackQuery) -> None:
    if not await is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа.", show_alert=True)
        return

    offset = int(callback.data.split("_")[-1])
    items, total = await get_broadcasts(offset=offset, limit=_PAGE_SIZE)

    if not items:
        try:
            await callback.message.edit_text(
                "📜 История рассылок пуста.",
                reply_markup=_back_admin_kb(),
            )
        except TelegramBadRequest:
            await callback.message.answer("📜 История рассылок пуста.", reply_markup=_back_admin_kb())
        await callback.answer()
        return

    lines = ["📜 <b>История рассылок</b>\n"]
    for b in items:
        sender = b["sender_name"] or f"ID {b['sender_id']}"
        if b["sender_username"]:
            sender += f" (@{b['sender_username']})"
        preview = ""
        if b["text"]:
            preview = html.escape(b["text"][:80])
            if len(b["text"]) > 80:
                preview += "…"
        elif b["photo_file_id"]:
            preview = "📷 Фото"

        lines.append(
            f"<b>#{b['id']}</b> {b['sent_at']}\n"
            f"👤 {html.escape(sender)}\n"
            f"📝 {preview}\n"
            f"✅ {b['recipients']} / {b['total']}\n"
        )

    text = "\n".join(lines)
    try:
        await callback.message.edit_text(
            text,
            reply_markup=_history_kb(offset, total),
            parse_mode="HTML",
        )
    except TelegramBadRequest:
        await callback.message.answer(
            text,
            reply_markup=_history_kb(offset, total),
            parse_mode="HTML",
        )
    await callback.answer()


# ─── admin management ─────────────────────────────────────────────────────────

@router.callback_query(F.data == "adm_admins")
async def cb_adm_admins(callback: CallbackQuery) -> None:
    if callback.from_user.id != SUPER_ADMIN_ID:
        await callback.answer("⛔ Только для суперадмина.", show_alert=True)
        return
    admins = await get_all_admins()
    text   = "👥 <b>Список администраторов</b>\n"
    if not admins:
        text += "\nАдминистраторов нет."
    try:
        await callback.message.edit_text(
            text,
            reply_markup=_admins_kb(admins, callback.from_user.id),
            parse_mode="HTML",
        )
    except TelegramBadRequest:
        await callback.message.answer(
            text,
            reply_markup=_admins_kb(admins, callback.from_user.id),
            parse_mode="HTML",
        )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_del_"))
async def cb_adm_del(callback: CallbackQuery) -> None:
    if callback.from_user.id != SUPER_ADMIN_ID:
        await callback.answer("⛔ Только для суперадмина.", show_alert=True)
        return
    uid = int(callback.data.split("_")[-1])
    await remove_admin(uid)
    admins = await get_all_admins()
    text   = "👥 <b>Список администраторов</b>\n"
    if not admins:
        text += "\nАдминистраторов нет."
    try:
        await callback.message.edit_text(
            text,
            reply_markup=_admins_kb(admins, callback.from_user.id),
            parse_mode="HTML",
        )
    except TelegramBadRequest:
        await callback.message.answer(
            text,
            reply_markup=_admins_kb(admins, callback.from_user.id),
            parse_mode="HTML",
        )
    await callback.answer("✅ Удалён")


@router.callback_query(F.data == "adm_add")
async def cb_adm_add(callback: CallbackQuery, state: FSMContext) -> None:
    if callback.from_user.id != SUPER_ADMIN_ID:
        await callback.answer("⛔ Только для суперадмина.", show_alert=True)
        return
    await state.set_state(AdminStates.adding_admin)
    try:
        await callback.message.edit_text(
            "➕ Отправьте Telegram ID пользователя, которому хотите выдать права администратора.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Назад", callback_data="adm_admins")],
            ]),
        )
    except TelegramBadRequest:
        await callback.message.answer(
            "➕ Отправьте Telegram ID пользователя, которому хотите выдать права администратора.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Назад", callback_data="adm_admins")],
            ]),
        )
    await callback.answer()


@router.message(AdminStates.adding_admin, F.text)
async def handle_add_admin_id(message: Message, state: FSMContext) -> None:
    if message.from_user.id != SUPER_ADMIN_ID:
        return
    raw = (message.text or "").strip()
    if not raw.isdigit():
        await message.answer("❌ Отправьте числовой Telegram ID.")
        return
    new_id = int(raw)
    if new_id == SUPER_ADMIN_ID:
        await message.answer("ℹ️ Это суперадмин, он уже имеет все права.")
        return
    await add_admin(new_id, granted_by=message.from_user.id)
    await state.clear()
    admins = await get_all_admins()
    text   = f"✅ Пользователь <code>{new_id}</code> назначен администратором.\n\n👥 <b>Список администраторов</b>"
    if not admins:
        text += "\n\nАдминистраторов нет."
    await message.answer(
        text,
        reply_markup=_admins_kb(admins, message.from_user.id),
        parse_mode="HTML",
    )


# ─── noop callback ────────────────────────────────────────────────────────────

@router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery) -> None:
    await callback.answer()
