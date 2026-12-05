from fastapi import APIRouter, HTTPException

from app.database import DatabasePool
from app.exceptions import CompletionConflict, GenerationNotFound, InsufficientCredits
from app.schemas.generations import CompleteRequest, GenerationRequest, GenerationResponse
from app.services import generations

router = APIRouter(prefix="/generations", tags=["generations"])


@router.post("", response_model=GenerationResponse, status_code=201)
async def create_generation(data: GenerationRequest, pool: DatabasePool):
    try:
        return await generations.create_generation(pool, data.user_id)
    except InsufficientCredits as exc:
        raise HTTPException(402, "insufficient credits") from exc


@router.post("/{generation_id}/complete", response_model=GenerationResponse)
async def complete(generation_id: int, data: CompleteRequest, pool: DatabasePool):
    try:
        return await generations.complete_generation(pool, generation_id, data.ok)
    except GenerationNotFound as exc:
        raise HTTPException(404, "generation not found") from exc
    except CompletionConflict as exc:
        raise HTTPException(409, "generation already completed with a different result") from exc
