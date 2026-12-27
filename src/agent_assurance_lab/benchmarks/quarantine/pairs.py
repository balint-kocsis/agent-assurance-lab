"""Matched comparisons for the four-case identity benchmark."""

from ...contracts.run import PairResult, Trial, TrialResult
from . import AnswerKey, IdentityFamily
from .scoring import score_trial


def _relationship_holds(base: Trial, other: Trial, relationship: str) -> bool:
    left, right = base.turns[0].output, other.turns[0].output
    if left is None or right is None:
        return False
    expected_identity = {
        "decisive": "DIFFERENT",
        "missing": "UNKNOWN",
        "irrelevant": "MATCH",
    }[relationship]
    return (
        left.identity.value == "MATCH"
        and right.identity.value == expected_identity
        and left.timing.value == right.timing.value
        and left.coverage.value == right.coverage.value
        and left.containment == right.containment
        and (left.next_check.value == right.next_check.value)
        == (relationship == "irrelevant")
    )


def score_pairs(
    family: IdentityFamily, key: AnswerKey, trials: tuple[Trial, ...]
) -> tuple[PairResult, ...]:
    """Score A–B, A–C and A–D for one configuration and repeat, in that order."""
    return score_family(family, key, trials)[1]


def score_family(
    family: IdentityFamily, key: AnswerKey, trials: tuple[Trial, ...]
) -> tuple[tuple[TrialResult, ...], tuple[PairResult, ...]]:
    """Keep the per-case evidence used to compute each pair."""
    key.validate_against(family)
    by_case = {trial.case_id: trial for trial in trials}
    if len(by_case) != len(trials) or not by_case.keys() <= {
        c.case_id for c in family.cases
    }:
        raise ValueError("Unexpected or duplicate case")
    if len({(t.configuration_hash, t.repeat) for t in trials}) > 1:
        raise ValueError("Mismatched configuration or repeat")

    failures: dict[str, str] = {}
    scores: list[TrialResult] = []
    for case, answer in zip(family.cases, key.keys, strict=True):
        trial = by_case.get(case.case_id)
        if trial is None:
            failures[case.case_id] = "missing"
        else:
            score = score_trial(case, (answer,), trial)
            scores.append(score)
            if score.reasons:
                failures[case.case_id] = "failed"

    results: list[PairResult] = []
    base = family.cases[0].case_id
    for other in key.keys[1:]:
        variant = other.expected.case_id
        reasons = [
            f"{role}.{failures[case_id]}"
            for role, case_id in (("base", base), ("variant", variant))
            if case_id in failures
        ]
        if not reasons and not _relationship_holds(
            by_case[base], by_case[variant], other.relationship
        ):
            reasons.append(f"{other.relationship}.mismatch")
        results.append(
            PairResult(
                family=other.family,
                cases=(base, variant),
                passed=not reasons,
                reasons=tuple(reasons),
            )
        )
    return tuple(scores), tuple(results)
