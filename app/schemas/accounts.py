from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.config import MAX_BIGINT
from app.schemas.common import Identifier, InputModel


class TopupRequest(InputModel):
    user_id: Identifier
    payment_id: Identifier
    amount: Annotated[int, Field(strict=True, gt=0, le=MAX_BIGINT)]


class TopupResponse(BaseModel):
    payment_id: str
    credited: bool
    balance: int


class OperationResponse(BaseModel):
    id: int
    kind: Literal["topup", "debit", "refund"]
    amount: int
    payment_id: str | None
    generation_id: int | None
    created_at: datetime


class BalanceResponse(BaseModel):
    user_id: str
    balance: int
    operations: list[OperationResponse]
