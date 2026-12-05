from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.database import DatabasePool
from app.exceptions import PaymentConflict
from app.schemas.accounts import BalanceResponse, TopupRequest, TopupResponse
from app.schemas.common import Identifier
from app.services import accounts

router = APIRouter(tags=["credits"])


@router.post("/topup", response_model=TopupResponse)
async def topup(data: TopupRequest, pool: DatabasePool):
    try:
        return await accounts.topup(pool, data.user_id, data.payment_id, data.amount)
    except PaymentConflict as exc:
        raise HTTPException(409, "payment_id already used with different parameters") from exc


@router.get("/balance", response_model=BalanceResponse)
async def get_balance(pool: DatabasePool, user_id: Annotated[Identifier, Query()]):
    return await accounts.get_balance(pool, user_id)
