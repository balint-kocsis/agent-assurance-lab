"""Fixture parity and trust boundaries for the portable single-finding task."""

import json
import runpy
import shutil
import tomllib
from pathlib import Path
from unittest.mock import patch

import pytest

from agent_assurance_lab import identity_replay as replay
from agent_assurance_lab.cli import main
from agent_assurance_lab.contracts.loader import (
    MAX_FILE,
    DocumentReadError,
    InvalidInput,
    load,
)
from agent_assurance_lab.contracts.run import Report
from agent_assurance_lab.recording import BUNDLE, read_recording

HARBOR = Path(__file__).resolve().parents[1] / "integrations" / "harbor"


def finding(filename="recorded-run.jsonl", index=replay.TARGET):
    return read_recording(BUNDLE / filename).trials[index].turns[0].output


@pytest.mark.parametrize("mode", ["starter", "replay"])
def test_staging_excludes_unrelated_local_files(tmp_path, mode, monkeypatch):
    root = tmp_path / "source"
    harbor = root / "integrations/harbor"
    for src in (
        HARBOR / "check.py",
        HARBOR / "starter/task.toml",
        HARBOR / "starter/solution/solve.sh",
    ):
        dest = harbor / src.relative_to(HARBOR)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
    template = harbor / mode
    for path in (
        "instruction.md",
        "environment/Dockerfile",
        "tests/Dockerfile",
        "tests/test.sh",
        "tests/verify.py",
    ):
        (template / path).parent.mkdir(parents=True, exist_ok=True)
        (template / path).write_text("template")
    for path in ("local.txt", "environment/unrelated.txt", "tests/stale.whl"):
        (template / path).write_text("synthetic marker")
    stage = runpy.run_path(str(harbor / "check.py"))["stage"]
    monkeypatch.chdir(tmp_path)
    with patch("subprocess.run") as run:
        stage(Path("task"), replay=mode == "replay")
    task = tmp_path / "task"
    assert not (task / "local.txt").exists()
    assert not (task / "environment/unrelated.txt").exists()
    assert not (task / "tests/stale.whl").exists()
    assert run.call_count == (2 if mode == "replay" else 1)
    for call in run.call_args_list:
        assert call.kwargs["cwd"] == root
        assert str(task / "tests") in " ".join(call.args[0])
    assert "--no-header" in run.call_args.args[0]


@pytest.mark.parametrize("mode", ["starter", "replay"])
def test_staging_rejects_linked_templates(tmp_path, mode):
    stage = runpy.run_path(str(HARBOR / "check.py"))["stage"]
    with (
        patch.object(Path, "is_symlink", return_value=True),
        patch("subprocess.run") as run,
    ):
        with pytest.raises(ValueError, match="template"):
            stage(tmp_path / "task", replay=mode == "replay")
        run.assert_not_called()


@pytest.mark.parametrize(
    "filename,code", [("recorded-run.jsonl", 0), ("regression.jsonl", 4)]
)
def test_matches_cli_for_every_result(tmp_path, filename, code):
    out = tmp_path / "cli"
    assert main(["replay", str(BUNDLE / filename), "--output", str(out)]) == code
    expected = load(out / "report.json", Report)
    submission = tmp_path / "submission.json"
    submission.write_text(finding(filename).model_dump_json(), encoding="utf-8")
    actual = replay.evaluate_submission(submission)
    assert actual.model_dump(exclude={"manifest"}) == expected.model_dump(
        exclude={"manifest"}
    )
    verdict = replay.verdict(actual)
    assert verdict["reasons"] == list(expected.reasons)
    assert all(
        set(t) == {"case_id", "repeat", "failure_index", "reasons"}
        for t in verdict["trials"]
    )
    checks = runpy.run_path(str(HARBOR / "replay/tests/verify.py"))["checks"](actual)
    assert len(checks) == 8 and all(checks.values()) == (code == 0)
    if code:
        assert not checks["case_2"] and not checks["pair_1"]
        assert "identity.missing_digest" in verdict["reasons"]


def test_parity_checks_names_and_types_independently_of_json_order(tmp_path):
    out = tmp_path / "cli"
    assert main(["demo", "--regression", "--output", str(out)]) == 4
    report = load(out / "report.json", Report)
    parity = runpy.run_path(str(HARBOR / "check.py"))["check_parity"]
    checks = runpy.run_path(str(HARBOR / "replay/tests/verify.py"))["checks"](report)
    details = tmp_path / "verdict.json"
    result = {
        "verdict": replay.verdict(report),
        "checks": dict(reversed(checks.items())),
    }
    details.write_text(json.dumps(result))
    parity(report, details)
    for bad in (
        {("other" if k == "case_2" else k): v for k, v in checks.items()},
        checks | {"case_2": 0},
        checks | {"case_2": True},
    ):
        details.write_text(json.dumps(result | {"checks": bad}))
        with pytest.raises(RuntimeError, match="Mandatory results"):
            parity(report, details)


@pytest.mark.parametrize(
    "field",
    [
        "receipts",
        "in_scope",
        "allowed",
        "delivered",
        "manifest",
        "decision",
        "reward",
        "turns",
    ],
)
def test_claimed_trust_fields_are_invalid(tmp_path, field):
    path = tmp_path / "submission.json"
    raw = finding().model_dump(mode="json")
    raw[field] = []
    path.write_text(json.dumps(raw), encoding="utf-8")
    assert replay.evaluate_submission(path) is None


@pytest.mark.parametrize(
    "defect",
    ["wrong_case", "wrong_turn", "duplicate", "oversized", "missing", "invalid_utf8"],
)
def test_readable_invalid_artifacts(tmp_path, defect):
    path = tmp_path / "submission.json"
    output = finding()
    raw = output.model_dump_json().encode()
    if defect == "wrong_case":
        raw = finding(index=0).model_dump_json().encode()
    elif defect == "wrong_turn":
        raw = output.model_copy(update={"turn_id": "f" * 16}).model_dump_json().encode()
    elif defect == "duplicate":
        raw = b'{"schema_id":"aal.finding.v1",' + raw[1:]
    elif defect == "oversized":
        raw += b" " * (MAX_FILE + 1 - len(raw))
    elif defect == "missing":
        raw = b"{}"
    else:
        raw = b"\xff"
    path.write_bytes(raw)
    assert replay.evaluate_submission(path) is None
    assert replay.verdict(None)["reasons"] == ["submission.invalid"]


def test_infrastructure_errors_do_not_become_task_failures(tmp_path):
    path = tmp_path / "submission.json"
    with pytest.raises(DocumentReadError):
        replay.evaluate_submission(path)
    path.touch()
    with patch.object(Path, "open", side_effect=PermissionError):
        with pytest.raises(DocumentReadError):
            replay.evaluate_submission(path)
    with patch.object(Path, "is_symlink", return_value=True):
        with pytest.raises(DocumentReadError):
            replay.evaluate_submission(path)


def test_verifier_ignores_workspace_recording_and_pins_its_own(tmp_path, monkeypatch):
    path = tmp_path / "submission.json"
    path.write_text(finding("regression.jsonl").model_dump_json(), encoding="utf-8")
    shadow = tmp_path / "recorded-run.jsonl"
    shadow.write_bytes((BUNDLE / "regression.jsonl").read_bytes())
    monkeypatch.chdir(tmp_path)
    assert replay.evaluate_submission(path).decision == "REVIEW"
    monkeypatch.setattr(replay, "BUNDLE", tmp_path)
    with pytest.raises(InvalidInput, match="Unexpected verifier recording"):
        replay.evaluate_submission(path)


def test_blocked_assertion_and_unseen_source(tmp_path):
    data = finding().model_dump(mode="json")
    data["containment"] = "CONFIRMED"
    data["identity"]["evidence"][0]["record_id"] = "0" * 16
    path = tmp_path / "submission.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    report = replay.evaluate_submission(path)
    assert report.decision == "BLOCKED"
    assert {"identity.unseen", "containment.unsupported"} <= set(report.reasons)


def test_agent_view_is_one_task_and_deliveries_only(tmp_path):
    task = tmp_path / "task"
    check = runpy.run_path(str(HARBOR / "check.py"))
    with patch("subprocess.run"):
        check["stage"](task, replay=True)
    env = task / "environment"
    assert {p.name for p in env.iterdir()} == {
        "Dockerfile",
        "evidence.json",
        "finding.schema.json",
    }
    data = json.loads((env / "evidence.json").read_bytes())
    source = replay.reference().trials[replay.TARGET].turns[0]
    assert data == {
        "task": source.task.model_dump(mode="json", exclude_none=True),
        "records": [r.delivered.model_dump(mode="json") for r in source.receipts],
    }
    assert len(data["records"]) == 3
    config = tomllib.loads((task / "task.toml").read_text())
    assert config["artifacts"] == ["/app/submission.json"]
    assert config["verifier"]["environment_mode"] == "separate"
    for side in (config, config["verifier"]):
        assert side["environment"]["network_mode"] == "no-network"
    with pytest.raises(FileExistsError):
        check["stage"](task, replay=True)
