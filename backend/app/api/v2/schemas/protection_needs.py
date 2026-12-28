from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import Field

from app.api.v2.schemas.base import RequestSchema, ResponseSchema
from app.domain.enums import ProtectionNeedType


class ProtectionNeedCreateItem(RequestSchema):
    need_type: ProtectionNeedType
    amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    is_secured: bool = False


class ProtectionNeedsCreateRequest(RequestSchema):
    protection_needs: list[ProtectionNeedCreateItem] = Field(
        min_length=1, max_length=50
    )


class ProtectionNeedUpdateRequest(RequestSchema):
    need_type: ProtectionNeedType | None = None
    amount: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    is_secured: bool | None = None


class ProtectionNeedResponse(ResponseSchema):
    id: UUID
    client_id: UUID
    need_type: ProtectionNeedType
    amount: Decimal
    is_secured: bool
    created_at: datetime | None
    updated_at: datetime | None
