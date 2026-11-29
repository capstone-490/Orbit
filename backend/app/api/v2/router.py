from fastapi import APIRouter

from app.api.v2.routers import (
    advisors,
    auth,
    availability,
    clients,
    feature_flags,
    public_booking,
)

router = APIRouter()
router.include_router(advisors.router)
router.include_router(availability.router)
router.include_router(auth.router)
router.include_router(clients.router)
router.include_router(feature_flags.router)
router.include_router(public_booking.router)
