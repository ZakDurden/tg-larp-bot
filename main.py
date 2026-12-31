import asyncio
import html
import logging
import math
import os
import random
import re
import secrets
import sqlite3
import time
from contextlib import suppress
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware, Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatMemberStatus, ChatType, ParseMode
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramMigrateToChat,
    TelegramRetryAfter,
)
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    CallbackQuery,
    ChatMemberUpdated,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    ReactionTypeEmoji,
    TelegramObject,
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

ADMIN_ID = 0

SUGGEST_CHAT_ID = 0

LARP_MIN_GAIN = 15
LARP_MAX_GAIN = 25
LARP_COOLDOWN = 3600
LARP_EXTRA_CHANCE = 0.20
LARP_BOOSTER_PRICE = 300
LARP_BOOSTER_CHANCE = 0.90
LARP_BOOSTER_MULT = 2
LARP_BOOSTER2_PRICE = 300
LARP_BOOSTER2_CHANCE = 0.75
LARP_BOOSTER2_MULT = 3
BOOST_COOLDOWN = 10
FARM_COOLDOWN = 10
FARM_MAX_HOURS = 24
FARM_MAX_SECONDS = FARM_MAX_HOURS * 3600
FARM_LEVELS = {
    1: {"price": 400, "rate": 10},
    2: {"price": 800, "rate": 20},
    3: {"price": 1500, "rate": 32},
    4: {"price": 2800, "rate": 50},
}
FARM_MAX_LEVEL = max(FARM_LEVELS)
WARN_DELETE_AFTER = 60
CONFIRM_EXPIRE_SECONDS = 60
TOP_COOLDOWN = 300
PROFILE_COOLDOWN = 30
MENU_COOLDOWN = 300
CD_TEXT_COOLDOWN = 15
SUGGEST_COOLDOWN = 60
PM_COOLDOWN = 60
DEP_COOLDOWN = 300
DEP_EXPIRE_SECONDS = 300
GIVE_COOLDOWN = 10
ROB_COOLDOWN = 14400
ROB_VICTIM_COOLDOWN = 12600
ROB_MIN_BALANCE = 200
ROB_SUCCESS_CHANCE = 0.35
ROB_STEAL_MIN = 150
ROB_STEAL_MAX = 250
ROB_FINE_MIN = 50
ROB_FINE_MAX = 100
ROB_FINE_VICTIM_SHARE = 0.70
ROB_CHASE_TIMEOUT = 60
ROB_CHASE_CATCH_CHANCE = 0.40
ROB_CHASE_RETURN_SHARE = 0.70
RR_COOLDOWN = 300
RR_EXPIRE_SECONDS = 300
RR_TURN_TIMEOUT = 45
RR_SHOT_CHANCE = 1 / 6
KIT_COOLDOWN = 60
RBAN_COOLDOWN = 60
RBAN_ENABLED = True
IGNORED_USER_IDS = {777000, 1087968824}
MINES_COOLDOWN = 300
MINES_MIN_BET = 1
MINES_MAX_BET = 100
MINES_MIN_CASHOUT_MOVES = 2
MINES_GRID_DIM = 4
MINES_GRID_SIZE = MINES_GRID_DIM * MINES_GRID_DIM
MINES_OPTIONS = (3, 4, 5)
MINES_HOUSE_EDGE = 0.00
MINES_TIMEOUT = 120
BJ_COOLDOWN = 300
BJ_MIN_BET = 10
BJ_MAX_BET = 100
BJ_TIMEOUT = 120
CASE_COOLDOWN = 300
CASE_BASIC_PRICE = 70
CASE_PREMIUM_PRICE = 150
CASE_SELECT_TIMEOUT = 60
CASE_BASIC_DROPS = (
    (0.40, 40, 45),
    (0.36, 50, 65),
    (0.18, 80, 110),
    (0.06, 180, 230),
)
CASE_PREMIUM_DROPS = (
    (0.42, 90, 95),
    (0.33, 110, 140),
    (0.19, 175, 230),
    (0.06, 400, 500),
)
WHEEL_COOLDOWN = 300
WHEEL_MIN_BET = 10
WHEEL_MAX_BET = 100
WHEEL_COLORS = {
    "red": ("Красный", "🔴", 2),
    "black": ("Чёрный", "⚫", 2),
    "green": ("Зелёный", "🟢", 10),
}
DICE_COOLDOWN = 300
DICE_MIN_BET = 10
DICE_MAX_BET = 100
DICE_ANIMATION_DELAY = 3.5
DICE_MULTIPLIERS = {1: 4.0, 2: 2.5, 3: 1.8}
TOWER_COOLDOWN = 300
TOWER_MIN_BET = 10
TOWER_MAX_BET = 100
TOWER_MIN_CASHOUT_FLOOR = 2
TOWER_HOUSE_EDGE = 0.00
TOWER_TIMEOUT = 120
TOWER_MODES = {
    "tower": {
        "name": "Башня",
        "emoji": "🗼",
        "doors": (3, 3, 3, 3, 3, 3),
        "traps": 1,
        "min_cashout_floor": TOWER_MIN_CASHOUT_FLOOR,
    },
    "pyramid": {
        "name": "Пирамида",
        "emoji": "🔺",
        "doors": (5, 4, 3, 2),
        "traps": 1,
        "min_cashout_floor": TOWER_MIN_CASHOUT_FLOOR,
    },
}
ROPE_COOLDOWN = 300
ROPE_MIN_BET = 10
ROPE_MAX_BET = 100
ROPE_BREAK_CHANCE = 0.30
ROPE_MIN_CASHOUT_STEPS = 1
ROPE_HOUSE_EDGE = 0.00
ROPE_TIMEOUT = 120
WHEEL_SECTORS = ("red",) * 9 + ("black",) * 9 + ("green",)
WHEEL_COLOR_ALIASES = {
    "red": "red",
    "r": "red",
    "красный": "red",
    "красное": "red",
    "к": "red",
    "black": "black",
    "b": "black",
    "черный": "black",
    "черное": "black",
    "ч": "black",
    "green": "green",
    "g": "green",
    "зеленый": "green",
    "зеленое": "green",
    "з": "green",
}
CASE_INFO = {
    "basic": ("Обычный", "📦", CASE_BASIC_PRICE, CASE_BASIC_DROPS),
    "premium": ("Элитный", "💎", CASE_PREMIUM_PRICE, CASE_PREMIUM_DROPS),
}
EVENT_CHANCE = 0.5

BJ_SUITS = ("♠️", "♥️", "♦️", "♣️")
BJ_RANKS = ("6", "7", "8", "9", "10", "J", "Q", "K", "A")
BJ_RANK_NAMES = {"J": "В", "Q": "Д", "K": "К", "A": "Т"}

DEFAULT_EVENTS = []

DEFAULT_ALLOWED_CHATS: set[int] = set()
allowed_chat_ids: set[int] = set()

DB_PATH = "larp.db"
BOT_START_TIME = time.monotonic()

logging.basicConfig(level=logging.INFO)
dp = Dispatcher()


class WhitelistMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if isinstance(event, Message):
            if event.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
                if not is_chat_allowed(event.chat.id):
                    is_admin_cmd = False
                    if event.from_user and event.from_user.id == ADMIN_ID:
                        raw_text = (event.text or "").strip()
                        if raw_text.startswith("/"):
                            cmd_token = raw_text.split(maxsplit=1)[0].lower()
                            cmd_name = cmd_token.split("@", maxsplit=1)[0]
                            if cmd_name in {"/allow", "/unallow", "/allowed", "/ping"}:
                                is_admin_cmd = True
                    if not is_admin_cmd:
                        return None
        elif isinstance(event, CallbackQuery):
            msg = event.message
            if msg and msg.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
                if not is_chat_allowed(msg.chat.id):
                    is_suggest_btn = (
                        bool(SUGGEST_CHAT_ID)
                        and msg.chat.id == SUGGEST_CHAT_ID
                        and event.data in {"sug_done", "sug_reject"}
                    )
                    if not is_suggest_btn:
                        return None

        return await handler(event, data)


class TrackMembersMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if isinstance(event, Message):
            if event.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
                user = event.from_user
                if (
                    user
                    and not user.is_bot
                    and user.id not in IGNORED_USER_IDS
                    and not event.sender_chat
                ):
                    remember_chat_member(
                        event.chat.id, user.id, user.full_name, user.username
                    )
        return await handler(event, data)


dp.message.outer_middleware(WhitelistMiddleware())
dp.message.outer_middleware(TrackMembersMiddleware())
dp.callback_query.outer_middleware(WhitelistMiddleware())

_warn_last: dict[tuple, float] = {}
_warn_msg_id: dict[tuple, int] = {}
last_top: dict[int, float] = {}
last_top_msg_id: dict[int, int] = {}
last_profile: dict[tuple[int, int], float] = {}
last_profile_msg_id: dict[tuple[int, int], int] = {}
last_menu: dict[tuple[int, int], float] = {}
last_menu_msg_id: dict[tuple[int, int], int] = {}
last_boost: dict[tuple[int, int], float] = {}
last_farm: dict[tuple[int, int], float] = {}
last_suggest: dict[int, float] = {}
last_pm_reply: dict[int, float] = {}
last_dep: dict[tuple[int, int], float] = {}
last_give: dict[tuple[int, int], float] = {}
last_rr: dict[tuple[int, int], float] = {}
last_cd_reply: dict[tuple[int, int], float] = {}
last_cd_msg_id: dict[tuple[int, int], int] = {}
active_duels: dict[str, dict] = {}
active_roulettes: dict[str, dict] = {}
active_chases: dict[str, dict] = {}
active_mines: dict[str, dict] = {}
active_bj: dict[str, dict] = {}
active_cases: dict[str, dict] = {}
active_towers: dict[str, dict] = {}
active_ropes: dict[str, dict] = {}
active_dice: set[tuple[int, int]] = set()
last_kit: dict[tuple[int, int], float] = {}
last_rban: dict[int, float] = {}
rban_admins_seeded: set[int] = set()
chat_members_cache: dict[tuple[int, int], tuple[str, str | None, float]] = {}
pending_all_confirmations: dict[str, dict] = {}
background_tasks: set[asyncio.Task] = set()


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def init_db() -> None:
    with get_db() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS larp_stats (
                chat_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                username TEXT,
                level INTEGER NOT NULL DEFAULT 0,
                last_larp REAL NOT NULL DEFAULT 0,
                last_rob REAL NOT NULL DEFAULT 0,
                last_robbed REAL NOT NULL DEFAULT 0,
                last_mines REAL NOT NULL DEFAULT 0,
                last_bj REAL NOT NULL DEFAULT 0,
                last_case REAL NOT NULL DEFAULT 0,
                last_wheel REAL NOT NULL DEFAULT 0,
                last_dice REAL NOT NULL DEFAULT 0,
                last_tower REAL NOT NULL DEFAULT 0,
                last_rope REAL NOT NULL DEFAULT 0,
                max_level INTEGER NOT NULL DEFAULT 0,
                total_lost INTEGER NOT NULL DEFAULT 0,
                larp_count INTEGER NOT NULL DEFAULT 0,
                games_won INTEGER NOT NULL DEFAULT 0,
                games_lost INTEGER NOT NULL DEFAULT 0,
                robs_success INTEGER NOT NULL DEFAULT 0,
                robs_failed INTEGER NOT NULL DEFAULT 0,
                stolen_total INTEGER NOT NULL DEFAULT 0,
                has_booster INTEGER NOT NULL DEFAULT 0,
                extra_larp INTEGER NOT NULL DEFAULT 0,
                larpinator_level INTEGER NOT NULL DEFAULT 0,
                larpinator_last_claim REAL NOT NULL DEFAULT 0,
                PRIMARY KEY (chat_id, user_id)
            )
            """
        )
        columns = {
            row[1] for row in conn.execute("PRAGMA table_info(larp_stats)").fetchall()
        }
        migrations = (
            ("last_larp", "REAL NOT NULL DEFAULT 0"),
            ("username", "TEXT"),
            ("last_rob", "REAL NOT NULL DEFAULT 0"),
            ("last_robbed", "REAL NOT NULL DEFAULT 0"),
            ("last_mines", "REAL NOT NULL DEFAULT 0"),
            ("last_bj", "REAL NOT NULL DEFAULT 0"),
            ("last_case", "REAL NOT NULL DEFAULT 0"),
            ("last_wheel", "REAL NOT NULL DEFAULT 0"),
            ("last_dice", "REAL NOT NULL DEFAULT 0"),
            ("last_tower", "REAL NOT NULL DEFAULT 0"),
            ("last_rope", "REAL NOT NULL DEFAULT 0"),
            ("max_level", "INTEGER NOT NULL DEFAULT 0"),
            ("total_lost", "INTEGER NOT NULL DEFAULT 0"),
            ("larp_count", "INTEGER NOT NULL DEFAULT 0"),
            ("games_won", "INTEGER NOT NULL DEFAULT 0"),
            ("games_lost", "INTEGER NOT NULL DEFAULT 0"),
            ("robs_success", "INTEGER NOT NULL DEFAULT 0"),
            ("robs_failed", "INTEGER NOT NULL DEFAULT 0"),
            ("stolen_total", "INTEGER NOT NULL DEFAULT 0"),
            ("has_booster", "INTEGER NOT NULL DEFAULT 0"),
            ("extra_larp", "INTEGER NOT NULL DEFAULT 0"),
            ("larpinator_level", "INTEGER NOT NULL DEFAULT 0"),
            ("larpinator_last_claim", "REAL NOT NULL DEFAULT 0"),
        )
        added_max_level = False
        for col_name, col_def in migrations:
            if col_name not in columns:
                conn.execute(
                    f"ALTER TABLE larp_stats ADD COLUMN {col_name} {col_def}"
                )
                if col_name == "max_level":
                    added_max_level = True

        if added_max_level:
            conn.execute(
                "UPDATE larp_stats SET max_level = level WHERE level > max_level"
            )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chats (
                chat_id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                rban_enabled INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        chat_columns = {
            row[1] for row in conn.execute("PRAGMA table_info(chats)").fetchall()
        }
        if "rban_enabled" not in chat_columns:
            conn.execute(
                "ALTER TABLE chats ADD COLUMN rban_enabled INTEGER NOT NULL DEFAULT 1"
            )

        chat_members_exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='chat_members'"
        ).fetchone()
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_members (
                chat_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                username TEXT,
                PRIMARY KEY (chat_id, user_id)
            )
            """
        )
        if not chat_members_exists:
            conn.execute(
                """
                INSERT OR IGNORE INTO chat_members (chat_id, user_id, name, username)
                SELECT chat_id, user_id, name, username FROM larp_stats
                """
            )

        events_exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='events'"
        ).fetchone()
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                bonus INTEGER NOT NULL
            )
            """
        )
        if not events_exists and DEFAULT_EVENTS:
            conn.executemany(
                "INSERT INTO events (text, bonus) VALUES (?, ?)",
                [(e["text"], e["bonus"]) for e in DEFAULT_EVENTS],
            )

        allowed_exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='allowed_chats'"
        ).fetchone()
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS allowed_chats (
                chat_id INTEGER PRIMARY KEY
            )
            """
        )
        if not allowed_exists and DEFAULT_ALLOWED_CHATS:
            conn.executemany(
                "INSERT OR IGNORE INTO allowed_chats (chat_id) VALUES (?)",
                [(cid,) for cid in DEFAULT_ALLOWED_CHATS],
            )
        allowed_chat_ids.clear()
        allowed_chat_ids.update(
            row[0]
            for row in conn.execute("SELECT chat_id FROM allowed_chats").fetchall()
        )


def add_event(text: str, bonus: int) -> int:
    with get_db() as conn:
        conn.execute(
            "INSERT INTO events (text, bonus) VALUES (?, ?)",
            (text, bonus),
        )
        return conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]


def get_events_count() -> int:
    with get_db() as conn:
        return conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]


def get_all_events() -> list[tuple[int, str, int]]:
    with get_db() as conn:
        return conn.execute(
            "SELECT id, text, bonus FROM events ORDER BY id ASC"
        ).fetchall()


def delete_event(event_id: int) -> tuple[str, int] | None:
    with get_db() as conn:
        row = conn.execute(
            "SELECT text, bonus FROM events WHERE id = ?",
            (event_id,),
        ).fetchone()
        if not row:
            return None
        conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
        return row[0], row[1]


def reset_user_timers(user_id: int, chat_id: int | None = None) -> None:
    with get_db() as conn:
        if chat_id is not None:
            conn.execute(
                """
                UPDATE larp_stats
                SET last_larp = 0, extra_larp = 0, last_rob = 0, last_robbed = 0,
                    last_mines = 0, last_bj = 0, last_case = 0, last_wheel = 0,
                    last_dice = 0, last_tower = 0, last_rope = 0
                WHERE chat_id = ? AND user_id = ?
                """,
                (chat_id, user_id),
            )
        else:
            conn.execute(
                """
                UPDATE larp_stats
                SET last_larp = 0, extra_larp = 0, last_rob = 0, last_robbed = 0,
                    last_mines = 0, last_bj = 0, last_case = 0, last_wheel = 0,
                    last_dice = 0, last_tower = 0, last_rope = 0
                WHERE user_id = ?
                """,
                (user_id,),
            )


def adjust_larp(
    chat_id: int,
    user_id: int,
    name: str,
    username: str | None,
    delta: int,
) -> tuple[int, int]:
    norm_u = username.lower() if username else None
    init_max = max(0, delta)
    with get_db() as conn:
        row = conn.execute(
            "SELECT level FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()
        before = row[0] if row else 0
        conn.execute(
            """
            INSERT INTO larp_stats (chat_id, user_id, name, username, level, max_level, last_larp)
            VALUES (?, ?, ?, ?, ?, ?, 0)
            ON CONFLICT(chat_id, user_id) DO UPDATE SET
                level = level + excluded.level,
                max_level = MAX(larp_stats.max_level, larp_stats.level + excluded.level),
                name = excluded.name,
                username = COALESCE(excluded.username, larp_stats.username)
            """,
            (chat_id, user_id, name, norm_u, delta, init_max),
        )
        after = conn.execute(
            "SELECT level FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()[0]
        return before, after


def get_larp_booster_level(chat_id: int, user_id: int) -> int:
    with get_db() as conn:
        row = conn.execute(
            "SELECT has_booster FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()
        if not row or not row[0]:
            return 0
        return min(int(row[0]), 2)


def get_larp_booster_price(level: int) -> int:
    if level <= 0:
        return LARP_BOOSTER_PRICE
    return LARP_BOOSTER2_PRICE


def buy_larp_booster_db(
    chat_id: int,
    user_id: int,
    name: str,
    username: str | None,
) -> tuple[str, int]:
    norm_u = username.lower() if username else None
    with get_db() as conn:
        row = conn.execute(
            "SELECT level, has_booster FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()
        balance = row[0] if row else 0
        booster_level = min(int(row[1]), 2) if row and row[1] else 0

        if booster_level >= 2:
            return "already_max", balance

        price = get_larp_booster_price(booster_level)
        if balance < price:
            return "insufficient_funds", balance

        if not row:
            conn.execute(
                """
                INSERT INTO larp_stats (
                    chat_id, user_id, name, username, level, max_level, last_larp, has_booster
                )
                VALUES (?, ?, ?, ?, 0, 0, 0, 1)
                """,
                (chat_id, user_id, name, norm_u),
            )
        else:
            conn.execute(
                """
                UPDATE larp_stats
                SET level = level - ?,
                    has_booster = ?,
                    name = ?,
                    username = COALESCE(?, username)
                WHERE chat_id = ? AND user_id = ?
                """,
                (price, booster_level + 1, name, norm_u, chat_id, user_id),
            )
        return "ok", balance - price


def upsert_chat(chat_id: int, title: str | None) -> None:
    if SUGGEST_CHAT_ID and chat_id == SUGGEST_CHAT_ID:
        return
    safe_title = title or "Без названия"
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO chats (chat_id, title)
            VALUES (?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
                title = excluded.title
            """,
            (chat_id, safe_title),
        )


def remove_chat(chat_id: int) -> None:
    with get_db() as conn:
        conn.execute("DELETE FROM chats WHERE chat_id = ?", (chat_id,))


def get_all_chats() -> list[tuple[int, str]]:
    with get_db() as conn:
        return conn.execute(
            "SELECT chat_id, title FROM chats ORDER BY title ASC, chat_id ASC"
        ).fetchall()


def is_rban_enabled(chat_id: int) -> bool:
    with get_db() as conn:
        row = conn.execute(
            "SELECT rban_enabled FROM chats WHERE chat_id = ?",
            (chat_id,),
        ).fetchone()
        if not row:
            return True
        return bool(row[0])


def set_rban_enabled(chat_id: int, enabled: bool) -> None:
    with get_db() as conn:
        conn.execute(
            "UPDATE chats SET rban_enabled = ? WHERE chat_id = ?",
            (1 if enabled else 0, chat_id),
        )


def upsert_chat_member(
    chat_id: int,
    user_id: int,
    name: str,
    username: str | None,
) -> None:
    norm_u = username.lower() if username else None
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO chat_members (chat_id, user_id, name, username)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(chat_id, user_id) DO UPDATE SET
                name = excluded.name,
                username = COALESCE(excluded.username, chat_members.username)
            """,
            (chat_id, user_id, name, norm_u),
        )


def remember_chat_member(
    chat_id: int,
    user_id: int,
    name: str,
    username: str | None,
    force: bool = False,
) -> None:
    norm_u = username.lower() if username else None
    key = (chat_id, user_id)
    now = time.monotonic()
    cached = chat_members_cache.get(key)
    if (
        not force
        and cached is not None
        and cached[0] == name
        and cached[1] == norm_u
        and now - cached[2] < 600
    ):
        return
    upsert_chat_member(chat_id, user_id, name, username)
    chat_members_cache[key] = (name, norm_u, now)


def remove_chat_member(chat_id: int, user_id: int) -> None:
    chat_members_cache.pop((chat_id, user_id), None)
    with get_db() as conn:
        conn.execute(
            "DELETE FROM chat_members WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        )


def get_chat_members(chat_id: int) -> list[tuple[int, str, str | None]]:
    with get_db() as conn:
        return conn.execute(
            "SELECT user_id, name, username FROM chat_members WHERE chat_id = ?",
            (chat_id,),
        ).fetchall()


def is_chat_allowed(chat_id: int) -> bool:
    return chat_id in allowed_chat_ids


def add_allowed_chat(chat_id: int) -> bool:
    with get_db() as conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO allowed_chats (chat_id) VALUES (?)",
            (chat_id,),
        )
        added = cur.rowcount > 0
    allowed_chat_ids.add(chat_id)
    return added


def remove_allowed_chat(chat_id: int) -> bool:
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM allowed_chats WHERE chat_id = ?",
            (chat_id,),
        )
        removed = cur.rowcount > 0
    allowed_chat_ids.discard(chat_id)
    return removed


def get_allowed_chats_info() -> list[tuple[int, str | None]]:
    with get_db() as conn:
        return conn.execute(
            """
            SELECT a.chat_id, c.title
            FROM allowed_chats a
            LEFT JOIN chats c ON a.chat_id = c.chat_id
            ORDER BY COALESCE(c.title, '') ASC, a.chat_id ASC
            """
        ).fetchall()


def get_larp_state(chat_id: int, user_id: int) -> tuple[float, bool]:
    with get_db() as conn:
        row = conn.execute(
            "SELECT last_larp, extra_larp FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()
        if not row:
            return 0.0, False
        return row[0], bool(row[1])


STAT_TS_COLUMNS = frozenset({
    "last_rob",
    "last_robbed",
    "last_mines",
    "last_bj",
    "last_case",
    "last_wheel",
    "last_dice",
    "last_tower",
    "last_rope",
})


def get_stat_ts(chat_id: int, user_id: int, column: str) -> float:
    if column not in STAT_TS_COLUMNS:
        raise ValueError("Недопустимая колонка")
    with get_db() as conn:
        row = conn.execute(
            f"SELECT {column} FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()
        return row[0] if row else 0.0


def get_larp_level(chat_id: int, user_id: int) -> int:
    with get_db() as conn:
        row = conn.execute(
            "SELECT level FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()
        return row[0] if row else 0


def calc_farm_income(
    level: int, last_claim: float, now_ts: float
) -> tuple[int, int, float, bool]:
    if level <= 0 or level not in FARM_LEVELS:
        return 0, 0, 0.0, False

    rate = FARM_LEVELS[level]["rate"]
    max_cap = rate * FARM_MAX_HOURS

    if last_claim <= 0:
        return 0, max_cap, 3600.0 / rate, False

    elapsed = max(0.0, now_ts - last_claim)
    is_full = elapsed >= FARM_MAX_SECONDS
    capped = min(elapsed, FARM_MAX_SECONDS)

    sec_per_lp = 3600.0 / rate
    claimable = min(
        max_cap, int((capped + 1e-9) // sec_per_lp)
    )

    if is_full or claimable >= max_cap:
        next_lp_in_sec = 0.0
        is_full = True
    else:
        next_lp_in_sec = max(1.0, (claimable + 1) * sec_per_lp - capped)

    return claimable, max_cap, next_lp_in_sec, is_full


def get_farm_state(chat_id: int, user_id: int) -> tuple[int, float]:
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT larpinator_level, larpinator_last_claim
            FROM larp_stats
            WHERE chat_id = ? AND user_id = ?
            """,
            (chat_id, user_id),
        ).fetchone()
        if not row:
            return 0, 0.0
        return int(row[0] or 0), float(row[1] or 0.0)


def claim_farm_db(
    chat_id: int,
    user_id: int,
    name: str,
    username: str | None,
    now_ts: float,
) -> tuple[str, int, int, int, float]:
    norm_u = username.lower() if username else None
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT level, max_level, larpinator_level, larpinator_last_claim
            FROM larp_stats
            WHERE chat_id = ? AND user_id = ?
            """,
            (chat_id, user_id),
        ).fetchone()
        if not row:
            return "not_owned", 0, 0, 0, 0.0

        balance = row[0]
        max_level = row[1]
        level = int(row[2] or 0)
        last_claim = float(row[3] or 0.0)

        if level <= 0:
            return "not_owned", 0, balance, balance, 0.0

        claimable = calc_farm_income(level, last_claim, now_ts)[0]

        if last_claim <= 0:
            conn.execute(
                """
                UPDATE larp_stats
                SET larpinator_last_claim = ?,
                    name = ?,
                    username = COALESCE(?, username)
                WHERE chat_id = ? AND user_id = ?
                """,
                (now_ts, name, norm_u, chat_id, user_id),
            )
            return "nothing", 0, balance, balance, next_lp_in_sec

        if claimable <= 0:
            return "nothing", 0, balance, balance, next_lp_in_sec

        rate = FARM_LEVELS[level]["rate"]
        if is_full:
            new_last_claim = now_ts
        else:
            new_last_claim = last_claim + claimable * (3600.0 / rate)

        new_balance = balance + claimable
        new_max_level = max(max_level, new_balance)
        conn.execute(
            """
            UPDATE larp_stats
            SET level = ?,
                max_level = ?,
                name = ?,
                username = COALESCE(?, username),
                larpinator_last_claim = ?
            WHERE chat_id = ? AND user_id = ?
            """,
            (
                new_balance,
                new_max_level,
                name,
                norm_u,
                new_last_claim,
                chat_id,
                user_id,
            ),
        )
        return "ok", claimable, balance, new_balance, next_lp_in_sec


def buy_or_upgrade_farm_db(
    chat_id: int,
    user_id: int,
    name: str,
    username: str | None,
    now_ts: float,
) -> tuple[str, int, int, int, int, int]:
    norm_u = username.lower() if username else None
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT level, max_level, larpinator_level, larpinator_last_claim
            FROM larp_stats
            WHERE chat_id = ? AND user_id = ?
            """,
            (chat_id, user_id),
        ).fetchone()
        if not row:
            return "insufficient_funds", 0, 1, 0, 0, 0

        balance = row[0]
        max_level = row[1]
        level = int(row[2] or 0)
        last_claim = float(row[3] or 0.0)

        if level >= FARM_MAX_LEVEL:
            return "already_max", level, level, 0, balance, balance

        next_level = level + 1
        price = FARM_LEVELS[next_level]["price"]
        auto_claimed = (
            calc_farm_income(level, last_claim, now_ts)[0] if level > 0 else 0
        )
        gross = balance + auto_claimed
        if gross < price:
            return (
                "insufficient_funds",
                level,
                next_level,
                auto_claimed,
                balance,
                balance,
            )

        new_balance = gross - price
        new_max_level = max(max_level, gross)
        conn.execute(
            """
            UPDATE larp_stats
            SET level = ?,
                max_level = ?,
                larpinator_level = ?,
                larpinator_last_claim = ?,
                name = ?,
                username = COALESCE(?, username)
            WHERE chat_id = ? AND user_id = ?
            """,
            (
                new_balance,
                new_max_level,
                next_level,
                now_ts,
                name,
                norm_u,
                chat_id,
                user_id,
            ),
        )
        return "ok", level, next_level, auto_claimed, balance, new_balance


def get_user_profile(chat_id: int, user_id: int) -> dict | None:
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT
                name, level, max_level, total_lost, larp_count,
                games_won, games_lost, robs_success, robs_failed, stolen_total,
                last_larp, last_rob, last_mines, last_bj, last_case, last_wheel,
                has_booster, extra_larp, last_dice, last_tower, last_rope,
                larpinator_level, larpinator_last_claim
            FROM larp_stats
            WHERE chat_id = ? AND user_id = ?
            """,
            (chat_id, user_id),
        ).fetchone()
        if not row:
            return None

        higher_count = conn.execute(
            "SELECT COUNT(*) FROM larp_stats WHERE chat_id = ? AND level > ?",
            (chat_id, row[1]),
        ).fetchone()[0]
        total_players = conn.execute(
            "SELECT COUNT(*) FROM larp_stats WHERE chat_id = ?",
            (chat_id,),
        ).fetchone()[0]

        return {
            "name": row[0],
            "level": row[1],
            "max_level": max(row[2], row[1]),
            "total_lost": row[3],
            "larp_count": row[4],
            "games_won": row[5],
            "games_lost": row[6],
            "robs_success": row[7],
            "robs_failed": row[8],
            "stolen_total": row[9],
            "last_larp": row[10],
            "last_rob": row[11],
            "last_mines": row[12],
            "last_bj": row[13],
            "last_case": row[14],
            "last_wheel": row[15],
            "has_booster": bool(row[16]),
            "booster_level": min(int(row[16]), 2) if row[16] else 0,
            "extra_larp": bool(row[17]),
            "last_dice": row[18],
            "last_tower": row[19],
            "last_rope": row[20],
            "farm_level": int(row[21] or 0),
            "farm_last_claim": float(row[22] or 0.0),
            "rank": higher_count + 1,
            "total_players": total_players,
        }


def find_user_by_username(chat_id: int, username: str) -> tuple[int, str] | None:
    with get_db() as conn:
        return conn.execute(
            """
            SELECT user_id, name
            FROM larp_stats
            WHERE chat_id = ? AND LOWER(username) = ?
            LIMIT 1
            """,
            (chat_id, username.lower()),
        ).fetchone()


def get_random_rob_targets(
    chat_id: int, robber_id: int, now_ts: float
) -> list[tuple[int, str, str | None]]:
    with get_db() as conn:
        return conn.execute(
            """
            SELECT user_id, name, username
            FROM larp_stats
            WHERE chat_id = ?
              AND user_id != ?
              AND level >= ?
              AND (? - last_robbed) >= ?
            """,
            (chat_id, robber_id, ROB_MIN_BALANCE, now_ts, ROB_VICTIM_COOLDOWN),
        ).fetchall()


def get_user_rank(chat_id: int, user_id: int) -> tuple[int, int]:
    with get_db() as conn:
        row = conn.execute(
            "SELECT level FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()
        if not row:
            return 0, 0

        user_level = row[0]
        higher_count = conn.execute(
            "SELECT COUNT(*) FROM larp_stats WHERE chat_id = ? AND level > ?",
            (chat_id, user_level),
        ).fetchone()[0]
        total_players = conn.execute(
            "SELECT COUNT(*) FROM larp_stats WHERE chat_id = ?",
            (chat_id,),
        ).fetchone()[0]
        return higher_count + 1, total_players


def add_larp(
    chat_id: int,
    user_id: int,
    name: str,
    username: str | None,
    amount: int,
    now_ts: float,
    extra_larp: int = 0,
) -> int:
    norm_username = username.lower() if username else None
    lost = abs(amount) if amount < 0 else 0
    init_max = max(0, amount)
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO larp_stats (
                chat_id, user_id, name, username, level, max_level,
                total_lost, larp_count, last_larp, extra_larp
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            ON CONFLICT(chat_id, user_id) DO UPDATE SET
                level = level + excluded.level,
                max_level = MAX(larp_stats.max_level, larp_stats.level + excluded.level),
                total_lost = larp_stats.total_lost + excluded.total_lost,
                larp_count = larp_stats.larp_count + 1,
                name = excluded.name,
                username = COALESCE(excluded.username, larp_stats.username),
                last_larp = excluded.last_larp,
                extra_larp = excluded.extra_larp
            """,
            (
                chat_id,
                user_id,
                name,
                norm_username,
                amount,
                init_max,
                lost,
                now_ts,
                extra_larp,
            ),
        )
        row = conn.execute(
            "SELECT level FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()
        return row[0]


def transfer_larp(
    chat_id: int,
    sender_id: int,
    sender_name: str,
    sender_username: str | None,
    receiver_id: int,
    receiver_name: str,
    receiver_username: str | None,
    amount: int,
) -> tuple[int, int] | None:
    norm_sender_u = sender_username.lower() if sender_username else None
    norm_receiver_u = receiver_username.lower() if receiver_username else None
    with get_db() as conn:
        row = conn.execute(
            "SELECT level FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, sender_id),
        ).fetchone()
        if not row or row[0] < amount:
            return None

        conn.execute(
            """
            UPDATE larp_stats
            SET level = level - ?, name = ?, username = COALESCE(?, username)
            WHERE chat_id = ? AND user_id = ?
            """,
            (amount, sender_name, norm_sender_u, chat_id, sender_id),
        )
        conn.execute(
            """
            INSERT INTO larp_stats (chat_id, user_id, name, username, level, max_level, last_larp)
            VALUES (?, ?, ?, ?, ?, ?, 0)
            ON CONFLICT(chat_id, user_id) DO UPDATE SET
                level = level + excluded.level,
                max_level = MAX(larp_stats.max_level, larp_stats.level + excluded.level),
                name = excluded.name,
                username = COALESCE(excluded.username, larp_stats.username)
            """,
            (chat_id, receiver_id, receiver_name, norm_receiver_u, amount, amount),
        )
        sender_level = conn.execute(
            "SELECT level FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, sender_id),
        ).fetchone()[0]
        receiver_level = conn.execute(
            "SELECT level FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, receiver_id),
        ).fetchone()[0]
        return sender_level, receiver_level


def rob_attempt(
    chat_id: int,
    robber_id: int,
    robber_name: str,
    robber_username: str | None,
    victim_id: int,
    victim_name: str,
    victim_username: str | None,
    now_ts: float,
) -> dict:
    norm_robber_u = robber_username.lower() if robber_username else None
    norm_victim_u = victim_username.lower() if victim_username else None

    with get_db() as conn:
        r_row = conn.execute(
            "SELECT level FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, robber_id),
        ).fetchone()
        robber_before = r_row[0] if r_row else 0
        if robber_before < ROB_MIN_BALANCE:
            return {
                "error": (
                    f"Чтобы грабить, нужно минимум <b>{ROB_MIN_BALANCE} Lp</b>. "
                    f"Твой баланс: <b>{robber_before} Lp</b>."
                )
            }

        v_row = conn.execute(
            "SELECT level, last_robbed FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, victim_id),
        ).fetchone()
        victim_before = v_row[0] if v_row else 0
        victim_last_robbed = v_row[1] if v_row else 0.0

        if victim_before < ROB_MIN_BALANCE:
            return {
                "error": (
                    f"У этого игрока слишком мало ларпа для ограбления "
                    f"(нужно минимум <b>{ROB_MIN_BALANCE} Lp</b>)."
                )
            }

        elapsed_shield = now_ts - victim_last_robbed
        if elapsed_shield < ROB_VICTIM_COOLDOWN:
            rem = format_remaining(ROB_VICTIM_COOLDOWN - elapsed_shield)
            return {
                "error": (
                    f"🛡 Этого игрока недавно уже ограбили. "
                    f"Снова его можно ограбить через <b>{rem}</b>."
                )
            }

        success_rate = ROB_SUCCESS_CHANCE
        chance_pct = round(success_rate * 100)

        if random.random() < success_rate:
            stolen = min(victim_before, random.randint(ROB_STEAL_MIN, ROB_STEAL_MAX))
            conn.execute(
                """
                UPDATE larp_stats
                SET level = level - ?,
                    total_lost = total_lost + ?,
                    name = ?,
                    username = COALESCE(?, username),
                    last_robbed = ?
                WHERE chat_id = ? AND user_id = ?
                """,
                (stolen, stolen, victim_name, norm_victim_u, now_ts, chat_id, victim_id),
            )
            conn.execute(
                """
                UPDATE larp_stats
                SET level = level + ?,
                    max_level = MAX(max_level, level + ?),
                    robs_success = robs_success + 1,
                    stolen_total = stolen_total + ?,
                    name = ?,
                    username = COALESCE(?, username),
                    last_rob = ?
                WHERE chat_id = ? AND user_id = ?
                """,
                (
                    stolen,
                    stolen,
                    stolen,
                    robber_name,
                    norm_robber_u,
                    now_ts,
                    chat_id,
                    robber_id,
                ),
            )
            return {
                "error": None,
                "success": True,
                "stolen": stolen,
                "robber_before": robber_before,
                "robber_after": robber_before + stolen,
                "victim_before": victim_before,
                "victim_after": victim_before - stolen,
                "chance_pct": chance_pct,
            }

        fine = min(robber_before, random.randint(ROB_FINE_MIN, ROB_FINE_MAX))
        victim_comp = min(fine, max(1, round(fine * ROB_FINE_VICTIM_SHARE)))

        conn.execute(
            """
            UPDATE larp_stats
            SET level = level - ?,
                total_lost = total_lost + ?,
                robs_failed = robs_failed + 1,
                name = ?,
                username = COALESCE(?, username),
                last_rob = ?
            WHERE chat_id = ? AND user_id = ?
            """,
            (fine, fine, robber_name, norm_robber_u, now_ts, chat_id, robber_id),
        )
        conn.execute(
            """
            UPDATE larp_stats
            SET level = level + ?,
                max_level = MAX(max_level, level + ?),
                name = ?,
                username = COALESCE(?, username)
            WHERE chat_id = ? AND user_id = ?
            """,
            (victim_comp, victim_comp, victim_name, norm_victim_u, chat_id, victim_id),
        )
        return {
            "error": None,
            "success": False,
            "fine": fine,
            "victim_comp": victim_comp,
            "robber_before": robber_before,
            "robber_after": robber_before - fine,
            "victim_before": victim_before,
            "victim_after": victim_before + victim_comp,
            "chance_pct": chance_pct,
        }


def settle_rob_chase_caught(
    chat_id: int,
    robber_id: int,
    victim_id: int,
    stolen: int,
) -> tuple[int, int, int]:
    with get_db() as conn:
        robber_level = conn.execute(
            "SELECT level FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, robber_id),
        ).fetchone()[0]
        victim_level = conn.execute(
            "SELECT level FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, victim_id),
        ).fetchone()[0]

        returned = min(stolen, max(1, round(stolen * ROB_CHASE_RETURN_SHARE)))
        robber_after = robber_level - stolen
        victim_after = victim_level + returned

        conn.execute(
            """
            UPDATE larp_stats
            SET level = ?,
                stolen_total = MAX(0, stolen_total - ?)
            WHERE chat_id = ? AND user_id = ?
            """,
            (robber_after, stolen, chat_id, robber_id),
        )
        conn.execute(
            """
            UPDATE larp_stats
            SET level = ?,
                max_level = MAX(max_level, ?),
                total_lost = MAX(0, total_lost - ?)
            WHERE chat_id = ? AND user_id = ?
            """,
            (victim_after, victim_after, returned, chat_id, victim_id),
        )
        return returned, robber_after, victim_after


GAME_COOLDOWN_COLUMNS = ("last_mines", "last_tower", "last_rope", "last_bj")


def start_game_db(
    chat_id: int,
    user_id: int,
    name: str,
    username: str | None,
    amount: int,
    now_ts: float,
    cooldown_col: str,
) -> int | None:
    if cooldown_col not in GAME_COOLDOWN_COLUMNS:
        raise ValueError("Недопустимая колонка кулдауна")

    norm_u = username.lower() if username else None
    with get_db() as conn:
        row = conn.execute(
            "SELECT level FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()
        if not row or row[0] < amount:
            return None

        before = row[0]
        conn.execute(
            f"""
            UPDATE larp_stats
            SET level = level - ?, name = ?, username = COALESCE(?, username), {cooldown_col} = ?
            WHERE chat_id = ? AND user_id = ?
            """,
            (amount, name, norm_u, now_ts, chat_id, user_id),
        )
        return before


def credit_payout_db(
    chat_id: int,
    user_id: int,
    name: str,
    amount: int,
    count_win: bool = True,
) -> int:
    win_inc = 1 if count_win else 0
    with get_db() as conn:
        conn.execute(
            """
            UPDATE larp_stats
            SET level = level + ?,
                max_level = MAX(max_level, level + ?),
                games_won = games_won + ?,
                name = ?
            WHERE chat_id = ? AND user_id = ?
            """,
            (amount, amount, win_inc, name, chat_id, user_id),
        )
        return conn.execute(
            "SELECT level FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()[0]


def record_game_loss_db(chat_id: int, user_id: int, lost_amount: int) -> None:
    with get_db() as conn:
        conn.execute(
            """
            UPDATE larp_stats
            SET games_lost = games_lost + 1,
                total_lost = total_lost + ?
            WHERE chat_id = ? AND user_id = ?
            """,
            (lost_amount, chat_id, user_id),
        )


CASINO_COOLDOWN_COLUMNS = ("last_case", "last_wheel", "last_dice")


def apply_casino_round_db(
    chat_id: int,
    user_id: int,
    name: str,
    username: str | None,
    price: int,
    payout: int,
    cooldown_column: str,
    now_ts: float,
) -> int | None:
    if cooldown_column not in CASINO_COOLDOWN_COLUMNS:
        raise ValueError("Недопустимая колонка кулдауна")

    net = payout - price
    norm_u = username.lower() if username else None
    win_inc = 1 if net > 0 else 0
    loss_inc = 1 if net < 0 else 0
    lost_inc = -net if net < 0 else 0

    with get_db() as conn:
        row = conn.execute(
            "SELECT level FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()
        if not row or row[0] < price:
            return None

        before = row[0]
        conn.execute(
            f"""
            UPDATE larp_stats
            SET level = level + ?,
                max_level = MAX(max_level, level + ?),
                games_won = games_won + ?,
                games_lost = games_lost + ?,
                total_lost = total_lost + ?,
                name = ?,
                username = COALESCE(?, username),
                {cooldown_column} = ?
            WHERE chat_id = ? AND user_id = ?
            """,
            (
                net,
                net,
                win_inc,
                loss_inc,
                lost_inc,
                name,
                norm_u,
                now_ts,
                chat_id,
                user_id,
            ),
        )
        return before


def settle_duel(
    chat_id: int,
    winner_id: int,
    winner_name: str,
    loser_id: int,
    loser_name: str,
    amount: int,
) -> tuple[int, int]:
    with get_db() as conn:
        conn.execute(
            """
            UPDATE larp_stats
            SET level = level + ?,
                max_level = MAX(max_level, level + ?),
                games_won = games_won + 1,
                name = ?
            WHERE chat_id = ? AND user_id = ?
            """,
            (amount, amount, winner_name, chat_id, winner_id),
        )
        conn.execute(
            """
            UPDATE larp_stats
            SET level = level - ?,
                total_lost = total_lost + ?,
                games_lost = games_lost + 1,
                name = ?
            WHERE chat_id = ? AND user_id = ?
            """,
            (amount, amount, loser_name, chat_id, loser_id),
        )
        winner_level = conn.execute(
            "SELECT level FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, winner_id),
        ).fetchone()[0]
        loser_level = conn.execute(
            "SELECT level FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, loser_id),
        ).fetchone()[0]
        return winner_level, loser_level


def settle_roulette(
    chat_id: int,
    winner: dict,
    losers: list[dict],
    amount: int,
) -> tuple[tuple[int, int], list[tuple[str, int, int]]]:
    total_gain = amount * len(losers)
    loser_results = []

    with get_db() as conn:
        w_before = conn.execute(
            "SELECT level FROM larp_stats WHERE chat_id = ? AND user_id = ?",
            (chat_id, winner["id"]),
        ).fetchone()[0]
        conn.execute(
            """
            UPDATE larp_stats
            SET level = level + ?,
                max_level = MAX(max_level, level + ?),
                games_won = games_won + 1,
                name = ?
            WHERE chat_id = ? AND user_id = ?
            """,
            (total_gain, total_gain, winner["name"], chat_id, winner["id"]),
        )
        w_after = w_before + total_gain

        for loser in losers:
            l_before = conn.execute(
                "SELECT level FROM larp_stats WHERE chat_id = ? AND user_id = ?",
                (chat_id, loser["id"]),
            ).fetchone()[0]
            conn.execute(
                """
                UPDATE larp_stats
                SET level = level - ?,
                    total_lost = total_lost + ?,
                    games_lost = games_lost + 1,
                    name = ?
                WHERE chat_id = ? AND user_id = ?
                """,
                (amount, amount, loser["name"], chat_id, loser["id"]),
            )
            loser_results.append((loser["name"], l_before, l_before - amount))

    return (w_before, w_after), loser_results


def get_top_larpers(chat_id: int, limit: int = 10) -> list[tuple[str, int]]:
    with get_db() as conn:
        return conn.execute(
            """
            SELECT name, level
            FROM larp_stats
            WHERE chat_id = ?
            ORDER BY level DESC
            LIMIT ?
            """,
            (chat_id, limit),
        ).fetchall()


def get_stats() -> tuple[list[tuple[str, int]], int]:
    with get_db() as conn:
        chats = conn.execute(
            """
            SELECT c.title, COUNT(l.user_id) AS players
            FROM chats c
            LEFT JOIN larp_stats l ON c.chat_id = l.chat_id
            GROUP BY c.chat_id, c.title
            ORDER BY players DESC, c.title ASC
            """
        ).fetchall()
        total_users = conn.execute(
            "SELECT COUNT(DISTINCT user_id) FROM larp_stats"
        ).fetchone()[0]
        return chats, total_users


def roll_event() -> dict | None:
    if random.random() >= EVENT_CHANCE:
        return None
    with get_db() as conn:
        row = conn.execute(
            "SELECT text, bonus FROM events ORDER BY RANDOM() LIMIT 1"
        ).fetchone()
    if not row:
        return None
    return {"text": row[0], "bonus": row[1]}


def format_delta(amount: int) -> str:
    if amount > 0:
        return f"+{amount} Lp"
    return f"{amount} Lp"


def format_remaining(seconds: float) -> str:
    total_sec = max(1, math.ceil(seconds))
    if total_sec >= 3600:
        hours, rem = divmod(total_sec, 3600)
        mins = rem // 60
        if mins > 0:
            return f"{hours} ч. {mins} мин."
        return f"{hours} ч."

    mins, secs = divmod(total_sec, 60)
    if mins > 0 and secs > 0:
        return f"{mins} мин. {secs} сек."
    if mins > 0:
        return f"{mins} мин."
    return f"{secs} сек."


def format_cd_status(last_ts: float, cooldown: int, now_ts: float) -> str:
    elapsed = now_ts - last_ts
    if elapsed >= cooldown:
        return "✅"
    return f"{format_remaining(cooldown - elapsed)}"


def format_uptime(seconds: float) -> str:
    total = int(seconds)
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    mins, secs = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days} дн.")
    if hours:
        parts.append(f"{hours} ч.")
    if mins:
        parts.append(f"{mins} мин.")
    parts.append(f"{secs} сек.")
    return " ".join(parts)


async def delete_message_safe(bot: Bot, chat_id: int, message_id: int) -> None:
    with suppress(TelegramAPIError):
        await bot.delete_message(chat_id, message_id)


def schedule_delete_by_id(bot: Bot, chat_id: int, message_id: int) -> None:
    task = asyncio.create_task(delete_message_safe(bot, chat_id, message_id))
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)


async def delete_later(msg: Message, delay: int) -> None:
    await asyncio.sleep(delay)
    with suppress(TelegramAPIError):
        await msg.delete()


def schedule_delete(msg: Message, delay: int) -> None:
    task = asyncio.create_task(delete_later(msg, delay))
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)


WARN_REPEAT_SECONDS = 15


def _warn_key(message: Message, scope: str, per_chat: bool = True) -> tuple:
    chat_id = message.chat.id if per_chat else 0
    return scope, chat_id, message.from_user.id


async def send_temp_warn(
    message: Message,
    bot: Bot,
    scope: str,
    text: str,
    *,
    per_chat: bool = True,
    delete_previous: bool = True,
    now: float | None = None,
) -> None:
    key = _warn_key(message, scope, per_chat)
    now = time.monotonic() if now is None else now
    last = _warn_last.get(key)
    if last is not None and now - last < WARN_REPEAT_SECONDS:
        return
    _warn_last[key] = now
    if delete_previous:
        prev_id = _warn_msg_id.pop(key, None)
        if prev_id:
            schedule_delete_by_id(bot, message.chat.id, prev_id)
    warn_msg = await message.reply(text)
    if delete_previous:
        _warn_msg_id[key] = warn_msg.message_id
    schedule_delete(warn_msg, WARN_DELETE_AFTER)


def clear_temp_warn(bot: Bot, scope: str, chat_id: int, user_id: int) -> None:
    key = (scope, chat_id, user_id)
    _warn_last.pop(key, None)
    prev_id = _warn_msg_id.pop(key, None)
    if prev_id:
        schedule_delete_by_id(bot, chat_id, prev_id)


async def react_sleep(message: Message) -> None:
    with suppress(TelegramAPIError):
        await message.react([ReactionTypeEmoji(emoji="😴")])


async def send_cooldown_reply(
    message: Message,
    bot: Bot,
    target: str,
    remaining: float,
) -> None:
    if not message.from_user:
        await react_sleep(message)
        return

    chat_id = message.chat.id
    user_key = (chat_id, message.from_user.id)
    now = time.monotonic()

    if user_key in last_cd_reply and now - last_cd_reply[user_key] < CD_TEXT_COOLDOWN:
        await react_sleep(message)
        return

    last_cd_reply[user_key] = now
    prev_id = last_cd_msg_id.pop(user_key, None)
    if prev_id:
        schedule_delete_by_id(bot, chat_id, prev_id)

    label = MENU_COOLDOWN_LABELS.get(target, "Команда на кулдауне, осталось")
    sent = await message.reply(f"⏳ {label} <b>{format_remaining(remaining)}</b>")
    last_cd_msg_id[user_key] = sent.message_id


MENU_COOLDOWN_LABELS = {
    "larp": "Снова ларпить можно через",
    "profile": "Профиль снова можно открыть через",
    "top": "Топ снова можно открыть через",
    "menu": "Меню снова можно открыть через",
    "boost": "Магазин усилителя снова доступен через",
    "farm": "Меню фермы снова доступно через",
    "mines": "Снова играть в мины можно через",
    "bj": "Снова играть в очко можно через",
    "case": "Снова открывать кейсы можно через",
    "wheel": "Снова крутить колесо можно через",
    "dice": "Снова играть в кости можно через",
    "tower": "Снова играть в башню можно через",
    "rope": "Снова лезть по верёвке можно через",
    "duel": "Новую дуэль можно бросить через",
    "rr": "Новую рулетку можно запустить через",
    "rob": "Снова грабить можно через",
}


def get_cooldown_remaining(target: str, chat_id: int, user_id: int) -> float:
    key = (chat_id, user_id)
    now_ts = time.time()
    now_mono = time.monotonic()

    if target == "larp":
        last_ts, has_extra = get_larp_state(chat_id, user_id)
        if has_extra:
            return 0.0
        return max(0.0, LARP_COOLDOWN - (now_ts - last_ts))

    db_based = {
        "rob": ("last_rob", ROB_COOLDOWN),
        "mines": ("last_mines", MINES_COOLDOWN),
        "bj": ("last_bj", BJ_COOLDOWN),
        "case": ("last_case", CASE_COOLDOWN),
        "wheel": ("last_wheel", WHEEL_COOLDOWN),
        "dice": ("last_dice", DICE_COOLDOWN),
        "tower": ("last_tower", TOWER_COOLDOWN),
        "rope": ("last_rope", ROPE_COOLDOWN),
    }
    if target in db_based:
        column, cooldown = db_based[target]
        return max(0.0, cooldown - (now_ts - get_stat_ts(chat_id, user_id, column)))

    mono_based = {
        "profile": (last_profile.get(key), PROFILE_COOLDOWN),
        "top": (last_top.get(chat_id), TOP_COOLDOWN),
        "boost": (last_boost.get(key), BOOST_COOLDOWN),
        "farm": (last_farm.get(key), FARM_COOLDOWN),
        "duel": (last_dep.get(key), DEP_COOLDOWN),
        "rr": (last_rr.get(key), RR_COOLDOWN),
    }
    if target in mono_based:
        last, cooldown = mono_based[target]
        if last is None:
            return 0.0
        return max(0.0, cooldown - (now_mono - last))

    return 0.0


def cleanup_expired_duels(now: float) -> None:
    expired = [
        duel_id
        for duel_id, duel in active_duels.items()
        if now - duel["created_at"] >= DEP_EXPIRE_SECONDS
    ]
    for duel_id in expired:
        active_duels.pop(duel_id, None)


def cleanup_expired_roulettes(now: float) -> None:
    expired = [
        game_id
        for game_id, game in active_roulettes.items()
        if game["stage"] != "playing" and now - game["created_at"] >= RR_EXPIRE_SECONDS
    ]
    for game_id in expired:
        active_roulettes.pop(game_id, None)


def cleanup_expired_mines(now: float) -> None:
    expired = [
        game_id
        for game_id, game in active_mines.items()
        if game["stage"] == "choosing_mines" and now - game["created_at"] >= MINES_TIMEOUT
    ]
    for game_id in expired:
        active_mines.pop(game_id, None)


def cleanup_expired_towers(now: float) -> None:
    expired = [
        game_id
        for game_id, game in active_towers.items()
        if game["stage"] == "choosing_mode" and now - game["created_at"] >= TOWER_TIMEOUT
    ]
    for game_id in expired:
        active_towers.pop(game_id, None)


def cleanup_expired_confirmations(now: float) -> None:
    expired = [
        conf_id
        for conf_id, conf in pending_all_confirmations.items()
        if now - conf["created_at"] >= CONFIRM_EXPIRE_SECONDS
    ]
    for conf_id in expired:
        pending_all_confirmations.pop(conf_id, None)


def has_pending_confirmation(chat_id: int, user_id: int) -> bool:
    return any(
        c["chat_id"] == chat_id and c["user_id"] == user_id
        for c in pending_all_confirmations.values()
    )


async def confirm_timeout_worker(bot: Bot, conf_id: str, delay: int) -> None:
    await asyncio.sleep(delay)
    conf = pending_all_confirmations.pop(conf_id, None)
    if not conf or not conf.get("message_id"):
        return

    with suppress(TelegramAPIError):
        await bot.edit_message_text(
            chat_id=conf["chat_id"],
            message_id=conf["message_id"],
            text="⌛ Время на подтверждение истекло.",
            reply_markup=None,
        )


def schedule_confirm_timeout(bot: Bot, conf_id: str, delay: int) -> None:
    task = asyncio.create_task(confirm_timeout_worker(bot, conf_id, delay))
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)


ACTIVE_GAME_ORDER = (
    "roulette",
    "mines",
    "bj",
    "case",
    "tower",
    "rope",
    "dice",
    "chase",
)

BLOCK_TEXTS = {
    "command": {
        "roulette": "Сначала закончи игру в русскую рулетку.",
        "mines": "Сначала закончи игру в мины.",
        "bj": "Сначала закончи игру в очко.",
        "case": "Сначала заверши выбор кейса.",
        "tower": "Сначала закончи игру в башню.",
        "rope": "Сначала закончи игру в верёвку.",
        "dice": "Сначала дождись броска костей.",
        "chase": "Сначала скройся от погони после ограбления!",
    },
    "give": {
        "roulette": "Нельзя переводить ларп, пока ты участвуешь в русской рулетке.",
        "mines": "Нельзя переводить ларп, пока ты играешь в мины.",
        "bj": "Нельзя переводить ларп, пока ты играешь в очко.",
        "tower": "Нельзя переводить ларп, пока ты играешь в башню.",
        "rope": "Нельзя переводить ларп, пока ты лезешь по верёвке.",
        "dice": "Нельзя переводить ларп, пока бросаются кости.",
        "chase": "Нельзя переводить ларп, пока за тобой идёт погоня!",
    },
    "victim": {
        "roulette": "Этот игрок сейчас играет в русскую рулетку — подожди окончания игры.",
        "mines": "Этот игрок сейчас играет в мины — подожди окончания игры.",
        "bj": "Этот игрок сейчас играет в очко — подожди окончания игры.",
        "case": "Этот игрок сейчас выбирает кейс — подожди, пока он закончит.",
        "tower": "Этот игрок сейчас проходит башню — подожди окончания игры.",
        "rope": "Этот игрок сейчас лезет по верёвке — подожди окончания игры.",
        "dice": "Этот игрок сейчас бросает кости — подожди окончания броска.",
    },
}


def find_active_game(
    chat_id: int,
    user_id: int,
    skip: tuple[str, ...] = (),
    only: str | None = None,
) -> str | None:
    checks = {
        "roulette": lambda: any(
            game["chat_id"] == chat_id
            and (
                game["creator_id"] == user_id
                or any(p["id"] == user_id for p in game["players"])
            )
            for game in active_roulettes.values()
        ),
        "mines": lambda: any(
            game["chat_id"] == chat_id and game["user_id"] == user_id
            for game in active_mines.values()
        ),
        "bj": lambda: any(
            game["chat_id"] == chat_id and game["user_id"] == user_id
            for game in active_bj.values()
        ),
        "case": lambda: any(
            game["chat_id"] == chat_id and game["user_id"] == user_id
            for game in active_cases.values()
        ),
        "tower": lambda: any(
            game["chat_id"] == chat_id and game["user_id"] == user_id
            for game in active_towers.values()
        ),
        "rope": lambda: any(
            game["chat_id"] == chat_id and game["user_id"] == user_id
            for game in active_ropes.values()
        ),
        "dice": lambda: (chat_id, user_id) in active_dice,
        "chase": lambda: any(
            chase["chat_id"] == chat_id
            and chase["robber_id"] == user_id
            and time.monotonic() - chase["created_at"] < ROB_CHASE_TIMEOUT
            for chase in active_chases.values()
        ),
    }
    for key in (only,) if only else ACTIVE_GAME_ORDER:
        if key not in skip and checks[key]():
            return key
    return None


def get_active_block_reason(
    chat_id: int,
    user_id: int,
    *,
    skip: tuple[str, ...] = (),
    style: str = "command",
) -> str | None:
    game = find_active_game(chat_id, user_id, skip)
    if game is None:
        return None
    if style == "exclaim":
        return BLOCK_TEXTS["command"][game].rstrip(".!") + "!"
    return BLOCK_TEXTS[style][game]


async def rob_chase_timeout_worker(bot: Bot, chase_id: str, delay: int) -> None:
    await asyncio.sleep(delay)
    chase = active_chases.pop(chase_id, None)
    if not chase or not chase.get("message_id"):
        return

    with suppress(TelegramAPIError):
        await bot.edit_message_text(
            chat_id=chase["chat_id"],
            message_id=chase["message_id"],
            text=chase["base_text"] + "\n\n💨 <i>Вор успешно скрылся с добычей.</i>",
            reply_markup=None,
        )


def schedule_rob_chase_timeout(bot: Bot, chase_id: str, delay: int) -> None:
    task = asyncio.create_task(rob_chase_timeout_worker(bot, chase_id, delay))
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)


def create_bj_deck() -> list[tuple[str, str]]:
    deck = [(rank, suit) for suit in BJ_SUITS for rank in BJ_RANKS]
    random.shuffle(deck)
    return deck


def bj_card_points(hand: list[tuple[str, str]]) -> tuple[list[int], int]:
    face_values = {"J": 2, "Q": 3, "K": 4}
    values = []
    ace_indexes = []
    for i, (rank, _) in enumerate(hand):
        if rank in face_values:
            values.append(face_values[rank])
        elif rank == "A":
            values.append(11)
            ace_indexes.append(i)
        else:
            values.append(int(rank))

    total = sum(values)
    for idx in ace_indexes:
        if total <= 21:
            break
        values[idx] = 1
        total -= 10
    return values, total


def bj_hand_value(hand: list[tuple[str, str]]) -> int:
    return bj_card_points(hand)[1]


def format_bj_cards(hand: list[tuple[str, str]]) -> str:
    values, total = bj_card_points(hand)
    cards = "  ".join(
        f"<code>{BJ_RANK_NAMES.get(r, r)}{s}</code>" for r, s in hand
    )
    if len(values) > 1:
        expr = " + ".join(map(str, values))
        return f"{cards}\n<i>({expr} = {total})</i>"
    return cards


def format_bj_board(game: dict) -> tuple[str, InlineKeyboardMarkup]:
    game_id = game["game_id"]
    safe_name = html.escape(game["user_name"])
    p_val = bj_hand_value(game["player_hand"])
    d_open_val = bj_hand_value(game["dealer_hand"])

    text = (
        f"🃏 <b>Очко (21)</b> | Игрок: <b>{safe_name}</b>\n"
        f"Ставка: <b>{game['amount']} Lp</b>\n\n"
        f"🎩 <b>Дилер</b> ({d_open_val}):\n"
        f"{format_bj_cards(game['dealer_hand'])}\n\n"
        f"👤 <b>Твои карты</b> ({p_val}):\n"
        f"{format_bj_cards(game['player_hand'])}"
    )

    buttons = [
        [
            InlineKeyboardButton(text="🃏 Ещё", callback_data=f"bj_hit:{game_id}"),
            InlineKeyboardButton(text="✋ Хватит", callback_data=f"bj_stand:{game_id}"),
        ]
    ]

    return text, InlineKeyboardMarkup(inline_keyboard=buttons)


async def resolve_bj_game(
    bot: Bot,
    game: dict,
    auto_stand: bool = False,
) -> None:
    chat_id = game["chat_id"]
    message_id = game.get("message_id")
    if not message_id:
        return

    deck = game["deck"]
    dealer_hand = game["dealer_hand"]
    player_hand = game["player_hand"]

    while bj_hand_value(dealer_hand) < 17 and deck:
        dealer_hand.append(deck.pop())

    p_val = bj_hand_value(player_hand)
    d_val = bj_hand_value(dealer_hand)
    amount = game["amount"]
    balance_before = game["balance_before"]
    safe_name = html.escape(game["user_name"])

    note = ""
    if auto_stand:
        note = "⏰ <i>Время вышло — ход передан дилеру автоматически.</i>\n"

    if d_val > 21 or p_val > d_val:
        payout = amount * 2
        new_balance = credit_payout_db(
            chat_id, game["user_id"], game["user_name"], payout, count_win=True
        )
        reason = "У дилера перебор!" if d_val > 21 else "Ты обыграл дилера!"
        outcome_line = (
            f"🏆 <b>Победа! {reason}</b>\n"
            f"💰 Выплата: <b>{payout} Lp</b> (<b>+{amount} Lp</b>)"
        )
    elif p_val == d_val:
        new_balance = credit_payout_db(
            chat_id, game["user_id"], game["user_name"], amount, count_win=False
        )
        outcome_line = (
            f"🤝 <b>Ничья!</b>\n"
            f"💰 Ставка возвращена: <b>{amount} Lp</b>"
        )
    else:
        record_game_loss_db(chat_id, game["user_id"], amount)
        new_balance = get_larp_level(chat_id, game["user_id"])
        outcome_line = (
            f"💀 <b>Дилер победил!</b>\n"
            f"💸 Проигрыш: <b>-{amount} Lp</b>"
        )

    text = (
        f"🃏 <b>Очко (21)</b> | Игрок: <b>{safe_name}</b>\n"
        f"Ставка: <b>{amount} Lp</b>\n"
        f"{note}\n"
        f"🎩 <b>Дилер</b> ({d_val}):\n"
        f"{format_bj_cards(dealer_hand)}\n\n"
        f"👤 <b>Твои карты</b> ({p_val}):\n"
        f"{format_bj_cards(player_hand)}\n\n"
        f"{outcome_line}\n"
        f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
    )
    with suppress(TelegramAPIError):
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=text,
            reply_markup=None,
        )


async def bj_timeout_worker(
    bot: Bot, game_id: str, action_token: str, delay: int
) -> None:
    await asyncio.sleep(delay)
    game = active_bj.get(game_id)
    if not game or game.get("action_token") != action_token or game.get("locked"):
        return

    game = active_bj.pop(game_id, None)
    if not game:
        return

    await resolve_bj_game(bot, game, auto_stand=True)


def schedule_bj_timeout(bot: Bot, game: dict, delay: int = BJ_TIMEOUT) -> None:
    token = secrets.token_hex(4)
    game["action_token"] = token
    task = asyncio.create_task(
        bj_timeout_worker(bot, game["game_id"], token, delay)
    )
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)


def calc_mines_multiplier(mines_count: int, opened_count: int) -> float:
    if opened_count <= 0:
        return 1.0
    mult = 1.0
    for i in range(opened_count):
        mult *= (MINES_GRID_SIZE - i) / (MINES_GRID_SIZE - mines_count - i)
    return max(1.01, round(mult * (1.0 - MINES_HOUSE_EDGE), 2))


def format_mines_config_message(
    game_id: str, user_name: str, amount: int
) -> tuple[str, InlineKeyboardMarkup]:
    safe_name = html.escape(user_name)
    text = (
        f"💣 <b>Мины</b> | Игрок: <b>{safe_name}</b>\n"
        f"Ставка: <b>{amount} Lp</b> | Поле: <b>{MINES_GRID_DIM}×{MINES_GRID_DIM}</b>\n"
        f"Вывод выигрыша доступен со <b>{MINES_MIN_CASHOUT_MOVES}-го хода</b>.\n\n"
        f"Выбери количество мин (больше мин — выше множитель):"
    )
    option_buttons = []
    for m in MINES_OPTIONS:
        min_mult = calc_mines_multiplier(m, MINES_MIN_CASHOUT_MOVES)
        option_buttons.append(
            InlineKeyboardButton(
                text=f"{m} (от x{min_mult:.2f})",
                callback_data=f"mines_cfg:{game_id}:{m}",
            )
        )
    if len(option_buttons) <= 3:
        rows = [option_buttons]
    else:
        rows = [
            option_buttons[i : i + 2] for i in range(0, len(option_buttons), 2)
        ]
    rows.append(
        [
            InlineKeyboardButton(
                text="❌ Отмена",
                callback_data=f"mines_cancel:{game_id}",
            )
        ]
    )
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


def render_mines_reveal(
    mines: set[int], opened: set[int], exploded_idx: int | None = None
) -> str:
    rows = []
    for r in range(MINES_GRID_DIM):
        row_cells = []
        for c in range(MINES_GRID_DIM):
            idx = r * MINES_GRID_DIM + c
            if idx == exploded_idx:
                row_cells.append("💥")
            elif idx in mines:
                row_cells.append("💣")
            elif idx in opened:
                row_cells.append("💎")
            else:
                row_cells.append("⬜")
        rows.append("".join(row_cells))
    return "\n".join(rows)


def format_mines_board(game: dict) -> tuple[str, InlineKeyboardMarkup]:
    game_id = game["game_id"]
    safe_name = html.escape(game["user_name"])
    amount = game["amount"]
    mines_count = game["mines_count"]
    opened = game["opened"]
    opened_count = len(opened)
    total_safe = MINES_GRID_SIZE - mines_count

    current_mult = calc_mines_multiplier(mines_count, opened_count)
    current_payout = round(amount * current_mult) if opened_count > 0 else amount
    next_mult = (
        calc_mines_multiplier(mines_count, opened_count + 1)
        if opened_count < total_safe
        else current_mult
    )

    lines = [
        f"💣 <b>Мины</b> | Игрок: <b>{safe_name}</b>",
        f"Ставка: <b>{amount} Lp</b> | Мин на поле: <b>{mines_count}</b>",
        f"Открыто: <b>{opened_count}/{total_safe}</b>",
    ]
    if opened_count >= MINES_MIN_CASHOUT_MOVES:
        lines.append(
            f"Текущий выигрыш: <b>{current_payout} Lp</b> (x{current_mult:.2f})"
        )
    elif opened_count > 0:
        left = MINES_MIN_CASHOUT_MOVES - opened_count
        lines.append(
            f"🔒 Вывод со {MINES_MIN_CASHOUT_MOVES}-го хода (открой ещё <b>{left}</b>)"
        )
    lines.append(f"Следующая клетка: <b>x{next_mult:.2f}</b>")

    keyboard_rows = []
    for r in range(MINES_GRID_DIM):
        row = []
        for c in range(MINES_GRID_DIM):
            idx = r * MINES_GRID_DIM + c
            cell_label = "💎" if idx in opened else "⬜"
            row.append(
                InlineKeyboardButton(
                    text=cell_label,
                    callback_data=f"mines_open:{game_id}:{idx}",
                )
            )
        keyboard_rows.append(row)

    if opened_count >= MINES_MIN_CASHOUT_MOVES:
        keyboard_rows.append(
            [
                InlineKeyboardButton(
                    text=f"💰 Забрать {current_payout} Lp (x{current_mult:.2f})",
                    callback_data=f"mines_cashout:{game_id}",
                )
            ]
        )

    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=keyboard_rows)


async def mines_timeout_worker(
    bot: Bot, game_id: str, action_token: str, delay: int
) -> None:
    await asyncio.sleep(delay)
    game = active_mines.get(game_id)
    if not game or game.get("action_token") != action_token:
        return

    game = active_mines.pop(game_id, None)
    if not game or not game.get("message_id"):
        return

    chat_id = game["chat_id"]
    message_id = game["message_id"]
    safe_name = html.escape(game["user_name"])

    if game["stage"] == "choosing_mines":
        with suppress(TelegramAPIError):
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text="⌛ Время на выбор количества мин истекло.",
                reply_markup=None,
            )
        return

    opened_count = len(game["opened"])
    amount = game["amount"]
    balance_before = game["balance_before"]
    reveal = render_mines_reveal(game["mines"], game["opened"])

    if opened_count >= MINES_MIN_CASHOUT_MOVES:
        mult = calc_mines_multiplier(game["mines_count"], opened_count)
        payout = round(amount * mult)
        new_balance = credit_payout_db(
            chat_id, game["user_id"], game["user_name"], payout, count_win=True
        )
        profit = payout - amount
        text = (
            f"⏰ <b>Время вышло — выигрыш забран автоматически!</b>\n"
            f"Игрок: <b>{safe_name}</b> | Мин: <b>{game['mines_count']}</b> | x{mult:.2f}\n\n"
            f"{reveal}\n\n"
            f"💰 Выплата: <b>{payout} Lp</b> ({format_delta(profit)})\n"
            f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
        )
    elif opened_count == 0:
        new_balance = credit_payout_db(
            chat_id, game["user_id"], game["user_name"], amount, count_win=False
        )
        text = (
            f"⌛ <b>Время игры в мины истекло</b>\n"
            f"Игрок <b>{safe_name}</b> не открыл ни одной клетки — ставка <b>{amount} Lp</b> возвращена.\n"
            f"Баланс: <b>{new_balance} Lp</b>"
        )
    else:
        record_game_loss_db(chat_id, game["user_id"], amount)
        new_balance = get_larp_level(chat_id, game["user_id"])
        text = (
            f"⌛ <b>Время игры в мины истекло</b>\n"
            f"Игрок <b>{safe_name}</b> не дошёл до {MINES_MIN_CASHOUT_MOVES}-го хода — "
            f"ставка <b>{amount} Lp</b> сгорела.\n\n"
            f"{reveal}\n\n"
            f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
        )

    with suppress(TelegramAPIError):
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=text,
            reply_markup=None,
        )


def schedule_mines_timeout(bot: Bot, game: dict, delay: int = MINES_TIMEOUT) -> None:
    token = secrets.token_hex(4)
    game["action_token"] = token
    task = asyncio.create_task(
        mines_timeout_worker(bot, game["game_id"], token, delay)
    )
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)


def calc_tower_multiplier(mode: str, passed_floors: int) -> float:
    if passed_floors <= 0:
        return 1.0
    cfg = TOWER_MODES[mode]
    doors = cfg["doors"]
    traps = cfg["traps"]
    mult = 1.0
    for i in range(passed_floors):
        mult *= doors[i] / (doors[i] - traps)
    return round(mult * (1.0 - TOWER_HOUSE_EDGE), 2)


def render_tower_reveal(
    game: dict, exploded: tuple[int, int] | None = None
) -> str:
    cfg = TOWER_MODES.get(game.get("mode", "tower"), TOWER_MODES["tower"])
    doors = cfg["doors"]
    lines = []
    for floor in range(len(doors), 0, -1):
        trap_door = game["traps"][floor - 1]
        cells = []
        for door in range(doors[floor - 1]):
            if exploded == (floor, door):
                cells.append("💥")
            elif door == trap_door:
                cells.append("💣")
            elif floor <= game["floor"] and game["opened"].get(floor) == door:
                cells.append("💎")
            else:
                cells.append("⬜")
        lines.append(f"{floor}| " + "".join(cells))
    return "\n".join(lines)


def format_tower_board(game: dict) -> tuple[str, InlineKeyboardMarkup]:
    game_id = game["game_id"]
    mode = game.get("mode", "tower")
    cfg = TOWER_MODES.get(mode, TOWER_MODES["tower"])
    doors = cfg["doors"]
    total_floors = len(doors)
    min_cashout_floor = cfg.get("min_cashout_floor", TOWER_MIN_CASHOUT_FLOOR)
    safe_name = html.escape(game["user_name"])
    amount = game["amount"]
    passed = game["floor"]
    current_floor = passed + 1

    lines = [
        f"{cfg['emoji']} <b>{cfg['name']}</b> | Игрок: <b>{safe_name}</b>",
        f"Ставка: <b>{amount} Lp</b> | Этаж: <b>{passed}/{total_floors}</b>",
    ]
    if passed >= min_cashout_floor:
        mult = calc_tower_multiplier(mode, passed)
        payout = round(amount * mult)
        lines.append(f"Текущий выигрыш: <b>{payout} Lp</b> (x{mult:.2f})")
    elif passed > 0:
        left = min_cashout_floor - passed
        lines.append(
            f"🔒 Вывод со {min_cashout_floor}-го этажа (пройди ещё {left})"
        )
    else:
        lines.append("Выбери одну из дверей на текущем этаже:")
    if passed < total_floors:
        next_mult = calc_tower_multiplier(mode, passed + 1)
        lines.append(f"Следующий этаж: <b>x{next_mult:.2f}</b>")

    rows = []
    for floor in range(total_floors, 0, -1):
        row = []
        for door in range(doors[floor - 1]):
            callback_data = f"tower_open:{game_id}:{floor}:{door}"
            if floor == current_floor:
                label = "🚪"
            elif floor <= passed:
                label = "💎" if game["opened"].get(floor) == door else "⬜"
            else:
                label = "🔒"
            row.append(
                InlineKeyboardButton(text=label, callback_data=callback_data)
            )
        rows.append(row)

    if passed >= min_cashout_floor:
        mult = calc_tower_multiplier(mode, passed)
        payout = round(amount * mult)
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"💰 Забрать {payout} Lp (x{mult:.2f})",
                    callback_data=f"tower_cashout:{game_id}",
                )
            ]
        )

    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


async def tower_timeout_worker(
    bot: Bot, game_id: str, action_token: str, delay: int
) -> None:
    await asyncio.sleep(delay)
    game = active_towers.get(game_id)
    if (
        not game
        or game.get("action_token") != action_token
        or game.get("locked")
    ):
        return

    game = active_towers.pop(game_id, None)
    if not game or not game.get("message_id"):
        return

    chat_id = game["chat_id"]
    message_id = game["message_id"]

    if game["stage"] == "choosing_mode":
        with suppress(TelegramAPIError):
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text="⌛ Время на выбор режима истекло.",
                reply_markup=None,
            )
        return

    mode = game.get("mode", "tower")
    cfg = TOWER_MODES.get(mode, TOWER_MODES["tower"])
    total_floors = len(cfg["doors"])
    min_cashout_floor = cfg.get("min_cashout_floor", TOWER_MIN_CASHOUT_FLOOR)
    safe_name = html.escape(game["user_name"])
    amount = game["amount"]
    balance_before = game["balance_before"]
    passed = game["floor"]

    if passed >= min_cashout_floor:
        mult = calc_tower_multiplier(mode, passed)
        payout = round(amount * mult)
        new_balance = credit_payout_db(
            chat_id, game["user_id"], game["user_name"], payout, count_win=True
        )
        profit = payout - amount
        reveal = render_tower_reveal(game)
        text = (
            f"⏰ <b>Время вышло — выигрыш забран автоматически!</b>\n"
            f"Игрок: <b>{safe_name}</b> | {cfg['emoji']} {cfg['name']} | "
            f"Этаж: <b>{passed}/{total_floors}</b> | <b>x{mult:.2f}</b>\n\n"
            f"{reveal}\n\n"
            f"💰 Выплата: <b>{payout} Lp</b> ({format_delta(profit)})\n"
            f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
        )
    elif passed == 0:
        new_balance = credit_payout_db(
            chat_id, game["user_id"], game["user_name"], amount, count_win=False
        )
        text = (
            f"⌛ <b>Время игры в башню истекло</b>\n"
            f"Игрок <b>{safe_name}</b> не прошёл ни одного этажа — "
            f"ставка <b>{amount} Lp</b> возвращена.\n"
            f"Баланс: <b>{new_balance} Lp</b>"
        )
    else:
        record_game_loss_db(chat_id, game["user_id"], amount)
        new_balance = get_larp_level(chat_id, game["user_id"])
        reveal = render_tower_reveal(game)
        text = (
            f"⌛ <b>Время игры в башню истекло</b>\n"
            f"Игрок <b>{safe_name}</b> не дошёл до {min_cashout_floor}-го этажа — "
            f"ставка <b>{amount} Lp</b> сгорела.\n\n"
            f"{reveal}\n\n"
            f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
        )

    with suppress(TelegramAPIError):
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=text,
            reply_markup=None,
        )


def schedule_tower_timeout(
    bot: Bot, game: dict, delay: int = TOWER_TIMEOUT
) -> None:
    token = secrets.token_hex(4)
    game["action_token"] = token
    task = asyncio.create_task(
        tower_timeout_worker(bot, game["game_id"], token, delay)
    )
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)


def calc_rope_multiplier(steps: int) -> float:
    if steps <= 0:
        return 1.0
    try:
        mult = ((1.0 / (1.0 - ROPE_BREAK_CHANCE)) ** steps) * (
            1.0 - ROPE_HOUSE_EDGE
        )
    except OverflowError:
        return float("inf")
    return round(mult, 2)


def render_rope_scale(steps: int, snapped: bool = False) -> str:
    lines = []
    if snapped:
        lines.append(f"{steps + 1}| 💥 Обрыв!")
    else:
        next_mult = calc_rope_multiplier(steps + 1)
        lines.append(f"{steps + 1}| ┆  (x{next_mult:.2f})")
        if steps > 0:
            lines.append(f"{steps}| 🧗 x{calc_rope_multiplier(steps):.2f}")

    lower = max(1, steps - 5)
    if snapped:
        for i in range(steps, lower - 1, -1):
            lines.append(f"{i}| │")
    else:
        for i in range(steps - 1, lower - 1, -1):
            lines.append(f"{i}| │")

    if steps > 6:
        lines.append(f"⋮ (ниже ещё {steps - 6} м)")

    lines.append("0| 🧗 Старт" if steps == 0 else "0| 🏁 Старт")

    return "\n".join(lines)


def format_rope_board(game: dict) -> tuple[str, InlineKeyboardMarkup]:
    game_id = game["game_id"]
    safe_name = html.escape(game["user_name"])
    amount = game["amount"]
    steps = game["steps"]
    break_pct = round(ROPE_BREAK_CHANCE * 100)

    lines = [
        f"🧗 <b>Верёвка</b> | Игрок: <b>{safe_name}</b>",
        f"Ставка: <b>{amount} Lp</b> | Пройдено шагов: <b>{steps}</b>",
        f"Шанс обрыва: {break_pct}%",
    ]
    if steps >= ROPE_MIN_CASHOUT_STEPS:
        mult = calc_rope_multiplier(steps)
        payout = round(amount * mult)
        lines.append(f"Текущий выигрыш: <b>{payout} Lp</b> (x{mult:.2f})")
    next_mult = calc_rope_multiplier(steps + 1)
    lines.append(f"Множитель следующего шага: <b>x{next_mult:.2f}</b>")
    lines.append("")
    lines.append(render_rope_scale(steps))

    rows = []
    if steps == 0:
        rows.append(
            [
                InlineKeyboardButton(
                    text="🧗 Лезть вверх",
                    callback_data=f"rope_climb:{game_id}",
                )
            ]
        )
    else:
        mult = calc_rope_multiplier(steps)
        payout = round(amount * mult)
        rows.append(
            [
                InlineKeyboardButton(
                    text="🧗 Лезть дальше",
                    callback_data=f"rope_climb:{game_id}",
                )
            ]
        )
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"💰 Забрать {payout} Lp (x{mult:.2f})",
                    callback_data=f"rope_cashout:{game_id}",
                )
            ]
        )

    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


async def rope_timeout_worker(
    bot: Bot, game_id: str, action_token: str, delay: int
) -> None:
    await asyncio.sleep(delay)
    game = active_ropes.get(game_id)
    if (
        not game
        or game.get("action_token") != action_token
        or game.get("locked")
    ):
        return

    game = active_ropes.pop(game_id, None)
    if not game or not game.get("message_id"):
        return

    chat_id = game["chat_id"]
    message_id = game["message_id"]
    safe_name = html.escape(game["user_name"])
    amount = game["amount"]
    balance_before = game["balance_before"]
    steps = game["steps"]

    if steps >= ROPE_MIN_CASHOUT_STEPS:
        mult = calc_rope_multiplier(steps)
        payout = round(amount * mult)
        new_balance = credit_payout_db(
            chat_id, game["user_id"], game["user_name"], payout, count_win=True
        )
        profit = payout - amount
        scale = render_rope_scale(steps)
        text = (
            f"⏰ <b>Время вышло — выигрыш забран автоматически!</b>\n"
            f"Игрок: <b>{safe_name}</b> | 🧗 Верёвка | "
            f"Шагов: <b>{steps}</b> | <b>x{mult:.2f}</b>\n\n"
            f"{scale}\n\n"
            f"💰 Выплата: <b>{payout} Lp</b> ({format_delta(profit)})\n"
            f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
        )
    else:
        new_balance = credit_payout_db(
            chat_id, game["user_id"], game["user_name"], amount, count_win=False
        )
        text = (
            f"⌛ <b>Время игры в верёвку истекло</b>\n"
            f"Игрок <b>{safe_name}</b> не сделал ни одного рывка — "
            f"ставка <b>{amount} Lp</b> возвращена.\n"
            f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
        )

    with suppress(TelegramAPIError):
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=text,
            reply_markup=None,
        )


def schedule_rope_timeout(
    bot: Bot, game: dict, delay: int = ROPE_TIMEOUT
) -> None:
    token = secrets.token_hex(4)
    game["action_token"] = token
    task = asyncio.create_task(
        rope_timeout_worker(bot, game["game_id"], token, delay)
    )
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)


def format_rr_lobby(game: dict, note: str = "") -> tuple[str, InlineKeyboardMarkup]:
    joined = len(game["players"])
    total = game["max_players"]
    amount = game["amount"]
    win_gain = amount * (total - 1)

    lines = [
        f"🔫 <b>Русская рулетка</b> на <b>{amount} Lp</b> ({joined}/{total})",
        f"Выигрыш выжившего: <b>+{win_gain} Lp</b>\n",
        "<b>Участники:</b>",
    ]
    for idx, p in enumerate(game["players"], start=1):
        lines.append(f"{idx}| {html.escape(p['name'])}")

    if note:
        lines.append(f"\n<i>{note}</i>")

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔫 Вступить",
                    callback_data=f"rr_join:{game['game_id']}",
                ),
                InlineKeyboardButton(
                    text="❌ Отменить",
                    callback_data=f"rr_cancel:{game['game_id']}",
                ),
            ]
        ]
    )
    return "\n".join(lines), keyboard


def format_rr_turn(game: dict, event_line: str = "") -> tuple[str, InlineKeyboardMarkup]:
    amount = game["amount"]
    win_gain = amount * (len(game["players"]) - 1)
    current = game["players"][game["turn_idx"]]

    lines = [
        f"🔫 <b>Русская рулетка</b> | Ставка: <b>{amount} Lp</b> | Выигрыш: <b>+{win_gain} Lp</b>\n",
        "<b>Игроки:</b>",
    ]
    for idx, p in enumerate(game["players"], start=1):
        safe_name = html.escape(p["name"])
        if p["alive"]:
            lines.append(f"{idx}| ❤️ {safe_name}")
        else:
            lines.append(f"{idx}| 💀 <s>{safe_name}</s>")

    if event_line:
        lines.append(f"\n{event_line}")

    safe_turn = html.escape(current["name"])
    lines.append(f"\n🎯 Очередь стрелять: <b>{safe_turn}</b>")

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"🔫 Выстрелить ({current['name'][:20]})",
                    callback_data=f"rr_shoot:{game['game_id']}",
                )
            ]
        ]
    )
    return "\n".join(lines), keyboard


def next_alive_index(players: list[dict], current_idx: int) -> int:
    total = len(players)
    for step in range(1, total + 1):
        idx = (current_idx + step) % total
        if players[idx]["alive"]:
            return idx
    return current_idx


async def rr_turn_timeout_worker(
    bot: Bot, game_id: str, turn_token: str, delay: int
) -> None:
    await asyncio.sleep(delay)
    game = active_roulettes.get(game_id)
    if (
        not game
        or game.get("stage") != "playing"
        or game.get("turn_token") != turn_token
    ):
        return

    game["turn_token"] = "locked"
    await execute_rr_shot(bot, game, auto=True)


def schedule_rr_turn_timeout(bot: Bot, game: dict) -> None:
    token = secrets.token_hex(4)
    game["turn_token"] = token
    task = asyncio.create_task(
        rr_turn_timeout_worker(bot, game["game_id"], token, RR_TURN_TIMEOUT)
    )
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)


async def execute_rr_shot(bot: Bot, game: dict, auto: bool = False) -> None:
    chat_id = game["chat_id"]
    message_id = game.get("message_id")
    if not message_id:
        active_roulettes.pop(game["game_id"], None)
        return

    game["shots"] = game.get("shots", 0) + 1
    shooter = game["players"][game["turn_idx"]]
    safe_shooter = html.escape(shooter["name"])
    prefix = "⏰ <i>Время вышло — спуск нажат автоматически!</i>\n" if auto else ""

    if random.random() < RR_SHOT_CHANCE:
        shooter["alive"] = False
        event_line = f"{prefix}💥 <b>БАХ! {safe_shooter} выбывает из игры!</b>"
        alive = [p for p in game["players"] if p["alive"]]

        if len(alive) <= 1:
            active_roulettes.pop(game["game_id"], None)
            winner = alive[0]
            losers = [p for p in game["players"] if not p["alive"]]
            amount = game["amount"]

            (w_before, w_after), loser_stats = settle_roulette(
                chat_id, winner, losers, amount
            )

            safe_winner = html.escape(winner["name"])
            lines = [
                f"🔫 <b>Итоги русской рулетки (ставка {amount} Lp):</b>\n",
                f"{event_line}\n",
                f"🏆 Выжил и победил <b>{safe_winner}</b> ({w_before} Lp → <b>{w_after} Lp</b>)",
            ]
            for l_name, l_before, l_after in loser_stats:
                lines.append(
                    f"💀 Проиграл <b>{html.escape(l_name)}</b> ({l_before} Lp → <b>{l_after} Lp</b>)"
                )
            lines.append(f"\n🎯 Всего выстрелов: <b>{game['shots']}</b>")

            with suppress(TelegramAPIError):
                await bot.edit_message_text(
                    chat_id=chat_id,
                    message_id=message_id,
                    text="\n".join(lines),
                    reply_markup=None,
                )
            return

        game["turn_idx"] = next_alive_index(game["players"], game["turn_idx"])
        text, keyboard = format_rr_turn(game, event_line)
        schedule_rr_turn_timeout(bot, game)
        with suppress(TelegramAPIError):
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=text,
                reply_markup=keyboard,
            )
    else:
        event_line = f"{prefix}💨 <i>Щелчок! <b>{safe_shooter}</b> остался в живых.</i>"
        game["turn_idx"] = next_alive_index(game["players"], game["turn_idx"])
        text, keyboard = format_rr_turn(game, event_line)
        schedule_rr_turn_timeout(bot, game)
        with suppress(TelegramAPIError):
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=text,
                reply_markup=keyboard,
            )


def resolve_target_user(
    message: Message,
    command_args: str | None,
) -> tuple[int | None, str | None, str | None, str | None]:
    chat_id = message.chat.id
    tokens = (command_args or "").split()
    mention_username = None
    for tok in tokens:
        if tok.startswith("@") and len(tok) > 1:
            mention_username = tok[1:]
            break

    reply = message.reply_to_message
    if reply and reply.from_user and not reply.forum_topic_created:
        target = reply.from_user
        if target.is_bot:
            return None, None, None, "Нельзя взаимодействовать с ботами."
        return target.id, target.full_name, target.username, None

    for entity in message.entities or []:
        if entity.type == "text_mention" and entity.user:
            target = entity.user
            if target.is_bot:
                return None, None, None, "Нельзя взаимодействовать с ботами."
            return target.id, target.full_name, target.username, None

    if mention_username:
        found = find_user_by_username(chat_id, mention_username)
        if not found:
            return (
                None,
                None,
                None,
                "Не нашёл этого игрока в базе чата. Ответь на его сообщение командой.",
            )
        return found[0], found[1], mention_username, None

    return None, None, None, None


@dp.my_chat_member(F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def on_my_chat_member(event: ChatMemberUpdated) -> None:
    status = event.new_chat_member.status
    if status in {ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR}:
        if is_chat_allowed(event.chat.id):
            upsert_chat(event.chat.id, event.chat.title)
    elif status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}:
        remove_chat(event.chat.id)


@dp.chat_member(F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def on_chat_member(event: ChatMemberUpdated) -> None:
    if not is_chat_allowed(event.chat.id):
        return

    user = event.new_chat_member.user
    if user.is_bot or user.id in IGNORED_USER_IDS:
        return

    status = event.new_chat_member.status
    if status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED} or (
        status == ChatMemberStatus.RESTRICTED
        and not event.new_chat_member.is_member
    ):
        remove_chat_member(event.chat.id, user.id)
    else:
        remember_chat_member(
            event.chat.id,
            user.id,
            user.full_name,
            user.username,
            force=True,
        )


@dp.message(
    Command("add", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_add(message: Message, command: CommandObject) -> None:
    raw_args = (command.args or "").strip()
    match = re.fullmatch(r'["«“\'](.+?)["»”\']\s+([+-]?\d+)', raw_args)
    if not match:
        await message.reply(
            "Неверный формат. Укажи текст в кавычках и количество Lp:\n"
            '<code>/add "Вы ишак" 30</code>'
        )
        return

    event_text = match.group(1).strip()
    bonus = int(match.group(2))

    if not event_text or len(event_text) > 200:
        await message.reply("Текст события должен быть от 1 до 200 символов.")
        return

    if bonus == 0:
        await message.reply("Бонус не может быть равен 0 Lp.")
        return

    total_events = add_event(event_text, bonus)
    safe_text = html.escape(event_text)
    delta = format_delta(bonus)
    await message.reply(
        f"✅ Событие добавлено!\n\n"
        f"🎲 <b>{safe_text}!</b> ({delta})\n"
        f"Всего событий в базе: <b>{total_events}</b>"
    )


@dp.message(
    Command("events", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_events(message: Message) -> None:
    events = get_all_events()
    if not events:
        await message.reply("В базе пока нет событий.")
        return

    chunk_size = 50
    for start in range(0, len(events), chunk_size):
        chunk = events[start : start + chunk_size]
        lines = (
            [f"📋 <b>События ({len(events)}):</b>\n"]
            if start == 0
            else []
        )
        for ev_id, text, bonus in chunk:
            lines.append(
                f"<code>{ev_id}</code>| {html.escape(text)} ({format_delta(bonus)})"
            )
        await message.answer("\n".join(lines))


@dp.message(
    Command("dele", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_del(message: Message, command: CommandObject) -> None:
    raw_id = (command.args or "").strip()
    if not raw_id.isdigit():
        await message.reply(
            "Укажи ID события из <code>/events</code>, например:\n"
            "<code>/dele 5</code>"
        )
        return

    deleted = delete_event(int(raw_id))
    if not deleted:
        await message.reply(f"Событие с ID <code>{raw_id}</code> не найдено.")
        return

    text, bonus = deleted
    remaining = get_events_count()
    await message.reply(
        f"🗑 Удалено событие <code>#{raw_id}</code>:\n"
        f"<b>{html.escape(text)}</b> ({format_delta(bonus)})\n"
        f"Осталось событий: <b>{remaining}</b>"
    )


@dp.message(
    Command("lp", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_lp(message: Message, command: CommandObject) -> None:
    if not message.from_user:
        return

    if message.chat.type not in {ChatType.GROUP, ChatType.SUPERGROUP}:
        await message.reply("Эту команду нужно использовать в групповом чате.")
        return

    tokens = (command.args or "").split()
    delta = None
    for tok in tokens:
        if re.fullmatch(r"[+-]?\d+", tok) and delta is None:
            delta = int(tok)

    if delta is None or delta == 0:
        await message.reply(
            "Укажи количество Lp (с минусом, чтобы забрать):\n"
            "• Ответом на сообщение: <code>/lp -1108</code> или <code>/lp 500</code>\n"
            "• По юзернейму: <code>/lp @ник -1108</code>\n"
            "• Себе: <code>/lp 500</code>"
        )
        return

    target_id, target_name, target_username, err = resolve_target_user(
        message, command.args
    )
    if err:
        await message.reply(err)
        return

    if target_id is None or target_name is None:
        target_id = message.from_user.id
        target_name = message.from_user.full_name
        target_username = message.from_user.username

    upsert_chat(message.chat.id, message.chat.title)
    before, after = adjust_larp(
        chat_id=message.chat.id,
        user_id=target_id,
        name=target_name,
        username=target_username,
        delta=delta,
    )
    safe_name = html.escape(target_name)
    if delta > 0:
        header = f"➕ Админ начислил <b>{delta} Lp</b> игроку <b>{safe_name}</b>"
    else:
        header = f"➖ Админ забрал <b>{abs(delta)} Lp</b> у игрока <b>{safe_name}</b>"

    await message.reply(
        f"{header}\n"
        f"Баланс: {before} Lp → <b>{after} Lp</b> ({format_delta(delta)})"
    )


@dp.message(
    Command("resett", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_resett(message: Message) -> None:
    uid = ADMIN_ID
    tuple_dicts = (
        last_profile,
        last_menu,
        last_menu_msg_id,
        last_boost,
        last_farm,
        last_dep,
        last_give,
        last_rr,
        last_cd_reply,
        last_cd_msg_id,
        last_kit,
    )

    if message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
        chat_id = message.chat.id
        reset_user_timers(uid, chat_id)
        key = (chat_id, uid)
        for d in tuple_dicts:
            d.pop(key, None)
        for store in (_warn_last, _warn_msg_id):
            for k in [
                k for k in store if k[2] == uid and k[1] in (chat_id, 0)
            ]:
                store.pop(k, None)
        for case_id in [
            case_id
            for case_id, game in active_cases.items()
            if game["chat_id"] == chat_id and game["user_id"] == uid
        ]:
            active_cases.pop(case_id, None)
        last_top.pop(chat_id, None)
        last_rban.pop(chat_id, None)
        scope_text = "в этом чате"
    else:
        reset_user_timers(uid, None)
        for d in tuple_dicts:
            for k in [k for k in d if k[1] == uid]:
                d.pop(k, None)
        for store in (_warn_last, _warn_msg_id):
            for k in [k for k in store if k[2] == uid]:
                store.pop(k, None)
        for case_id in [
            case_id for case_id, game in active_cases.items() if game["user_id"] == uid
        ]:
            active_cases.pop(case_id, None)
        scope_text = "во всех чатах"

    last_suggest.pop(uid, None)
    last_pm_reply.pop(uid, None)

    await message.reply(f"✅ Твои таймеры и кулдауны сброшены ({scope_text}).")


@dp.message(
    Command("ping", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_ping(message: Message) -> None:
    t0 = time.perf_counter()
    sent = await message.reply("🏓 Измеряю...")
    api_ms = (time.perf_counter() - t0) * 1000

    t_db = time.perf_counter()
    get_stats()
    events_count = get_events_count()
    db_ms = (time.perf_counter() - t_db) * 1000

    now = time.monotonic()
    cleanup_expired_duels(now)
    cleanup_expired_roulettes(now)
    cleanup_expired_mines(now)
    cleanup_expired_towers(now)
    cleanup_expired_confirmations(now)
    uptime = format_uptime(now - BOT_START_TIME)
    db_size_kb = os.path.getsize(DB_PATH) / 1024 if os.path.exists(DB_PATH) else 0.0

    text = (
        f"🏓 <b>Pong!</b>\n\n"
        f"Telegram API: <b>{api_ms:.0f} мс</b>\n"
        f"SQLite: <b>{db_ms:.1f} мс</b> ({db_size_kb:.1f} КБ)\n"
        f"Аптайм: <b>{uptime}</b>\n"
        f"Дуэлей: <b>{len(active_duels)}</b> | Рулеток: <b>{len(active_roulettes)}</b> | "
        f"Мин: <b>{len(active_mines)}</b> | 21: <b>{len(active_bj)}</b> | "
        f"Кейсов: <b>{len(active_cases)}</b> | Башен: <b>{len(active_towers)}</b> | "
        f"Верёвок: <b>{len(active_ropes)}</b> | "
        f"Костей: <b>{len(active_dice)}</b> | Событий: <b>{events_count}</b>\n"
        f"ID этого чата: <code>{message.chat.id}</code>"
    )
    with suppress(TelegramAPIError):
        await sent.edit_text(text)


@dp.message(
    Command("allow", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_allow(message: Message, command: CommandObject) -> None:
    raw_arg = (command.args or "").strip()
    if raw_arg:
        if not re.fullmatch(r"-\d+", raw_arg):
            await message.reply(
                "Неверный формат ID. Укажи отрицательный ID группы, например:\n"
                "<code>/allow -1001234567890</code>"
            )
            return
        target_chat_id = int(raw_arg)
    elif message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
        target_chat_id = message.chat.id
    else:
        await message.reply(
            "Укажи ID группы (отрицательное число), например:\n"
            "<code>/allow -1001234567890</code>\n"
            "Или вызови <code>/allow</code> прямо в нужной группе."
        )
        return

    added = add_allowed_chat(target_chat_id)
    if (
        message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}
        and target_chat_id == message.chat.id
    ):
        upsert_chat(target_chat_id, message.chat.title)

    if added:
        await message.reply(
            f"✅ Группа <code>{target_chat_id}</code> добавлена в белый список."
        )
    else:
        await message.reply(
            f"ℹ️ Группа <code>{target_chat_id}</code> уже есть в белом списке."
        )


@dp.message(
    Command("unallow", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_unallow(message: Message, command: CommandObject) -> None:
    raw_arg = (command.args or "").strip()
    if raw_arg:
        if not re.fullmatch(r"-\d+", raw_arg):
            await message.reply(
                "Неверный формат ID. Укажи отрицательный ID группы, например:\n"
                "<code>/unallow -1001234567890</code>"
            )
            return
        target_chat_id = int(raw_arg)
    elif message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
        target_chat_id = message.chat.id
    else:
        await message.reply(
            "Укажи ID группы (отрицательное число), например:\n"
            "<code>/unallow -1001234567890</code>\n"
            "Или вызови <code>/unallow</code> прямо в нужной группе."
        )
        return

    removed = remove_allowed_chat(target_chat_id)
    remove_chat(target_chat_id)

    if removed:
        await message.reply(
            f"🚫 Группа <code>{target_chat_id}</code> удалена из белого списка."
        )
    else:
        await message.reply(
            f"ℹ️ Группы <code>{target_chat_id}</code> не было в белом списке."
        )


@dp.message(
    Command("allowed", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_allowed(message: Message) -> None:
    chats = get_allowed_chats_info()
    if not chats:
        await message.reply(
            "🔇 Белый список пуст — сейчас бот молчит во всех группах.\n"
            "Чтобы разрешить группу, используй <code>/allow</code>."
        )
        return

    lines = [f"✅ <b>Разрешённые группы ({len(chats)}):</b>\n"]
    for idx, (chat_id, title) in enumerate(chats, start=1):
        safe_title = html.escape(title) if title else "ещё без названия"
        lines.append(f"{idx}. {safe_title} — <code>{chat_id}</code>")
    await message.reply("\n".join(lines))


cleanstats_lock = asyncio.Lock()


async def _check_chat_alive(bot: Bot, chat_id: int) -> tuple[str, str]:
    for attempt in range(2):
        try:
            member = await bot.get_chat_member(chat_id, bot.id)
            if member.status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}:
                return "dead", f"статус: {member.status.value}"
            return "alive", ""
        except TelegramRetryAfter as err:
            if attempt == 0:
                await asyncio.sleep(err.retry_after + 0.5)
                continue
            return "error", f"флуд-лимит ({err.retry_after} сек.)"
        except TelegramForbiddenError:
            return "dead", "бота удалили или заблокировали"
        except TelegramMigrateToChat:
            return "dead", "группа переехала в супергруппу (старый ID)"
        except TelegramBadRequest as err:
            msg = (err.message or "").lower()
            dead_markers = (
                "chat not found",
                "bot is not a member",
                "group chat was upgraded",
                "chat_id is empty",
                "supergroup chat was deactivated",
                "group chat was deactivated",
            )
            if any(marker in msg for marker in dead_markers):
                return "dead", err.message or "чат не найден"
            return "error", err.message or "ошибка запроса"
        except TelegramAPIError as err:
            return "error", str(err)
    return "error", "не удалось проверить"


@dp.message(
    Command("cleanstats", ignore_case=True),
    F.from_user.id == ADMIN_ID,
)
async def cmd_cleanstats(message: Message, bot: Bot) -> None:
    if cleanstats_lock.locked():
        await message.reply("⏳ Очистка уже запущена, дождись завершения.")
        return

    chats = get_all_chats()
    if not chats:
        await message.reply("Таблица групп пуста — чистить нечего.")
        return

    async with cleanstats_lock:
        status_msg = await message.reply(
            f"🧹 Проверяю группы (<b>{len(chats)}</b>)..."
        )

        removed = []
        errors = []
        alive_count = 0

        for chat_id, title in chats:
            state, reason = await _check_chat_alive(bot, chat_id)
            if state == "dead":
                remove_chat(chat_id)
                removed.append((chat_id, title, reason))
            elif state == "alive":
                alive_count += 1
            else:
                errors.append((chat_id, title, reason))
            await asyncio.sleep(0.1)

        lines = [
            "🧹 <b>Очистка /stats завершена</b>\n",
            f"Проверено: <b>{len(chats)}</b>",
            f"Живых: <b>{alive_count}</b>",
            f"Удалено мёртвых: <b>{len(removed)}</b>",
        ]

        if removed:
            lines.append("\n<b>Удалённые группы:</b>")
            max_show = 25
            for idx, (cid, title, reason) in enumerate(removed[:max_show], start=1):
                safe_title = html.escape(title)
                safe_reason = html.escape(reason)
                lines.append(
                    f"{idx}. {safe_title} — <code>{cid}</code> <i>({safe_reason})</i>"
                )
            if len(removed) > max_show:
                lines.append(f"<i>...и ещё {len(removed) - max_show}</i>")

        if errors:
            lines.append(f"\n⚠️ <b>Пропущено из-за ошибок ({len(errors)}):</b>")
            for cid, title, reason in errors[:10]:
                lines.append(
                    f"• {html.escape(title)} (<code>{cid}</code>): "
                    f"<i>{html.escape(reason)}</i>"
                )

        try:
            await status_msg.edit_text("\n".join(lines))
        except TelegramAPIError:
            await message.answer("\n".join(lines))


@dp.message(
    Command("stats", ignore_case=True),
    F.chat.type == ChatType.PRIVATE,
    F.from_user.id == ADMIN_ID,
)
async def cmd_stats(message: Message) -> None:
    chats, total_users = get_stats()

    lines = [
        "📊 <b>Статистика бота</b>\n",
        f"Активных групп: <b>{len(chats)}</b>",
        f"Уникальных ларперов: <b>{total_users}</b>",
    ]

    if chats:
        lines.append("\n<b>Список групп:</b>")
        max_show = 30
        for index, (title, players) in enumerate(chats[:max_show], start=1):
            safe_title = html.escape(title)
            lines.append(f"{index}. {safe_title} — {players} чел.")
        if len(chats) > max_show:
            lines.append(f"<i>...и ещё {len(chats) - max_show}</i>")

    await message.answer("\n".join(lines))


@dp.message(F.chat.type == ChatType.PRIVATE)
async def block_private_messages(message: Message) -> None:
    if message.from_user:
        now = time.monotonic()
        uid = message.from_user.id
        if uid in last_pm_reply and now - last_pm_reply[uid] < PM_COOLDOWN:
            return
        last_pm_reply[uid] = now

    await message.answer(
        "Этот бот работает только в групповых чатах.\n"
        "Добавьте бота в группу, чтобы начать ларпить!"
    )


@dp.message(
    Command("profile", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_profile(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    requester = message.from_user
    chat_id = message.chat.id
    key = (chat_id, requester.id)
    now_mono = time.monotonic()

    if key in last_profile and now_mono - last_profile[key] < PROFILE_COOLDOWN:
        await send_cooldown_reply(
            message, bot, "profile", PROFILE_COOLDOWN - (now_mono - last_profile[key])
        )
        return
    last_profile[key] = now_mono

    upsert_chat(chat_id, message.chat.title)

    target_id, _, _, err = resolve_target_user(message, command.args)
    if err:
        warn_msg = await message.reply(err)
        schedule_delete(warn_msg, WARN_DELETE_AFTER)
        return

    is_self = target_id is None or target_id == requester.id
    if target_id is None:
        target_id = requester.id

    profile = get_user_profile(chat_id, target_id)
    if not profile:
        if is_self:
            await message.reply("Ты ещё ни разу не ларпил в этом чате. Пропиши /larp!")
        else:
            await message.reply("Этот игрок ещё ни разу не ларпил в этом чате.")
        return

    now_ts = time.time()
    total_games = profile["games_won"] + profile["games_lost"]
    if total_games > 0:
        winrate = round((profile["games_won"] / total_games) * 100)
        games_line = (
            f"<b>{profile['games_won']}</b> побед / <b>{profile['games_lost']}</b> пораж. "
            f"({winrate}%)"
        )
    else:
        games_line = "пока нет игр"

    booster_level = profile["booster_level"]
    if booster_level >= 2:
        booster_status = (
            f"макс. уровень 2 "
            f"(шанс {round(LARP_BOOSTER2_CHANCE * 100)}% на x{LARP_BOOSTER2_MULT})"
        )
    elif booster_level == 1:
        booster_status = (
            f"уровень 1 (шанс {round(LARP_BOOSTER_CHANCE * 100)}% на x{LARP_BOOSTER_MULT}) "
            f"— можно улучшить до x{LARP_BOOSTER2_MULT} за {LARP_BOOSTER2_PRICE} Lp"
        )
    else:
        booster_status = (
            f"не куплен (<code>/boost</code> — {LARP_BOOSTER_PRICE} Lp)"
        )

    farm_level = profile["farm_level"]
    if farm_level <= 0 or farm_level not in FARM_LEVELS:
        farm_line = (
            f"• Ферма: <b>не куплена "
            f"(<code>/farm</code> — {FARM_LEVELS[1]['price']} Lp)</b>"
        )
    else:
        farm_rate = FARM_LEVELS[farm_level]["rate"]
        farm_claimable, farm_max_cap, _, _ = calc_farm_income(
            farm_level, profile["farm_last_claim"], now_ts
        )
        farm_line = (
            f"• Ферма: <b>ур. {farm_level}/{FARM_MAX_LEVEL} "
            f"({farm_rate} Lp/ч, накоплено "
            f"{farm_claimable}/{farm_max_cap} Lp)</b>"
        )

    larp_cd_text = (
        "✅ готов (бонусный)"
        if profile["extra_larp"]
        else format_cd_status(profile["last_larp"], LARP_COOLDOWN, now_ts)
    )

    safe_name = html.escape(profile["name"])
    text = (
        f"👤 <b>Профиль: {safe_name}</b>\n\n"
        f"💰 Баланс: <b>{profile['level']} Lp</b> "
        f"(топ <b>#{profile['rank']}</b> из {profile['total_players']})\n"
        f"• Рекорд баланса: <b>{profile['max_level']} Lp</b>\n"
        f"• Утрачено ларпа: <b>{profile['total_lost']} Lp</b>\n"
        f"• Усилитель /larp: <b>{booster_status}</b>\n"
        f"{farm_line}\n\n"
        f"📊 <b>Статистика:</b>\n"
        f"• Прописано /larp: <b>{profile['larp_count']}</b>\n"
        f"• Игры: {games_line}\n"
        f"• Ограбления: <b>{profile['robs_success']}</b> удачн. / "
        f"<b>{profile['robs_failed']}</b> провал. "
        f"(украдено <b>{profile['stolen_total']} Lp</b>)\n\n"
        f"⏳ <b>Таймеры:</b>\n"
        f"• /larp: {larp_cd_text}\n"
        f"• /rob: {format_cd_status(profile['last_rob'], ROB_COOLDOWN, now_ts)}\n"
        f"• /mines: {format_cd_status(profile['last_mines'], MINES_COOLDOWN, now_ts)}\n"
        f"• /bj: {format_cd_status(profile['last_bj'], BJ_COOLDOWN, now_ts)}\n"
        f"• /case: {format_cd_status(profile['last_case'], CASE_COOLDOWN, now_ts)}\n"
        f"• /wheel: {format_cd_status(profile['last_wheel'], WHEEL_COOLDOWN, now_ts)}\n"
        f"• /dice: {format_cd_status(profile['last_dice'], DICE_COOLDOWN, now_ts)}\n"
        f"• /tower: {format_cd_status(profile['last_tower'], TOWER_COOLDOWN, now_ts)}\n"
        f"• /rope: {format_cd_status(profile['last_rope'], ROPE_COOLDOWN, now_ts)}"
    )

    prev_profile_id = last_profile_msg_id.pop(key, None)
    if prev_profile_id:
        schedule_delete_by_id(bot, chat_id, prev_profile_id)

    sent = await message.reply(text)
    last_profile_msg_id[key] = sent.message_id


@dp.message(
    Command("larp", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
@dp.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    lambda message: bool(message.text) and message.text.strip().lower() == "ларп",
)
async def cmd_larp(message: Message, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    now_ts = time.time()

    last_ts, has_extra = get_larp_state(chat_id, user.id)
    elapsed = now_ts - last_ts
    on_cooldown = elapsed < LARP_COOLDOWN

    if on_cooldown and not has_extra:
        await send_cooldown_reply(message, bot, "larp", LARP_COOLDOWN - elapsed)
        return

    upsert_chat(chat_id, message.chat.title)
    display_name = user.full_name
    booster_level = get_larp_booster_level(chat_id, user.id)
    if booster_level >= 2:
        booster_chance = LARP_BOOSTER2_CHANCE
        booster_mult = LARP_BOOSTER2_MULT
    elif booster_level == 1:
        booster_chance = LARP_BOOSTER_CHANCE
        booster_mult = LARP_BOOSTER_MULT
    else:
        booster_chance = 0.0
        booster_mult = 1

    used_extra = on_cooldown and has_extra
    got_extra = (not used_extra) and (random.random() < LARP_EXTRA_CHANCE)
    next_extra_flag = 1 if got_extra else 0

    footer_line = (
        "🍀 <b>Удача! Можешь поларпить ещё раз</b>"
        if got_extra
        else "Следующая попытка через час."
    )

    event = roll_event()
    if event:
        gain = event["bonus"]
        boosted = (
            gain > 0
            and booster_level > 0
            and random.random() < booster_chance
        )
        if boosted:
            gain *= booster_mult

        new_level = add_larp(
            chat_id,
            user.id,
            display_name,
            user.username,
            gain,
            now_ts,
            extra_larp=next_extra_flag,
        )
        rank, _ = get_user_rank(chat_id, user.id)
        delta = format_delta(gain)
        boost_tag = f" ⚡ <b>x{booster_mult} усилитель!</b>" if boosted else ""
        safe_event_text = html.escape(event["text"])
        text = (
            f"🎲 <b>{safe_event_text}!</b> ({delta}){boost_tag}\n"
            f"Уровень ларпа: <b>{new_level} Lp</b>\n"
            f"Место в топе: <b>#{rank}</b>\n"
            f"{footer_line}"
        )
    else:
        gain = random.randint(LARP_MIN_GAIN, LARP_MAX_GAIN)
        boosted = (
            booster_level > 0 and random.random() < booster_chance
        )
        if boosted:
            gain *= booster_mult

        new_level = add_larp(
            chat_id,
            user.id,
            display_name,
            user.username,
            gain,
            now_ts,
            extra_larp=next_extra_flag,
        )
        rank, _ = get_user_rank(chat_id, user.id)
        delta = format_delta(gain)
        boost_tag = f" ⚡ <b>x{booster_mult} усилитель!</b>" if boosted else ""
        text = (
            f"Вы ларпите, уровень ларпа <b>{new_level} Lp</b> ({delta}){boost_tag}\n"
            f"Место в топе: <b>#{rank}</b>\n"
            f"{footer_line}"
        )

    await message.reply(text)


def format_booster_card(
    chat_id: int, user_id: int, user_name: str
) -> tuple[str, InlineKeyboardMarkup | None]:
    safe_name = html.escape(user_name)
    chance_pct = round(LARP_BOOSTER_CHANCE * 100)
    chance2_pct = round(LARP_BOOSTER2_CHANCE * 100)
    level = get_larp_booster_level(chat_id, user_id)
    balance = get_larp_level(chat_id, user_id)

    if level >= 2:
        text = (
            f"⚡ <b>Ларп-усилитель</b> | Игрок: <b>{safe_name}</b>\n\n"
            f"Статус: ✅ <b>Максимальный уровень 2</b>\n"
            f"Эффект: с шансом <b>{chance2_pct}%</b> утраивает "
            f"(<b>x{LARP_BOOSTER2_MULT}</b>) награду за <code>/larp</code>."
        )
        return text, None

    if level == 1:
        text = (
            f"⚡ <b>Ларп-усилитель</b> | Игрок: <b>{safe_name}</b>\n\n"
            f"Статус: ✅ <b>Уровень 1 активирован</b>\n"
            f"Текущий эффект: с шансом <b>{chance_pct}%</b> удваивает "
            f"(<b>x{LARP_BOOSTER_MULT}</b>) награду за <code>/larp</code>.\n\n"
            f"Следующий уровень: с шансом <b>{chance2_pct}%</b> утраивает "
            f"(<b>x{LARP_BOOSTER2_MULT}</b>) награду.\n"
            f"💰 Цена улучшения: <b>{LARP_BOOSTER2_PRICE} Lp</b>\n"
            f"👛 Твой баланс: <b>{balance} Lp</b>"
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"⚡ Улучшить до x{LARP_BOOSTER2_MULT} за {LARP_BOOSTER2_PRICE} Lp",
                        callback_data=f"boost_buy:{user_id}",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="❌ Закрыть",
                        callback_data=f"boost_close:{user_id}",
                    )
                ],
            ]
        )
        return text, keyboard

    text = (
        f"⚡ <b>Ларп-усилитель</b> | Игрок: <b>{safe_name}</b>\n\n"
        f"Эффект: после покупки при каждом <code>/larp</code> есть шанс "
        f"<b>{chance_pct}%</b> получить <b>x{LARP_BOOSTER_MULT} Lp</b>.\n"
        f"Действует постоянно в этом чате.\n\n"
        f"💰 Цена: <b>{LARP_BOOSTER_PRICE} Lp</b>\n"
        f"👛 Твой баланс: <b>{balance} Lp</b>"
    )
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"⚡ Купить за {LARP_BOOSTER_PRICE} Lp",
                    callback_data=f"boost_buy:{user_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="❌ Закрыть",
                    callback_data=f"boost_close:{user_id}",
                )
            ],
        ]
    )
    return text, keyboard


@dp.message(
    Command("boost", "booster", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_boost(message: Message, command: CommandObject) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    key = (chat_id, user.id)
    now = time.monotonic()

    if key in last_boost and now - last_boost[key] < BOOST_COOLDOWN:
        await react_sleep(message)
        return
    last_boost[key] = now

    upsert_chat(chat_id, message.chat.title)

    raw_arg = (command.args or "").strip().lower()
    if raw_arg in {"buy", "купить"}:
        if find_active_game(chat_id, user.id):
            warn_msg = await message.reply(
                "Сначала закончи активную игру или скройся от погони!"
            )
            schedule_delete(warn_msg, WARN_DELETE_AFTER)
            return

        old_level = get_larp_booster_level(chat_id, user.id)
        required_price = get_larp_booster_price(old_level)
        status, balance = buy_larp_booster_db(
            chat_id=chat_id,
            user_id=user.id,
            name=user.full_name,
            username=user.username,
        )
        safe_name = html.escape(user.full_name)
        if status == "already_max":
            await message.reply(
                f"⚡ <b>{safe_name}</b>, у тебя уже максимальный уровень усилителя "
                f"(x{LARP_BOOSTER2_MULT})!"
            )
        elif status == "insufficient_funds":
            warn_msg = await message.reply(
                f"Недостаточно ларпа для покупки/улучшения усилителя. "
                f"Нужно <b>{required_price} Lp</b>, твой баланс: <b>{balance} Lp</b>."
            )
            schedule_delete(warn_msg, WARN_DELETE_AFTER)
        else:
            before = balance + required_price
            if old_level == 0:
                chance_pct = round(LARP_BOOSTER_CHANCE * 100)
                await message.reply(
                    f"⚡ <b>{safe_name}</b> купил <b>ларп-усилитель</b> (уровень 1)!\n"
                    f"Теперь при каждом <code>/larp</code> есть шанс <b>{chance_pct}%</b> "
                    f"получить <b>x{LARP_BOOSTER_MULT} Lp</b>.\n"
                    f"Баланс: {before} Lp → <b>{balance} Lp</b>"
                )
            else:
                chance2_pct = round(LARP_BOOSTER2_CHANCE * 100)
                await message.reply(
                    f"⚡ <b>{safe_name}</b> улучшил <b>ларп-усилитель</b> до уровня 2!\n"
                    f"Теперь при каждом <code>/larp</code> есть шанс <b>{chance2_pct}%</b> "
                    f"получить <b>x{LARP_BOOSTER2_MULT} Lp</b>.\n"
                    f"Баланс: {before} Lp → <b>{balance} Lp</b>"
                )
        return

    text, keyboard = format_booster_card(chat_id, user.id, user.full_name)
    await message.reply(text, reply_markup=keyboard)


@dp.callback_query(F.data.startswith("boost_buy:"))
async def cb_boost_buy(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data or not isinstance(callback.message, Message):
        return

    try:
        owner_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        return

    if callback.from_user.id != owner_id:
        await callback.answer("Это не твоё окно покупки! Пропиши /boost", show_alert=True)
        return

    chat_id = callback.message.chat.id
    user = callback.from_user

    if find_active_game(chat_id, user.id):
        await callback.answer(
            "Сначала закончи активную игру или скройся от погони!", show_alert=True
        )
        return

    old_level = get_larp_booster_level(chat_id, user.id)
    required_price = get_larp_booster_price(old_level)
    status, balance = buy_larp_booster_db(
        chat_id=chat_id,
        user_id=user.id,
        name=user.full_name,
        username=user.username,
    )
    safe_name = html.escape(user.full_name)

    if status == "already_max":
        await callback.answer("Усилитель уже максимального уровня!", show_alert=True)
        max_text, _ = format_booster_card(chat_id, user.id, user.full_name)
        with suppress(TelegramAPIError):
            await callback.message.edit_text(max_text, reply_markup=None)
        return

    if status == "insufficient_funds":
        await callback.answer(
            f"Недостаточно Lp! Нужно {required_price} Lp, у тебя {balance} Lp.",
            show_alert=True,
        )
        return

    before = balance + required_price
    if old_level == 0:
        chance_pct = round(LARP_BOOSTER_CHANCE * 100)
        await callback.answer("⚡ Усилитель куплен!")
        with suppress(TelegramAPIError):
            await callback.message.edit_text(
                f"⚡ <b>{safe_name}</b> купил <b>ларп-усилитель</b> (уровень 1)!\n"
                f"Теперь при каждом <code>/larp</code> есть шанс <b>{chance_pct}%</b> "
                f"получить <b>x{LARP_BOOSTER_MULT} Lp</b>.\n"
                f"Баланс: {before} Lp → <b>{balance} Lp</b>",
                reply_markup=None,
            )
    else:
        chance2_pct = round(LARP_BOOSTER2_CHANCE * 100)
        await callback.answer("⚡ Усилитель улучшен до x3!")
        with suppress(TelegramAPIError):
            await callback.message.edit_text(
                f"⚡ <b>{safe_name}</b> улучшил <b>ларп-усилитель</b> до уровня 2!\n"
                f"Теперь при каждом <code>/larp</code> есть шанс <b>{chance2_pct}%</b> "
                f"получить <b>x{LARP_BOOSTER2_MULT} Lp</b>.\n"
                f"Баланс: {before} Lp → <b>{balance} Lp</b>",
                reply_markup=None,
            )


@dp.callback_query(F.data.startswith("boost_close:"))
async def cb_boost_close(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    try:
        owner_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        return

    if callback.from_user.id != owner_id:
        await callback.answer("Закрыть окно может только его автор.", show_alert=True)
        return

    await callback.answer()
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.delete()


def format_farm_card(
    chat_id: int, user_id: int, user_name: str
) -> tuple[str, InlineKeyboardMarkup]:
    safe_name = html.escape(user_name)
    balance = get_larp_level(chat_id, user_id)
    level, last_claim = get_farm_state(chat_id, user_id)
    now_ts = time.time()

    if level <= 0 or level not in FARM_LEVELS:
        start_rate = FARM_LEVELS[1]["rate"]
        start_cap = start_rate * FARM_MAX_HOURS
        start_price = FARM_LEVELS[1]["price"]
        max_rate = FARM_LEVELS[FARM_MAX_LEVEL]["rate"]
        max_cap = max_rate * FARM_MAX_HOURS
        text = (
            f"🌾 <b>Ферма</b> | Игрок: <b>{safe_name}</b>\n\n"
            "Пассивный доход: ферма сама накапливает Lp, пока ты занят делами.\n"
            f"• Старт: <b>{start_rate} Lp/ч</b> "
            f"(макс. <b>{start_cap} Lp</b> за {FARM_MAX_HOURS} ч)\n"
            f"• Улучшение до {FARM_MAX_LEVEL}-го ур.: "
            f"<b>{max_rate} Lp/ч</b> (<b>{max_cap} Lp/день</b>)\n"
            "• Накопленные Lp нельзя украсть через <code>/rob</code> до сбора\n"
            "• Усилитель <code>/boost</code> на ферму не влияет\n\n"
            f"💰 Цена: <b>{start_price} Lp</b>\n"
            f"👛 Твой баланс: <b>{balance} Lp</b>"
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"🌾 Купить за {start_price} Lp",
                        callback_data=f"farm_buy:{user_id}",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="❌ Закрыть",
                        callback_data=f"farm_close:{user_id}",
                    )
                ],
            ]
        )
        return text, keyboard

    rate = FARM_LEVELS[level]["rate"]
    claimable, max_cap, _, _ = calc_farm_income(
        level, last_claim, now_ts
    )

    claim_label = (
        f"💰 Забрать {claimable} Lp"
        if claimable > 0
        else "🔄 Проверить (0 Lp)"
    )
    rows = [
        [
            InlineKeyboardButton(
                text=claim_label,
                callback_data=f"farm_claim:{user_id}",
            )
        ]
    ]

    if level >= FARM_MAX_LEVEL:
        text = (
            f"🌾 <b>Ферма</b> | Игрок: <b>{safe_name}</b>\n\n"
            f"Статус: ✅ <b>Максимальный уровень {FARM_MAX_LEVEL}</b>\n"
            f"Доход: <b>{rate} Lp/ч</b>\n"
            f"📦 Накоплено: <b>{claimable}/{max_cap} Lp</b>\n"
            f"👛 Твой баланс: <b>{balance} Lp</b>"
        )
    else:
        next_level = level + 1
        next_rate = FARM_LEVELS[next_level]["rate"]
        next_cap = next_rate * FARM_MAX_HOURS
        price = FARM_LEVELS[next_level]["price"]
        auto_note = ""
        if claimable > 0:
            auto_note = (
                f"\n💰 Накопленные <b>{claimable} Lp</b> автоматически "
                "зачислятся при улучшении."
            )
        text = (
            f"🌾 <b>Ферма</b> | Игрок: <b>{safe_name}</b>\n\n"
            f"• Уровень: <b>{level}/{FARM_MAX_LEVEL}</b>\n"
            f"• Доход: <b>{rate} Lp/ч</b>\n"
            f"• Накоплено: <b>{claimable}/{max_cap} Lp</b>\n"
            f"• Твой баланс: <b>{balance} Lp</b>\n\n"
            f"⬆️ Следующий уровень ({next_level}):\n"
            f"• Доход: <b>{next_rate} Lp/ч</b> "
            f"(макс. <b>{next_cap} Lp/день</b>)\n"
            f"• Цена: <b>{price} Lp</b>"
            f"{auto_note}"
        )
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"⬆️ Улучшить до {next_level} ур. ({price} Lp)",
                    callback_data=f"farm_buy:{user_id}",
                )
            ]
        )

    rows.append(
        [
            InlineKeyboardButton(
                text="❌ Закрыть",
                callback_data=f"farm_close:{user_id}",
            )
        ]
    )
    keyboard = InlineKeyboardMarkup(inline_keyboard=rows)
    return text, keyboard


@dp.message(
    Command("farm", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_farm(message: Message) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    key = (chat_id, user.id)
    now = time.monotonic()

    if key in last_farm and now - last_farm[key] < FARM_COOLDOWN:
        await react_sleep(message)
        return
    last_farm[key] = now

    upsert_chat(chat_id, message.chat.title)

    text, keyboard = format_farm_card(chat_id, user.id, user.full_name)
    await message.reply(text, reply_markup=keyboard)


@dp.callback_query(F.data.startswith("farm_claim:"))
async def cb_farm_claim(callback: CallbackQuery) -> None:
    if (
        not callback.from_user
        or not callback.data
        or not isinstance(callback.message, Message)
    ):
        return

    try:
        owner_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        return

    if callback.from_user.id != owner_id:
        await callback.answer(
            "Это не твоя ферма! Пропиши /farm", show_alert=True
        )
        return

    chat_id = callback.message.chat.id
    user = callback.from_user

    if find_active_game(chat_id, user.id):
        await callback.answer(
            "Сначала закончи активную игру или скройся от погони!", show_alert=True
        )
        return

    status, claimed, _, after_balance, next_lp_in_sec = (
        claim_farm_db(
            chat_id,
            user.id,
            user.full_name,
            user.username,
            time.time(),
        )
    )

    if status == "not_owned":
        await callback.answer("У тебя ещё нет фермы!", show_alert=True)
        text, keyboard = format_farm_card(chat_id, user.id, user.full_name)
        with suppress(TelegramAPIError):
            await callback.message.edit_text(text, reply_markup=keyboard)
        return

    if status == "nothing":
        await callback.answer(
            f"⏳ Следующий 1 Lp через {format_remaining(next_lp_in_sec)}",
            show_alert=True,
        )
        text, keyboard = format_farm_card(chat_id, user.id, user.full_name)
        with suppress(TelegramAPIError):
            await callback.message.edit_text(text, reply_markup=keyboard)
        return

    await callback.answer(
        f"💰 Собрано +{claimed} Lp! Баланс: {after_balance} Lp",
        show_alert=True,
    )
    text, keyboard = format_farm_card(chat_id, user.id, user.full_name)
    with suppress(TelegramAPIError):
        await callback.message.edit_text(text, reply_markup=keyboard)


@dp.callback_query(F.data.startswith("farm_buy:"))
async def cb_farm_buy(callback: CallbackQuery) -> None:
    if (
        not callback.from_user
        or not callback.data
        or not isinstance(callback.message, Message)
    ):
        return

    try:
        owner_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        return

    if callback.from_user.id != owner_id:
        await callback.answer(
            "Это не твоя ферма! Пропиши /farm", show_alert=True
        )
        return

    chat_id = callback.message.chat.id
    user = callback.from_user

    if find_active_game(chat_id, user.id):
        await callback.answer(
            "Сначала закончи активную игру или скройся от погони!", show_alert=True
        )
        return

    status, old_level, new_level, auto_claimed, before_balance, after_balance = (
        buy_or_upgrade_farm_db(
            chat_id,
            user.id,
            user.full_name,
            user.username,
            time.time(),
        )
    )

    if status == "already_max":
        await callback.answer(
            "У фермы уже максимальный уровень!", show_alert=True
        )
        text, keyboard = format_farm_card(chat_id, user.id, user.full_name)
        with suppress(TelegramAPIError):
            await callback.message.edit_text(text, reply_markup=keyboard)
        return

    if status == "insufficient_funds":
        price = FARM_LEVELS[new_level]["price"]
        alert_text = (
            f"Недостаточно Lp! Нужно {price} Lp, "
            f"твой баланс: {before_balance} Lp."
        )
        if auto_claimed > 0:
            alert_text += (
                f" Накоплено {auto_claimed} Lp — с автосбором всего "
                f"{before_balance + auto_claimed} Lp."
            )
        await callback.answer(alert_text, show_alert=True)
        return

    if old_level == 0:
        await callback.answer("🌾 Ферма куплена!", show_alert=True)
        summary = (
            f"🌾 <b>Ферма куплена!</b> "
            f"Баланс: {before_balance} Lp → <b>{after_balance} Lp</b>"
        )
    else:
        await callback.answer(
            f"⬆️ Ферма улучшена до {new_level} ур.!", show_alert=True
        )
        summary = (
            f"⬆️ <b>Ферма улучшена до {new_level} ур.!</b> "
            f"Баланс: {before_balance} Lp → <b>{after_balance} Lp</b>"
        )
    if auto_claimed > 0:
        summary += f" (автосбор: +{auto_claimed} Lp перед улучшением)"

    text, keyboard = format_farm_card(chat_id, user.id, user.full_name)
    with suppress(TelegramAPIError):
        await callback.message.edit_text(
            f"{summary}\n\n{text}", reply_markup=keyboard
        )


@dp.callback_query(F.data.startswith("farm_close:"))
async def cb_farm_close(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    try:
        owner_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        return

    if callback.from_user.id != owner_id:
        await callback.answer(
            "Это не твоя ферма! Пропиши /farm", show_alert=True
        )
        return

    await callback.answer()
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.delete()


@dp.message(
    Command("rob", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_rob(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    robber = message.from_user
    chat_id = message.chat.id
    now_ts = time.time()
    now_mono = time.monotonic()

    last_ts = get_stat_ts(chat_id, robber.id, "last_rob")
    elapsed = now_ts - last_ts
    if elapsed < ROB_COOLDOWN:
        await send_cooldown_reply(message, bot, "rob", ROB_COOLDOWN - elapsed)
        return

    upsert_chat(chat_id, message.chat.title)
    cleanup_expired_roulettes(now_mono)
    cleanup_expired_mines(now_mono)
    cleanup_expired_towers(now_mono)

    reason = get_active_block_reason(chat_id, robber.id, skip=("chase",))
    if reason:
        await send_temp_warn(message, bot, "rob", reason)
        return

    robber_level = get_larp_level(chat_id, robber.id)
    if robber_level < ROB_MIN_BALANCE:
        await send_temp_warn(
            message, bot, "rob",
            f"Чтобы грабить, нужно минимум <b>{ROB_MIN_BALANCE} Lp</b>. "
            f"Твой баланс: <b>{robber_level} Lp</b>.",
        )
        return

    raw_args = (command.args or "").strip()
    victim_id = None
    victim_name = None
    victim_username = None

    if raw_args.lower() == "random":
        candidates = [
            row
            for row in get_random_rob_targets(chat_id, robber.id, now_ts)
            if not find_active_game(chat_id, row[0], skip=("chase",))
        ]
        if not candidates:
            await send_temp_warn(
                message, bot, "rob",
                f"Сейчас в чате нет подходящих целей для ограбления "
                f"(нужен баланс от <b>{ROB_MIN_BALANCE} Lp</b> и отсутствие защиты).",
            )
            return
        victim_id, victim_name, victim_username = random.choice(candidates)
    else:
        victim_id, victim_name, victim_username, err = resolve_target_user(
            message, command.args
        )
        if err:
            await send_temp_warn(message, bot, "rob", err)
            return

    if victim_id is None or victim_name is None:
        await send_temp_warn(
            message, bot, "rob",
            "Ответь на сообщение игрока командой <code>/rob</code>,\n"
            "укажи юзернейм: <code>/rob @ник</code>\n"
            "или выбери случайную цель: <code>/rob random</code>.",
        )
        return

    if victim_id == robber.id:
        await send_temp_warn(message, bot, "rob", "Нельзя ограбить самого себя.")
        return

    reason = get_active_block_reason(
        chat_id, victim_id, skip=("chase",), style="victim"
    )
    if reason:
        await send_temp_warn(message, bot, "rob", reason)
        return

    outcome = rob_attempt(
        chat_id=chat_id,
        robber_id=robber.id,
        robber_name=robber.full_name,
        robber_username=robber.username,
        victim_id=victim_id,
        victim_name=victim_name,
        victim_username=victim_username,
        now_ts=now_ts,
    )
    if outcome["error"]:
        await send_temp_warn(message, bot, "rob", outcome["error"])
        return

    clear_temp_warn(bot, "rob", chat_id, robber.id)

    safe_robber = html.escape(robber.full_name)
    safe_victim = html.escape(victim_name)
    victim_mention = f'<a href="tg://user?id={victim_id}">{safe_victim}</a>'
    chance_pct = outcome["chance_pct"]

    if outcome["success"]:
        stolen = outcome["stolen"]
        base_text = (
            f"🦹 <b>{safe_robber}</b> успешно ограбил <b>{victim_mention}</b> "
            f"и унёс <b>{stolen} Lp</b>! <i>(шанс {chance_pct}%)</i>\n\n"
            f"💰 {safe_robber}: {outcome['robber_before']} Lp → <b>{outcome['robber_after']} Lp</b>\n"
            f"💸 {safe_victim}: {outcome['victim_before']} Lp → <b>{outcome['victim_after']} Lp</b>"
        )
        chase_id = secrets.token_hex(4)
        catch_pct = round(ROB_CHASE_CATCH_CHANCE * 100)
        chase_hint = (
            f"\n\n<i>🚨 У жертвы есть {ROB_CHASE_TIMEOUT} сек., "
            f"чтобы попробовать поймать вора (шанс {catch_pct}%)!</i>"
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🚨 Поймать с поличным",
                        callback_data=f"rob_chase:{chase_id}",
                    )
                ]
            ]
        )
        active_chases[chase_id] = {
            "chase_id": chase_id,
            "chat_id": chat_id,
            "message_id": None,
            "robber_id": robber.id,
            "robber_name": robber.full_name,
            "victim_id": victim_id,
            "victim_name": victim_name,
            "stolen": stolen,
            "base_text": base_text,
            "created_at": time.monotonic(),
        }
        sent = await message.reply(base_text + chase_hint, reply_markup=keyboard)
        if chase_id in active_chases:
            active_chases[chase_id]["message_id"] = sent.message_id
            schedule_rob_chase_timeout(bot, chase_id, ROB_CHASE_TIMEOUT)
    else:
        fine = outcome["fine"]
        victim_comp = outcome["victim_comp"]
        text = (
            f"🚓 <b>{safe_robber}</b> попытался ограбить <b>{victim_mention}</b>, "
            f"но спалился! <i>(шанс был {chance_pct}%)</i>\n\n"
            f"Штраф: <b>-{fine} Lp</b> (жертве досталось <b>+{victim_comp} Lp</b>)\n"
            f"💸 {safe_robber}: {outcome['robber_before']} Lp → <b>{outcome['robber_after']} Lp</b>\n"
            f"🛡 {safe_victim}: {outcome['victim_before']} Lp → <b>{outcome['victim_after']} Lp</b>"
        )
        await message.reply(text)


@dp.callback_query(F.data.startswith("rob_chase:"))
async def cb_rob_chase(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    chase_id = callback.data.split(":", 1)[1]
    chase = active_chases.get(chase_id)
    now = time.monotonic()

    if not chase or now - chase["created_at"] >= ROB_CHASE_TIMEOUT:
        active_chases.pop(chase_id, None)
        await callback.answer("Поздно — вор уже успел скрыться!", show_alert=True)
        return

    if callback.from_user.id != chase["victim_id"]:
        await callback.answer(
            "Поймать вора может только жертва ограбления!", show_alert=True
        )
        return

    chase = active_chases.pop(chase_id, None)
    if not chase:
        await callback.answer("Погоня уже завершена.", show_alert=True)
        return

    safe_robber = html.escape(chase["robber_name"])
    safe_victim = html.escape(chase["victim_name"])

    if random.random() < ROB_CHASE_CATCH_CHANCE:
        returned, robber_after, victim_after = settle_rob_chase_caught(
            chat_id=chase["chat_id"],
            robber_id=chase["robber_id"],
            victim_id=chase["victim_id"],
            stolen=chase["stolen"],
        )
        result_text = (
            f"{chase['base_text']}\n\n"
            f"🚨 <b>Погоня удалась!</b> <b>{safe_victim}</b> поймал вора с поличным!\n"
            f"Добычу отобрали, жертве удалось вернуть <b>{returned} Lp</b> из {chase['stolen']} Lp.\n"
            f"💸 {safe_robber}: <b>{robber_after} Lp</b>\n"
            f"🛡 {safe_victim}: <b>{victim_after} Lp</b>"
        )
        await callback.answer("Ты поймал вора с поличным!")
    else:
        result_text = (
            f"{chase['base_text']}\n\n"
            f"🏃 <b>{safe_victim}</b> бросился в погоню, "
            f"но <b>{safe_robber}</b> сумел оторваться и скрылся с добычей!"
        )
        await callback.answer("Вор сумел сбежать!")

    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.edit_text(result_text, reply_markup=None)


@dp.message(
    Command("bj", "ochko", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_bj(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    now_ts = time.time()
    now_mono = time.monotonic()

    last_ts = get_stat_ts(chat_id, user.id, "last_bj")
    elapsed = now_ts - last_ts
    if elapsed < BJ_COOLDOWN:
        await send_cooldown_reply(message, bot, "bj", BJ_COOLDOWN - elapsed)
        return

    upsert_chat(chat_id, message.chat.title)
    cleanup_expired_roulettes(now_mono)
    cleanup_expired_mines(now_mono)
    cleanup_expired_towers(now_mono)

    if find_active_game(chat_id, user.id, only="bj"):
        await send_temp_warn(
            message, bot, "bj",
            "У тебя уже открыта партия в очко. Заверши её сначала.",
        )
        return

    reason = get_active_block_reason(chat_id, user.id, skip=("bj", "case"))
    if reason:
        await send_temp_warn(message, bot, "bj", reason)
        return

    raw_arg = (command.args or "").strip()
    is_all = raw_arg.lower() == "all"
    if not is_all and (not raw_arg.isdigit() or int(raw_arg) <= 0):
        await send_temp_warn(
            message, bot, "bj",
            f"Укажи ставку целым числом от <b>{BJ_MIN_BET}</b> до <b>{BJ_MAX_BET} Lp</b> или <code>all</code>, например:\n"
            f"<code>/bj 50</code> или <code>/bj all</code>",
        )
        return

    user_level = get_larp_level(chat_id, user.id)
    if is_all:
        if user_level <= 0:
            await send_temp_warn(
                message, bot, "bj",
                "Недостаточно ларпа для ставки. Твой баланс: <b>0 Lp</b>.",
            )
            return
        amount = user_level
    else:
        amount = int(raw_arg)
        if amount < BJ_MIN_BET:
            await send_temp_warn(
                message, bot, "bj",
                f"Минимальная ставка в очко — <b>{BJ_MIN_BET} Lp</b>.",
            )
            return

        if amount > BJ_MAX_BET:
            await send_temp_warn(
                message, bot, "bj",
                f"Максимальная ставка в очко — <b>{BJ_MAX_BET} Lp</b>.",
            )
            return

        if user_level < amount:
            await send_temp_warn(
                message, bot, "bj",
                f"Недостаточно ларпа для ставки. Твой баланс: <b>{user_level} Lp</b>.",
            )
            return

    balance_before = start_game_db(
        chat_id=chat_id,
        user_id=user.id,
        name=user.full_name,
        username=user.username,
        amount=amount,
        now_ts=now_ts,
        cooldown_col="last_bj",
    )
    if balance_before is None:
        await send_temp_warn(message, bot, "bj", "Недостаточно ларпа для ставки.")
        return

    clear_temp_warn(bot, "bj", chat_id, user.id)

    deck = create_bj_deck()
    player_hand = [deck.pop()]
    dealer_hand = [deck.pop()]

    game_id = secrets.token_hex(4)
    game = {
        "game_id": game_id,
        "chat_id": chat_id,
        "message_id": None,
        "user_id": user.id,
        "user_name": user.full_name,
        "amount": amount,
        "balance_before": balance_before,
        "deck": deck,
        "player_hand": player_hand,
        "dealer_hand": dealer_hand,
        "locked": False,
        "action_token": "",
        "created_at": now_mono,
    }
    active_bj[game_id] = game

    text, keyboard = format_bj_board(game)
    sent = await message.reply(text, reply_markup=keyboard)
    if game_id in active_bj:
        active_bj[game_id]["message_id"] = sent.message_id
        schedule_bj_timeout(bot, active_bj[game_id], BJ_TIMEOUT)


@dp.callback_query(F.data.startswith("bj_hit:"))
async def cb_bj_hit(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = active_bj.get(game_id)

    if not game:
        await callback.answer("Эта партия уже завершена.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    if game["locked"]:
        await callback.answer()
        return

    game["locked"] = True
    try:
        game["player_hand"].append(game["deck"].pop())
        p_val = bj_hand_value(game["player_hand"])

        if p_val > 21:
            active_bj.pop(game_id, None)
            amount = game["amount"]
            record_game_loss_db(game["chat_id"], game["user_id"], amount)
            new_balance = get_larp_level(game["chat_id"], game["user_id"])
            d_val = bj_hand_value(game["dealer_hand"])
            safe_name = html.escape(game["user_name"])
            text = (
                f"🃏 <b>Очко (21)</b> | Игрок: <b>{safe_name}</b>\n"
                f"Ставка: <b>{amount} Lp</b>\n\n"
                f"🎩 <b>Дилер</b> ({d_val}):\n"
                f"{format_bj_cards(game['dealer_hand'])}\n\n"
                f"👤 <b>Твои карты</b> ({p_val}):\n"
                f"{format_bj_cards(game['player_hand'])}\n\n"
                f"💥 <b>Перебор!</b>\n"
                f"💸 Проигрыш: <b>-{amount} Lp</b>\n"
                f"Баланс: {game['balance_before']} Lp → <b>{new_balance} Lp</b>"
            )
            await callback.answer("💥 Перебор!")
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(text, reply_markup=None)
            return

        if p_val == 21:
            active_bj.pop(game_id, None)
            await callback.answer("21! Ход дилера...")
            await resolve_bj_game(bot, game, auto_stand=False)
            return

        text, keyboard = format_bj_board(game)
        schedule_bj_timeout(bot, game, BJ_TIMEOUT)
        await callback.answer(f"Сумма: {p_val}")
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(text, reply_markup=keyboard)
    finally:
        if game_id in active_bj:
            active_bj[game_id]["locked"] = False


@dp.callback_query(F.data.startswith("bj_stand:"))
async def cb_bj_stand(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = active_bj.get(game_id)

    if not game:
        await callback.answer("Эта партия уже завершена.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    if game["locked"]:
        await callback.answer()
        return

    game["locked"] = True
    active_bj.pop(game_id, None)
    await callback.answer("Дилер открывает карты...")
    await resolve_bj_game(bot, game, auto_stand=False)


@dp.message(
    Command("mines", "mine", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_mines(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    now_ts = time.time()
    now_mono = time.monotonic()

    last_ts = get_stat_ts(chat_id, user.id, "last_mines")
    elapsed = now_ts - last_ts
    if elapsed < MINES_COOLDOWN:
        await send_cooldown_reply(message, bot, "mines", MINES_COOLDOWN - elapsed)
        return

    upsert_chat(chat_id, message.chat.title)
    cleanup_expired_roulettes(now_mono)
    cleanup_expired_mines(now_mono)
    cleanup_expired_towers(now_mono)

    if find_active_game(chat_id, user.id, only="mines"):
        await send_temp_warn(
            message, bot, "mines",
            "У тебя уже открыта игра в мины. Заверши её сначала.",
        )
        return

    reason = get_active_block_reason(chat_id, user.id, skip=("mines", "case"))
    if reason:
        await send_temp_warn(message, bot, "mines", reason)
        return

    raw_arg = (command.args or "").strip()
    is_all = raw_arg.lower() == "all"
    if not is_all and (not raw_arg.isdigit() or int(raw_arg) <= 0):
        await send_temp_warn(
            message, bot, "mines",
            f"Укажи ставку целым числом от <b>{MINES_MIN_BET}</b> до <b>{MINES_MAX_BET} Lp</b> или <code>all</code>, например:\n"
            f"<code>/mines 50</code> или <code>/mines all</code>",
        )
        return

    user_level = get_larp_level(chat_id, user.id)
    if is_all:
        if user_level <= 0:
            await send_temp_warn(
                message, bot, "mines",
                "Недостаточно ларпа для ставки. Твой баланс: <b>0 Lp</b>.",
            )
            return
        amount = user_level
    else:
        amount = int(raw_arg)
        if amount < MINES_MIN_BET:
            await send_temp_warn(
                message, bot, "mines",
                f"Минимальная ставка в минах — <b>{MINES_MIN_BET} Lp</b>.",
            )
            return

        if amount > MINES_MAX_BET:
            await send_temp_warn(
                message, bot, "mines",
                f"Максимальная ставка в минах — <b>{MINES_MAX_BET} Lp</b>.",
            )
            return

        if user_level < amount:
            await send_temp_warn(
                message, bot, "mines",
                f"Недостаточно ларпа для ставки. Твой баланс: <b>{user_level} Lp</b>.",
            )
            return

    clear_temp_warn(bot, "mines", chat_id, user.id)

    game_id = secrets.token_hex(4)
    game = {
        "game_id": game_id,
        "chat_id": chat_id,
        "message_id": None,
        "user_id": user.id,
        "user_name": user.full_name,
        "user_username": user.username,
        "amount": amount,
        "balance_before": user_level,
        "stage": "choosing_mines",
        "mines_count": 0,
        "mines": set(),
        "opened": set(),
        "locked": False,
        "action_token": "",
        "created_at": now_mono,
    }
    active_mines[game_id] = game

    text, keyboard = format_mines_config_message(game_id, user.full_name, amount)
    sent = await message.reply(text, reply_markup=keyboard)
    if game_id in active_mines:
        active_mines[game_id]["message_id"] = sent.message_id
        schedule_mines_timeout(bot, active_mines[game_id], MINES_TIMEOUT)


@dp.callback_query(F.data.startswith("mines_cfg:"))
async def cb_mines_cfg(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    parts = callback.data.split(":")
    if len(parts) != 3 or not parts[2].isdigit():
        return
    game_id, mines_count = parts[1], int(parts[2])
    game = active_mines.get(game_id)

    if not game or game["stage"] != "choosing_mines":
        await callback.answer("Эта игра уже неактуальна.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    if mines_count not in MINES_OPTIONS:
        await callback.answer()
        return

    if game["locked"]:
        await callback.answer()
        return

    chat_id = game["chat_id"]
    user_id = game["user_id"]
    now_ts = time.time()

    elapsed = now_ts - get_stat_ts(chat_id, user_id, "last_mines")
    if elapsed < MINES_COOLDOWN:
        active_mines.pop(game_id, None)
        rem = format_remaining(MINES_COOLDOWN - elapsed)
        await callback.answer(
            f"⏳ Снова играть в мины можно через {rem}", show_alert=True
        )
        if isinstance(callback.message, Message):
            await delete_message_safe(
                bot, callback.message.chat.id, callback.message.message_id
            )
        return

    if find_active_game(chat_id, user_id, skip=("mines", "case")):
        active_mines.pop(game_id, None)
        await callback.answer(
            "Сначала закончи активную игру или скройся от погони!", show_alert=True
        )
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    "❌ Игра в мины отменена.", reply_markup=None
                )
        return

    game["locked"] = True
    try:
        balance_before = start_game_db(
            chat_id=chat_id,
            user_id=user_id,
            name=callback.from_user.full_name,
            username=callback.from_user.username,
            amount=game["amount"],
            now_ts=now_ts,
            cooldown_col="last_mines",
        )
        if balance_before is None:
            active_mines.pop(game_id, None)
            await callback.answer("Недостаточно Lp для ставки!", show_alert=True)
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(
                        "❌ Игра отменена: недостаточно ларпа для ставки.",
                        reply_markup=None,
                    )
            return

        game["user_name"] = callback.from_user.full_name
        game["balance_before"] = balance_before
        game["mines_count"] = mines_count
        game["mines"] = set(random.sample(range(MINES_GRID_SIZE), mines_count))
        game["opened"] = set()
        game["stage"] = "playing"

        text, keyboard = format_mines_board(game)
        schedule_mines_timeout(bot, game, MINES_TIMEOUT)

        await callback.answer(f"Поле создано ({mines_count} мин)!")
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(text, reply_markup=keyboard)
    finally:
        if game_id in active_mines:
            active_mines[game_id]["locked"] = False


@dp.callback_query(F.data.startswith("mines_cancel:"))
async def cb_mines_cancel(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = active_mines.get(game_id)

    if not game or game["stage"] != "choosing_mines":
        await callback.answer("Эту игру уже нельзя отменить.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Отменить игру может только её автор.", show_alert=True)
        return

    active_mines.pop(game_id, None)
    await callback.answer("Игра отменена.")
    if isinstance(callback.message, Message):
        safe_name = html.escape(game["user_name"])
        with suppress(TelegramAPIError):
            await callback.message.edit_text(
                f"❌ <b>{safe_name}</b> отменил игру в мины.",
                reply_markup=None,
            )


@dp.callback_query(F.data.startswith("mines_open:"))
async def cb_mines_open(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    parts = callback.data.split(":")
    if len(parts) != 3 or not parts[2].isdigit():
        return
    game_id, cell_idx = parts[1], int(parts[2])
    game = active_mines.get(game_id)

    if not game or game["stage"] != "playing":
        await callback.answer("Эта игра уже завершена.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    if cell_idx < 0 or cell_idx >= MINES_GRID_SIZE:
        await callback.answer()
        return

    if cell_idx in game["opened"]:
        await callback.answer("Эта клетка уже открыта.")
        return

    if game["locked"]:
        await callback.answer()
        return

    game["locked"] = True
    try:
        chat_id = game["chat_id"]
        amount = game["amount"]
        balance_before = game["balance_before"]
        safe_name = html.escape(game["user_name"])

        if cell_idx in game["mines"]:
            active_mines.pop(game_id, None)
            record_game_loss_db(chat_id, game["user_id"], amount)
            reveal = render_mines_reveal(game["mines"], game["opened"], exploded_idx=cell_idx)
            new_balance = get_larp_level(chat_id, game["user_id"])
            text = (
                f"💥 <b>БАХ! Ты подорвался на мине!</b>\n"
                f"Игрок: <b>{safe_name}</b> | Ставка: <b>{amount} Lp</b> | Мин: <b>{game['mines_count']}</b>\n\n"
                f"{reveal}\n\n"
                f"💸 Проигрыш: <b>-{amount} Lp</b>\n"
                f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
            )
            await callback.answer("💥 БАХ! Мина!")
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(text, reply_markup=None)
            return

        game["opened"].add(cell_idx)
        opened_count = len(game["opened"])
        total_safe = MINES_GRID_SIZE - game["mines_count"]

        if opened_count >= total_safe:
            active_mines.pop(game_id, None)
            mult = calc_mines_multiplier(game["mines_count"], opened_count)
            payout = round(amount * mult)
            new_balance = credit_payout_db(
                chat_id, game["user_id"], game["user_name"], payout, count_win=True
            )
            profit = payout - amount
            reveal = render_mines_reveal(game["mines"], game["opened"])
            text = (
                f"🏆 <b>ДЖЕКПОТ! Все безопасные клетки открыты!</b>\n"
                f"Игрок: <b>{safe_name}</b> | Мин: <b>{game['mines_count']}</b> | Множитель: <b>x{mult:.2f}</b>\n\n"
                f"{reveal}\n\n"
                f"💰 Выплата: <b>{payout} Lp</b> ({format_delta(profit)})\n"
                f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
            )
            await callback.answer(f"🏆 Джекпот! +{profit} Lp!")
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(text, reply_markup=None)
            return

        text, keyboard = format_mines_board(game)
        schedule_mines_timeout(bot, game, MINES_TIMEOUT)
        mult = calc_mines_multiplier(game["mines_count"], opened_count)
        if opened_count < MINES_MIN_CASHOUT_MOVES:
            left = MINES_MIN_CASHOUT_MOVES - opened_count
            await callback.answer(
                f"💎 Чисто! Открой ещё {left}, чтобы открыть вывод."
            )
        else:
            await callback.answer(f"💎 Чисто! Текущий множитель: x{mult:.2f}")
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(text, reply_markup=keyboard)
    finally:
        if game_id in active_mines:
            active_mines[game_id]["locked"] = False


@dp.callback_query(F.data.startswith("mines_cashout:"))
async def cb_mines_cashout(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = active_mines.get(game_id)

    if not game or game["stage"] != "playing":
        await callback.answer("Эта игра уже завершена.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    if len(game["opened"]) < MINES_MIN_CASHOUT_MOVES:
        await callback.answer(
            f"Выводить выигрыш можно минимум со {MINES_MIN_CASHOUT_MOVES}-го хода!",
            show_alert=True,
        )
        return

    if game["locked"]:
        await callback.answer()
        return

    active_mines.pop(game_id, None)
    opened_count = len(game["opened"])
    amount = game["amount"]
    balance_before = game["balance_before"]
    mult = calc_mines_multiplier(game["mines_count"], opened_count)
    payout = round(amount * mult)
    new_balance = credit_payout_db(
        game["chat_id"], game["user_id"], game["user_name"], payout, count_win=True
    )
    profit = payout - amount
    reveal = render_mines_reveal(game["mines"], game["opened"])
    safe_name = html.escape(game["user_name"])

    text = (
        f"💰 <b>Выигрыш забран!</b>\n"
        f"Игрок: <b>{safe_name}</b> | Мин: <b>{game['mines_count']}</b> | "
        f"Открыто: <b>{opened_count}</b> | <b>x{mult:.2f}</b>\n\n"
        f"{reveal}\n\n"
        f"💰 Выплата: <b>{payout} Lp</b> ({format_delta(profit)})\n"
        f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
    )
    await callback.answer(f"💰 Забрал {payout} Lp!")
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.edit_text(text, reply_markup=None)


def roll_case_drop(
    drops: tuple[tuple[float, int, int], ...],
) -> tuple[int, bool]:
    roll = random.random()
    cumulative = 0.0
    for index, (chance, min_reward, max_reward) in enumerate(drops):
        cumulative += chance
        if roll < cumulative:
            return random.randint(min_reward, max_reward), index == len(drops) - 1

    _, min_reward, max_reward = drops[-1]
    return random.randint(min_reward, max_reward), True


def build_case_result(
    chat_id: int,
    user_id: int,
    name: str,
    username: str | None,
    case_kind: str,
    now_ts: float,
) -> str | None:
    title, emoji, price, drops = CASE_INFO[case_kind]
    reward, jackpot = roll_case_drop(drops)

    balance_before = apply_casino_round_db(
        chat_id=chat_id,
        user_id=user_id,
        name=name,
        username=username,
        price=price,
        payout=reward,
        cooldown_column="last_case",
        now_ts=now_ts,
    )
    if balance_before is None:
        return None

    net = reward - price
    balance_after = balance_before + net
    safe_name = html.escape(name)
    jackpot_line = "🔥 <b>ДЖЕКПОТ!</b>\n" if jackpot else ""

    return (
        f"{emoji} <b>{title} кейс</b>\n"
        f"Игрок: <b>{safe_name}</b> | Цена: <b>{price} Lp</b>\n\n"
        f"{jackpot_line}"
        f"🎁 Выпало: <b>{reward} Lp</b>\n"
        f"📊 Итог: <b>{format_delta(net)}</b>\n"
        f"Баланс: {balance_before} Lp → <b>{balance_after} Lp</b>"
    )


async def case_timeout_worker(bot: Bot, case_id: str, delay: int) -> None:
    await asyncio.sleep(delay)
    game = active_cases.pop(case_id, None)
    if not game or not game.get("message_id"):
        return

    with suppress(TelegramAPIError):
        await bot.edit_message_text(
            chat_id=game["chat_id"],
            message_id=game["message_id"],
            text="⌛ Время на выбор кейса истекло.",
            reply_markup=None,
        )


def schedule_case_timeout(bot: Bot, case_id: str, delay: int = CASE_SELECT_TIMEOUT) -> None:
    task = asyncio.create_task(case_timeout_worker(bot, case_id, delay))
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)


@dp.message(
    Command("case", "cases", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_case(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    now_ts = time.time()
    now_mono = time.monotonic()

    last_ts = get_stat_ts(chat_id, user.id, "last_case")
    elapsed = now_ts - last_ts
    if elapsed < CASE_COOLDOWN:
        await send_cooldown_reply(message, bot, "case", CASE_COOLDOWN - elapsed)
        return

    upsert_chat(chat_id, message.chat.title)
    cleanup_expired_roulettes(now_mono)
    cleanup_expired_mines(now_mono)
    cleanup_expired_towers(now_mono)

    if find_active_game(chat_id, user.id, only="case"):
        await send_temp_warn(
            message, bot, "case",
            "У тебя уже открыто меню кейсов. Нажми кнопку или отмени выбор.",
        )
        return

    reason = get_active_block_reason(chat_id, user.id, skip=("case",))
    if reason:
        await send_temp_warn(message, bot, "case", reason)
        return

    raw_arg = (command.args or "").strip().lower()
    if not raw_arg:
        case_id = secrets.token_hex(4)
        active_cases[case_id] = {
            "case_id": case_id,
            "chat_id": chat_id,
            "message_id": None,
            "user_id": user.id,
            "locked": False,
            "created_at": now_mono,
        }

        safe_name = html.escape(user.full_name)
        text = (
            f"📦 <b>Кейсы</b>\n"
            f"Игрок: <b>{safe_name}</b>\n\n"
            f"Выбери кейс — цена списывается сразу:\n"
            f"• 📦 Обычный — <b>{CASE_BASIC_PRICE} Lp</b>\n"
            f"• 💎 Элитный — <b>{CASE_PREMIUM_PRICE} Lp</b>\n\n"
            f"Быстрый запуск: <code>/case 1</code> или <code>/case 2</code>."
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=f"📦 Обычный ({CASE_BASIC_PRICE} Lp)",
                        callback_data=f"case_buy:{case_id}:basic",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=f"💎 Элитный ({CASE_PREMIUM_PRICE} Lp)",
                        callback_data=f"case_buy:{case_id}:premium",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="❌ Отмена",
                        callback_data=f"case_cancel:{case_id}",
                    )
                ],
            ]
        )
        sent = await message.reply(text, reply_markup=keyboard)
        if case_id in active_cases:
            active_cases[case_id]["message_id"] = sent.message_id
            schedule_case_timeout(bot, case_id, CASE_SELECT_TIMEOUT)
        return

    case_kind = {
        "1": "basic",
        str(CASE_BASIC_PRICE): "basic",
        "2": "premium",
        str(CASE_PREMIUM_PRICE): "premium",
    }.get(raw_arg)
    if case_kind is None:
        await send_temp_warn(
            message, bot, "case",
            f"Выбери кейс:\n"
            f"<code>/case {CASE_BASIC_PRICE}</code> — Обычный\n"
            f"<code>/case {CASE_PREMIUM_PRICE}</code> — Элитный",
        )
        return

    result = build_case_result(
        chat_id=chat_id,
        user_id=user.id,
        name=user.full_name,
        username=user.username,
        case_kind=case_kind,
        now_ts=now_ts,
    )
    if result is None:
        await send_temp_warn(
            message, bot, "case",
            f"Недостаточно ларпа для кейса. Твой баланс: "
            f"<b>{get_larp_level(chat_id, user.id)} Lp</b>.",
        )
        return

    clear_temp_warn(bot, "case", chat_id, user.id)

    await message.reply(result)


@dp.callback_query(F.data.startswith("case_buy:"))
async def cb_case_buy(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    parts = callback.data.split(":")
    if len(parts) != 3:
        return
    _, case_id, case_kind = parts

    if case_kind not in CASE_INFO:
        return

    game = active_cases.get(case_id)
    if not game:
        await callback.answer("Время выбора кейса истекло.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твой кейс!", show_alert=True)
        return

    if game["locked"]:
        await callback.answer()
        return

    game["locked"] = True
    active_cases.pop(case_id, None)

    chat_id = game["chat_id"]
    user = callback.from_user

    if find_active_game(chat_id, user.id, skip=("case",)):
        await callback.answer(
            "Сначала закончи активную игру или скройся от погони!", show_alert=True
        )
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    "❌ Выбор кейса отменён: есть активная игра.", reply_markup=None
                )
        return

    result = build_case_result(
        chat_id=chat_id,
        user_id=user.id,
        name=user.full_name,
        username=user.username,
        case_kind=case_kind,
        now_ts=time.time(),
    )
    if result is None:
        await callback.answer("Недостаточно Lp для кейса!", show_alert=True)
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    "❌ Кейс не открыт: недостаточно ларпа для ставки.",
                    reply_markup=None,
                )
        return

    clear_temp_warn(bot, "case", chat_id, user.id)

    await callback.answer("Кейс открывается...")
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.edit_text(result, reply_markup=None)


@dp.callback_query(F.data.startswith("case_cancel:"))
async def cb_case_cancel(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    case_id = callback.data.split(":", 1)[1]
    game = active_cases.get(case_id)

    if not game:
        await callback.answer("Этот выбор уже закрыт.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Отменить выбор может только его автор.", show_alert=True)
        return

    active_cases.pop(case_id, None)
    await callback.answer("Выбор кейса отменён.")
    if isinstance(callback.message, Message):
        safe_name = html.escape(callback.from_user.full_name)
        with suppress(TelegramAPIError):
            await callback.message.edit_text(
                f"❌ <b>{safe_name}</b> отменил выбор кейса.",
                reply_markup=None,
            )


def normalize_wheel_color(token: str) -> str | None:
    return WHEEL_COLOR_ALIASES.get(token.strip().lower().replace("ё", "е"))


def spin_wheel() -> tuple[str, list[str]]:
    sectors = list(WHEEL_SECTORS)
    random.shuffle(sectors)
    index = random.randrange(len(sectors))
    strip = [sectors[(index + offset) % len(sectors)] for offset in range(-2, 3)]
    return sectors[index], strip


def build_wheel_result(
    chat_id: int,
    user_id: int,
    name: str,
    username: str | None,
    bet: int,
    color: str,
    now_ts: float,
) -> str | None:
    winner, strip = spin_wheel()
    multiplier = WHEEL_COLORS[color][2] if winner == color else 0

    balance_before = apply_casino_round_db(
        chat_id=chat_id,
        user_id=user_id,
        name=name,
        username=username,
        price=bet,
        payout=bet * multiplier,
        cooldown_column="last_wheel",
        now_ts=now_ts,
    )
    if balance_before is None:
        return None

    payout = bet * multiplier
    net = payout - bet
    balance_after = balance_before + net
    safe_name = html.escape(name)

    color_name, color_emoji, color_mult = WHEEL_COLORS[color]
    winner_name, winner_emoji, _ = WHEEL_COLORS[winner]
    strip_text = " ".join(
        f"⟨{WHEEL_COLORS[sector][1]}⟩" if index == 2 else WHEEL_COLORS[sector][1]
        for index, sector in enumerate(strip)
    )

    if multiplier:
        outcome_line = (
            f"🏆 <b>Победа!</b> Выплата: <b>{payout} Lp</b> "
            f"({format_delta(net)})"
        )
    else:
        outcome_line = f"💀 <b>Не повезло!</b> Проигрыш: <b>-{bet} Lp</b>"

    return (
        f"🎡 <b>Цветная рулетка</b>\n"
        f"Игрок: <b>{safe_name}</b> | Ставка: <b>{bet} Lp</b>\n\n"
        f"🎯 Твой цвет: {color_emoji} <b>{color_name}</b> (x{color_mult})\n"
        f"🎲 Выпало: {winner_emoji} <b>{winner_name}</b>\n\n"
        f"{strip_text}\n\n"
        f"{outcome_line}\n"
        f"Баланс: {balance_before} Lp → <b>{balance_after} Lp</b>"
    )


@dp.message(
    Command("wheel", "color", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_wheel(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    now_ts = time.time()
    now_mono = time.monotonic()

    last_ts = get_stat_ts(chat_id, user.id, "last_wheel")
    elapsed = now_ts - last_ts
    if elapsed < WHEEL_COOLDOWN:
        await send_cooldown_reply(message, bot, "wheel", WHEEL_COOLDOWN - elapsed)
        return

    upsert_chat(chat_id, message.chat.title)
    cleanup_expired_roulettes(now_mono)
    cleanup_expired_mines(now_mono)
    cleanup_expired_towers(now_mono)

    reason = get_active_block_reason(chat_id, user.id)
    if reason:
        await send_temp_warn(message, bot, "wheel", reason)
        return

    bet = None
    color = None
    invalid = False
    is_all = False
    tokens = (command.args or "").split()
    for token in tokens:
        if bet is None and not is_all and re.fullmatch(
            r"[+-]?\d+", token.replace("\u2212", "-"), re.ASCII
        ):
            bet = int(token.replace("\u2212", "-"))
            continue
        if bet is None and not is_all and token.lower() == "all":
            is_all = True
            continue
        parsed_color = normalize_wheel_color(token)
        if parsed_color and color is None:
            color = parsed_color
            continue
        invalid = True
        break

    if invalid or (bet is None and not is_all) or color is None or len(tokens) != 2:
        await send_temp_warn(
            message, bot, "wheel",
            f"Укажи ставку и цвет, например:\n"
            f"<code>/wheel 50 red</code>, <code>/wheel з 20</code> или <code>/wheel red all</code>\n"
            f"Цвета: 🔴 red, ⚫ black, 🟢 green.",
        )
        return

    user_level = get_larp_level(chat_id, user.id)
    if is_all:
        if user_level <= 0:
            await send_temp_warn(
                message, bot, "wheel",
                "Недостаточно ларпа для ставки. Твой баланс: <b>0 Lp</b>.",
            )
            return
        bet = user_level
    else:
        if bet < WHEEL_MIN_BET:
            await send_temp_warn(
                message, bot, "wheel",
                f"Минимальная ставка — <b>{WHEEL_MIN_BET} Lp</b>.",
            )
            return

        if bet > WHEEL_MAX_BET:
            await send_temp_warn(
                message, bot, "wheel",
                f"Максимальная ставка — <b>{WHEEL_MAX_BET} Lp</b>.",
            )
            return

        if user_level < bet:
            await send_temp_warn(
                message, bot, "wheel",
                f"Недостаточно ларпа для ставки. Твой баланс: <b>{user_level} Lp</b>.",
            )
            return

    result = build_wheel_result(
        chat_id=chat_id,
        user_id=user.id,
        name=user.full_name,
        username=user.username,
        bet=bet,
        color=color,
        now_ts=now_ts,
    )
    if result is None:
        await send_temp_warn(message, bot, "wheel", "Недостаточно ларпа для ставки.")
        return

    clear_temp_warn(bot, "wheel", chat_id, user.id)

    await message.reply(result)


@dp.message(
    Command("dice", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_dice(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    key = (chat_id, user.id)
    now_ts = time.time()
    now_mono = time.monotonic()

    last_ts = get_stat_ts(chat_id, user.id, "last_dice")
    elapsed = now_ts - last_ts
    if elapsed < DICE_COOLDOWN:
        await send_cooldown_reply(message, bot, "dice", DICE_COOLDOWN - elapsed)
        return

    upsert_chat(chat_id, message.chat.title)
    cleanup_expired_roulettes(now_mono)
    cleanup_expired_mines(now_mono)
    cleanup_expired_towers(now_mono)

    if find_active_game(chat_id, user.id, only="dice"):
        await send_temp_warn(
            message, bot, "dice",
            "Ты уже бросаешь кости — дождись результата.",
        )
        return

    reason = get_active_block_reason(chat_id, user.id, skip=("dice",))
    if reason:
        await send_temp_warn(message, bot, "dice", reason)
        return

    tokens = (command.args or "").split()
    if not (2 <= len(tokens) <= 4):
        await send_temp_warn(
            message, bot, "dice",
            "Укажи от 1 до 3 чисел (1–6) и ставку в конце, например:\n"
            "<code>/dice 6 50</code> — 1 число (x4)\n"
            "<code>/dice 2 5 50</code> — 2 числа (x2.5)\n"
            "<code>/dice 1 2 3 50</code> — 3 числа (x1.8)",
        )
        return

    bet_token = tokens[-1]
    is_all = bet_token.lower() == "all"
    if not is_all and not re.fullmatch(r"\d+", bet_token, re.ASCII):
        await send_temp_warn(
            message, bot, "dice",
            "Ставка должна быть целым числом больше 0 или <code>all</code>.",
        )
        return

    chosen = []
    number_tokens = tokens[:-1]
    invalid_number = False
    duplicate_number = False
    for token in number_tokens:
        if not re.fullmatch(r"\d+", token, re.ASCII):
            invalid_number = True
            break
        value = int(token)
        if value < 1 or value > 6:
            invalid_number = True
            break
        if value in chosen:
            duplicate_number = True
            break
        chosen.append(value)

    if duplicate_number:
        await send_temp_warn(
            message, bot, "dice",
            "Числа не должны повторяться. Укажи разные числа от 1 до 6, например:\n"
            "<code>/dice 2 5 50</code>",
        )
        return

    if invalid_number or not chosen:
        await send_temp_warn(
            message, bot, "dice",
            "Числа должны быть целыми от 1 до 6, например:\n"
            "<code>/dice 2 5 50</code>",
        )
        return

    user_level = get_larp_level(chat_id, user.id)
    if is_all:
        if user_level <= 0:
            await send_temp_warn(
                message, bot, "dice",
                "Недостаточно ларпа для ставки. Твой баланс: <b>0 Lp</b>.",
            )
            return
        bet = user_level
    else:
        bet = int(bet_token)
        if bet < DICE_MIN_BET:
            await send_temp_warn(
                message, bot, "dice",
                f"Минимальная ставка — <b>{DICE_MIN_BET} Lp</b>.",
            )
            return

        if bet > DICE_MAX_BET:
            await send_temp_warn(
                message, bot, "dice",
                f"Максимальная ставка — <b>{DICE_MAX_BET} Lp</b>.",
            )
            return

        if user_level < bet:
            await send_temp_warn(
                message, bot, "dice",
                f"Недостаточно ларпа для ставки. Твой баланс: <b>{user_level} Lp</b>.",
            )
            return

    clear_temp_warn(bot, "dice", chat_id, user.id)

    active_dice.add(key)
    try:
        sent_dice = await message.reply_dice(emoji="🎲")
        rolled = sent_dice.dice.value
        await asyncio.sleep(DICE_ANIMATION_DELAY)

        mult = DICE_MULTIPLIERS[len(chosen)]
        payout = round(bet * mult) if rolled in chosen else 0
        balance_before = apply_casino_round_db(
            chat_id=chat_id,
            user_id=user.id,
            name=user.full_name,
            username=user.username,
            price=bet,
            payout=payout,
            cooldown_column="last_dice",
            now_ts=time.time(),
        )
        if balance_before is None:
            await send_temp_warn(message, bot, "dice", "Недостаточно ларпа для ставки.")
            return

        net = payout - bet
        balance_after = balance_before + net
        safe_name = html.escape(user.full_name)
        chosen_text = ", ".join(str(n) for n in chosen)
        if payout > 0:
            outcome_line = (
                f"🏆 <b>Победа!</b> Выплата: <b>{payout} Lp</b> "
                f"({format_delta(net)})"
            )
        else:
            outcome_line = f"💀 <b>Не повезло!</b> Проигрыш: <b>-{bet} Lp</b>"

        text = (
            f"🎲 <b>Кости</b>\n"
            f"Игрок: <b>{safe_name}</b> | Ставка: <b>{bet} Lp</b>\n\n"
            f"🎯 Твои числа: <b>{chosen_text}</b> (множитель <b>x{mult:g}</b>)\n"
            f"🎲 Выпало: <b>{rolled}</b>\n\n"
            f"{outcome_line}\n"
            f"Баланс: {balance_before} Lp → <b>{balance_after} Lp</b>"
        )
        await message.reply(text)
    finally:
        active_dice.discard(key)


def format_tower_mode_choice(game: dict) -> tuple[str, InlineKeyboardMarkup]:
    game_id = game["game_id"]
    safe_name = html.escape(game["user_name"])
    amount = game["amount"]
    lines = [
        f"<b>Выбор режима</b> | Игрок: <b>{safe_name}</b>",
        f"Ставка: <b>{amount} Lp</b>",
        f"Вывод выигрыша со {TOWER_MIN_CASHOUT_FLOOR}-го пройденного этажа.\n",
        "Выбери режим:",
    ]
    rows = []
    for mode_key in ("tower", "pyramid"):
        cfg = TOWER_MODES[mode_key]
        total_floors = len(cfg["doors"])
        min_mult = calc_tower_multiplier(mode_key, cfg["min_cashout_floor"])
        max_mult = calc_tower_multiplier(mode_key, total_floors)
        label = (
            f"{cfg['emoji']} {cfg['name']} "
            f"({total_floors} эт., x{min_mult:.2f}–x{max_mult:.2f})"
        )
        rows.append(
            [
                InlineKeyboardButton(
                    text=label,
                    callback_data=f"tower_mode:{game_id}:{mode_key}",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text="❌ Отмена",
                callback_data=f"tower_cancel:{game_id}",
            )
        ]
    )
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@dp.message(
    Command("tower", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_tower(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    now_ts = time.time()
    now_mono = time.monotonic()

    last_ts = get_stat_ts(chat_id, user.id, "last_tower")
    elapsed = now_ts - last_ts
    if elapsed < TOWER_COOLDOWN:
        await send_cooldown_reply(message, bot, "tower", TOWER_COOLDOWN - elapsed)
        return

    upsert_chat(chat_id, message.chat.title)
    cleanup_expired_roulettes(now_mono)
    cleanup_expired_mines(now_mono)
    cleanup_expired_towers(now_mono)

    if find_active_game(chat_id, user.id, only="tower"):
        await send_temp_warn(
            message, bot, "tower",
            "У тебя уже идёт игра в башню. Заверши её сначала.",
        )
        return

    reason = get_active_block_reason(chat_id, user.id, skip=("tower",))
    if reason:
        await send_temp_warn(message, bot, "tower", reason)
        return

    raw_arg = (command.args or "").strip()
    is_all = raw_arg.lower() == "all"
    if not is_all and (not raw_arg.isdigit() or int(raw_arg) <= 0):
        await send_temp_warn(
            message, bot, "tower",
            f"Укажи ставку целым числом от <b>{TOWER_MIN_BET}</b> до <b>{TOWER_MAX_BET} Lp</b> или <code>all</code>, например:\n"
            f"<code>/tower 50</code> или <code>/tower all</code>",
        )
        return

    user_level = get_larp_level(chat_id, user.id)
    if is_all:
        if user_level <= 0:
            await send_temp_warn(
                message, bot, "tower",
                "Недостаточно ларпа для ставки. Твой баланс: <b>0 Lp</b>.",
            )
            return
        amount = user_level
    else:
        amount = int(raw_arg)
        if amount < TOWER_MIN_BET:
            await send_temp_warn(
                message, bot, "tower",
                f"Минимальная ставка в башне — <b>{TOWER_MIN_BET} Lp</b>.",
            )
            return

        if amount > TOWER_MAX_BET:
            await send_temp_warn(
                message, bot, "tower",
                f"Максимальная ставка в башне — <b>{TOWER_MAX_BET} Lp</b>.",
            )
            return

        if user_level < amount:
            await send_temp_warn(
                message, bot, "tower",
                f"Недостаточно ларпа для ставки. Твой баланс: <b>{user_level} Lp</b>.",
            )
            return

    clear_temp_warn(bot, "tower", chat_id, user.id)

    game_id = secrets.token_hex(4)
    game = {
        "game_id": game_id,
        "chat_id": chat_id,
        "message_id": None,
        "user_id": user.id,
        "user_name": user.full_name,
        "user_username": user.username,
        "amount": amount,
        "balance_before": user_level,
        "mode": "",
        "traps": [],
        "floor": 0,
        "opened": [],
        "stage": "choosing_mode",
        "locked": False,
        "action_token": "",
        "created_at": now_mono,
    }
    active_towers[game_id] = game

    text, keyboard = format_tower_mode_choice(game)
    sent = await message.reply(text, reply_markup=keyboard)
    if game_id in active_towers:
        active_towers[game_id]["message_id"] = sent.message_id
        schedule_tower_timeout(bot, active_towers[game_id], TOWER_TIMEOUT)


@dp.callback_query(F.data.startswith("tower_mode:"))
async def cb_tower_mode(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    parts = callback.data.split(":")
    if len(parts) != 3:
        return
    game_id, mode = parts[1], parts[2]
    game = active_towers.get(game_id)

    if not game or game.get("stage") != "choosing_mode":
        await callback.answer("Эта игра уже неактуальна.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    if mode not in TOWER_MODES:
        await callback.answer()
        return

    if game["locked"]:
        await callback.answer()
        return

    chat_id = game["chat_id"]
    user_id = game["user_id"]
    now_ts = time.time()

    elapsed = now_ts - get_stat_ts(chat_id, user_id, "last_tower")
    if elapsed < TOWER_COOLDOWN:
        active_towers.pop(game_id, None)
        rem = format_remaining(TOWER_COOLDOWN - elapsed)
        await callback.answer(
            f"⏳ Снова играть в башню можно через {rem}", show_alert=True
        )
        if isinstance(callback.message, Message):
            await delete_message_safe(
                bot, callback.message.chat.id, callback.message.message_id
            )
        return

    if find_active_game(chat_id, user_id, skip=("tower",)):
        active_towers.pop(game_id, None)
        await callback.answer(
            "Сначала закончи активную игру или скройся от погони!", show_alert=True
        )
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    "❌ Игра в башню отменена.", reply_markup=None
                )
        return

    game["locked"] = True
    try:
        balance_before = start_game_db(
            chat_id=chat_id,
            user_id=user_id,
            name=callback.from_user.full_name,
            username=callback.from_user.username,
            amount=game["amount"],
            now_ts=now_ts,
            cooldown_col="last_tower",
        )
        if balance_before is None:
            active_towers.pop(game_id, None)
            await callback.answer("Недостаточно Lp для ставки!", show_alert=True)
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(
                        "❌ Игра отменена: недостаточно ларпа для ставки.",
                        reply_markup=None,
                    )
            return

        cfg = TOWER_MODES[mode]
        game["user_name"] = callback.from_user.full_name
        game["balance_before"] = balance_before
        game["mode"] = mode
        game["traps"] = [
            random.randrange(doors_count) for doors_count in cfg["doors"]
        ]
        game["opened"] = {}
        game["floor"] = 0
        game["stage"] = "playing"

        text, keyboard = format_tower_board(game)
        await callback.answer(f"{cfg['emoji']} Режим «{cfg['name']}» выбран!")
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(text, reply_markup=keyboard)
        schedule_tower_timeout(bot, game, TOWER_TIMEOUT)
    finally:
        if game_id in active_towers:
            active_towers[game_id]["locked"] = False


@dp.callback_query(F.data.startswith("tower_cancel:"))
async def cb_tower_cancel(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = active_towers.get(game_id)

    if not game or game.get("stage") != "choosing_mode":
        await callback.answer("Эту игру уже нельзя отменить.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Отменить игру может только её автор.", show_alert=True)
        return

    active_towers.pop(game_id, None)
    await callback.answer("Игра отменена.")
    if isinstance(callback.message, Message):
        safe_name = html.escape(game["user_name"])
        with suppress(TelegramAPIError):
            await callback.message.edit_text(
                f"❌ <b>{safe_name}</b> отменил игру в башню.",
                reply_markup=None,
            )


@dp.callback_query(F.data.startswith("tower_open:"))
async def cb_tower_open(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    parts = callback.data.split(":")
    if len(parts) != 4 or not parts[2].isdigit() or not parts[3].isdigit():
        return
    game_id = parts[1]
    floor = int(parts[2])
    door = int(parts[3])
    game = active_towers.get(game_id)

    if not game or game.get("stage") != "playing":
        await callback.answer("Эта игра уже завершена.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    if game["locked"]:
        await callback.answer()
        return

    mode = game.get("mode", "tower")
    cfg = TOWER_MODES.get(mode, TOWER_MODES["tower"])
    doors = cfg["doors"]
    total_floors = len(doors)
    current_floor = game["floor"] + 1
    if floor < current_floor:
        await callback.answer("Этот этаж уже пройден")
        return

    if floor > current_floor:
        await callback.answer("Сначала пройди текущий этаж")
        return

    if floor < 1 or floor > total_floors:
        await callback.answer()
        return

    doors_on_floor = doors[floor - 1]
    if door < 0 or door >= doors_on_floor:
        await callback.answer()
        return

    game["locked"] = True
    try:
        chat_id = game["chat_id"]
        amount = game["amount"]
        balance_before = game["balance_before"]
        safe_name = html.escape(game["user_name"])

        if door == game["traps"][floor - 1]:
            active_towers.pop(game_id, None)
            record_game_loss_db(chat_id, game["user_id"], amount)
            new_balance = get_larp_level(chat_id, game["user_id"])
            reveal = render_tower_reveal(game, exploded=(floor, door))
            text = (
                f"💥 <b>БАХ! Ты попал в ловушку на {floor}-м этаже!</b>\n"
                f"Игрок: <b>{safe_name}</b> | {cfg['emoji']} {cfg['name']} | "
                f"Ставка: <b>{amount} Lp</b> | "
                f"Пройдено этажей: <b>{game['floor']}/{total_floors}</b>\n\n"
                f"{reveal}\n\n"
                f"💸 Проигрыш: <b>-{amount} Lp</b>\n"
                f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
            )
            await callback.answer("💥 Ловушка!")
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(text, reply_markup=None)
            return

        game["opened"][floor] = door
        game["floor"] = floor

        if floor >= total_floors:
            active_towers.pop(game_id, None)
            mult = calc_tower_multiplier(mode, total_floors)
            payout = round(amount * mult)
            new_balance = credit_payout_db(
                chat_id, game["user_id"], game["user_name"], payout, count_win=True
            )
            profit = payout - amount
            reveal = render_tower_reveal(game)
            text = (
                f"🏆 <b>ДЖЕКПОТ! Все этажи пройдены ({total_floors}/{total_floors})!</b>\n"
                f"Игрок: <b>{safe_name}</b> | {cfg['emoji']} {cfg['name']} | "
                f"Ставка: <b>{amount} Lp</b> | "
                f"Множитель: <b>x{mult:.2f}</b>\n\n"
                f"{reveal}\n\n"
                f"💰 Выплата: <b>{payout} Lp</b> ({format_delta(profit)})\n"
                f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
            )
            await callback.answer(f"🏆 Джекпот! +{profit} Lp!")
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(text, reply_markup=None)
            return

        text, keyboard = format_tower_board(game)
        schedule_tower_timeout(bot, game, TOWER_TIMEOUT)
        await callback.answer(f"💎 Чисто! Этаж {floor} пройден")
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(text, reply_markup=keyboard)
    finally:
        if game_id in active_towers:
            active_towers[game_id]["locked"] = False


@dp.callback_query(F.data.startswith("tower_cashout:"))
async def cb_tower_cashout(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = active_towers.get(game_id)

    if not game or game.get("stage") != "playing":
        await callback.answer("Эта игра уже завершена.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    mode = game.get("mode", "tower")
    cfg = TOWER_MODES.get(mode, TOWER_MODES["tower"])
    total_floors = len(cfg["doors"])
    min_cashout_floor = cfg.get("min_cashout_floor", TOWER_MIN_CASHOUT_FLOOR)

    if game["floor"] < min_cashout_floor:
        await callback.answer(
            f"Выводить выигрыш можно минимум после {min_cashout_floor}-го этажа!",
            show_alert=True,
        )
        return

    if game["locked"]:
        await callback.answer()
        return

    game["locked"] = True
    active_towers.pop(game_id, None)

    chat_id = game["chat_id"]
    amount = game["amount"]
    balance_before = game["balance_before"]
    passed = game["floor"]
    mult = calc_tower_multiplier(mode, passed)
    payout = round(amount * mult)
    new_balance = credit_payout_db(
        chat_id, game["user_id"], game["user_name"], payout, count_win=True
    )
    profit = payout - amount
    reveal = render_tower_reveal(game)
    safe_name = html.escape(game["user_name"])

    text = (
        f"💰 <b>Выигрыш забран!</b>\n"
        f"Игрок: <b>{safe_name}</b> | {cfg['emoji']} {cfg['name']} | "
        f"Ставка: <b>{amount} Lp</b> | "
        f"Этаж: <b>{passed}/{total_floors}</b> | <b>x{mult:.2f}</b>\n\n"
        f"{reveal}\n\n"
        f"💰 Выплата: <b>{payout} Lp</b> ({format_delta(profit)})\n"
        f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
    )
    await callback.answer(f"💰 Забрал {payout} Lp!")
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.edit_text(text, reply_markup=None)


@dp.message(
    Command("rope", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_rope(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    now_ts = time.time()
    now_mono = time.monotonic()

    last_ts = get_stat_ts(chat_id, user.id, "last_rope")
    elapsed = now_ts - last_ts
    if elapsed < ROPE_COOLDOWN:
        await send_cooldown_reply(message, bot, "rope", ROPE_COOLDOWN - elapsed)
        return

    upsert_chat(chat_id, message.chat.title)
    cleanup_expired_roulettes(now_mono)
    cleanup_expired_mines(now_mono)
    cleanup_expired_towers(now_mono)

    if find_active_game(chat_id, user.id, only="rope"):
        await send_temp_warn(
            message, bot, "rope",
            "У тебя уже идёт игра в верёвку. Заверши её сначала.",
        )
        return

    reason = get_active_block_reason(chat_id, user.id, skip=("rope",))
    if reason:
        await send_temp_warn(message, bot, "rope", reason)
        return

    raw_arg = (command.args or "").strip()
    is_all = raw_arg.lower() == "all"
    if not is_all and (not raw_arg.isdigit() or int(raw_arg) <= 0):
        await send_temp_warn(
            message, bot, "rope",
            f"Укажи ставку целым числом от <b>{ROPE_MIN_BET}</b> до <b>{ROPE_MAX_BET} Lp</b> или <code>all</code>, например:\n"
            f"<code>/rope 50</code> или <code>/rope all</code>",
        )
        return

    user_level = get_larp_level(chat_id, user.id)
    if is_all:
        if user_level <= 0:
            await send_temp_warn(
                message, bot, "rope",
                "Недостаточно ларпа для ставки. Твой баланс: <b>0 Lp</b>.",
            )
            return
        amount = user_level
    else:
        amount = int(raw_arg)
        if amount < ROPE_MIN_BET:
            await send_temp_warn(
                message, bot, "rope",
                f"Минимальная ставка в верёвке — <b>{ROPE_MIN_BET} Lp</b>.",
            )
            return

        if amount > ROPE_MAX_BET:
            await send_temp_warn(
                message, bot, "rope",
                f"Максимальная ставка в верёвке — <b>{ROPE_MAX_BET} Lp</b>.",
            )
            return

        if user_level < amount:
            await send_temp_warn(
                message, bot, "rope",
                f"Недостаточно ларпа для ставки. Твой баланс: <b>{user_level} Lp</b>.",
            )
            return

    balance_before = start_game_db(
        chat_id=chat_id,
        user_id=user.id,
        name=user.full_name,
        username=user.username,
        amount=amount,
        now_ts=now_ts,
        cooldown_col="last_rope",
    )
    if balance_before is None:
        await send_temp_warn(message, bot, "rope", "Недостаточно ларпа для ставки.")
        return

    clear_temp_warn(bot, "rope", chat_id, user.id)

    game_id = secrets.token_hex(4)
    game = {
        "game_id": game_id,
        "chat_id": chat_id,
        "message_id": None,
        "user_id": user.id,
        "user_name": user.full_name,
        "user_username": user.username,
        "amount": amount,
        "balance_before": balance_before,
        "steps": 0,
        "locked": False,
        "action_token": "",
        "created_at": now_mono,
    }
    active_ropes[game_id] = game

    text, keyboard = format_rope_board(game)
    sent = await message.reply(text, reply_markup=keyboard)
    if game_id in active_ropes:
        active_ropes[game_id]["message_id"] = sent.message_id
        schedule_rope_timeout(bot, active_ropes[game_id], ROPE_TIMEOUT)


@dp.callback_query(F.data.startswith("rope_climb:"))
async def cb_rope_climb(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = active_ropes.get(game_id)

    if not game:
        await callback.answer("Эта игра уже завершена.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    if game["locked"]:
        await callback.answer()
        return

    game["locked"] = True
    try:
        chat_id = game["chat_id"]
        amount = game["amount"]
        balance_before = game["balance_before"]
        steps = game["steps"]
        safe_name = html.escape(game["user_name"])

        if random.random() < ROPE_BREAK_CHANCE:
            active_ropes.pop(game_id, None)
            record_game_loss_db(chat_id, game["user_id"], amount)
            new_balance = get_larp_level(chat_id, game["user_id"])
            scale = render_rope_scale(steps, snapped=True)
            text = (
                f"💥 <b>Верёвка оборвалась!</b>\n"
                f"Игрок: <b>{safe_name}</b> | 🧗 Верёвка | "
                f"Ставка: <b>{amount} Lp</b> | Шагов: <b>{steps}</b>\n\n"
                f"{scale}\n\n"
                f"💸 Проигрыш: <b>-{amount} Lp</b>\n"
                f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
            )
            await callback.answer("💥 Верёвка оборвалась!")
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(text, reply_markup=None)
            return

        game["steps"] += 1
        text, keyboard = format_rope_board(game)
        schedule_rope_timeout(bot, game, ROPE_TIMEOUT)
        await callback.answer(
            f"🧗 Выше! x{calc_rope_multiplier(game['steps']):.2f}"
        )
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(text, reply_markup=keyboard)
    finally:
        if game_id in active_ropes:
            active_ropes[game_id]["locked"] = False


@dp.callback_query(F.data.startswith("rope_cashout:"))
async def cb_rope_cashout(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = active_ropes.get(game_id)

    if not game:
        await callback.answer("Эта игра уже завершена.", show_alert=True)
        return

    if callback.from_user.id != game["user_id"]:
        await callback.answer("Это не твоя игра!", show_alert=True)
        return

    if game["steps"] < ROPE_MIN_CASHOUT_STEPS:
        await callback.answer(
            f"Выводить выигрыш можно минимум после {ROPE_MIN_CASHOUT_STEPS}-го шага!",
            show_alert=True,
        )
        return

    if game["locked"]:
        await callback.answer()
        return

    game["locked"] = True
    active_ropes.pop(game_id, None)

    chat_id = game["chat_id"]
    amount = game["amount"]
    balance_before = game["balance_before"]
    steps = game["steps"]
    mult = calc_rope_multiplier(steps)
    payout = round(amount * mult)
    new_balance = credit_payout_db(
        chat_id, game["user_id"], game["user_name"], payout, count_win=True
    )
    profit = payout - amount
    scale = render_rope_scale(steps)
    safe_name = html.escape(game["user_name"])

    text = (
        f"💰 <b>Выигрыш забран!</b>\n"
        f"Игрок: <b>{safe_name}</b> | 🧗 Верёвка | "
        f"Ставка: <b>{amount} Lp</b> | "
        f"Шагов: <b>{steps}</b> | <b>x{mult:.2f}</b>\n\n"
        f"{scale}\n\n"
        f"💰 Выплата: <b>{payout} Lp</b> ({format_delta(profit)})\n"
        f"Баланс: {balance_before} Lp → <b>{new_balance} Lp</b>"
    )
    await callback.answer(f"💰 Забрал {payout} Lp!")
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.edit_text(text, reply_markup=None)


@dp.message(
    Command("give", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_give(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    sender = message.from_user
    chat_id = message.chat.id
    key = (chat_id, sender.id)
    now = time.monotonic()

    if key in last_give and now - last_give[key] < GIVE_COOLDOWN:
        await react_sleep(message)
        return

    upsert_chat(chat_id, message.chat.title)

    cleanup_expired_roulettes(now)
    cleanup_expired_mines(now)
    cleanup_expired_towers(now)
    cleanup_expired_confirmations(now)

    reason = get_active_block_reason(
        chat_id, sender.id, skip=("case",), style="give"
    )
    if reason:
        await send_temp_warn(
            message, bot, "give",
            delete_previous=False,
            text=reason,
        )
        return

    tokens = (command.args or "").split()
    amount = None
    is_all = False
    for tok in tokens:
        if tok.lower() == "all" and amount is None:
            is_all = True
        elif tok.isdigit() and amount is None and not is_all:
            amount = int(tok)

    receiver_id, receiver_name, receiver_username, err = resolve_target_user(
        message, command.args
    )
    if err:
        await send_temp_warn(message, bot, "give", delete_previous=False, text=err)
        return

    if receiver_id is None or receiver_name is None or (not is_all and (amount is None or amount <= 0)):
        await send_temp_warn(
            message, bot, "give",
            delete_previous=False,
            text="Ответь на сообщение игрока и напиши <code>/give 10</code> (или <code>/give all</code>)\n"
            "или укажи юзернейм: <code>/give @ник 10</code>.",
        )
        return

    if receiver_id == sender.id:
        await send_temp_warn(
            message, bot, "give",
            delete_previous=False,
            text="Нельзя передать ларп самому себе.",
        )
        return

    sender_level = get_larp_level(chat_id, sender.id)

    if is_all:
        if sender_level <= 0:
            await send_temp_warn(
                message, bot, "give",
                delete_previous=False,
                text=f"Недостаточно ларпа для перевода. Твой баланс: <b>{sender_level} Lp</b>.",
            )
            return

        if has_pending_confirmation(chat_id, sender.id):
            await send_temp_warn(
                message, bot, "give",
                delete_previous=False,
                text="У тебя уже есть неподтверждённый запрос. Подтверди или отмени его выше.",
            )
            return

        conf_id = secrets.token_hex(4)
        pending_all_confirmations[conf_id] = {
            "type": "give",
            "chat_id": chat_id,
            "message_id": None,
            "user_id": sender.id,
            "user_name": sender.full_name,
            "user_username": sender.username,
            "receiver_id": receiver_id,
            "receiver_name": receiver_name,
            "receiver_username": receiver_username,
            "created_at": now,
        }
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="✅ Да, передать всё",
                        callback_data=f"all_confirm_yes:{conf_id}",
                    ),
                    InlineKeyboardButton(
                        text="❌ Отмена",
                        callback_data=f"all_confirm_no:{conf_id}",
                    ),
                ]
            ]
        )
        safe_sender = html.escape(sender.full_name)
        safe_receiver = html.escape(receiver_name)
        sent = await message.reply(
            f"⚠️ <b>{safe_sender}</b>, ты уверен, что хочешь передать "
            f"<b>весь баланс ({sender_level} Lp)</b> игроку <b>{safe_receiver}</b>?",
            reply_markup=keyboard,
        )
        if conf_id in pending_all_confirmations:
            pending_all_confirmations[conf_id]["message_id"] = sent.message_id
            schedule_confirm_timeout(bot, conf_id, CONFIRM_EXPIRE_SECONDS)
        return

    if amount is None or sender_level < amount:
        await send_temp_warn(
            message, bot, "give",
            delete_previous=False,
            text=f"Недостаточно ларпа для перевода. Твой баланс: <b>{sender_level} Lp</b>.",
        )
        return

    result = transfer_larp(
        chat_id=chat_id,
        sender_id=sender.id,
        sender_name=sender.full_name,
        sender_username=sender.username,
        receiver_id=receiver_id,
        receiver_name=receiver_name,
        receiver_username=receiver_username,
        amount=amount,
    )
    if result is None:
        await send_temp_warn(
            message, bot, "give",
            delete_previous=False,
            text="Недостаточно ларпа для перевода.",
        )
        return

    new_sender_level, new_receiver_level = result
    sender_before = new_sender_level + amount
    receiver_before = new_receiver_level - amount

    last_give[key] = now

    safe_sender = html.escape(sender.full_name)
    safe_receiver = html.escape(receiver_name)
    await message.reply(
        f"💸 <b>{safe_sender}</b> передал <b>{amount} Lp</b> игроку <b>{safe_receiver}</b>!\n\n"
        f"📤 {safe_sender}: {sender_before} Lp → <b>{new_sender_level} Lp</b>\n"
        f"📥 {safe_receiver}: {receiver_before} Lp → <b>{new_receiver_level} Lp</b>"
    )


@dp.message(
    Command("duel", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_dep(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    key = (chat_id, user.id)
    now = time.monotonic()

    cleanup_expired_duels(now)
    cleanup_expired_roulettes(now)
    cleanup_expired_mines(now)
    cleanup_expired_towers(now)
    cleanup_expired_confirmations(now)

    if key in last_dep and now - last_dep[key] < DEP_COOLDOWN:
        await send_cooldown_reply(
            message, bot, "duel", DEP_COOLDOWN - (now - last_dep[key])
        )
        return

    upsert_chat(chat_id, message.chat.title)

    reason = get_active_block_reason(chat_id, user.id, skip=("case",))
    if reason:
        await send_temp_warn(
            message, bot, "dep",
            delete_previous=False,
            text=reason,
        )
        return

    has_active = any(
        d["chat_id"] == chat_id and d["creator_id"] == user.id
        for d in active_duels.values()
    )
    if has_active:
        await send_temp_warn(
            message, bot, "dep",
            delete_previous=False,
            text="У тебя уже есть активный вызов. Дождись соперника или отмени его.",
        )
        return

    raw_arg = (command.args or "").strip()
    is_all = raw_arg.lower() == "all"

    if not is_all and (not raw_arg.isdigit() or int(raw_arg) <= 0):
        await send_temp_warn(
            message, bot, "dep",
            delete_previous=False,
            text="Укажи ставку целым числом больше 0 или <code>all</code>, например:\n"
            "<code>/duel 10</code> или <code>/duel all</code>",
        )
        return

    user_level = get_larp_level(chat_id, user.id)

    if is_all:
        if user_level <= 0:
            await send_temp_warn(
                message, bot, "dep",
                delete_previous=False,
                text=f"Недостаточно ларпа для ставки. Твой баланс: <b>{user_level} Lp</b>.",
            )
            return

        if has_pending_confirmation(chat_id, user.id):
            await send_temp_warn(
                message, bot, "dep",
                delete_previous=False,
                text="У тебя уже есть неподтверждённый запрос. Подтверди или отмени его выше.",
            )
            return

        conf_id = secrets.token_hex(4)
        pending_all_confirmations[conf_id] = {
            "type": "dep",
            "chat_id": chat_id,
            "message_id": None,
            "user_id": user.id,
            "user_name": user.full_name,
            "created_at": now,
        }
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="✅ Да, поставить всё",
                        callback_data=f"all_confirm_yes:{conf_id}",
                    ),
                    InlineKeyboardButton(
                        text="❌ Отмена",
                        callback_data=f"all_confirm_no:{conf_id}",
                    ),
                ]
            ]
        )
        safe_name = html.escape(user.full_name)
        sent = await message.reply(
            f"⚠️ <b>{safe_name}</b>, ты уверен, что хочешь кинуть вызов "
            f"на <b>весь баланс ({user_level} Lp)</b>?",
            reply_markup=keyboard,
        )
        if conf_id in pending_all_confirmations:
            pending_all_confirmations[conf_id]["message_id"] = sent.message_id
            schedule_confirm_timeout(bot, conf_id, CONFIRM_EXPIRE_SECONDS)
        return

    amount = int(raw_arg)
    if user_level < amount:
        await send_temp_warn(
            message, bot, "dep",
            delete_previous=False,
            text=f"Недостаточно ларпа для ставки. Твой баланс: <b>{user_level} Lp</b>.",
        )
        return

    duel_id = secrets.token_hex(4)
    active_duels[duel_id] = {
        "chat_id": chat_id,
        "creator_id": user.id,
        "creator_name": user.full_name,
        "amount": amount,
        "created_at": now,
    }

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Принять",
                    callback_data=f"dep_accept:{duel_id}",
                ),
                InlineKeyboardButton(
                    text="❌ Отменить",
                    callback_data=f"dep_cancel:{duel_id}",
                ),
            ]
        ]
    )

    safe_name = html.escape(user.full_name)
    await message.answer(
        f"🎲 <b>{safe_name}</b> кинул вызов на <b>{amount} Lp</b>!",
        reply_markup=keyboard,
    )


@dp.callback_query(F.data.startswith("all_confirm_yes:"))
async def cb_all_confirm_yes(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    conf_id = callback.data.split(":", 1)[1]
    conf = pending_all_confirmations.get(conf_id)
    now = time.monotonic()

    if not conf or now - conf["created_at"] >= CONFIRM_EXPIRE_SECONDS:
        pending_all_confirmations.pop(conf_id, None)
        await callback.answer("Время на подтверждение истекло.", show_alert=True)
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    "⌛ Время на подтверждение истекло.", reply_markup=None
                )
        return

    if callback.from_user.id != conf["user_id"]:
        await callback.answer(
            "Подтвердить действие может только автор команды!", show_alert=True
        )
        return

    pending_all_confirmations.pop(conf_id, None)
    chat_id = conf["chat_id"]
    user_id = conf["user_id"]
    key = (chat_id, user_id)

    cleanup_expired_roulettes(now)
    cleanup_expired_mines(now)
    cleanup_expired_towers(now)

    reason = get_active_block_reason(
        chat_id, user_id, skip=("case",), style="exclaim"
    )
    if reason:
        game = find_active_game(chat_id, user_id, skip=("case",))
        cancel_texts = {
            "roulette": "❌ Отменено: ты участвуешь в русской рулетке.",
            "mines": "❌ Отменено: у тебя уже открыта игра в мины.",
            "bj": "❌ Отменено: у тебя уже открыта игра в очко.",
            "tower": "❌ Отменено: у тебя уже идёт игра в башню.",
            "rope": "❌ Отменено: у тебя уже идёт игра в верёвку.",
            "dice": "❌ Отменено: сейчас бросаются кости.",
            "chase": "❌ Отменено: за тобой идёт погоня!",
        }
        await callback.answer(reason, show_alert=True)
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    cancel_texts[game], reply_markup=None
                )
        return

    amount = get_larp_level(chat_id, user_id)
    if amount <= 0:
        await callback.answer("На балансе недостаточно Lp.", show_alert=True)
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    f"❌ Отменено: на балансе недостаточно ларпа ({amount} Lp).",
                    reply_markup=None,
                )
        return

    if conf["type"] == "dep":
        cleanup_expired_duels(now)
        has_active = any(
            d["chat_id"] == chat_id and d["creator_id"] == user_id
            for d in active_duels.values()
        )
        if has_active:
            await callback.answer("У тебя уже есть активный вызов!", show_alert=True)
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(
                        "❌ Отменено: у тебя уже есть активный вызов.", reply_markup=None
                    )
            return

        duel_id = secrets.token_hex(4)
        active_duels[duel_id] = {
            "chat_id": chat_id,
            "creator_id": user_id,
            "creator_name": conf["user_name"],
            "amount": amount,
            "created_at": now,
        }

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="✅ Принять",
                        callback_data=f"dep_accept:{duel_id}",
                    ),
                    InlineKeyboardButton(
                        text="❌ Отменить",
                        callback_data=f"dep_cancel:{duel_id}",
                    ),
                ]
            ]
        )
        safe_name = html.escape(conf["user_name"])
        await callback.answer("Вызов на весь баланс создан!")
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    f"🎲 <b>{safe_name}</b> кинул вызов на <b>{amount} Lp</b> (ва-банк)!",
                    reply_markup=keyboard,
                )

    elif conf["type"] == "give":
        result = transfer_larp(
            chat_id=chat_id,
            sender_id=user_id,
            sender_name=conf["user_name"],
            sender_username=conf["user_username"],
            receiver_id=conf["receiver_id"],
            receiver_name=conf["receiver_name"],
            receiver_username=conf["receiver_username"],
            amount=amount,
        )
        if result is None:
            await callback.answer("Недостаточно ларпа для перевода.", show_alert=True)
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(
                        "❌ Отменено: недостаточно ларпа для перевода.",
                        reply_markup=None,
                    )
            return

        new_sender_level, new_receiver_level = result
        sender_before = new_sender_level + amount
        receiver_before = new_receiver_level - amount
        last_give[key] = now

        safe_sender = html.escape(conf["user_name"])
        safe_receiver = html.escape(conf["receiver_name"])
        await callback.answer("Перевод выполнен!")
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    f"💸 <b>{safe_sender}</b> передал <b>{amount} Lp</b> игроку <b>{safe_receiver}</b>!\n\n"
                    f"📤 {safe_sender}: {sender_before} Lp → <b>{new_sender_level} Lp</b>\n"
                    f"📥 {safe_receiver}: {receiver_before} Lp → <b>{new_receiver_level} Lp</b>",
                    reply_markup=None,
                )


@dp.callback_query(F.data.startswith("all_confirm_no:"))
async def cb_all_confirm_no(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    conf_id = callback.data.split(":", 1)[1]
    conf = pending_all_confirmations.get(conf_id)

    if not conf:
        await callback.answer("Запрос уже закрыт.", show_alert=True)
        return

    if callback.from_user.id != conf["user_id"]:
        await callback.answer(
            "Отменить действие может только автор команды!", show_alert=True
        )
        return

    pending_all_confirmations.pop(conf_id, None)
    await callback.answer("Отменено.")
    if isinstance(callback.message, Message):
        safe_name = html.escape(conf["user_name"])
        with suppress(TelegramAPIError):
            await callback.message.edit_text(
                f"❌ <b>{safe_name}</b> передумал ставить/передавать весь баланс.",
                reply_markup=None,
            )


@dp.callback_query(F.data.startswith("dep_accept:"))
async def cb_dep_accept(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    duel_id = callback.data.split(":", 1)[1]
    duel = active_duels.get(duel_id)
    now = time.monotonic()

    if not duel or now - duel["created_at"] >= DEP_EXPIRE_SECONDS:
        active_duels.pop(duel_id, None)
        await callback.answer("Этот вызов уже неактуален.", show_alert=True)
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text("⌛ Вызов истёк.")
        return

    acceptor = callback.from_user
    if acceptor.id == duel["creator_id"]:
        await callback.answer("Нельзя принять собственный вызов!", show_alert=True)
        return

    chat_id = duel["chat_id"]
    reason = get_active_block_reason(
        chat_id, acceptor.id, skip=("case",), style="exclaim"
    )
    if reason:
        await callback.answer(reason, show_alert=True)
        return

    amount = duel["amount"]

    acceptor_level = get_larp_level(chat_id, acceptor.id)
    if acceptor_level < amount:
        await callback.answer(
            f"Недостаточно ларпа! У тебя {acceptor_level} Lp, а нужно минимум {amount} Lp.",
            show_alert=True,
        )
        return

    creator_level = get_larp_level(chat_id, duel["creator_id"])
    if creator_level < amount:
        active_duels.pop(duel_id, None)
        await callback.answer("У автора вызова уже не хватает ларпа.", show_alert=True)
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(
                    "❌ Вызов отменён: у автора недостаточно ларпа."
                )
        return

    active_duels.pop(duel_id, None)
    last_dep[(chat_id, duel["creator_id"])] = now

    players = [
        (duel["creator_id"], duel["creator_name"]),
        (acceptor.id, acceptor.full_name),
    ]
    winner, loser = random.sample(players, 2)
    winner_id, winner_name = winner
    loser_id, loser_name = loser

    winner_level, loser_level = settle_duel(
        chat_id, winner_id, winner_name, loser_id, loser_name, amount
    )
    winner_before = winner_level - amount
    loser_before = loser_level + amount

    safe_winner = html.escape(winner_name)
    safe_loser = html.escape(loser_name)
    result_text = (
        f"🎰 <b>Итоги дуэли на {amount} Lp:</b>\n\n"
        f"🏆 Победил <b>{safe_winner}</b> ({winner_before} Lp → <b>{winner_level} Lp</b>)\n"
        f"💀 Проиграл <b>{safe_loser}</b> ({loser_before} Lp → <b>{loser_level} Lp</b>)"
    )

    await callback.answer()
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.edit_text(result_text)


@dp.callback_query(F.data.startswith("dep_cancel:"))
async def cb_dep_cancel(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    duel_id = callback.data.split(":", 1)[1]
    duel = active_duels.get(duel_id)

    if not duel:
        await callback.answer("Этот вызов уже закрыт.", show_alert=True)
        return

    if callback.from_user.id != duel["creator_id"]:
        await callback.answer("Отменить вызов может только его автор.", show_alert=True)
        return

    active_duels.pop(duel_id, None)
    await callback.answer("Вызов отменён.")

    if isinstance(callback.message, Message):
        safe_name = html.escape(duel["creator_name"])
        with suppress(TelegramAPIError):
            await callback.message.edit_text(
                f"❌ <b>{safe_name}</b> отменил вызов на {duel['amount']} Lp."
            )


@dp.message(
    Command("rr", "roulette", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_rr(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    chat_id = message.chat.id
    key = (chat_id, user.id)
    now = time.monotonic()

    cleanup_expired_roulettes(now)
    cleanup_expired_mines(now)
    cleanup_expired_towers(now)

    if key in last_rr and now - last_rr[key] < RR_COOLDOWN:
        await send_cooldown_reply(
            message, bot, "rr", RR_COOLDOWN - (now - last_rr[key])
        )
        return

    upsert_chat(chat_id, message.chat.title)

    if find_active_game(chat_id, user.id, only="roulette"):
        await send_temp_warn(
            message, bot, "rr",
            delete_previous=False,
            text="Ты уже участвуешь в русской рулетке в этом чате.",
        )
        return

    reason = get_active_block_reason(chat_id, user.id, skip=("roulette", "case"))
    if reason:
        await send_temp_warn(
            message, bot, "rr",
            delete_previous=False,
            text=reason,
        )
        return

    raw_arg = (command.args or "").strip()
    if not raw_arg.isdigit() or int(raw_arg) <= 0:
        await send_temp_warn(
            message, bot, "rr",
            delete_previous=False,
            text="Укажи ставку целым числом больше 0, например:\n"
            "<code>/rr 10</code>",
        )
        return

    amount = int(raw_arg)
    user_level = get_larp_level(chat_id, user.id)
    if user_level < amount:
        await send_temp_warn(
            message, bot, "rr",
            delete_previous=False,
            text=f"Недостаточно ларпа для ставки. Твой баланс: <b>{user_level} Lp</b>.",
        )
        return

    game_id = secrets.token_hex(4)
    active_roulettes[game_id] = {
        "game_id": game_id,
        "chat_id": chat_id,
        "message_id": None,
        "creator_id": user.id,
        "creator_name": user.full_name,
        "amount": amount,
        "stage": "choosing_size",
        "max_players": 0,
        "players": [{"id": user.id, "name": user.full_name, "alive": True}],
        "turn_idx": 0,
        "turn_token": "",
        "shots": 0,
        "created_at": now,
    }

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="2 игрока",
                    callback_data=f"rr_size:{game_id}:2",
                ),
                InlineKeyboardButton(
                    text="3 игрока",
                    callback_data=f"rr_size:{game_id}:3",
                ),
                InlineKeyboardButton(
                    text="4 игрока",
                    callback_data=f"rr_size:{game_id}:4",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="❌ Отменить",
                    callback_data=f"rr_cancel:{game_id}",
                )
            ],
        ]
    )

    safe_name = html.escape(user.full_name)
    sent = await message.answer(
        f"🔫 <b>{safe_name}</b> запускает русскую рулетку на <b>{amount} Lp</b>!\n"
        f"Выберите количество игроков:",
        reply_markup=keyboard,
    )
    active_roulettes[game_id]["message_id"] = sent.message_id


@dp.callback_query(F.data.startswith("rr_size:"))
async def cb_rr_size(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    parts = callback.data.split(":")
    if len(parts) != 3:
        return
    game_id, size_str = parts[1], parts[2]
    game = active_roulettes.get(game_id)
    now = time.monotonic()

    if not game or now - game["created_at"] >= RR_EXPIRE_SECONDS:
        active_roulettes.pop(game_id, None)
        await callback.answer("Эта игра уже неактуальна.", show_alert=True)
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text("⌛ Время ожидания истекло.")
        return

    if callback.from_user.id != game["creator_id"]:
        await callback.answer(
            "Выбрать количество игроков может только создатель игры.", show_alert=True
        )
        return

    if game["stage"] != "choosing_size" or size_str not in {"2", "3", "4"}:
        await callback.answer()
        return

    game["max_players"] = int(size_str)
    game["stage"] = "recruiting"
    game["created_at"] = now

    text, keyboard = format_rr_lobby(game)
    await callback.answer()
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.edit_text(text, reply_markup=keyboard)


@dp.callback_query(F.data.startswith("rr_join:"))
async def cb_rr_join(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = active_roulettes.get(game_id)
    now = time.monotonic()

    if not game or game["stage"] != "recruiting" or now - game["created_at"] >= RR_EXPIRE_SECONDS:
        if game and game.get("stage") != "playing":
            active_roulettes.pop(game_id, None)
        await callback.answer("Набор в эту игру уже закрыт.", show_alert=True)
        if isinstance(callback.message, Message) and not game:
            with suppress(TelegramAPIError):
                await callback.message.edit_text("⌛ Набор игроков истёк.")
        return

    joiner = callback.from_user
    if any(p["id"] == joiner.id for p in game["players"]):
        await callback.answer("Ты уже в списке участников!", show_alert=True)
        return

    chat_id = game["chat_id"]
    if find_active_game(chat_id, joiner.id, only="roulette"):
        await callback.answer(
            "Ты уже участвуешь в другой русской рулетке!", show_alert=True
        )
        return

    reason = get_active_block_reason(
        chat_id, joiner.id, skip=("roulette", "case"), style="exclaim"
    )
    if reason:
        await callback.answer(reason, show_alert=True)
        return

    amount = game["amount"]
    joiner_level = get_larp_level(chat_id, joiner.id)
    if joiner_level < amount:
        await callback.answer(
            f"Недостаточно ларпа! У тебя {joiner_level} Lp, а нужно минимум {amount} Lp.",
            show_alert=True,
        )
        return

    game["players"].append({"id": joiner.id, "name": joiner.full_name, "alive": True})

    if len(game["players"]) < game["max_players"]:
        text, keyboard = format_rr_lobby(game)
        await callback.answer("Ты в игре!")
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(text, reply_markup=keyboard)
        return

    valid_players = []
    dropped_names = []
    for p in game["players"]:
        if get_larp_level(chat_id, p["id"]) >= amount:
            valid_players.append(p)
        else:
            dropped_names.append(html.escape(p["name"]))

    if len(valid_players) < game["max_players"]:
        game["players"] = valid_players
        if not valid_players:
            active_roulettes.pop(game_id, None)
            await callback.answer("Игра отменена: у игроков не хватило ларпа.", show_alert=True)
            if isinstance(callback.message, Message):
                with suppress(TelegramAPIError):
                    await callback.message.edit_text(
                        "❌ Игра отменена: у участников недостаточно ларпа."
                    )
            return

        note = f"Выбыли из-за нехватки ларпа: {', '.join(dropped_names)}"
        text, keyboard = format_rr_lobby(game, note=note)
        await callback.answer("Не у всех участников хватило баланса.", show_alert=True)
        if isinstance(callback.message, Message):
            with suppress(TelegramAPIError):
                await callback.message.edit_text(text, reply_markup=keyboard)
        return

    game["stage"] = "playing"
    game["turn_idx"] = 0
    last_rr[(chat_id, game["creator_id"])] = now
    text, keyboard = format_rr_turn(game)
    schedule_rr_turn_timeout(bot, game)

    await callback.answer("Игра начинается!")
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.edit_text(text, reply_markup=keyboard)


@dp.callback_query(F.data.startswith("rr_shoot:"))
async def cb_rr_shoot(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = active_roulettes.get(game_id)

    if not game or game.get("stage") != "playing":
        await callback.answer("Эта игра уже завершена.", show_alert=True)
        return

    current_player = game["players"][game["turn_idx"]]
    if callback.from_user.id != current_player["id"]:
        await callback.answer(
            f"Сейчас очередь игрока {current_player['name']}!", show_alert=True
        )
        return

    if game.get("turn_token") == "locked":
        await callback.answer()
        return

    game["turn_token"] = "locked"
    await callback.answer()
    await execute_rr_shot(bot, game, auto=False)


@dp.callback_query(F.data.startswith("rr_cancel:"))
async def cb_rr_cancel(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return

    game_id = callback.data.split(":", 1)[1]
    game = active_roulettes.get(game_id)

    if not game or game.get("stage") == "playing":
        await callback.answer("Эту игру уже нельзя отменить.", show_alert=True)
        return

    if callback.from_user.id != game["creator_id"]:
        await callback.answer("Отменить игру может только её создатель.", show_alert=True)
        return

    active_roulettes.pop(game_id, None)
    await callback.answer("Игра отменена.")

    if isinstance(callback.message, Message):
        safe_name = html.escape(game["creator_name"])
        with suppress(TelegramAPIError):
            await callback.message.edit_text(
                f"❌ <b>{safe_name}</b> отменил русскую рулетку на {game['amount']} Lp."
            )


@dp.message(
    Command("topLarp", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_top_larp(message: Message, bot: Bot) -> None:
    now = time.monotonic()
    chat_id = message.chat.id

    if chat_id in last_top and now - last_top[chat_id] < TOP_COOLDOWN:
        await send_cooldown_reply(
            message, bot, "top", TOP_COOLDOWN - (now - last_top[chat_id])
        )
        return
    last_top[chat_id] = now

    upsert_chat(chat_id, message.chat.title)

    prev_top_id = last_top_msg_id.pop(chat_id, None)
    if prev_top_id:
        schedule_delete_by_id(bot, chat_id, prev_top_id)

    top_users = get_top_larpers(chat_id, limit=10)

    if not top_users:
        sent = await message.answer("В этой группе ещё никто не ларпил. Пропишите /larp!")
        last_top_msg_id[chat_id] = sent.message_id
        return

    lines = ["🏆 <b>Топ-10 ларперов чата:</b>\n"]

    for index, (name, level) in enumerate(top_users, start=1):
        safe_name = html.escape(name)
        lines.append(f"{index}| {safe_name} — <b>{level} Lp</b>")

    sent = await message.answer("\n".join(lines))
    last_top_msg_id[chat_id] = sent.message_id


def menu_button(label: str, user_id: int, action: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=label, callback_data=f"mn:{user_id}:{action}")


def build_menu_screen(
    action: str, user_id: int, args: list[str], chat_id: int | None = None
) -> tuple[str, InlineKeyboardMarkup]:
    def button(label: str, target: str) -> InlineKeyboardButton:
        return menu_button(label, user_id, target)

    if action == "casino":
        mines_variants = "/".join(map(str, MINES_OPTIONS))
        tower_cfg = TOWER_MODES["tower"]
        pyramid_cfg = TOWER_MODES["pyramid"]
        tower_max = calc_tower_multiplier("tower", len(tower_cfg["doors"]))
        pyramid_max = calc_tower_multiplier("pyramid", len(pyramid_cfg["doors"]))
        text = (
            "🎰 <b>Казино</b>\n\n"
            f"• Мины — поле {MINES_GRID_DIM}×{MINES_GRID_DIM}, мины {mines_variants}\n"
            "• Очко (21) — дилер добирает до 17\n"
            f"• Кейсы — от {CASE_BASIC_PRICE} Lp\n"
            f"• Цветная рулетка — ставки {WHEEL_MIN_BET}–{WHEEL_MAX_BET} Lp\n"
            f"• Башня ({len(tower_cfg['doors'])} эт.) и Пирамида ({len(pyramid_cfg['doors'])} эт.) — "
            f"до x{tower_max:.2f} / x{pyramid_max:.2f}, вывод со {TOWER_MIN_CASHOUT_FLOOR}-го этажа\n"
            "• Верёвка — бесконечный подъём, обрыв 30%\n"
            "• Кости — угадай 1–3 числа (x4 / x2.5 / x1.8)\n\n"
            "Выбери игру:"
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [button("💣 Мины", "bets:mines")],
                [button("🃏 Очко (21)", "bets:bj")],
                [button("📦 Кейсы", "cases")],
                [button("🎡 Цветная рулетка", "colors")],
                [button("🗼 Башня", "bets:tower")],
                [button("🧗 Верёвка", "bets:rope")],
                [button("🎲 Кости", "dice")],
                [button("⬅️ Назад", "main")],
            ]
        )
        return text, keyboard

    if action == "pvp":
        text = (
            "⚔️ <b>PvP</b>\n\n"
            "• Дуэль 1 на 1 — ставки от 25 Lp\n"
            "• Русская рулетка — 2–4 игрока\n"
            "• Ограбить случайного — <code>/rob random</code>\n\n"
            "Конкретного игрока: ответь на его сообщение <code>/rob</code>.\n"
            "Перевести ларп: <code>/give @ник 50</code>."
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [button("🎲 Дуэль 1 на 1", "bets:duel")],
                [button("🔫 Русская рулетка", "bets:rr")],
                [button("🦹 Ограбить случайного", "do:rob")],
                [button("⬅️ Назад", "main")],
            ]
        )
        return text, keyboard

    if action == "bets":
        game = args[0] if args else ""
        if game in ("mines", "bj", "tower", "rope"):
            if game == "mines":
                title = "💣 <b>Мины</b>"
            elif game == "tower":
                title = "🗼 <b>Башня</b>"
            elif game == "rope":
                title = "🧗 <b>Верёвка</b>"
            else:
                title = "🃏 <b>Очко (21)</b>"
            hint = "Выбери ставку (или укажи свою от 1 Lp / all командой):"
            bets = (10, 25, 50, 100)
            back = "casino"
        elif game == "duel":
            title = "🎲 <b>Дуэль 1 на 1</b>"
            hint = "Выбери ставку:"
            bets = (25, 50, 100)
            back = "pvp"
        elif game == "rr":
            title = "🔫 <b>Русская рулетка</b>"
            hint = "Выбери ставку:"
            bets = (25, 50, 100)
            back = "pvp"
        else:
            return build_menu_screen("main", user_id, [], chat_id)

        rows = [
            [button(f"{bet} Lp", f"do:{game}:{bet}") for bet in bets]
        ]
        if game in ("duel", "mines", "bj", "tower", "rope"):
            rows.append([button("Ва-банк", f"do:{game}:all")])
        rows.append([button("⬅️ Назад", back)])
        return f"{title}\n\n{hint}", InlineKeyboardMarkup(inline_keyboard=rows)

    if action == "cases":
        text = "📦 <b>Кейсы</b>\n\nВыбери кейс:"
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [button(f"📦 Обычный ({CASE_BASIC_PRICE} Lp)", "do:case:basic")],
                [button(f"💎 Элитный ({CASE_PREMIUM_PRICE} Lp)", "do:case:premium")],
                [button("⬅️ Назад", "casino")],
            ]
        )
        return text, keyboard

    if action == "colors":
        text = "🎡 <b>Цветная рулетка</b>\n\nСначала выбери цвет:"
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [button("🔴 Красный x2", "wheelbet:red")],
                [button("⚫ Чёрный x2", "wheelbet:black")],
                [button("🟢 Зелёный x10", "wheelbet:green")],
                [button("⬅️ Назад", "casino")],
            ]
        )
        return text, keyboard

    if action == "wheelbet":
        color = args[0] if args else ""
        if color not in WHEEL_COLORS:
            return build_menu_screen("main", user_id, [], chat_id)

        color_name, color_emoji, color_mult = WHEEL_COLORS[color]
        text = (
            f"🎡 <b>Цветная рулетка</b>\n"
            f"Цвет: {color_emoji} <b>{color_name}</b> (x{color_mult})\n\n"
            f"Выбери ставку (или укажи свою от 1 Lp / all командой):"
        )
        rows = [
            [
                button(f"{bet} Lp", f"do:wheel:{color}:{bet}")
                for bet in (10, 25, 50, 100)
            ],
            [button("Ва-банк", f"do:wheel:{color}:all")],
            [button("⬅️ Назад", "colors")],
        ]
        return text, InlineKeyboardMarkup(inline_keyboard=rows)

    if action == "dice":
        text = (
            "🎲 <b>Кости</b>\n\n"
            "Команда: <code>/dice &lt;числа 1–6&gt; &lt;ставка&gt;</code>\n"
            "Укажи от 1 до 3 разных чисел, ставка — в конце.\n\n"
            "Множители:\n"
            "• 1 число — <b>x4</b>\n"
            "• 2 числа — <b>x2.5</b>\n"
            "• 3 числа — <b>x1.8</b>\n\n"
            f"Ставки: <b>{DICE_MIN_BET}–{DICE_MAX_BET} Lp</b>, кулдаун {DICE_COOLDOWN // 60} мин.\n"
            "Пример: <code>/dice 2 5 50</code> или <code>/dice 6 all</code>"
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[[button("⬅️ Назад", "casino")]]
        )
        return text, keyboard

    if action == "booster":
        chance_pct = round(LARP_BOOSTER_CHANCE * 100)
        chance2_pct = round(LARP_BOOSTER2_CHANCE * 100)
        booster_level = (
            get_larp_booster_level(chat_id, user_id)
            if chat_id is not None
            else 0
        )
        if booster_level >= 2:
            text = (
                "⚡ <b>Ларп-усилитель</b>\n\n"
                "Статус: <b>Максимальный уровень 2</b>\n"
                f"С шансом <b>{chance2_pct}%</b> утраивает "
                f"(<b>x{LARP_BOOSTER2_MULT}</b>) награду за <code>/larp</code>.\n"
                "Проверить статус можно командой <code>/boost</code>."
            )
            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[[button("⬅️ Назад", "main")]]
            )
            return text, keyboard

        if booster_level == 1:
            text = (
                "⚡ <b>Ларп-усилитель</b>\n\n"
                "Статус: ✅ <b>Уровень 1 активирован</b>\n"
                f"Текущий эффект: с шансом <b>{chance_pct}%</b> удваивает "
                f"(<b>x{LARP_BOOSTER_MULT}</b>) награду за <code>/larp</code>.\n\n"
                f"Улучшение до уровня 2: с шансом <b>{chance2_pct}%</b> утраивает "
                f"(<b>x{LARP_BOOSTER2_MULT}</b>) награду.\n"
                f"Цена улучшения: <b>{LARP_BOOSTER2_PRICE} Lp</b>.\n"
                "Проверить статус можно командой <code>/boost</code>."
            )
            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        button(
                            f"⚡ Улучшить до x{LARP_BOOSTER2_MULT} за {LARP_BOOSTER2_PRICE} Lp",
                            "do:boost:buy",
                        )
                    ],
                    [button("⬅️ Назад", "main")],
                ]
            )
            return text, keyboard

        text = (
            "⚡ <b>Ларп-усилитель</b>\n\n"
            f"С шансом <b>{chance_pct}%</b> удваивает (<b>x{LARP_BOOSTER_MULT}</b>) "
            f"награду за <code>/larp</code>.\n"
            f"Цена: <b>{LARP_BOOSTER_PRICE} Lp</b> (навсегда в этом чате).\n"
            f"Проверить статус можно командой <code>/boost</code>."
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [button(f"⚡ Купить ({LARP_BOOSTER_PRICE} Lp)", "do:boost:buy")],
                [button("⬅️ Назад", "main")],
            ]
        )
        return text, keyboard

    if action == "farm":
        start_rate = FARM_LEVELS[1]["rate"]
        start_price = FARM_LEVELS[1]["price"]
        max_rate = FARM_LEVELS[FARM_MAX_LEVEL]["rate"]
        max_cap = max_rate * FARM_MAX_HOURS
        text = (
            "🌾 <b>Ферма</b>\n\n"
            f"• Пассивный доход: 4 уровня — от <b>{start_rate} Lp/ч</b> "
            f"до <b>{max_rate} Lp/ч</b>.\n"
            f"• Накопление идёт до <b>{FARM_MAX_HOURS} ч</b> "
            f"(максимум <b>{max_cap} Lp</b> в день на "
            f"{FARM_MAX_LEVEL} ур.).\n"
            "• Накопленные Lp нельзя украсть через <code>/rob</code> до сбора.\n"
            "• Усилитель <code>/boost</code> на ферму не влияет.\n"
        )
        if chat_id is not None:
            farm_level, farm_last_claim = get_farm_state(chat_id, user_id)
            if farm_level <= 0 or farm_level not in FARM_LEVELS:
                text += (
                    f"\nСтатус: не куплена (цена <b>{start_price} Lp</b>)"
                )
            else:
                farm_rate = FARM_LEVELS[farm_level]["rate"]
                farm_claimable, farm_max_cap, _, _ = calc_farm_income(
                    farm_level, farm_last_claim, time.time()
                )
                text += (
                    f"\nСтатус: <b>ур. {farm_level}/{FARM_MAX_LEVEL}</b> "
                    f"({farm_rate} Lp/ч)\n"
                    f"📦 Накоплено: <b>{farm_claimable}/{farm_max_cap} Lp</b>"
                )
        text += (
            "\n\nОткрыть карточку: <code>/farm</code> "
            "или кнопкой ниже."
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [button("🌾 Открыть ферму", "do:farm")],
                [button("⬅️ Назад", "main")],
            ]
        )
        return text, keyboard

    if action == "suggest":
        text = (
            "💡 <b>Предложить идею</b>\n\n"
            "Отправь команду:\n"
            "<code>/suggest Твоя идея события</code>\n\n"
            "Идея уйдёт админам с кнопками статуса."
        )
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[[button("⬅️ Назад", "main")]]
        )
        return text, keyboard

    if action == "main":
        text = "🎮 <b>Меню Larp</b>\n\nВыбери действие:"
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [button("🌱 Ларпить", "do:larp")],
                [
                    button("👤 Профиль", "do:profile"),
                    button("🏆 Топ-10", "do:top"),
                ],
                [
                    button("🎰 Казино", "casino"),
                    button("⚔️ PvP", "pvp"),
                ],
                [
                    button("⚡ Усилитель", "booster"),
                    button("🌾 Ферма", "farm"),
                ],
                [button("💡 Предложить идею", "suggest")],
            ]
        )
        return text, keyboard

    return build_menu_screen("main", user_id, [], chat_id)


async def menu_launch(callback: CallbackQuery, bot: Bot, args: list[str]) -> None:
    if not callback.from_user or not isinstance(callback.message, Message):
        await callback.answer()
        return

    menu_message = callback.message
    user_message = menu_message.model_copy(
        update={"from_user": callback.from_user}
    )
    target = args[0] if args else ""
    payload = args[1:]

    remaining = get_cooldown_remaining(
        target, menu_message.chat.id, callback.from_user.id
    )
    if remaining > 0:
        label = MENU_COOLDOWN_LABELS.get(target, "Команда на кулдауне, осталось")
        await callback.answer(f"⏳ {label} {format_remaining(remaining)}")
        return

    await callback.answer()

    if target == "larp":
        await cmd_larp(user_message, bot)
    elif target == "profile":
        await cmd_profile(user_message, CommandObject(args=""), bot)
    elif target == "top":
        await cmd_top_larp(user_message, bot)
    elif target == "boost":
        arg = payload[0] if payload else ""
        await cmd_boost(user_message, CommandObject(args=arg))
    elif target == "farm":
        await cmd_farm(user_message)
    elif target == "mines" and payload:
        await cmd_mines(user_message, CommandObject(args=payload[0]), bot)
    elif target == "bj" and payload:
        await cmd_bj(user_message, CommandObject(args=payload[0]), bot)
    elif target == "tower" and payload:
        await cmd_tower(user_message, CommandObject(args=payload[0]), bot)
    elif target == "rope" and payload:
        await cmd_rope(user_message, CommandObject(args=payload[0]), bot)
    elif target == "case" and payload and payload[0] in ("basic", "premium"):
        await cmd_case(
            user_message,
            CommandObject(args="1" if payload[0] == "basic" else "2"),
            bot,
        )
    elif target == "wheel" and len(payload) >= 2:
        await cmd_wheel(
            user_message,
            CommandObject(args=f"{payload[1]} {payload[0]}"),
            bot,
        )
    elif target == "duel" and payload:
        await cmd_dep(user_message, CommandObject(args=payload[0]), bot)
    elif target == "rr" and payload:
        await cmd_rr(user_message, CommandObject(args=payload[0]), bot)
    elif target == "rob":
        await cmd_rob(user_message, CommandObject(args="random"), bot)
    else:
        return

    menu_key = (menu_message.chat.id, callback.from_user.id)
    if last_menu_msg_id.get(menu_key) == menu_message.message_id:
        last_menu_msg_id.pop(menu_key, None)

    with suppress(TelegramAPIError):
        await menu_message.delete()


@dp.message(
    Command("menu", "commands", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_menu(message: Message, bot: Bot) -> None:
    if not message.from_user:
        return

    chat_id = message.chat.id
    key = (chat_id, message.from_user.id)
    now = time.monotonic()

    if key in last_menu and now - last_menu[key] < MENU_COOLDOWN:
        await send_cooldown_reply(
            message, bot, "menu", MENU_COOLDOWN - (now - last_menu[key])
        )
        return
    last_menu[key] = now

    upsert_chat(chat_id, message.chat.title)

    prev_id = last_menu_msg_id.pop(key, None)
    if prev_id:
        schedule_delete_by_id(bot, chat_id, prev_id)

    text, keyboard = build_menu_screen("main", message.from_user.id, [], chat_id)
    sent = await message.answer(text, reply_markup=keyboard)
    last_menu_msg_id[key] = sent.message_id


@dp.callback_query(F.data.startswith("mn:"))
async def cb_menu(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.from_user or not callback.data:
        return

    parts = callback.data.split(":")
    if len(parts) < 3 or parts[0] != "mn":
        return

    try:
        owner_id = int(parts[1])
    except ValueError:
        return

    if callback.from_user.id != owner_id:
        await callback.answer("Открой своё меню через /menu", show_alert=True)
        return

    action = parts[2]
    args = parts[3:]

    if action == "do":
        await menu_launch(callback, bot, args)
        return

    menu_chat_id = (
        callback.message.chat.id
        if isinstance(callback.message, Message)
        else None
    )
    text, keyboard = build_menu_screen(action, owner_id, args, menu_chat_id)
    await callback.answer()
    if isinstance(callback.message, Message):
        with suppress(TelegramAPIError):
            await callback.message.edit_text(text, reply_markup=keyboard)


@dp.message(
    Command("suggest", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_suggest(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user:
        return

    user = message.from_user
    now = time.monotonic()

    if user.id in last_suggest and now - last_suggest[user.id] < SUGGEST_COOLDOWN:
        await react_sleep(message)
        return

    upsert_chat(message.chat.id, message.chat.title)

    idea = (command.args or "").strip()
    if not idea or len(idea) > 200:
        text = (
            "Напишите вашу идею сразу после команды, например:\n"
            "<code>/suggest Вы используете виндовс11</code>"
            if not idea
            else "Слишком длинное предложение (максимум 200 символов)."
        )
        await send_temp_warn(
            message, bot, "suggest",
            text,
            per_chat=False,
            delete_previous=False,
        )
        return

    author = html.escape(user.full_name)
    if user.username:
        author += f" (@{user.username})"
    chat_title = html.escape(message.chat.title or "Группа")
    safe_idea = html.escape(idea)

    admin_text = (
        f"💡 <b>Новое предложение события</b>\n"
        f"Чат: {chat_title}\n"
        f"От: {author}\n\n"
        f"«{safe_idea}»"
    )

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Сделал", callback_data="sug_done"),
                InlineKeyboardButton(text="❌ Отклонил", callback_data="sug_reject"),
            ]
        ]
    )

    target_chat = SUGGEST_CHAT_ID or ADMIN_ID
    try:
        await bot.send_message(target_chat, admin_text, reply_markup=keyboard)
    except TelegramAPIError as err:
        logging.error("Не удалось отправить предложение: %s", err)
        return

    last_suggest[user.id] = now
    await message.reply("✅ Спасибо! Идея отправлена админу.")


@dp.callback_query(F.data.in_({"sug_done", "sug_reject"}))
async def cb_suggest_status(callback: CallbackQuery) -> None:
    if not callback.from_user or callback.from_user.id != ADMIN_ID:
        await callback.answer("Только админ может менять статус.", show_alert=True)
        return

    if not isinstance(callback.message, Message):
        await callback.answer()
        return

    if callback.data == "sug_done":
        status_line = "\n\n✅ <b>Статус: Сделано</b>"
        toast = "Отмечено: сделано"
    else:
        status_line = "\n\n❌ <b>Статус: Отклонено</b>"
        toast = "Отмечено: отклонено"

    await callback.answer(toast)
    with suppress(TelegramAPIError):
        await callback.message.edit_text(
            callback.message.html_text + status_line,
            reply_markup=None,
        )


@dp.message(
    Command("kit", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_kit(message: Message) -> None:
    if not message.from_user or message.from_user.is_bot:
        return

    key = (message.chat.id, message.from_user.id)
    now = time.monotonic()
    if key in last_kit and now - last_kit[key] < KIT_COOLDOWN:
        await react_sleep(message)
        return
    last_kit[key] = now

    count = random.randint(2, 10)
    await message.reply(" ".join(["Мяу"] + ["мяу"] * (count - 1)))


@dp.message(
    Command("zakkk", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_zakkk(message: Message) -> None:
    if not message.from_user or message.from_user.is_bot:
        return

    key = (message.chat.id, message.from_user.id)
    now = time.monotonic()
    if key in last_kit and now - last_kit[key] < KIT_COOLDOWN:
        await react_sleep(message)
        return
    last_kit[key] = now

    await message.reply("🥶")


@dp.message(
    Command("rban", ignore_case=True),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_rban(message: Message, command: CommandObject, bot: Bot) -> None:
    chat_id = message.chat.id

    if message.from_user and message.from_user.id == ADMIN_ID:
        arg = (command.args or "").strip().lower()
        if arg in {"off", "выкл"}:
            upsert_chat(chat_id, message.chat.title)
            set_rban_enabled(chat_id, False)
            await message.reply(
                "🔇 Команда /rban выключена в этом чате. Включить: /rban on"
            )
            return
        if arg in {"on", "вкл"}:
            upsert_chat(chat_id, message.chat.title)
            set_rban_enabled(chat_id, True)
            await message.reply("✅ Команда /rban включена в этом чате.")
            return

    if not RBAN_ENABLED or not is_rban_enabled(chat_id):
        return

    now = time.monotonic()
    if chat_id in last_rban and now - last_rban[chat_id] < RBAN_COOLDOWN:
        await react_sleep(message)
        return

    upsert_chat(chat_id, message.chat.title)

    if chat_id not in rban_admins_seeded:
        rban_admins_seeded.add(chat_id)
        try:
            admins = await bot.get_chat_administrators(chat_id)
        except TelegramAPIError:
            admins = []
        for member in admins:
            user = member.user
            if user.is_bot or user.id in IGNORED_USER_IDS:
                continue
            remember_chat_member(
                chat_id,
                user.id,
                user.full_name,
                user.username,
                force=True,
            )

    members = get_chat_members(chat_id)
    if not members:
        await message.reply(
            "В базе чата пока пусто — пусть кто-нибудь напишет сообщение."
        )
        return

    random.shuffle(members)
    target_id = None
    target_name = None
    for user_id, name, _username in members[:15]:
        try:
            member = await bot.get_chat_member(chat_id, user_id)
        except TelegramBadRequest as err:
            err_msg = (err.message or "").lower()
            if any(
                marker in err_msg
                for marker in (
                    "user not found",
                    "participant_id_invalid",
                    "user_not_participant",
                )
            ):
                remove_chat_member(chat_id, user_id)
                continue
            target_id = user_id
            target_name = name
            break
        except TelegramAPIError:
            target_id = user_id
            target_name = name
            break

        member_user = member.user
        if (
            member_user.is_bot
            or member_user.id in IGNORED_USER_IDS
            or member.status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}
            or (
                member.status == ChatMemberStatus.RESTRICTED
                and not member.is_member
            )
        ):
            remove_chat_member(chat_id, user_id)
            continue

        fresh_name = member_user.full_name
        remember_chat_member(
            chat_id,
            user_id,
            fresh_name,
            member_user.username,
            force=True,
        )
        target_id = user_id
        target_name = fresh_name
        break

    if target_id is None or target_name is None:
        await message.reply(
            "Не удалось выбрать участника — попробуй ещё раз позже."
        )
        return

    last_rban[chat_id] = now
    mention = (
        f'<a href="tg://user?id={target_id}">'
        f"{html.escape(target_name)}</a>"
    )
    await message.reply(f"⚡ Боги выбрали {mention} в качестве жертвы!")


async def main() -> None:
    global BOT_START_TIME
    if not BOT_TOKEN:
        raise RuntimeError("Переменная окружения BOT_TOKEN не задана")
    BOT_START_TIME = time.monotonic()
    init_db()
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    await bot.delete_webhook(drop_pending_updates=True)
    logging.info("Бот запущен")
    await dp.start_polling(
        bot,
        allowed_updates=dp.resolve_used_update_types(),
    )


if __name__ == "__main__":
    asyncio.run(main())
