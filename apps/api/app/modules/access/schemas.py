from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Scope = Literal["reports:write", "reports:read", "batch:write", "usage:read"]


class ApiKeyCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    label: str = Field(min_length=1, max_length=60)
    environment: Literal["live", "test"] = "test"
    scopes: list[Scope] | None = None

    @field_validator("scopes")
    @classmethod
    def _unique(cls, value: list[Scope] | None) -> list[Scope] | None:
        if value is not None and not value:
            raise ValueError("choose at least one scope")
        return sorted(set(value)) if value is not None else None


class ApiKeyOut(BaseModel):
    id: str
    label: str
    environment: Literal["live", "test"]
    prefix: str
    scopes: list[str]
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None


class ApiKeyCreatedOut(ApiKeyOut):
    key: str = Field(
        description="The full key. Shown once: store it now, it cannot be retrieved later."
    )


class ApiKeyListOut(BaseModel):
    data: list[ApiKeyOut]
