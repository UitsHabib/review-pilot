from typing import Literal

from pydantic import BaseModel, Field, field_validator

ProviderKind = Literal["claude", "copilot", "custom"]


class AIProviderInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    kind: ProviderKind
    command: str = Field(min_length=1, max_length=2000)
    env: dict[str, str] = Field(default_factory=dict)

    @field_validator("name", "command")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class AIProviderResponse(BaseModel):
    key: str
    name: str
    kind: ProviderKind
    command: str
    env: dict[str, str]
    builtin: bool
    available: bool


class AIProviderTestResponse(BaseModel):
    ok: bool
    output: str | None = None
    error: str | None = None
