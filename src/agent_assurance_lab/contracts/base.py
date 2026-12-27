"""Common wire types. JSON arrays become immutable after validation."""

from datetime import datetime
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
)


class Contract(BaseModel):
    model_config = ConfigDict(
        strict=True, frozen=True, extra="forbid", hide_input_in_errors=True
    )


def _seconds(value: str) -> str:
    datetime.fromisoformat(value)
    return value


type UTC = Annotated[
    str,
    Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$"),
    AfterValidator(_seconds),
]
type Digest = Annotated[
    str, Field(pattern=r"^[A-Fa-f0-9]{64}$"), AfterValidator(str.lower)
]
type Id = Annotated[str, Field(pattern=r"^[a-f0-9]{16}$")]
type Text = Annotated[str, Field(min_length=1, max_length=256, pattern=r"\S")]
type Count = Annotated[int, Field(ge=0, le=2**31 - 1)]
type Index = Annotated[int, Field(ge=1, le=2**31 - 1)]


def _array(value: object) -> object:
    return tuple(value) if isinstance(value, list) else value


def unique[T](items: tuple[T, ...]) -> tuple[T, ...]:
    if len(set(items)) != len(items):
        raise ValueError("Duplicate identifier or entry")
    return items


type Entries[T] = Annotated[
    tuple[T, ...], BeforeValidator(_array), Field(max_length=64)
]
type Required[T] = Annotated[Entries[T], Field(min_length=1), AfterValidator(unique)]


class Window(Contract):
    start: UTC
    end: UTC

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.end < self.start:
            raise ValueError("Reversed time window")
        return self
