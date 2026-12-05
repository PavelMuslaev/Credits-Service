from typing import Literal

from pydantic import BaseModel, StrictBool

from app.schemas.common import Identifier, InputModel


class GenerationRequest(InputModel):
    user_id: Identifier


class CompleteRequest(InputModel):
    ok: StrictBool


class GenerationResponse(BaseModel):
    id: int
    user_id: str
    status: Literal["pending", "done", "failed"]
    cost: int
