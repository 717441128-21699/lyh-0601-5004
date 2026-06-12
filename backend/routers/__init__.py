from backend.routers.auth import router as auth_router
from backend.routers.users import router as users_router
from backend.routers.assets import router as assets_router
from backend.routers.benchmarks import router as benchmarks_router
from backend.routers.scans import router as scans_router
from backend.routers.tickets import router as tickets_router
from backend.routers.reports import router as reports_router
from backend.routers.notifications import router as notifications_router
from backend.routers.audit_logs import router as audit_logs_router
from backend.routers.dashboard import router as dashboard_router

all_routers = [
    auth_router,
    users_router,
    assets_router,
    benchmarks_router,
    scans_router,
    tickets_router,
    reports_router,
    notifications_router,
    audit_logs_router,
    dashboard_router,
]

__all__ = ["all_routers"]
