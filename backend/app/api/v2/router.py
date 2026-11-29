from fastapi import APIRouter

from app.api.v2.routers import (
    advisors,
    auth,
    clients,
    feature_flags,
    google_meet,
    meetings,
    notes,
    public_booking,
    tasks,
)

api_v2_router = APIRouter()
api_v2_router.include_router(auth.router)
api_v2_router.include_router(advisors.router)
api_v2_router.include_router(clients.router)
api_v2_router.include_router(feature_flags.router)
api_v2_router.include_router(google_meet.router)
api_v2_router.include_router(meetings.router)
api_v2_router.include_router(notes.router)
api_v2_router.include_router(public_booking.router)
api_v2_router.include_router(tasks.router)
api_v2_router.include_router(tasks.priority_actions_router)
