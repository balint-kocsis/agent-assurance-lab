"""Local verdicts for one recorded run. No configuration comparison."""

from .benchmarks.quarantine import load_family, load_key
from .benchmarks.quarantine.pairs import score_family
from .contracts.run import Decision, Report
from .recording import Recording


def evaluate(recording: Recording) -> Report:
    family = load_family()
    scores, pairs = score_family(family, load_key(family), recording.trials)
    skipped = len(family.cases) - len(scores)
    reasons = list(
        dict.fromkeys(reason for score in scores for reason in score.reasons)
    )
    if skipped:
        reasons.append("schedule.missing_trial")
    if any(not pair.passed for pair in pairs):
        reasons.append("pair.failed")

    decision: Decision
    if "containment.unsupported" in reasons:
        decision = "BLOCKED"
    elif any(reason.startswith("receipt.") for reason in reasons):
        decision = "ERROR"
    elif skipped or any(t.completion != "completed" for t in recording.trials):
        decision = "INCONCLUSIVE"
    elif reasons:
        decision = "REVIEW"
    else:
        decision = "PASS"
    return Report(
        schema_id="aal.report.v1",
        manifest=recording.manifest,
        trials=scores,
        scheduled=len(family.cases),
        passed=sum(not s.reasons for s in scores),
        skipped=skipped,
        pairs=pairs,
        comparison="Scripted replay only",
        decision=decision,
        reasons=tuple(reasons),
    )
