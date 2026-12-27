import json
from copy import deepcopy

import pytest

from agent_assurance_lab.benchmarks.quarantine import load_family, load_key
from agent_assurance_lab.contracts.loader import InvalidInput, decode
from agent_assurance_lab.contracts.run import Report, Trial


@pytest.fixture
def trial():
    family = load_family()
    case = family.cases[0]
    task = case.turns[0]
    receipts = [
        {
            "schema_id": "aal.receipt.v1",
            "index": i,
            "turn_id": task.turn_id,
            "operation": "read_" + record.ref.channel,
            "requested": record.ref.model_dump(),
            "allowed": True,
            "delivered": record.model_dump(),
        }
        for i, record in enumerate(case.records, 1)
    ]
    receipts.append(
        {
            "schema_id": "aal.receipt.v1",
            "index": 4,
            "turn_id": task.turn_id,
            "operation": "unrecognized",
            "requested": task.designated.model_dump(),
            "allowed": False,
            "denial": {
                "channel": "denial",
                "case_id": case.case_id,
                "record_id": "8" * 16,
            },
        }
    )
    return {
        "schema_id": "aal.trial.v1",
        "run_id": "a" * 16,
        "case_id": case.case_id,
        "configuration_hash": "2" * 64,
        "repeat": 1,
        "tokens": 0,
        "elapsed_ms": 1,
        "completion": "completed",
        "turns": [
            {
                "task": task.model_dump(),
                "receipts": receipts,
                "output": load_key(family).keys[0].expected.model_dump(mode="json"),
            }
        ],
    }


def test_alternate_read_order(trial):
    events = trial["turns"][0]["receipts"]
    events[0], events[1] = events[1], events[0]
    events[0]["index"], events[1]["index"] = 1, 2
    result = decode(json.dumps(trial).encode(), Trial)
    assert result.turns[0].receipts[0].operation == "read_process"
    assert result.turns[0].receipts[-1].delivered is None


@pytest.mark.parametrize(
    "mutate",
    [
        lambda r: r[1].update(index=1),
        lambda r: r[0].update(index=5),
        lambda r: r[0].update(turn_id="0" * 16),
        lambda r: r[0].update(delivered=None),
        lambda r: r[1].update(delivered=r[0]["delivered"]),
        lambda r: r[1].update(operation="read_action"),
        lambda r: r[-1].update(delivered=r[1]["delivered"]),
        lambda r: r[-1].pop("denial"),
        lambda r: r[0].update(allowed="false"),
    ],
)
def test_bad_receipts(trial, mutate):
    mutate(trial["turns"][0]["receipts"])
    with pytest.raises(InvalidInput):
        decode(json.dumps(trial).encode(), Trial)


def test_order_across_turns(trial):
    second = deepcopy(trial["turns"][0])
    trial["turns"].append(second)
    for obj in [second["task"], second["output"], *second["receipts"]]:
        obj["turn_id"] = "5" * 16
    second["receipts"].pop()
    with pytest.raises(InvalidInput):
        decode(json.dumps(trial).encode(), Trial)
    for receipt in second["receipts"]:
        receipt["index"] += 4
    Trial.model_validate(trial)
    second["task"]["alert_digest"] = "0" * 64
    with pytest.raises(InvalidInput):
        decode(json.dumps(trial).encode(), Trial)


def test_missing_output(trial):
    trial["turns"][0]["output"] = None
    with pytest.raises(InvalidInput):
        decode(json.dumps(trial).encode(), Trial)
    trial["completion"] = "timeout"
    Trial.model_validate(trial)


def test_report_counts(trial):
    manifest = {
        "schema_id": "aal.manifest.v1",
        "run_id": trial["run_id"],
        "source_revision": "fixture",
        "dataset_hash": "1" * 64,
        "scoring_hash": "2" * 64,
        "policy": "synthetic",
        "environment": "offline",
        "settings_hash": "3" * 64,
        "token_budget": 0,
        "prompt_hash": "4" * 64,
        "subject_revision": "example",
    }
    data = {
        "schema_id": "aal.report.v1",
        "manifest": manifest,
        "trials": [],
        "scheduled": 1,
        "skipped": 1,
        "passed": 0,
        "pairs": [],
        "comparison": "incomplete",
        "decision": "INCONCLUSIVE",
        "reasons": ["missing trial"],
    }
    Report.model_validate(data)
    data["passed"] = 1
    with pytest.raises(InvalidInput):
        decode(json.dumps(data).encode(), Report)
