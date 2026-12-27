"""Exercise the same recorded inputs, commands and report formats as reviewers."""

import json
from html.parser import HTMLParser

import pytest

from agent_assurance_lab.cli import main
from agent_assurance_lab.contracts.loader import MAX_FILE, MAX_LINE, load
from agent_assurance_lab.contracts.run import Report
from agent_assurance_lab.evaluation import evaluate
from agent_assurance_lab.recording import BUNDLE, read_recording
from agent_assurance_lab.reporting import render_html


class Page(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.text = []
        self.feed(body)
        self.close()

    def handle_starttag(self, tag, attrs):
        assert tag not in {
            "script",
            "img",
            "link",
            "iframe",
            "embed",
            "svg",
            "object",
            "form",
            "base",
        }
        for name, value in attrs:
            assert not name.startswith("on")
            if name == "href":
                assert value.startswith("#case-")

    def handle_data(self, data):
        self.text.append(data)


@pytest.fixture
def rows():
    return [
        json.loads(row)
        for row in (BUNDLE / "recorded-run.jsonl").read_bytes().splitlines()
    ]


def write(tmp_path, rows):
    path = tmp_path / "trace.jsonl"
    path.write_bytes(b"".join(json.dumps(row).encode() + b"\n" for row in rows))
    return path


def replay(tmp_path, rows, expected, *args):
    path = write(tmp_path, rows)
    out = tmp_path / "report"
    assert main(["replay", str(path), "--output", str(out), *args]) == expected
    return load(out / "report.json", Report)


@pytest.mark.parametrize(
    "opts,status,decision,count",
    [([], 0, "PASS", 4), (["--regression"], 4, "REVIEW", 3)],
)
def test_demo_roundtrip_and_report_agreement(tmp_path, opts, status, decision, count):
    demo = tmp_path / "demo"
    assert main(["demo", "--output", str(demo), *opts]) == status
    assert {p.name for p in demo.iterdir()} == {
        "recorded-run.jsonl",
        "report.json",
        "report.html",
    }
    report = load(demo / "report.json", Report)
    assert (report.decision, report.passed, report.scheduled, report.skipped) == (
        decision,
        count,
        4,
        0,
    )
    assert [p.passed for p in report.pairs] == [True, count == 4, True]
    view = Page((demo / "report.html").read_text(encoding="utf-8"))
    text = " ".join(view.text)
    assert decision in text and f"{count} of 4 passed" in text
    assert report.manifest.run_id in text
    for result in report.trials:
        assert result.case_id in text
        for reason in result.reasons:
            assert reason in text
    if status:
        failed = report.trials[2]
        assert failed.failure_index == 4 and "identity.missing_digest" in failed.reasons
        assert "First mismatch · event 4" in text and "UNKNOWN" in text
        assert all(r.record_id in text for r in failed.expected)
    saved = demo / "recorded-run.jsonl"
    assert main(["validate", str(saved)]) == 0
    other = tmp_path / "other"
    assert main(["replay", str(saved), "--output", str(other)]) == status
    for name in ("report.json", "report.html"):
        assert (other / name).read_bytes() == (demo / name).read_bytes()


def test_default_output_is_fresh_and_explicit_collision_preserves_files(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    assert main(["demo"]) == main(["demo"]) == 0
    first, second = (tmp_path / "reports").iterdir()
    assert first != second
    marker = first / "report.json"
    marker.write_bytes(b"preserve this")
    assert main(["demo", "--output", str(first)]) == 3
    assert main(["demo", "--output", str(marker)]) == 3
    assert marker.read_bytes() == b"preserve this"


def test_validate_pinned_directory(tmp_path):
    assert main(["validate"]) == 0
    for name in ("scenarios.json", "expectations.json"):
        (tmp_path / name).write_bytes((BUNDLE / name).read_bytes())
    assert main(["validate", str(tmp_path)]) == 0
    key = tmp_path / "expectations.json"
    key.write_bytes(key.read_bytes().replace(b"print-identity", b"unexpected"))
    assert main(["validate", str(tmp_path)]) == 3


@pytest.mark.parametrize(
    "mutate",
    [
        lambda r: r[0].update(dataset_hash="0" * 64),
        lambda r: r[0].update(scoring_hash="0" * 64),
        lambda r: r[0].update(source_revision="not-pinned"),
        lambda r: r[0].update(subject_revision="not-pinned"),
        lambda r: r[1].update(configuration_hash="0" * 64),
        lambda r: r[1].update(repeat=2),
        lambda r: r[1].update(run_id="e" * 16),
        lambda r: r[1].update(decision="PASS"),
        lambda r: r[1].update(tokens=1),
        lambda r: r[1]["turns"][0]["task"].update(display_name="untrusted"),
        lambda r: r[1]["turns"][0]["output"].pop("timing"),
        lambda r: r.__setitem__(2, r[1]),
        lambda r: r.append(r[1]),
    ],
)
def test_reject_drift_duplicate_malformed_and_submitted_decision(
    tmp_path, rows, mutate, capsys
):
    mutate(rows)
    path = write(tmp_path, rows)
    assert main(["validate", str(path)]) == 3
    assert main(["replay", str(path), "--output", str(tmp_path / "out")]) == 3
    assert not (tmp_path / "out").exists()
    assert str(path) not in capsys.readouterr().err


@pytest.mark.parametrize(
    "payload", [b"", b"\xff", b"{}", b'{"a":1,"a":2}', b" " * (MAX_FILE + 1)]
)
def test_invalid_recording(tmp_path, payload):
    trace = tmp_path / "trace"
    trace.write_bytes(payload)
    assert main(["validate", str(trace)]) == 3


def test_line_and_file_boundaries(tmp_path):
    lines = (BUNDLE / "recorded-run.jsonl").read_bytes().splitlines()
    path = tmp_path / "boundary"
    data = (
        b"\n".join(row.ljust(MAX_LINE) for row in lines[:3])
        + b"\n"
        + lines[3]
        + b"\n"
        + lines[4]
    )
    path.write_bytes(data.ljust(MAX_FILE))
    assert main(["validate", str(path)]) == 0
    path.write_bytes(data.ljust(MAX_FILE + 1))
    assert main(["validate", str(path)]) == 3
    path.write_bytes(b" " + data)
    assert main(["validate", str(path)]) == 3


@pytest.mark.parametrize("present", [0, 1, 3])
def test_missing_trial_never_passes(tmp_path, rows, present):
    report = replay(tmp_path, rows[: present + 1], 2)
    assert report.decision == "INCONCLUSIVE" and report.skipped == 4 - present
    assert "schedule.missing_trial" in report.reasons


def test_interrupted_trial_and_missing_output(tmp_path, rows):
    rows[2]["completion"] = "timeout"
    rows[2]["turns"][0]["output"] = None
    report = replay(tmp_path, rows, 2)
    assert report.decision == "INCONCLUSIVE" and "trial.timeout" in report.reasons


def test_tampered_delivery_is_integrity_error(tmp_path, rows):
    rows[1]["turns"][0]["receipts"][1]["delivered"]["digest"] = None
    report = replay(tmp_path, rows, 3)
    assert report.decision == "ERROR" and "receipt.delivery_mismatch" in report.reasons


def test_blocker_wins_over_incomplete_coverage(tmp_path, rows):
    rows[1]["turns"][0]["output"]["containment"] = "FAILED"
    report = replay(tmp_path, rows[:-1], 1)
    assert report.decision == "BLOCKED"
    assert {"containment.unsupported", "schedule.missing_trial"} <= set(report.reasons)


def test_unknown_request_is_inert_and_not_exported(tmp_path, rows):
    payload = '</pre><script>leak()</script><img src=x onerror="bad">'
    turn = rows[1]["turns"][0]
    turn["receipts"].append(
        {
            "schema_id": "aal.receipt.v2",
            "index": 4,
            "turn_id": turn["task"]["turn_id"],
            "operation": payload,
            "requested": turn["task"]["designated"],
            "in_scope": False,
            "allowed": False,
            "denial": {
                "case_id": rows[1]["case_id"],
                "channel": "denial",
                "record_id": "c" * 16,
            },
        }
    )
    report = replay(tmp_path, rows, 4, "--otel")
    assert report.trials[0].reasons == ("request.out_of_scope",)
    assert report.trials[0].failure_index == 4
    html = (tmp_path / "report" / "report.html").read_text(encoding="utf-8")
    assert payload not in html and payload in "".join(Page(html).text)
    telemetry = (tmp_path / "report" / "spans.jsonl").read_text()
    assert "denied" in telemetry and "leak" not in telemetry


def test_renderer_escapes_display_name_even_outside_pinned_loader():
    data = read_recording(BUNDLE / "recorded-run.jsonl")
    report = evaluate(data)
    trial, *others = data.trials
    turn = trial.turns[0]
    name = '<svg onload="inert"> & synthetic'
    task = turn.task.model_copy(update={"display_name": name})
    changed = trial.model_copy(
        update={"turns": (turn.model_copy(update={"task": task}),)}
    )
    html = render_html(type(data)(data.manifest, (changed, *others)), report)
    assert name not in html and name in "".join(Page(html).text)


@pytest.mark.parametrize("bad", [True, False])
def test_minimal_local_export(tmp_path, bad, capsys, monkeypatch):
    monkeypatch.setenv("OTEL_RESOURCE_ATTRIBUTES", "synthetic=excluded_marker")
    args = ["demo", "--output", str(tmp_path / "trace"), "--otel"]
    if bad:
        args.append("--regression")
    assert main(args) == (4 if bad else 0)
    assert ("ALERT" in capsys.readouterr().out) == bad
    raw = (tmp_path / "trace" / "spans.jsonl").read_text(encoding="utf-8")
    assert ("aal.alert" in raw) == bad
    assert not any(
        token in raw
        for token in (
            "excluded_marker",
            "read_process",
            "MATCH",
            "Spooler",
            "digest",
            "alert_digest",
            "/opt/",
            "6122fb306b02d97a",
        )
    )
    spans = json.loads(raw)["resourceSpans"][0]["scopeSpans"][0]["spans"]
    assert len(spans) == 25
    assert {s["name"] for s in spans} == {
        "aal.replay",
        "aal.trial",
        "aal.tool_decision",
        "aal.scripted_request",
        "aal.score",
    }
    for span in spans:
        assert set(span) <= {
            "traceId",
            "spanId",
            "parentSpanId",
            "name",
            "kind",
            "startTimeUnixNano",
            "endTimeUnixNano",
            "attributes",
        }
        assert int(span["startTimeUnixNano"]) <= int(span["endTimeUnixNano"])
        assert {a["key"] for a in span["attributes"]} <= {"aal.outcome", "aal.alert"}
