# Below 50% AI-generated code

from fastapi import APIRouter

from app.api.v1.routers import (
    advisor_registrations,
    advisors,
    client_presentations,
    clients,
    debug,
    feature_flags,
    follow_ups,
    google_meet_integration,
    meetings,
    notes,
    password_reset,
    priority_actions,
    sessions,
    tasks,
)

router = APIRouter()

router.include_router(advisor_registrations.router)
router.include_router(advisors.router)
router.include_router(clients.router)
router.include_router(client_presentations.router)
router.include_router(feature_flags.router)
router.include_router(google_meet_integration.router)
router.include_router(google_meet_integration.public_router)
router.include_router(debug.router)
router.include_router(follow_ups.router)
router.include_router(meetings.router)
router.include_router(notes.router)
router.include_router(password_reset.router)
router.include_router(priority_actions.router)
router.include_router(sessions.router)
router.include_router(tasks.router)
