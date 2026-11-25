from fastapi import APIRouter

from app.api.v1.admin import router as admin_router
from app.api.v1.auth import router as auth_router
from app.api.v1.collaboration import router as collaboration_router
from app.api.v1.concierge import router as concierge_router
from app.api.v1.health import router as health_router
from app.api.v1.invitations import router as invitations_router
from app.api.v1.recommendations import router as recommendations_router
from app.api.v1.trips import router as trips_router
from app.api.v1.users import router as users_router
from app.websocket.gateway import ws_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(users_router)
api_v1_router.include_router(trips_router)
api_v1_router.include_router(invitations_router)
api_v1_router.include_router(collaboration_router)
api_v1_router.include_router(recommendations_router)
api_v1_router.include_router(concierge_router)
api_v1_router.include_router(admin_router)
api_v1_router.include_router(ws_router)
