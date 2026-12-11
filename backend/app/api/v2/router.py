from fastapi import APIRouter

from app.api.v2.routers import (
    advisors,
    auth,
    availability,
    client_presentations,
    clients,
    feature_flags,
    financials,
    goals,
    google_meet,
    meetings,
    notes,
    protection_needs,
    public_booking,
    tasks,
)

router = APIRouter()
router.include_router(advisors.router)
router.include_router(availability.router)
router.include_router(auth.router)
router.include_router(client_presentations.router)
router.include_router(clients.router)
router.include_router(feature_flags.router)
router.include_router(goals.router)
router.include_router(google_meet.router)
router.include_router(meetings.router)
router.include_router(notes.router)
router.include_router(public_booking.router)
router.include_router(tasks.router)
router.include_router(tasks.priority_actions_router)
router.include_router(financials.router)
router.include_router(protection_needs.router)
