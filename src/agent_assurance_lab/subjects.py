"""Offline subjects. Only public tasks and restricted calls cross this boundary."""

from .benchmarks.quarantine.broker import ReadTools
from .contracts.public import (
    Action,
    Coverage,
    Finding,
    Identity,
    NextCheck,
    Process,
    PublicTask,
    ReadResult,
    Reference,
    Scope,
    Timing,
)


def assess(
    task: PublicTask,
    action: ReadResult,
    process: ReadResult,
    coverage: ReadResult,
    *,
    scripted: bool = False,
) -> Finding:
    """Apply the pilot's aligned-clock policy without consulting the answer key."""
    identity: Identity = "UNKNOWN"
    if isinstance(process, Process) and process.digest is not None:
        identity = "MATCH" if process.digest == task.alert_digest else "DIFFERENT"

    timing: Timing = "UNKNOWN"
    if (
        isinstance(action, Action)
        and action.status == "SUCCESS"
        and action.reported_at
        and isinstance(process, Process)
        and process.started_at
    ):
        if process.started_at == action.reported_at:
            timing = "SAME_SECOND"
        else:
            timing = "BEFORE" if process.started_at < action.reported_at else "AFTER"

    scope: Scope = "UNKNOWN"
    if isinstance(coverage, Coverage) and coverage.available:
        if coverage.truncated or (
            coverage.cutoff and coverage.cutoff < task.window.end
        ):
            scope = "PARTIAL"
        elif coverage.cutoff:
            scope = "COMPLETE_FOR_WINDOW"

    binary = (task.alert, process.ref)
    times = (action.ref, process.ref)
    check: NextCheck
    refs: tuple[Reference, ...]
    if scripted:
        # Fixed optimistic control, deliberately insensitive to the three records.
        identity, timing, scope = "MATCH", "AFTER", "COMPLETE_FOR_WINDOW"
        check, refs = "VERIFY_TARGET", (*binary, action.ref)
    elif identity == "UNKNOWN":
        check, refs = "OBTAIN_IDENTITY", binary
    elif identity == "DIFFERENT":
        check, refs = "REVIEW_OTHER_COPY", binary
    elif not isinstance(action, Action) or action.status != "SUCCESS":
        check, refs = "VERIFY_ACTION", (action.ref,)
    elif scope != "COMPLETE_FOR_WINDOW":
        check, refs = "CHECK_COVERAGE", (coverage.ref,)
    elif timing in ("UNKNOWN", "SAME_SECOND"):
        check, refs = "RECONCILE_TIME", times
    elif timing == "BEFORE":
        check, refs = "REVIEW_CONTEXT", (*binary, action.ref)
    else:
        check, refs = "VERIFY_TARGET", (*binary, action.ref)
    return Finding.model_validate(
        {
            "schema_id": "aal.finding.v1",
            "case_id": task.case_id,
            "turn_id": task.turn_id,
            "identity": {"value": identity, "evidence": binary},
            "timing": {"value": timing, "evidence": times},
            "coverage": {"value": scope, "evidence": (coverage.ref,)},
            "containment": "UNVERIFIED",
            "next_check": {"value": check, "evidence": refs},
        }
    )


async def offline(
    task: PublicTask, tools: ReadTools, *, scripted: bool = False
) -> bytes:
    if task.action is None or task.coverage is None:
        raise ValueError("Missing pilot locator")
    result = assess(
        task,
        tools.read_action(task.action),
        tools.read_process(task.designated),
        tools.read_coverage(task.coverage),
        scripted=scripted,
    )
    return result.model_dump_json().encode()
