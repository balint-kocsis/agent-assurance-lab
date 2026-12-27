import json
import runpy
import subprocess
import sys
import tomllib
from pathlib import Path
from unittest.mock import patch

import pytest

from agent_assurance_lab.contracts.loader import (
    DocumentReadError,
    InvalidInput,
    decode,
    load,
)
from agent_assurance_lab.contracts.public import Finding

HARBOR = Path(__file__).resolve().parents[1] / "integrations" / "harbor"
STARTER = HARBOR / "starter"


@pytest.mark.parametrize("name,score", [("valid", "1"), ("invalid", "0")])
def test_fixed_submission(name, score, tmp_path):
    path = HARBOR / f"{name}.json"
    output = subprocess.check_output(
        [sys.executable, "-I", str(STARTER / "tests" / "verify.py"), str(path)],
        text=True,
        cwd=tmp_path,
    )
    assert output.strip() == score


@pytest.mark.parametrize("name", ["valid", "invalid"])
def test_read_failure_is_not_a_score(name):
    reward = runpy.run_path(str(STARTER / "tests" / "verify.py"))["reward"]
    path = HARBOR / f"{name}.json"
    # The artifact exists, but opening it after the file check fails.
    with patch.object(Path, "open", side_effect=PermissionError("private-path")):
        with pytest.raises(DocumentReadError, match="^Cannot read document$"):
            reward(path)


def test_missing_artifact_exits_without_score(tmp_path):
    result = subprocess.run(
        [sys.executable, "-I", str(STARTER / "tests" / "verify.py"), "missing.json"],
        text=True,
        capture_output=True,
        cwd=tmp_path,
    )
    assert result.returncode != 0
    assert result.stdout == ""
    assert "Missing or unsafe submission artifact" in result.stderr


def test_separated_environments():
    config = tomllib.loads((STARTER / "task.toml").read_text())
    assert config["verifier"]["environment_mode"] == "separate"
    for env in [config, config["verifier"]]:
        assert env["environment"]["network_mode"] == "no-network"
    assert {path.name for path in (STARTER / "environment").iterdir()} == {"Dockerfile"}


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["identity"].pop("evidence"),
        lambda d: d["identity"].update(evidence=[]),
        lambda d: d["identity"].update(evidence=[{}]),
        lambda d: d["identity"]["evidence"][0].update(case_id="0" * 16),
        lambda d: d["timing"]["evidence"].append(d["timing"]["evidence"][0]),
        lambda d: d["coverage"].update(value="UNKNOWN ", expected=True),
        lambda d: d["next_check"].update(value="MATCH"),
        lambda d: d.pop("containment"),
        lambda d: d.update(schema_id="aal.finding.v0"),
    ],
)
def test_invalid_claims(change):
    data = load(HARBOR / "valid.json", Finding).model_dump(mode="json")
    change(data)
    with pytest.raises(InvalidInput):
        decode(json.dumps(data).encode(), Finding)


def test_nested_duplicate_key():
    data = (
        (HARBOR / "valid.json")
        .read_bytes()
        .replace(b'"value":', b'"value":"hidden", "value":', 1)
    )
    with pytest.raises(InvalidInput, match="Duplicate JSON key"):
        decode(data, Finding)
