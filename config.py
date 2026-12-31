import os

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

DB_PATH = "larp.db"

WARN_REPEAT_SECONDS = 15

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
