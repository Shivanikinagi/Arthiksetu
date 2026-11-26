"""Request/response schemas for the v1 API."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Language = Literal["hi", "mr", "en"]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str | None
    display_name: str | None
    preferred_language: str
    city: str | None
    created_at: datetime


class UserUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=120)
    preferred_language: Language | None = None
    city: str | None = Field(default=None, max_length=80)
