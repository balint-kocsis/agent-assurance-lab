"""Bounded JSON Lines recordings for the four scripted identity cases."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from .benchmarks import quarantine
from .benchmarks.quarantine import AnswerKey, IdentityFamily, load_family, load_key
from .contracts.loader import MAX_FILE, MAX_LINE, InvalidInput, decode, load
from .contracts.run import RunManifest, Trial

BUNDLE = Path(quarantine.__file__).parent


def manifest(run_id: str, family: IdentityFamily, key: AnswerKey) -> RunManifest:
    """Bind the example to the installed fixtures, scorer and scripted settings."""
    dataset = family.model_dump_json() + "\n" + key.model_dump_json()
    sources = [
        (BUNDLE / name).read_text(encoding="utf-8")
        for name in ("broker.py", "scoring.py", "pairs.py")
    ]
    return RunManifest(
        schema_id="aal.manifest.v1",
        run_id=run_id,
        source_revision="identity-v1",
        dataset_hash=sha256(dataset.encode()).hexdigest(),
        scoring_hash=sha256("\n".join(sources).encode()).hexdigest(),
        policy="identity-v1",
        environment="offline",
        settings_hash=sha256(b"identity-v1/one-repeat").hexdigest(),
        token_budget=0,
        prompt_hash=sha256(b"").hexdigest(),
        subject_revision="scripted-example-v1",
    )


def validate_family(directory: Path) -> None:
    family = load(directory / "scenarios.json", IdentityFamily)
    key = load(directory / "expectations.json", AnswerKey)
    key.validate_against(family)
    if family != load_family() or key != load_key(family):
        raise InvalidInput("Family does not match the installed benchmark")


@dataclass(frozen=True)
class Recording:
    manifest: RunManifest
    trials: tuple[Trial, ...]


def read_recording(path: Path, *, expected_sha256: str | None = None) -> Recording:
    with path.open("rb") as stream:
        data = stream.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise InvalidInput("Recording too large")
    if expected_sha256 is not None and sha256(data).hexdigest() != expected_sha256:
        raise InvalidInput("Unexpected verifier recording")
    lines = data.removesuffix(b"\n").split(b"\n")
    if len(lines) > 5 or any(len(line) > MAX_LINE for line in lines):
        raise InvalidInput("Too many trials or oversized line")
    header = decode(lines[0], RunManifest)
    family = load_family()
    if header != manifest(header.run_id, family, load_key(family)):
        raise InvalidInput("Unexpected manifest")
    cases = {case.case_id: case for case in family.cases}
    trials: dict[str, Trial] = {}
    for line in lines[1:]:
        trial = decode(line, Trial)
        case = cases.get(trial.case_id)
        if (
            case is None
            or trial.case_id in trials
            or trial.repeat != 1
            or trial.run_id != header.run_id
            or trial.configuration_hash != header.settings_hash
            or trial.tokens > header.token_budget
            or tuple(t.task for t in trial.turns) != case.turns
        ):
            raise InvalidInput("Trial does not match schedule")
        trials[trial.case_id] = trial
    return Recording(header, tuple(trials[k] for k in cases if k in trials))


def serialize(recording: Recording) -> str:
    return "".join(
        row.model_dump_json() + "\n" for row in (recording.manifest, *recording.trials)
    )
