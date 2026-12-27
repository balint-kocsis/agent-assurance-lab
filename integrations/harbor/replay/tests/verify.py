"""RewardKit adapter for a single findings-only replay, run in the verifier image."""

import json
from functools import partial
from pathlib import Path

from agent_assurance_lab.contracts.run import Report
from agent_assurance_lab.identity_replay import evaluate_submission, verdict


def checks(report: Report | None) -> dict[str, bool]:
    if report is None:
        return {"valid_submission": False}
    return {
        "all_required": report.decision == "PASS",
        **{f"case_{n}": not trial.reasons for n, trial in enumerate(report.trials)},
        **{f"pair_{n}": pair.passed for n, pair in enumerate(report.pairs)},
    }


def verify(workspace: Path, logs: Path) -> None:
    from rewardkit import Reward

    report = evaluate_submission(workspace / "submission.json")
    mandatory = checks(report)
    reward = Reward(
        criteria=[partial(bool, value) for value in mandatory.values()],
        name="reward",
        aggregation="all-pass",
    )
    scores = reward.run()
    if any(s.error for s in scores) or [s.value for s in scores] != list(
        mandatory.values()
    ):
        raise RuntimeError("RewardKit criterion error")
    if reward.score != float(all(mandatory.values())):
        raise RuntimeError("Unexpected RewardKit aggregation")
    details = {"verdict": verdict(report), "checks": mandatory}
    for name, data in (
        ("verdict.json", details),
        ("reward.json", {"reward": reward.score}),
    ):
        with (logs / name).open("x", encoding="utf-8") as stream:
            json.dump(data, stream)


if __name__ == "__main__":
    verify(Path("/app"), Path("/logs/verifier"))
