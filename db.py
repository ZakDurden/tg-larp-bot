import math
import random
import sqlite3
import time

import state
from config import (
    DB_PATH,
    DEFAULT_ALLOWED_CHATS,
    DEFAULT_EVENTS,
    EVENT_CHANCE,
    FARM_LEVELS,
    FARM_MAX_HOURS,
    FARM_MAX_LEVEL,
    FARM_MAX_SECONDS,
    LARP_BOOSTER2_PRICE,
    LARP_BOOSTER_PRICE,
    ROB_CHASE_RETURN_SHARE,
    ROB_FINE_MAX,
    ROB_FINE_MIN,
    ROB_FINE_VICTIM_SHARE,
    ROB_MIN_BALANCE,
    ROB_STEAL_MAX,
    ROB_STEAL_MIN,
    ROB_SUCCESS_CHANCE,
    ROB_VICTIM_COOLDOWN,
    SUGGEST_CHAT_ID,
)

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
        state.allowed_chat_ids.clear()
        state.allowed_chat_ids.update(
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
    cached = state.chat_members_cache.get(key)
    if (
        not force
        and cached is not None
        and cached[0] == name
        and cached[1] == norm_u
        and now - cached[2] < 600
    ):
        return
    upsert_chat_member(chat_id, user_id, name, username)
    state.chat_members_cache[key] = (name, norm_u, now)


def remove_chat_member(chat_id: int, user_id: int) -> None:
    state.chat_members_cache.pop((chat_id, user_id), None)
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
    return chat_id in state.allowed_chat_ids


def add_allowed_chat(chat_id: int) -> bool:
    with get_db() as conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO allowed_chats (chat_id) VALUES (?)",
            (chat_id,),
        )
        added = cur.rowcount > 0
    state.allowed_chat_ids.add(chat_id)
    return added


def remove_allowed_chat(chat_id: int) -> bool:
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM allowed_chats WHERE chat_id = ?",
            (chat_id,),
        )
        removed = cur.rowcount > 0
    state.allowed_chat_ids.discard(chat_id)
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
