from fastapi import APIRouter

from app.api.v2.routers import (
    availability,
    clients,
    google_meet_integration,
    google_oauth,
    public_booking,
)

router = APIRouter()

router.include_router(availability.router)
router.include_router(clients.router)
router.include_router(google_oauth.router)
router.include_router(google_meet_integration.router)
router.include_router(google_meet_integration.public_router)
router.include_router(public_booking.router)
