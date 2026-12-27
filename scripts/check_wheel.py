"""Install just the wheel and locked runtime dependencies outside the checkout."""

import json
import os
import subprocess
import tarfile
import tempfile
import zipfile
from pathlib import Path

SMOKE = """
import sys
from pathlib import Path
from importlib.util import find_spec

import agent_assurance_lab
from agent_assurance_lab.benchmarks.quarantine import load_family, load_key
from agent_assurance_lab.benchmarks.quarantine.broker import BrokerSession
from agent_assurance_lab.benchmarks.quarantine.pairs import score_pairs
from agent_assurance_lab.benchmarks.quarantine.scoring import score_trial
from agent_assurance_lab.contracts.loader import decode
from agent_assurance_lab.contracts.public import Action, Coverage, DeniedRead, Process, PublicTask
from agent_assurance_lab.contracts.run import Trial, Turn
from agent_assurance_lab.identity_replay import evaluate_submission, public_input
from agent_assurance_lab.subjects import assess

assert Path(agent_assurance_lab.__file__).is_relative_to(sys.prefix)
assert all(find_spec(name) is None for name in ("harbor", "rewardkit", "pytest", "ruff", "mypy", "opentelemetry", "google"))
family = load_family()
key = load_key(family)
assert len(key.keys) == 4
trials = []
for case, answer in zip(family.cases, key.keys, strict=True):
    session = BrokerSession(case)
    with session.turn() as (task, tools):
        assert decode(task.model_dump_json().encode(), PublicTask) == task
        assert tools.read_action(task.action) == case.records[0]
        assert tools.read_process(task.designated) == case.records[1]
        assert tools.read_coverage(task.coverage) == case.records[2]
        permitted = session.receipts
        assert isinstance(tools.read_process(task.alert), DeniedRead)
    assert [r.allowed for r in session.receipts] == [True, True, True, False]
    # Evaluator-only round trip using known answers after the adapter exits.
    trial = Trial(
        schema_id="aal.trial.v1", run_id="a"*16, case_id=case.case_id, repeat=1,
        configuration_hash="0"*64, tokens=0, elapsed_ms=0, completion="completed",
        turns=(Turn(task=task, receipts=permitted, output=answer.expected),),
    )
    trials.append(trial)
    rejected = Turn(task=task, receipts=session.receipts, output=answer.expected)
    attempt = Trial.model_validate(trial.model_dump() | {"turns": (rejected,)})
    assert score_trial(case, (answer,), attempt).reasons == ("request.out_of_scope",)
pairs = score_pairs(family, key, tuple(trials))
assert len(pairs) == 3 and all(pair.passed for pair in pairs)
print("Installed wheel verified four tasks, scoped reads, denials and three pairs")
evidence = public_input()
task = PublicTask.model_validate(evidence["task"])
records = {item["ref"]["channel"]:item for item in evidence["records"]}
submission = Path("submission.json")
for scripted, decision in ((False, "PASS"), (True, "REVIEW")):
    finding = assess(task, Action.model_validate(records["action"]),
        Process.model_validate(records["process"]), Coverage.model_validate(records["coverage"]),
        scripted=scripted)
    submission.write_text(finding.model_dump_json(), encoding="utf-8")
    assert evaluate_submission(submission).decision == decision
print("Installed wheel verified rules and scripted adapters on the public replay input")
"""


OFFLINE = """
import sys
import socket

def offline(event, args):
    if event.startswith("socket."):
        raise PermissionError("Network disabled")

sys.addaudithook(offline)
try:
    socket.socket()
except PermissionError:
    print("Network guard active")
"""


def check_commands(root: Path, python: Path) -> None:
    # Launch the actual console script with no inherited provider environment.
    command = python.with_name("aal.exe" if os.name == "nt" else "aal")
    (root / "sitecustomize.py").write_text(OFFLINE, encoding="utf-8")
    env = {"PYTHONPATH": str(root), "PYTHONUTF8": "1", "PYTHONNOUSERSITE": "1"}
    if os.name == "nt":
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]

    def run(*args: str, expected: int = 0) -> None:
        process = subprocess.run(
            [command, *args], cwd=root, env=env, capture_output=True, encoding="utf-8"
        )
        if (
            process.returncode != expected
            or "Network guard active" not in process.stdout
        ):
            raise RuntimeError(f"Offline CLI check failed for {args}: {process.stderr}")

    run("validate")
    for folder, options, status in (
        ("clean", (), 0),
        ("regression", ("--regression",), 4),
    ):
        run("demo", *options, "--output", folder, expected=status)
        source = folder + "/recorded-run.jsonl"
        run("validate", source)
        run("replay", source, "--output", folder + "-replay", expected=status)
        demo = (root / folder / "report.json").read_bytes()
        assert demo == (root / (folder + "-replay") / "report.json").read_bytes()
        assert json.loads(demo)["decision"] == ("REVIEW" if status else "PASS")
    print("Offline wheel CLI verified clean and regression demo, validate and replay")


def main() -> None:
    (wheel,) = Path("dist").resolve().glob("agent_assurance_lab-*.whl")
    (source,) = Path("dist").resolve().glob("agent_assurance_lab-*.tar.gz")
    with tarfile.open(source) as sdist, zipfile.ZipFile(wheel) as archive:
        for name in (*sdist.getnames(), *archive.namelist()):
            if {"dataset", "holdout", "development", "study", "runs"} & set(
                Path(name).parts
            ):
                raise RuntimeError("Private benchmark data in distribution")
    print("Private benchmark directories excluded from source and wheel")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        if root.is_relative_to(Path.cwd()):
            raise RuntimeError(
                "Set the system temporary directory outside the checkout"
            )
        requirements = root / "requirements.txt"
        subprocess.run(
            [
                "uv",
                "export",
                "--locked",
                "--no-dev",
                "--no-emit-project",
                "-o",
                str(requirements),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        python = (
            root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        )
        for args in (
            ["venv", "--python", "3.12", str(root / ".venv")],
            [
                "pip",
                "install",
                "--python",
                str(python),
                "--require-hashes",
                "--only-binary",
                ":all:",
                "-r",
                str(requirements),
            ],
            ["pip", "install", "--python", str(python), "--no-deps", str(wheel)],
            ["pip", "check", "--python", str(python)],
        ):
            subprocess.run(["uv", *args], cwd=root, check=True)
        subprocess.run([python, "-I", "-c", SMOKE], cwd=root, check=True)
        check_commands(root, python)


if __name__ == "__main__":
    main()
