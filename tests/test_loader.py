import json
from pathlib import Path

import pytest

from agent_assurance_lab.contracts.base import (
    UTC,
    Contract,
    Count,
    Digest,
    Entries,
    Text,
)
from agent_assurance_lab.contracts.loader import (
    MAX_DEPTH,
    MAX_FILE,
    MAX_ITEMS,
    MAX_LINE,
    MAX_STRING,
    InvalidInput,
    decode,
    load,
)


class Input(Contract):
    values: Entries[Count] = ()
    timestamp: UTC | None = None
    digest: Digest | None = None
    note: Text | None = None


def test_file_and_line_limits(tmp_path: Path):
    path = tmp_path / "input"
    data = (b"{}\n" + (b" " * (MAX_LINE - 1) + b"\n") * 4)[:MAX_FILE]
    path.write_bytes(data)
    assert load(path, Input) == Input()
    path.write_bytes(data + b"\n")
    with pytest.raises(InvalidInput, match="large"):
        load(path, Input)
    line = b"{}".ljust(MAX_LINE)
    assert decode(line, Input) == Input()
    with pytest.raises(InvalidInput, match="large"):
        decode(line + b" ", Input)
    with pytest.raises(InvalidInput, match="read"):
        load(tmp_path / "internal-name", Input)


def test_collection_and_string_limits():
    values = list(range(MAX_ITEMS))
    assert decode(json.dumps({"values": values}).encode(), Input).values == tuple(
        values
    )
    with pytest.raises(InvalidInput, match="Collection"):
        decode(json.dumps({"values": values + [0]}).encode(), Input)
    assert decode(json.dumps({"note": '"}[,]\\' * 40}).encode(), Input).note
    assert decode(json.dumps({"note": "x" * 256}).encode(), Input).note
    with pytest.raises(InvalidInput, match="contract"):
        decode(json.dumps({"note": "x" * 257}).encode(), Input)
    for size, reason in [(MAX_STRING, "contract"), (MAX_STRING + 1, "too long")]:
        with pytest.raises(InvalidInput, match=reason):
            decode(json.dumps({"note": "x" * size}).encode(), Input)


@pytest.mark.parametrize(
    "depth,reason", [(MAX_DEPTH, "contract"), (MAX_DEPTH + 1, "nested")]
)
def test_depth_before_parsing(depth, reason):
    with pytest.raises(InvalidInput, match=reason):
        decode(b"[" * depth + b"]" * depth, Input)


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"{}{}",
        b"null",
        b"{bad",
        b'{"note":"\xff"}',
        rb'{"note":"\ud800"}',
        b'{"note":"x","note":"y"}',
        rb'{"note":"x","n\u006fte":"y"}',
        b'{"values":[true]}',
        b'{"values":["1"]}',
        b'{"values":[-1]}',
        b'{"values":[2147483648]}',
        b'{"values":[10000000000]}',
        b'{"values":[NaN]}',
        b'{"values":[-Infinity]}',
        b'{"values":[Infinity]}',
        b'{"values":[1.0]}',
        b'{"values":[1e999]}',
        b'{"private-key":"MATCH"}',
    ],
)
def test_strict_rejection(data):
    with pytest.raises(InvalidInput) as exc:
        decode(data, Input)
    assert "private" not in str(exc.value) and "MATCH" not in str(exc.value)


@pytest.mark.parametrize(
    "bad",
    [
        "2025-02-29T10:00:00Z",
        "2026-03-05T24:00:00Z",
        "2026-03-05T10:05:00",
        "2026-03-05T10:05:00+01:00",
        "2026-03-05T10:05:00.001Z",
        "2026-03-05T10:05:60Z",
        "2026-03-05",
        123,
    ],
)
def test_timestamps(bad):
    with pytest.raises(InvalidInput):
        decode(json.dumps({"timestamp": bad}).encode(), Input)


def test_normalized_values():
    value = Input(
        timestamp="2024-02-29T00:00:00Z", digest="AB" * 32, values=(0, 2147483647)
    )
    assert value.digest == "ab" * 32
    assert decode(value.model_dump_json().encode(), Input) == value
