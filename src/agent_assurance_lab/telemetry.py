"""Optional local OTLP JSON projection. Never initialize a provider or exporter."""

import json
from secrets import token_hex
from time import time_ns

from .contracts.run import Report
from .recording import Recording


def export_spans(recording: Recording, report: Report) -> str:
    """Trace the local inspection, without copying trace text or external IDs."""
    trace_id = token_hex(16)
    spans: list[dict[str, object]] = []

    def span(
        name: str, outcome: str, start: int, parent: str = "", *, alert: bool = False
    ) -> str:
        identifier = token_hex(8)
        attributes = [{"key": "aal.outcome", "value": {"stringValue": outcome}}]
        if alert:
            attributes.append(
                {"key": "aal.alert", "value": {"stringValue": "regression"}}
            )
        entry: dict[str, object] = {
            "name": name,
            "kind": 1,
            "traceId": trace_id,
            "spanId": identifier,
            "startTimeUnixNano": str(start),
            "endTimeUnixNano": str(start),
            "attributes": attributes,
        }
        if parent:
            entry["parentSpanId"] = parent
        spans.append(entry)
        return identifier

    root = span(
        "aal.replay",
        report.decision,
        time_ns(),
        alert=report.decision in ("REVIEW", "BLOCKED"),
    )
    for trial, result in zip(recording.trials, report.trials, strict=True):
        index = len(spans)
        outcome = "failed" if result.reasons else "passed"
        parent = span("aal.trial", outcome, time_ns(), root)
        for turn in trial.turns:
            for receipt in turn.receipts:
                span(
                    "aal.tool_decision",
                    "allowed" if receipt.allowed else "denied",
                    time_ns(),
                    parent,
                )
            span(
                "aal.scripted_request",
                "answered" if turn.output else "missing",
                time_ns(),
                parent,
            )
        span("aal.score", outcome, time_ns(), parent)
        spans[index]["endTimeUnixNano"] = str(time_ns())
    spans[0]["endTimeUnixNano"] = str(time_ns())
    scope = {"scope": {"name": "agent_assurance_lab.replay"}, "spans": spans}
    return (
        json.dumps({"resourceSpans": [{"scopeSpans": [scope]}]}, separators=(",", ":"))
        + "\n"
    )
