from .admin import router as admin_router
from .economy import router as economy_router
from .pvp import router as pvp_router
from .casino import router as casino_router
from .menu import router as menu_router
from .misc import router as misc_router

routers = (
    admin_router,
    economy_router,
    pvp_router,
    casino_router,
    menu_router,
    misc_router,
)

__all__ = [
    "admin_router",
    "economy_router",
    "pvp_router",
    "casino_router",
    "menu_router",
    "misc_router",
    "routers",
]
