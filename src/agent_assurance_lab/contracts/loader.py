"""Decode one small JSON document. Never echo untrusted input to the caller."""

import json
from pathlib import Path
from typing import Never

from .base import Contract

MAX_FILE = 65536
MAX_LINE = 16384
MAX_STRING = 2048
MAX_DEPTH = 16
MAX_ITEMS = 64


class InvalidInput(ValueError):
    """A safe diagnostic without values, unknown keys or file paths."""


class DocumentReadError(InvalidInput):
    """The document could not be read, so its contents cannot be judged."""


def _check_bounds(data: bytes) -> None:
    if len(data) > MAX_FILE or any(len(line) > MAX_LINE for line in data.split(b"\n")):
        raise InvalidInput("Document or line too large")

    # Count separators only outside strings. Leave grammar checks to json.loads.
    counts: list[int] = []
    start: int | None = None
    escaped = False
    for pos, byte in enumerate(data):
        if start is not None:
            if escaped:
                escaped = False
            elif byte == ord("\\"):
                escaped = True
            elif byte == ord('"'):
                if pos - start > MAX_STRING:
                    raise InvalidInput("JSON string too long")
                start = None
        elif byte == ord('"'):
            start = pos + 1
        elif byte in b"[{":
            if len(counts) == MAX_DEPTH:
                raise InvalidInput("Too many nested containers")
            counts.append(1)
        elif byte in b"]}" and counts:
            counts.pop()
        elif byte == ord(",") and counts:
            counts[-1] += 1
            if counts[-1] > MAX_ITEMS:
                raise InvalidInput("Collection too large")


def _object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise InvalidInput("Duplicate JSON key")
    return result


def _reject_number(_: str) -> Never:
    raise InvalidInput("Only integer numbers are allowed")


def _integer(token: str) -> int:
    if len(token) > 10:
        raise InvalidInput("Integer too long")
    return int(token)


def decode[T: Contract](data: bytes, model: type[T]) -> T:
    _check_bounds(data)
    try:
        value = json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_object,
            parse_constant=_reject_number,
            parse_float=_reject_number,
            parse_int=_integer,
        )
        return model.model_validate(value)
    except InvalidInput:
        raise
    except (ValueError, RecursionError):
        raise InvalidInput("Invalid JSON or contract violation") from None


def load[T: Contract](path: Path, model: type[T]) -> T:
    try:
        with path.open("rb") as stream:
            data = stream.read(MAX_FILE + 1)
    except OSError:
        raise DocumentReadError("Cannot read document") from None
    return decode(data, model)
