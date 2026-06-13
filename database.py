import html
import json
import re
from datetime import datetime

import aiosqlite

DB_PATH = "bot.db"

DEFAULT_SETTINGS: dict = {
    "color": False, "stripes": False, "sunflare": False, "vignette": False,
    "geometry": False, "noise": False, "glare": False, "blur": False,
    "chroma": False, "flip": False, "format": "JPEG", "copies": 1,
}


def _now() -> str:
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS user_settings (
                user_id INTEGER PRIMARY KEY,
                effects TEXT NOT NULL DEFAULT '{}'
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id     INTEGER PRIMARY KEY,
                username    TEXT,
                first_name  TEXT,
                last_name   TEXT,
                join_date   TEXT NOT NULL,
                last_active TEXT NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS admins (
                user_id    INTEGER PRIMARY KEY,
                granted_by INTEGER,
                granted_at TEXT NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS broadcasts (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_id        INTEGER NOT NULL,
                text             TEXT,
                photo_file_id    TEXT,
                sent_at          TEXT NOT NULL,
                recipients_count INTEGER DEFAULT 0,
                total_users      INTEGER DEFAULT 0
            )
        """)
        await db.commit()


# ─── user settings ────────────────────────────────────────────────────────────

async def get_user_settings(user_id: int) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT effects FROM user_settings WHERE user_id = ?", (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                saved = json.loads(row[0])
                result = DEFAULT_SETTINGS.copy()
                result.update(saved)
                return result
            return DEFAULT_SETTINGS.copy()


async def save_user_settings(user_id: int, settings: dict) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO user_settings (user_id, effects) VALUES (?, ?)
            ON CONFLICT(user_id) DO UPDATE SET effects = excluded.effects
            """,
            (user_id, json.dumps(settings)),
        )
        await db.commit()


# ─── user tracking ────────────────────────────────────────────────────────────

async def register_or_update_user(
    user_id: int,
    username: str | None = None,
    first_name: str | None = None,
    last_name: str | None = None,
) -> None:
    now = _now()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO users (user_id, username, first_name, last_name, join_date, last_active)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username    = excluded.username,
                first_name  = excluded.first_name,
                last_name   = excluded.last_name,
                last_active = excluded.last_active
            """,
            (user_id, username, first_name, last_name, now, now),
        )
        await db.commit()


async def get_all_user_ids() -> list[int]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id FROM users") as cur:
            return [row[0] for row in await cur.fetchall()]


async def get_stats() -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        async def _n(q: str) -> int:
            async with db.execute(q) as c:
                row = await c.fetchone()
                return row[0] if row else 0

        return {
            "total":            await _n("SELECT COUNT(*) FROM users"),
            "active_today":     await _n("SELECT COUNT(*) FROM users WHERE date(last_active) = date('now')"),
            "active_week":      await _n("SELECT COUNT(*) FROM users WHERE date(last_active) >= date('now','-7 days')"),
            "active_month":     await _n("SELECT COUNT(*) FROM users WHERE date(last_active) >= date('now','-30 days')"),
            "new_today":        await _n("SELECT COUNT(*) FROM users WHERE date(join_date) = date('now')"),
            "new_week":         await _n("SELECT COUNT(*) FROM users WHERE date(join_date) >= date('now','-7 days')"),
            "new_month":        await _n("SELECT COUNT(*) FROM users WHERE date(join_date) >= date('now','-30 days')"),
            "total_broadcasts": await _n("SELECT COUNT(*) FROM broadcasts"),
        }


# ─── admins ───────────────────────────────────────────────────────────────────

async def is_admin(user_id: int) -> bool:
    from config import SUPER_ADMIN_ID
    if user_id == SUPER_ADMIN_ID:
        return True
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT 1 FROM admins WHERE user_id = ?", (user_id,)
        ) as cur:
            return await cur.fetchone() is not None


async def add_admin(user_id: int, granted_by: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO admins (user_id, granted_by, granted_at) VALUES (?, ?, ?)",
            (user_id, granted_by, _now()),
        )
        await db.commit()


async def remove_admin(user_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM admins WHERE user_id = ?", (user_id,))
        await db.commit()


async def get_all_admins() -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("""
            SELECT a.user_id, u.username, u.first_name, a.granted_by, a.granted_at
            FROM admins a LEFT JOIN users u ON a.user_id = u.user_id
            ORDER BY a.granted_at
        """) as cur:
            return [
                {"user_id": r[0], "username": r[1], "first_name": r[2],
                 "granted_by": r[3], "granted_at": r[4]}
                for r in await cur.fetchall()
            ]


# ─── broadcasts ───────────────────────────────────────────────────────────────

async def save_broadcast(
    sender_id: int, text: str | None, photo_file_id: str | None,
    recipients_count: int, total_users: int,
) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """INSERT INTO broadcasts
               (sender_id, text, photo_file_id, sent_at, recipients_count, total_users)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (sender_id, text, photo_file_id, _now(), recipients_count, total_users),
        )
        await db.commit()
        return cur.lastrowid


async def get_broadcasts(offset: int = 0, limit: int = 5) -> tuple[list[dict], int]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM broadcasts") as cur:
            total = (await cur.fetchone())[0]
        async with db.execute("""
            SELECT b.id, b.sender_id, u.username, u.first_name,
                   b.text, b.photo_file_id, b.sent_at,
                   b.recipients_count, b.total_users
            FROM broadcasts b LEFT JOIN users u ON b.sender_id = u.user_id
            ORDER BY b.sent_at DESC LIMIT ? OFFSET ?
        """, (limit, offset)) as cur:
            items = [
                {"id": r[0], "sender_id": r[1], "sender_username": r[2],
                 "sender_name": r[3], "text": r[4], "photo_file_id": r[5],
                 "sent_at": r[6], "recipients": r[7], "total": r[8]}
                for r in await cur.fetchall()
            ]
        return items, total


def strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text)
