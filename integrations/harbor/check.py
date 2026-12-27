"""Exercise the schema starter or the separate worked-example replay verifier."""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from agent_assurance_lab.contracts import public
from agent_assurance_lab.contracts.run import Report
from agent_assurance_lab.identity_replay import TARGET, bind, public_input, verdict
from agent_assurance_lab.recording import BUNDLE, read_recording

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
TEMPLATES = (
    "instruction.md",
    "environment/Dockerfile",
    "tests/Dockerfile",
    "tests/test.sh",
    "tests/verify.py",
)


def stage(task: Path, *, replay: bool = False) -> None:
    # Keep local scratch files out of both Docker build contexts.
    template = HERE / ("replay" if replay else "starter")
    sources = {name: template / name for name in TEMPLATES}
    for shared in ("task.toml", "solution/solve.sh"):
        sources[shared] = HERE / "starter" / shared
    for source in sources.values():
        if source.is_symlink() or source.resolve() != source or not source.is_file():
            raise ValueError("Missing or unsafe Harbor template")

    task = task.absolute()
    task.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name, source in sources.items():
        dest = task / name
        dest.parent.mkdir(exist_ok=True)
        shutil.copyfile(source, dest)
    schema = task / "environment" / "finding.schema.json"
    schema.write_text(json.dumps(public.Finding.model_json_schema()), encoding="utf-8")
    tests = task / "tests"
    if replay:
        (task / "environment/evidence.json").write_text(
            json.dumps(public_input()), encoding="utf-8"
        )
        subprocess.run(
            ["uv", "build", "--wheel", "--out-dir", str(tests)], cwd=PROJECT, check=True
        )
    else:
        contracts = tests / "agent_assurance_lab" / "contracts"
        contracts.mkdir(parents=True)
        for name in ("base.py", "loader.py", "public.py"):
            shutil.copyfile(Path(public.__file__).with_name(name), contracts / name)
    subprocess.run(
        [
            "uv",
            "export",
            "--locked",
            "--no-dev",
            "--no-emit-project",
            "--no-header",
            *(["--group", "verifier"] if replay else []),
            "--output-file",
            str(tests / "requirements.txt"),
        ],
        cwd=PROJECT,
        check=True,
        stdout=subprocess.DEVNULL,
    )


def oracle(task: Path, regression: bool) -> Report:
    """Keep the CLI reference outside the agent image. Transfer only one finding."""
    path = BUNDLE / ("regression.jsonl" if regression else "recorded-run.jsonl")
    observed = read_recording(path)
    if len(observed.trials) != 4:
        raise ValueError("Incomplete oracle")
    output = observed.trials[TARGET].turns[0].output
    if output is None:
        raise ValueError("Missing oracle finding")
    trusted = bind(output)
    if trusted is None or any(
        left.model_copy(update={"run_id": right.run_id}) != right
        for left, right in zip(observed.trials, trusted.trials, strict=True)
    ):
        raise ValueError("Oracle changed the trusted trial")
    (task / "solution/input.json").write_text(
        output.model_dump_json(), encoding="utf-8"
    )
    with tempfile.TemporaryDirectory() as work:
        report = Path(work) / "local"
        result = subprocess.run(
            ["aal", "replay", str(path), "--output", str(report)], check=False
        )
        if result.returncode != (4 if regression else 0):
            raise RuntimeError("Unexpected CLI replay result")
        return Report.model_validate_json((report / "report.json").read_bytes())


def check_parity(report: Report, details: Path) -> None:
    observed = json.loads(details.read_bytes())
    if observed["verdict"] != verdict(report):
        raise RuntimeError("CLI and RewardKit verdicts differ")
    expected = {"all_required": report.decision == "PASS"}
    for index, trial in enumerate(report.trials):
        expected[f"case_{index}"] = not trial.reasons
    for index, pair in enumerate(report.pairs):
        expected[f"pair_{index}"] = pair.passed
    checks = observed["checks"]
    if checks != expected or any(type(value) is not bool for value in checks.values()):
        raise RuntimeError("Mandatory results differ")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--replay",
        action="store_true",
        help="Check RewardKit parity on the worked example",
    )
    parser.add_argument(
        "--stage",
        type=Path,
        help="Prepare a replay task in a new directory without running it",
    )
    args = parser.parse_args()
    if args.stage:
        stage(args.stage, replay=True)
        oracle(args.stage, False)
        return
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        task = root / ("identity-replay" if args.replay else "starter")
        stage(task, replay=args.replay)
        for name, expected in (("valid", 1), ("invalid", 0)):
            submission = task / "solution/input.json"
            if args.replay:
                report = oracle(task, name == "invalid")
            else:
                shutil.copyfile(HERE / f"{name}.json", submission)
            subprocess.run(
                [
                    "uvx",
                    "--python",
                    "3.12",
                    "--from",
                    "harbor==0.31.0",
                    "harbor",
                    "trial",
                    "start",
                    "--path",
                    str(task),
                    "--agent",
                    "oracle",
                    "--trial-name",
                    name,
                    "--trials-dir",
                    str(root / "trials"),
                ],
                env={
                    **os.environ,
                    "HARBOR_TELEMETRY": "off",
                    "LITELLM_LOCAL_MODEL_COST_MAP": "True",
                },
                check=True,
                timeout=420,
            )
            trial = root / "trials" / name
            result = json.loads((trial / "result.json").read_text(encoding="utf-8"))
            if (
                result.get("exception_info")
                or (trial / "artifacts" / "app" / "submission.json").read_bytes()
                != submission.read_bytes()
            ):
                raise RuntimeError(f"{name} trial failed or artifact changed")
            if result["verifier_result"]["rewards"] != {"reward": expected}:
                raise RuntimeError(f"Unexpected {name} reward")
            if args.replay:
                check_parity(report, trial / "verifier/verdict.json")
                print(
                    f"{report.decision} - all 4 trials, 3 pairs and reason codes agree with CLI"
                )
            print(f"{name} reward = {expected}")


if __name__ == "__main__":
    main()
