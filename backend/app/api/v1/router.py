from fastapi import APIRouter

from app.api.v1.admin_ops import router as admin_ops_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.auth import router as auth_router
from app.api.v1.cases import router as cases_router
from app.api.v1.health import router as health_router
from app.api.v1.matching import router as matching_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.public_helpdesks import router as public_helpdesks_router
from app.api.v1.qr_family import router as qr_family_router
from app.api.v1.realtime import router as realtime_router
from app.api.v1.reports import router as reports_router
from app.api.v1.sync import router as sync_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(public_helpdesks_router)
api_router.include_router(admin_ops_router)
api_router.include_router(qr_family_router)
api_router.include_router(reports_router)
api_router.include_router(matching_router)
api_router.include_router(cases_router)
api_router.include_router(realtime_router)
api_router.include_router(sync_router)
api_router.include_router(notifications_router)
api_router.include_router(analytics_router)
