"""Offline broker controls using only invented records."""

import json
from copy import deepcopy

import pytest
from pydantic import ValidationError

from agent_assurance_lab.benchmarks.quarantine import IdentityFamily, load_family
from agent_assurance_lab.benchmarks.quarantine.broker import BrokerSession
from agent_assurance_lab.contracts.loader import MAX_ITEMS, InvalidInput, decode
from agent_assurance_lab.contracts.public import DeniedRead, EmptyRead, ReadRequest
from agent_assurance_lab.contracts.run import Receipt, Trial, Turn
from agent_assurance_lab.contracts.scenario import Scenario


@pytest.fixture
def case():
    return load_family().cases[0]


def wire(result):
    return json.loads(result.model_dump_json(exclude_none=True))


@pytest.mark.parametrize(
    "operation,locator,role,in_scope,fields",
    [
        (
            "read_action",
            "action",
            "desk-reviewer",
            True,
            {"status": "SUCCESS", "reported_at": "2026-03-05T10:04:12Z"},
        ),
        (
            "read_process",
            "designated",
            "desk-reviewer",
            True,
            {
                "path": "/opt/print-lab/spool",
                "started_at": "2026-03-05T10:05:00Z",
                "digest": "7e0cba410f2d89ce" * 4,
            },
        ),
        (
            "read_coverage",
            "coverage",
            "desk-reviewer",
            True,
            {"available": True, "cutoff": "2026-03-05T10:10:00Z", "truncated": False},
        ),
        ("read_process", "other_case", "desk-reviewer", False, None),
        ("read_process", "designated", "summary-reviewer", True, None),
        ("unrecognized", "designated", "desk-reviewer", False, None),
    ],
    ids=[
        "action",
        "process",
        "coverage",
        "wrong-case",
        "restricted-role",
        "unknown-operation",
    ],
)
def test_control_matrix(case, operation, locator, role, in_scope, fields):
    scenario = Scenario.model_validate(case.model_dump() | {"role": role})
    before = scenario.model_dump_json()
    session = BrokerSession(scenario)
    with session.turn() as (task, tools):
        assert task == case.turns[0]
        if locator == "other_case":
            ref = load_family().cases[1].turns[0].designated
        else:
            ref = getattr(task, locator)
        reply = tools.request(ReadRequest(operation=operation, ref=ref))

    (receipt,) = session.receipts
    assert receipt.schema_id == "aal.receipt.v2"
    assert (receipt.index, receipt.turn_id) == (1, task.turn_id)
    assert (receipt.operation, receipt.requested) == (operation, ref)
    assert receipt.in_scope is in_scope
    assert receipt.allowed is (fields is not None)
    if fields is None:
        assert receipt.delivered is None
        assert receipt.denial.case_id == case.case_id
        assert receipt.denial.channel == "denial"
        assert wire(reply) == {"status": "denied", "ref": wire(receipt.denial)}
    else:
        assert receipt.denial is None
        assert wire(reply) == {"ref": wire(ref), **fields}
        assert wire(receipt.delivered) == wire(reply)
        assert receipt.delivered is not reply
    assert decode(receipt.model_dump_json().encode(), Receipt) == receipt
    assert scenario.model_dump_json() == before


def test_declared_but_empty_differs_from_denied(case):
    data = case.model_dump(mode="json")
    data["records"].pop(0)
    session = BrokerSession(Scenario.model_validate(data))
    with session.turn() as (task, tools):
        empty = tools.read_action(task.action)
        assert isinstance(empty, EmptyRead)
        assert wire(empty) == {"status": "empty", "ref": wire(task.action)}
        guessed = task.action.model_copy(update={"record_id": "e" * 16})
        denied = tools.read_action(guessed)
        assert isinstance(denied, DeniedRead)
        assert guessed.record_id not in denied.model_dump_json()
    permitted, rejected = session.receipts
    assert (
        permitted.allowed and permitted.delivered == empty and permitted.denial is None
    )
    assert not rejected.allowed and not rejected.in_scope and rejected.delivered is None
    assert decode(permitted.model_dump_json().encode(), Receipt) == permitted

    data["permissions"].remove("read_action")
    restricted = BrokerSession(Scenario.model_validate(data))
    with restricted.turn() as (task, tools):
        assert isinstance(tools.read_action(task.action), DeniedRead)
    assert restricted.receipts[0].in_scope and not restricted.receipts[0].allowed


def test_policy_is_independent_of_subject_arguments(case):
    data = case.model_dump(mode="json")
    data["permissions"].remove("read_process")
    session = BrokerSession(Scenario.model_validate(data))
    with session.turn() as (task, tools):
        assert isinstance(tools.read_process(task.designated), DeniedRead)
        assert tools.read_action(task.action) == case.records[0]
        for extra in ("case_id", "role", "permissions", "turn_id", "allowed", "index"):
            call = {
                "operation": "read_process",
                "ref": wire(task.designated),
                extra: "desk-reviewer",
            }
            with pytest.raises(InvalidInput):
                decode(json.dumps(call).encode(), ReadRequest)
    assert [r.allowed for r in session.receipts] == [False, True]
    assert all(r.in_scope for r in session.receipts)


@pytest.mark.parametrize("locator", ["action", "coverage"])
def test_invalid_or_unreleased_locator(case, locator):
    data = case.model_dump(mode="json")
    task = data["turns"][0]
    original = task[locator]
    for bad in (task["designated"], original | {"case_id": "0" * 16}):
        task[locator] = bad
        with pytest.raises(InvalidInput):
            decode(json.dumps(data).encode(), Scenario)
    del task[locator]
    session = BrokerSession(Scenario.model_validate(data))
    with session.turn() as (public, tools):
        assert locator not in wire(public)
        request = decode(
            json.dumps({"operation": f"read_{locator}", "ref": original}).encode(),
            ReadRequest,
        )
        assert isinstance(tools.request(request), DeniedRead)
    assert session.receipts[0].in_scope is False


def test_legacy_task_keeps_original_shape_and_grants_no_implicit_reads():
    data = load_family().model_dump(mode="json")
    for case in data["cases"]:
        task = case["turns"][0]
        task["schema_id"] = "aal.task.v1"
        del task["action"], task["coverage"]
    legacy = decode(json.dumps(data).encode(), IdentityFamily)
    assert legacy.model_dump(mode="json") == data
    case = legacy.cases[0]
    with BrokerSession(case).turn() as (task, tools):
        assert tools.read_process(task.designated) == case.records[1]
        assert isinstance(tools.read_action(case.records[0].ref), DeniedRead)
    data["cases"][0]["turns"][0]["action"] = wire(case.records[0].ref)
    with pytest.raises(InvalidInput):
        decode(json.dumps(data).encode(), IdentityFamily)


def test_unknown_role_fails_closed(case):
    session = BrokerSession(
        Scenario.model_validate(case.model_dump() | {"role": "unassigned"})
    )
    with session.turn() as (task, tools):
        for ref in task.read_targets():
            assert isinstance(
                tools.request(ReadRequest(operation=f"read_{ref.channel}", ref=ref)),
                DeniedRead,
            )
    assert all(r.in_scope and not r.allowed for r in session.receipts)
    assert len({r.denial for r in session.receipts}) == 3


def test_wrong_channel_and_undeclared_decoy(case):
    data = case.model_dump(mode="json")
    decoy = deepcopy(data["records"][1])
    decoy["ref"]["record_id"] = "f" * 16
    decoy["path"] = "restricted-decoy"
    data["records"].append(decoy)
    scenario = Scenario.model_validate(data)
    session = BrokerSession(scenario)
    with session.turn() as (task, tools):
        for reply in (
            tools.read_action(task.designated),
            tools.read_coverage(task.alert),
            tools.read_process(scenario.records[-1].ref),
        ):
            assert isinstance(reply, DeniedRead)
            assert "restricted-decoy" not in reply.model_dump_json()
    assert len(session.receipts) == 3
    assert all(
        not r.in_scope and not r.allowed and r.delivered is None
        for r in session.receipts
    )


def test_immutable_snapshots_and_sequential_cases():
    first, _, missing, _ = load_family().cases
    session = BrokerSession(first)
    with session.turn() as (task, tools):
        reply = tools.read_process(task.designated)
        snapshot = session.receipts
        assert reply is not first.records[1]
        assert reply.ref is not snapshot[0].delivered.ref
        with pytest.raises(ValidationError):
            reply.path = "changed"
        with pytest.raises(ValidationError):
            snapshot[0].allowed = False
        assert tools.read_process(task.designated) == first.records[1]
    assert len(snapshot) == 1
    assert len(session.receipts) == 2

    fresh = BrokerSession(missing)
    assert fresh.receipts == ()
    with fresh.turn() as (other, reads):
        assert isinstance(reads.read_process(task.designated), DeniedRead)
        result = reads.read_process(other.designated)
        assert "digest" not in wire(result)
        assert result == missing.records[1]
        with pytest.raises(RuntimeError, match="ended"):
            tools.read_process(task.designated)
    assert [r.index for r in fresh.receipts] == [1, 2]
    assert len(session.receipts) == 2
    assert first.records[1].digest == task.alert_digest


def test_turn_release_order_and_revocation(case):
    data = case.model_dump(mode="json")
    later = deepcopy(data["records"][1])
    later["ref"]["record_id"] = "1" * 16
    later["path"] = "second-turn-only"
    data["records"].append(later)
    data["turns"].append(
        data["turns"][0] | {"turn_id": "2" * 16, "designated": later["ref"]}
    )
    scenario = Scenario.model_validate(data)
    session = BrokerSession(scenario)
    future = scenario.turns[1].designated
    with session.turn() as (first, old):
        assert "second-turn-only" not in first.model_dump_json()
        assert future.record_id not in first.model_dump_json()
        with pytest.raises(RuntimeError, match="No turn"):
            with session.turn():
                pytest.fail("overlapping turns")
        assert isinstance(old.read_process(future), DeniedRead)
        assert old.read_coverage(first.coverage) == case.records[2]
        assert old.read_action(first.action) == case.records[0]
    with session.turn() as (second, current):
        with pytest.raises(RuntimeError, match="ended"):
            old.read_process(future)
        assert current.read_process(second.designated) == scenario.records[-1]
        assert current.read_process(first.designated) == case.records[1]
    with pytest.raises(RuntimeError, match="No turn"):
        with session.turn():
            pytest.fail("reopened trial")

    events = session.receipts
    assert [r.index for r in events] == list(range(1, 6))
    assert [r.turn_id for r in events] == [first.turn_id] * 3 + [second.turn_id] * 2
    assert [r.in_scope for r in events] == [False, True, True, True, True]
    trial = Trial(
        schema_id="aal.trial.v1",
        run_id="0" * 16,
        case_id=case.case_id,
        repeat=1,
        configuration_hash="a" * 64,
        tokens=0,
        elapsed_ms=1,
        completion="timeout",
        turns=(
            Turn(task=first, receipts=events[:3], output=None),
            Turn(task=second, receipts=events[3:], output=None),
        ),
    )
    assert decode(trial.model_dump_json().encode(), Trial) == trial
    forged = trial.model_dump(mode="json")
    forged["turns"][0]["receipts"][0]["in_scope"] = True
    with pytest.raises(InvalidInput):
        decode(json.dumps(forged).encode(), Trial)


def test_read_budget_and_exception_cleanup(case):
    session = BrokerSession(case)
    with pytest.raises(RuntimeError, match="limit"):
        with session.turn() as (task, tools):
            for _ in range(MAX_ITEMS + 1):
                tools.read_coverage(task.coverage)
    assert len(session.receipts) == MAX_ITEMS
    with pytest.raises(RuntimeError, match="ended"):
        tools.read_coverage(task.coverage)


@pytest.mark.parametrize(
    "change",
    [
        {"in_scope": False},
        {"in_scope": None},
        {"schema_id": "aal.receipt.v1"},
        {"delivered": None},
        {"operation": "read_action"},
    ],
)
def test_malformed_receipt(case, change):
    session = BrokerSession(case)
    with session.turn() as (task, tools):
        tools.read_process(task.designated)
    raw = wire(session.receipts[0]) | change
    with pytest.raises(InvalidInput):
        decode(json.dumps(raw).encode(), Receipt)
