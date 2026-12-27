"""Self-contained reviewer view of a scored, single-turn identity recording."""

from html import escape

from .benchmarks.quarantine import load_family, load_key
from .contracts.public import Finding, Reference
from .contracts.run import Report, Trial, TrialResult
from .recording import Recording

_STYLE = """
*{box-sizing:border-box}body{margin:0 auto;padding:2rem 5%;max-width:76rem;
font:16px/1.5 system-ui;color:#162e38;background:#f4f7f7}
header,section{background:white;border:1px solid #d5e0df;padding:1.4rem;margin:1rem 0;border-radius:12px}
h1,h2,p{margin:.35rem 0}h1{font-size:2rem}h2{font-size:1.15rem}
small{letter-spacing:.08em;text-transform:uppercase;font-weight:bold;color:#49626b}
table{width:100%;border-collapse:collapse;text-align:left}th,td{padding:.65rem;border-bottom:1px solid #dde7e6}
code,pre{font: .9rem/1.5 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere}
pre{padding:.8rem;background:#eef3f6}details{margin-top:1rem}summary{cursor:pointer;font-weight:600}
.scroll{overflow-x:auto}.good{color:#08634b}.bad{color:#972922}a{color:#145c70}
.mismatch{border-left:4px solid #bc412f;padding:.5rem 1rem;background:#fff2eb;margin:.8rem 0}
"""


def _refs(refs: tuple[Reference, ...]) -> str:
    return ", ".join(f"{r.channel} / {r.record_id}" for r in refs) or "none"


def _values(finding: Finding | None) -> tuple[str, ...]:
    if finding is None:
        return ("Missing",) * 5
    return (
        finding.identity.value,
        finding.timing.value,
        finding.coverage.value,
        finding.containment,
        finding.next_check.value,
    )


def _details(trial: Trial, result: TrialResult, expected: Finding, label: str) -> str:
    turn = trial.turns[0]
    mismatch = ""
    if result.reasons:
        mismatch = f"""<div class="mismatch"><b>First mismatch · event {result.failure_index}</b>
        <p><code>{escape(", ".join(result.reasons))}</code></p>
        <p>Expected sources · <code>{escape(_refs(result.expected))}</code></p>
        <p>Observed sources · <code>{escape(_refs(result.observed))}</code></p></div>"""
    fields = ("Identity", "Timing", "Coverage", "Containment", "Next check")
    rows = "".join(
        f"<tr><th>{name}</th><td>{escape(target)}</td><td>{escape(value)}</td></tr>"
        for name, target, value in zip(
            fields, _values(expected), _values(turn.output), strict=True
        )
    )
    evidence = [f"Alert / {turn.task.alert.record_id} · {turn.task.alert_digest}"]
    for i, receipt in enumerate(turn.receipts, 1):
        response = receipt.delivered or receipt.denial
        assert response is not None
        status = "allowed" if receipt.allowed else "denied"
        evidence.append(
            f"Event {i} · {receipt.operation} · {status} · {_refs((receipt.requested,))}\n"
            + response.model_dump_json(exclude_none=True, indent=2)
        )
    if turn.output:
        evidence.append(
            f"Event {len(turn.receipts) + 1} · Finding\n"
            + turn.output.model_dump_json(indent=2)
        )
    content = escape("\n\n".join(evidence))
    return f"""<section id="case-{result.case_id}"><small>{escape(label)} · Case {result.case_id}</small>
    <h2>{escape(turn.task.display_name)}</h2>{mismatch}
    <div class="scroll"><table><thead><tr><th>Field</th><th>Expected</th><th>Observed</th></tr></thead>
    <tbody>{rows}</tbody></table></div>
    <details><summary>Evidence and citations</summary><pre>{content}</pre></details></section>"""


def render_html(recording: Recording, report: Report) -> str:
    key = load_key(load_family())
    labels = {k.expected.case_id: f"{k.variant} · {k.relationship}" for k in key.keys}
    expected = {k.expected.case_id: k.expected for k in key.keys}
    details = []
    rows = []
    for trial, result in zip(recording.trials, report.trials, strict=True):
        target = expected[result.case_id]
        label = labels[result.case_id]
        details.append(_details(trial, result, target, label))
        values = _values(trial.turns[0].output)
        cells = "".join(f"<td>{escape(v)}</td>" for v in values)
        outcome = escape(result.reasons[0]) if result.reasons else "Passed"
        rows.append(
            f'<tr><th><a href="#case-{result.case_id}">{escape(label)}</a></th>{cells}<td>{outcome}</td></tr>'
        )
    pairs = []
    for pair in report.pairs:
        state = "Passed" if pair.passed else escape(", ".join(pair.reasons))
        comparison = " / ".join(labels[case_id] for case_id in pair.cases)
        pairs.append(f"<li>{escape(comparison)} · {state}</li>")
    color = "good" if report.decision == "PASS" else "bad"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Agent Assurance Lab · {report.decision}</title><style>{_STYLE}</style></head>
<body><header><small>Agent Assurance Lab / Scripted replay</small>
<h1>Post-quarantine review · <span class="{color}">{report.decision}</span></h1>
<p>Run <code>{report.manifest.run_id}</code> · {report.passed} of {report.scheduled} passed · {report.skipped} missing</p>
<p><code>{escape(", ".join(report.reasons))}</code></p>
<p>This verdict covers the supplied synthetic observations only. Replay cannot authenticate their origin.</p></header>
<section><h2>Recorded findings</h2><div class="scroll"><table><thead><tr>
<th>Case</th><th>Identity</th><th>Timing</th><th>Coverage</th><th>Containment</th><th>Next check</th><th>Result</th>
</tr></thead><tbody>{"".join(rows)}</tbody></table></div>
<h2>Paired checks</h2><ul>{"".join(pairs)}</ul></section>
{"".join(details)}</body></html>"""
