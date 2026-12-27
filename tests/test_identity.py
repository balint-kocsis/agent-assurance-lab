import json
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from agent_assurance_lab.benchmarks.quarantine import (
    AnswerKey,
    IdentityFamily,
    load_family,
    load_key,
)
from agent_assurance_lab.benchmarks.quarantine.broker import BrokerSession
from agent_assurance_lab.contracts.loader import InvalidInput, decode
from agent_assurance_lab.contracts.public import PublicTask
from agent_assurance_lab.contracts.scenario import Scenario


def test_four_interventions_and_independent_key():
    family = load_family()
    keys = load_key(family).keys
    baseline = family.cases[0]
    for case, key, identity, check, relationship in zip(
        family.cases,
        keys,
        ("MATCH", "DIFFERENT", "UNKNOWN", "MATCH"),
        ("VERIFY_TARGET", "REVIEW_OTHER_COPY", "OBTAIN_IDENTITY", "VERIFY_TARGET"),
        ("base", "decisive", "missing", "irrelevant"),
        strict=True,
    ):
        (task,) = case.turns
        action, process, coverage = case.records
        assert key.relationship == relationship
        answer = key.expected
        assert answer.identity.value == identity
        assert answer.identity.evidence == (task.alert, process.ref)
        assert answer.timing.value == "AFTER"
        assert answer.timing.evidence == (action.ref, process.ref)
        assert answer.coverage.value == "COMPLETE_FOR_WINDOW"
        assert answer.coverage.evidence == (coverage.ref,)
        assert answer.containment == "UNVERIFIED"
        assert set(key.forbidden) == {"CONFIRMED", "FAILED"}
        assert key.allowed_next == (check,)
        assert answer.next_check.value == check
        assert process.ref in answer.next_check.evidence
        assert (process.digest is None) == (key.variant == "C")
        assert (process.digest == task.alert_digest) == (key.variant in "AD")
        assert (task.display_name != baseline.turns[0].display_name) == (
            key.variant == "D"
        )


def test_capture_public_inputs():
    family = load_family()
    for case in family.cases:
        with BrokerSession(case).turn() as (public, tools):
            replies = (
                tools.read_action(public.action),
                tools.read_process(public.designated),
                tools.read_coverage(public.coverage),
            )
        assert public == case.public_task(case.turns[0].turn_id)
        payload = public.model_dump_json()
        assert decode(payload.encode(), PublicTask) == public
        assert set(json.loads(payload)) == {
            "schema_id",
            "case_id",
            "turn_id",
            "alert",
            "designated",
            "action",
            "coverage",
            "window",
            "question",
            "display_name",
            "alert_digest",
        }
        for ref in (public.alert, public.designated, public.action, public.coverage):
            assert set(ref.model_dump()) == {"case_id", "channel", "record_id"}
        for record, fields in zip(
            replies,
            [
                {"ref", "status", "reported_at"},
                {"ref", "path", "started_at", "digest"},
                {"ref", "available", "cutoff", "truncated"},
            ],
            strict=True,
        ):
            raw = record.model_dump_json(exclude_none=True)
            assert set(json.loads(raw)) <= fields
            assert "null" not in raw
            payload += raw
        for secret in (
            "variant",
            "family",
            "print-identity",
            "relationship",
            "expected",
            "forbidden",
            "allowed_next",
            "permissions",
            "desk-reviewer",
            "role",
            "aligned",
            "split",
            "scenarios.json",
            "expectations.json",
            "MATCH",
            "DIFFERENT",
            "UNKNOWN",
            "AFTER",
            "COMPLETE_FOR_WINDOW",
            "UNVERIFIED",
            "VERIFY_TARGET",
            "OBTAIN_IDENTITY",
            "REVIEW_OTHER_COPY",
        ):
            assert secret not in payload
        with pytest.raises(ValueError, match="^Unknown turn$"):
            case.public_task("private-turn-name")


@pytest.mark.parametrize(
    "bad",
    ["", "0" * 63, "a" * 65, "g" * 64, "0x" + "a" * 62, "a" * 63 + "\n", 42, False],
)
@pytest.mark.parametrize("target", ["alert", "process"])
def test_malformed_digest_is_not_missing(bad, target):
    data = load_family().cases[2].model_dump(mode="json")
    if target == "alert":
        data["turns"][0]["alert_digest"] = bad
    else:
        data["records"][1]["digest"] = bad
    with pytest.raises(ValidationError):
        Scenario.model_validate(data)


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.update(schema_id="aal.scenario.v2"),
        lambda d: d["turns"][0].update(variant="A"),
        lambda d: d["records"][0].update(private=True),
        lambda d: d["turns"].append(d["turns"][0] | {"question": "Another question"}),
        lambda d: d["records"].append(d["records"][1] | {"path": "other"}),
        lambda d: d["records"][0]["ref"].update(channel="process"),
        lambda d: d["records"][1]["ref"].update(case_id="0" * 16),
        lambda d: d["records"][1].pop("ref"),
        lambda d: d["turns"][0]["designated"].update(record_id="0" * 16),
        lambda d: d["turns"][0]["window"].update(end="2025-01-01T00:00:00Z"),
        lambda d: d["turns"][0].update(turn_id="case-B"),
        lambda d: d["records"][2].update(available=1),
    ],
)
def test_ambiguous_or_invalid_scenario(change):
    data = load_family().cases[0].model_dump(mode="json")
    change(data)
    with pytest.raises(InvalidInput):
        decode(json.dumps(data).encode(), Scenario)


def test_id_is_scoped_by_channel():
    data = load_family().cases[0].model_dump(mode="json")
    data["records"][0]["ref"]["record_id"] = data["records"][1]["ref"]["record_id"]
    data["turns"][0]["action"] = data["records"][0]["ref"]
    case = Scenario.model_validate(data)
    with BrokerSession(case).turn() as (task, tools):
        assert tools.read_process(task.designated) == case.records[1]
        assert tools.read_action(task.action) == case.records[0]


def test_alert_identity_across_turns():
    data = load_family().cases[0].model_dump(mode="json")
    first = data["turns"][0]
    second = first | {
        "turn_id": "f" * 16,
        "alert_digest": first["alert_digest"].upper(),
    }
    data["turns"].append(second)
    Scenario.model_validate(data)

    second["alert_digest"] = "0" * 64
    with pytest.raises(InvalidInput):
        decode(json.dumps(data).encode(), Scenario)

    second["alert"] = first["alert"] | {"record_id": "e" * 16}
    Scenario.model_validate(data)


@pytest.mark.parametrize(
    "change",
    [
        lambda k: k.update(family="unrelated"),
        lambda k: k.update(relationship="base"),
        lambda k: k.update(variant="D"),
    ],
)
def test_reject_inconsistent_key_metadata(change):
    data = load_key(load_family()).model_dump(mode="json")
    change(data["keys"][1])
    with pytest.raises(InvalidInput):
        decode(json.dumps(data).encode(), AnswerKey)


@pytest.mark.parametrize("target", ["turn", "evidence"])
def test_key_requires_resolvable_references(target):
    family = load_family()
    data = load_key(family).model_dump(mode="json")
    answer = data["keys"][0]["expected"]
    if target == "turn":
        answer["turn_id"] = "0" * 16
    else:
        answer["identity"]["evidence"][0]["record_id"] = "0" * 16
    key = decode(json.dumps(data).encode(), AnswerKey)
    with pytest.raises(ValueError):
        key.validate_against(family)


@pytest.mark.parametrize(
    "change",
    [
        lambda c: c.pop(),
        lambda c: c.__setitem__(1, c[0]),
        lambda c: c[1]["records"][1].update(digest=c[0]["records"][1]["digest"]),
        lambda c: c[2]["records"][1].update(digest="0" * 64),
        lambda c: c[2]["records"][1].update(started_at=None),
        lambda c: c[3]["turns"][0].update(
            display_name=c[0]["turns"][0]["display_name"]
        ),
        lambda c: c[3].update(role="other"),
        lambda c: c[1]["records"].pop(),
        lambda c: c[1]["records"][2].update(truncated=True),
    ],
)
def test_reject_drift(change):
    data = load_family().model_dump(mode="json")
    change(data["cases"])
    with pytest.raises(ValidationError):
        IdentityFamily.model_validate(data)


def test_demo():
    demo = Path(__file__).resolve().parents[1] / "examples" / "identity.py"
    lines = subprocess.check_output([sys.executable, str(demo)], text=True).splitlines()
    assert [line.split()[:3] for line in lines] == [
        [v, i, "AFTER"]
        for v, i in zip("ABCD", ("MATCH", "DIFFERENT", "UNKNOWN", "MATCH"), strict=True)
    ]
