from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Identifier = Annotated[
    str, Field(strict=True, min_length=1, max_length=128, pattern=r"^\S+$")
]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
