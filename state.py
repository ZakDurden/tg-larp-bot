import asyncio
import time

bot_start_time = time.monotonic()
allowed_chat_ids: set[int] = set()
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

cleanstats_lock = asyncio.Lock()
