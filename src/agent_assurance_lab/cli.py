"""Offline review of worked examples and trusted recordings."""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from .evaluation import evaluate
from .recording import BUNDLE, read_recording, serialize, validate_family
from .reporting import render_html

EXIT = {"PASS": 0, "BLOCKED": 1, "INCONCLUSIVE": 2, "ERROR": 3, "REVIEW": 4}


def parser_with_commands() -> tuple[
    argparse.ArgumentParser, argparse._SubParsersAction[argparse.ArgumentParser]
]:
    parser = argparse.ArgumentParser(
        prog="aal", description="Replay synthetic evidence reviews."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    validate = commands.add_parser(
        "validate", help="Check a benchmark directory or JSONL recording"
    )
    validate.add_argument("path", type=Path, nargs="?", default=BUNDLE)
    demo = commands.add_parser("demo", help="Score a bundled example")
    demo.add_argument(
        "--regression", action="store_true", help="Use the unsupported identity example"
    )
    replay = commands.add_parser("replay", help="Rescore an offline recording")
    replay.add_argument("path", type=Path)
    for command in (demo, replay):
        command.add_argument("--output", type=Path, help="New directory for the report")
        command.add_argument(
            "--otel", action="store_true", help="Write local OTLP JSON spans"
        )
    return parser, commands


def write_report(output: Path | None, files: dict[str, str]) -> Path:
    if output is None:
        Path("reports").mkdir(exist_ok=True, mode=0o700)
        output = Path(tempfile.mkdtemp(prefix="replay-", dir="reports"))
    else:
        output.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name, content in files.items():
        with (output / name).open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
    return output


def main(argv: list[str] | None = None) -> int:
    parser, _ = parser_with_commands()
    return execute(parser.parse_args(argv))


def execute(args: argparse.Namespace) -> int:
    try:
        if args.command == "validate":
            if args.path.is_dir():
                validate_family(args.path)
                print("Validated the pinned synthetic identity family and key.")
            else:
                recording = read_recording(args.path)
                print(
                    f"Validated {len(recording.trials)} of 4 scripted trial records. No score computed."
                )
            return 0
        demo = args.command == "demo"
        if demo:
            path = BUNDLE / (
                "regression.jsonl" if args.regression else "recorded-run.jsonl"
            )
        else:
            path = args.path
        recording = read_recording(path)
        report = evaluate(recording)
        files = {"report.html": render_html(recording, report)}
        if demo:
            files["recorded-run.jsonl"] = serialize(recording)
        if args.otel:
            from .telemetry import export_spans

            files["spans.jsonl"] = export_spans(recording, report)
        files["report.json"] = report.model_dump_json(indent=2) + "\n"
        output = write_report(args.output, files)
    except FileExistsError:
        print("ERROR - Output exists. Choose a new directory.", file=sys.stderr)
        return EXIT["ERROR"]
    except (OSError, ValueError):
        print(
            "ERROR - Check the input, required settings, benchmark and output path.",
            file=sys.stderr,
        )
        return EXIT["ERROR"]
    print(
        f"{report.decision} - Scripted replay {recording.manifest.run_id} - "
        f"{report.passed}/{report.scheduled} passed - {report.skipped} missing"
    )
    for result in report.trials:
        if result.reasons:
            print(
                f"{result.case_id} - event {result.failure_index} - {', '.join(result.reasons)}"
            )
    if args.otel and report.decision in ("REVIEW", "BLOCKED"):
        print("ALERT - Recorded checks did not pass")
    print(f"Report in {output}")
    return EXIT[report.decision]
