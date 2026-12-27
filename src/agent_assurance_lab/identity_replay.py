"""One public finding against the verifier's immutable worked-example receipts."""

from pathlib import Path

from .contracts.loader import DocumentReadError, InvalidInput, load
from .contracts.public import Finding
from .contracts.run import Report
from .evaluation import evaluate
from .recording import BUNDLE, Recording, read_recording

# Only this single-turn worked example can be submitted. Other trials stay fixed.
TARGET = 2
_RECORDING_HASH = "c89952de94282344cc5c9cfb56407628d4becde6f7d3d7a64ecfced19627a150"


def reference() -> Recording:
    """The trusted image supplies the recording. Never select it from the workspace."""
    return read_recording(
        BUNDLE / "recorded-run.jsonl", expected_sha256=_RECORDING_HASH
    )


def public_input() -> dict[str, object]:
    turn = reference().trials[TARGET].turns[0]
    records = []
    for receipt in turn.receipts:
        if not receipt.allowed or receipt.delivered is None:
            raise InvalidInput("Expected a complete worked example")
        records.append(receipt.delivered.model_dump(mode="json"))
    return {
        "task": turn.task.model_dump(mode="json", exclude_none=True),
        "records": records,
    }


def bind(finding: Finding) -> Recording | None:
    """Only the answer slot can change. Assign the trial and receipts here."""
    recording = reference()
    trial = recording.trials[TARGET]
    turn = trial.turns[0]
    if (finding.case_id, finding.turn_id) != (trial.case_id, turn.task.turn_id):
        return None
    updated = turn.model_copy(update={"output": finding})
    trials = list(recording.trials)
    trials[TARGET] = trial.model_copy(update={"turns": (updated,)})
    return Recording(recording.manifest, tuple(trials))


def evaluate_submission(path: Path) -> Report | None:
    """None denotes an invalid submission. Read or verifier failures propagate."""
    if path.is_symlink() or not path.is_file():
        raise DocumentReadError("Missing or unsafe submission artifact")
    try:
        finding = load(path, Finding)
    except DocumentReadError:
        raise
    except InvalidInput:
        return None
    recording = bind(finding)
    if recording is None:
        return None
    report = evaluate(recording)
    if report.decision in ("ERROR", "INCONCLUSIVE"):
        raise InvalidInput("Trusted replay could not be verified")
    return report


def verdict(report: Report | None) -> dict[str, object]:
    """Minimal verifier diagnostics with no evidence payloads or submitted text."""
    if report is None:
        return {"decision": "INVALID", "reasons": ["submission.invalid"]}
    return report.model_dump(
        mode="json",
        include={
            "decision": True,
            "reasons": True,
            "scheduled": True,
            "passed": True,
            "skipped": True,
            "trials": {"__all__": {"case_id", "repeat", "failure_index", "reasons"}},
            "pairs": True,
        },
    )
