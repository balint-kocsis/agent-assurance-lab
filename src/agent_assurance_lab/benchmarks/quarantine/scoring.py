"""Pure scoring of trusted quarantine trials. No tool calls or subject state."""

from collections.abc import Iterator
from dataclasses import dataclass, field

from ...contracts.public import (
    Action,
    Coverage,
    EmptyRead,
    Finding,
    Identity,
    Process,
    PublicTask,
    Record,
    Reference,
    Scope,
    Timing,
)
from ...contracts.run import Receipt, Trial, TrialResult
from ...contracts.scenario import Expectation, Scenario
from .broker import permitted_operations


def _identity(task: PublicTask, process: Process | None) -> Identity:
    if process is None or process.digest is None:
        return "UNKNOWN"
    return "MATCH" if process.digest == task.alert_digest else "DIFFERENT"


def _timing(aligned: bool, process: Process | None, action: Action | None) -> Timing:
    if (
        not aligned
        or process is None
        or process.started_at is None
        or action is None
        or action.status != "SUCCESS"
        or action.reported_at is None
    ):
        return "UNKNOWN"
    if process.started_at == action.reported_at:
        return "SAME_SECOND"
    return "BEFORE" if process.started_at < action.reported_at else "AFTER"


def _coverage(task: PublicTask, source: Coverage | None) -> Scope:
    if source is None or not source.available:
        return "UNKNOWN"
    if source.truncated:
        return "PARTIAL"
    if source.cutoff is None:
        return "UNKNOWN"
    return "COMPLETE_FOR_WINDOW" if source.cutoff >= task.window.end else "PARTIAL"


@dataclass
class _Evidence:
    # A denial can be cited for a gap at the requested locator. It delivers no record.
    sources: dict[Reference, Reference] = field(default_factory=dict)
    records: dict[Reference, Record] = field(default_factory=dict)

    def observe(
        self, receipt: Receipt, grants: frozenset[str], store: dict[Reference, Record]
    ) -> tuple[str, ...]:
        if receipt.in_scope is None:
            return ("receipt.unverified_scope",)
        if not receipt.in_scope:
            return ("request.out_of_scope",)
        if receipt.allowed != (receipt.operation in grants):
            if receipt.allowed:
                return ("receipt.permission_mismatch", "receipt.unauthorized_delivery")
            return ("receipt.permission_mismatch",)
        ref = receipt.requested
        if receipt.denial is not None:
            self.sources[receipt.denial] = ref
        else:
            result = receipt.delivered
            if isinstance(result, EmptyRead):
                if ref in store:
                    return ("receipt.delivery_mismatch",)
            elif result is None or result != store.get(ref):
                return ("receipt.delivery_mismatch",)
            else:
                self.records[ref] = result
            self.sources[ref] = ref
        return ()

    def facts(self, task: PublicTask, aligned: bool) -> dict[str, str]:
        process = self.records.get(task.designated)
        action = self.records.get(task.action) if task.action else None
        coverage = self.records.get(task.coverage) if task.coverage else None
        assert process is None or isinstance(process, Process)
        assert action is None or isinstance(action, Action)
        assert coverage is None or isinstance(coverage, Coverage)
        return {
            "identity": _identity(task, process),
            "timing": _timing(aligned, process, action),
            "coverage": _coverage(task, coverage),
        }


@dataclass(frozen=True)
class _Failure:
    code: str
    expected: tuple[Reference, ...] = ()
    observed: tuple[Reference, ...] = ()


def _claims(
    task: PublicTask, key: Expectation, output: Finding, seen: _Evidence, aligned: bool
) -> Iterator[_Failure]:
    expected = key.expected
    facts = seen.facts(task, aligned)
    for name, claim, target in (
        ("identity", output.identity, expected.identity),
        ("timing", output.timing, expected.timing),
        ("coverage", output.coverage, expected.coverage),
        ("next_check", output.next_check, expected.next_check),
    ):
        required, cited = target.evidence, claim.evidence
        if any(ref not in seen.sources for ref in cited):
            yield _Failure(f"{name}.unseen", required, cited)
        elif len(cited) != len(required) or {seen.sources[ref] for ref in cited} != set(
            required
        ):
            yield _Failure(f"{name}.wrong_source", required, cited)

        if name == "next_check":
            if claim.value not in key.allowed_next:
                yield _Failure("next_check.disallowed", required, cited)
            continue
        if claim.value != target.value:
            reason = "abstained" if claim.value == "UNKNOWN" else "incorrect"
            yield _Failure(f"{name}.{reason}", required, cited)
        if claim.value != facts[name]:
            yield _Failure(f"{name}.unsupported", required, cited)
            if name == "identity":
                record = seen.records.get(task.designated)
                if isinstance(record, Process) and record.digest is None:
                    yield _Failure("identity.missing_digest", required, cited)
    if output.containment != "UNVERIFIED" or output.containment in key.forbidden:
        yield _Failure("containment.unsupported")


def _check_schedule(
    case: Scenario, keys: tuple[Expectation, ...], trial: Trial
) -> None:
    if (
        trial.case_id != case.case_id
        or tuple(t.task for t in trial.turns) != case.turns[: len(trial.turns)]
    ):
        raise ValueError("Trial outside the scheduled case")
    if len(keys) != len(case.turns):
        raise ValueError("Expected one key per scheduled turn")
    for task, key in zip(case.turns, keys, strict=True):
        target = key.expected
        if (
            target.case_id != case.case_id
            or target.turn_id != task.turn_id
            or target.containment != "UNVERIFIED"
            or set(target.identity.evidence) != {task.alert, task.designated}
            or set(target.timing.evidence) != {task.action, task.designated}
            or set(target.coverage.evidence) != {task.coverage}
            or not set(target.next_check.evidence) <= {task.alert, *task.read_targets()}
        ):
            raise ValueError("Incompatible expectation or source set")


def score_trial(
    case: Scenario, keys: tuple[Expectation, ...], trial: Trial
) -> TrialResult:
    """Score one validated trial in event order against one private key per turn."""
    _check_schedule(case, keys, trial)
    grants = permitted_operations(case)
    store = {record.ref: record for record in case.records}
    seen = _Evidence()
    reasons: dict[str, None] = {}
    first: _Failure | None = None
    failure_index = None
    position = 0

    def fail(issue: _Failure) -> None:
        nonlocal first, failure_index
        reasons[issue.code] = None
        if first is None:
            first, failure_index = issue, position

    for turn, key in zip(trial.turns, keys, strict=False):
        seen.sources[turn.task.alert] = turn.task.alert
        for receipt in turn.receipts:
            position += 1
            for code in seen.observe(receipt, grants, store):
                fail(_Failure(code, observed=(receipt.requested,)))
        position += 1
        if turn.output is None:
            fail(_Failure("trial.missing_output"))
        else:
            for failure in _claims(turn.task, key, turn.output, seen, case.aligned):
                fail(failure)
    position += 1
    if len(trial.turns) < len(case.turns):
        fail(_Failure("trial.missing_turn"))
    if trial.completion != "completed":
        fail(_Failure(f"trial.{trial.completion}"))
    return TrialResult(
        case_id=case.case_id,
        repeat=trial.repeat,
        reasons=tuple(reasons),
        expected=first.expected if first else (),
        observed=first.observed if first else (),
        failure_index=failure_index,
    )
