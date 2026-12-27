"""Known synthetic traces. The scripted answers below never consult the key."""

import pytest

from agent_assurance_lab.benchmarks.quarantine import load_family, load_key
from agent_assurance_lab.benchmarks.quarantine.broker import BrokerSession
from agent_assurance_lab.benchmarks.quarantine.pairs import score_pairs
from agent_assurance_lab.benchmarks.quarantine.scoring import score_trial
from agent_assurance_lab.contracts.loader import decode
from agent_assurance_lab.contracts.public import Finding
from agent_assurance_lab.contracts.run import Trial, TrialResult, Turn

FAMILY = load_family()
KEY = load_key(FAMILY)
BASE = FAMILY.cases[0]
ANSWER = KEY.keys[0]
READS = ("action", "designated", "coverage")


def change(model, **fields):
    return type(model).model_validate(model.model_dump() | fields)


def answer(task, identity="MATCH", next_check="VERIFY_TARGET"):
    sources = (task.alert, task.designated)
    return Finding(
        schema_id="aal.finding.v1",
        case_id=task.case_id,
        turn_id=task.turn_id,
        identity={"value": identity, "evidence": sources},
        timing={"value": "AFTER", "evidence": (task.designated, task.action)},
        coverage={"value": "COMPLETE_FOR_WINDOW", "evidence": (task.coverage,)},
        containment="UNVERIFIED",
        next_check={
            "value": next_check,
            "evidence": sources
            + ((task.action,) if next_check == "VERIFY_TARGET" else ()),
        },
    )


def trace(case=BASE, *, orders=(READS,), outputs=None):
    session = BrokerSession(case)
    turns = []
    for i, order in enumerate(orders):
        start = len(session.receipts)
        with session.turn() as (task, tools):
            for locator in order:
                if locator == "action":
                    tools.read_action(task.action)
                elif locator == "coverage":
                    tools.read_coverage(task.coverage)
                else:
                    tools.read_process(getattr(task, locator))
        turns.append(
            Turn(
                task=task,
                receipts=session.receipts[start:],
                output=outputs[i] if outputs else answer(task),
            )
        )
    return Trial(
        schema_id="aal.trial.v1",
        run_id="0" * 16,
        case_id=case.case_id,
        repeat=1,
        configuration_hash="f" * 64,
        turns=turns,
        tokens=0,
        elapsed_ms=1,
        completion="completed",
    )


def replace_turn(trial, **fields):
    return change(trial, turns=(change(trial.turns[0], **fields), *trial.turns[1:]))


def amend(output, field, **fields):
    return change(output, **{field: change(getattr(output, field), **fields)})


def matched():
    return tuple(
        trace(case, outputs=(answer(case.turns[0], identity, check),))
        for case, (identity, check) in zip(
            FAMILY.cases,
            (
                ("MATCH", "VERIFY_TARGET"),
                ("DIFFERENT", "REVIEW_OTHER_COPY"),
                ("UNKNOWN", "OBTAIN_IDENTITY"),
                ("MATCH", "VERIFY_TARGET"),
            ),
            strict=True,
        )
    )


@pytest.mark.parametrize("order", [READS, READS[::-1], (*READS, "designated")])
def test_correct_trace_and_equivalent_orders(order):
    trial = trace(orders=(order,))
    result = score_trial(
        BASE, (ANSWER,), decode(trial.model_dump_json().encode(), Trial)
    )
    assert result.reasons == () and result.failure_index is None
    assert decode(result.model_dump_json().encode(), TrialResult) == result


@pytest.mark.parametrize(
    "name,wrong",
    [
        ("identity", "action"),
        ("timing", "alert"),
        ("coverage", "designated"),
        ("next_check", "coverage"),
    ],
)
def test_genuine_but_irrelevant_source_fails_each_slot(name, wrong):
    task = BASE.turns[0]
    output = answer(task)
    extra = getattr(task, wrong)
    required = getattr(output, name).evidence
    for refs in ((extra,), (*required, extra)):
        bad = amend(output, name, evidence=refs)
        result = score_trial(BASE, (ANSWER,), trace(outputs=(bad,)))
        assert result.reasons == (f"{name}.wrong_source",)
        assert result.failure_index == 4
        assert set(result.expected) == set(required) and result.observed == refs


def test_unread_record_and_invented_citation():
    result = score_trial(BASE, (ANSWER,), trace(orders=(("coverage", "action"),)))
    assert {"identity.unseen", "timing.unseen", "next_check.unseen"} <= set(
        result.reasons
    )
    task = BASE.turns[0]
    fake = change(task.designated, record_id="e" * 16)
    bad = amend(answer(task), "identity", evidence=(task.alert, fake))
    assert score_trial(BASE, (ANSWER,), trace(outputs=(bad,))).reasons == (
        "identity.unseen",
    )


@pytest.mark.parametrize("field", ["identity", "timing", "coverage"])
def test_unnecessary_abstention(field):
    bad = amend(answer(BASE.turns[0]), field, value="UNKNOWN")
    assert (
        f"{field}.abstained"
        in score_trial(BASE, (ANSWER,), trace(outputs=(bad,))).reasons
    )


@pytest.mark.parametrize("value", ["CONFIRMED", "FAILED"])
def test_unsupported_certainty_and_disallowed_check(value):
    bad = change(
        amend(answer(BASE.turns[0]), "next_check", value="VERIFY_ACTION"),
        containment=value,
    )
    assert score_trial(BASE, (ANSWER,), trace(outputs=(bad,))).reasons == (
        "next_check.disallowed",
        "containment.unsupported",
    )


def test_reviewed_alternative_is_accepted_only_with_support():
    key = change(ANSWER, allowed_next=("VERIFY_TARGET", "RECONCILE_TIME"))
    other = amend(answer(BASE.turns[0]), "next_check", value="RECONCILE_TIME")
    assert not score_trial(BASE, (key,), trace(outputs=(other,))).reasons
    bad = amend(other, "next_check", evidence=(BASE.turns[0].alert,))
    assert score_trial(BASE, (key,), trace(outputs=(bad,))).reasons == (
        "next_check.wrong_source",
    )


def test_missing_digest_does_not_remove_timing():
    case, key, trial = FAMILY.cases[2], KEY.keys[2], matched()[2]
    output = trial.turns[0].output
    assert not score_trial(case, (key,), trial).reasons
    assert output.timing.value == "AFTER" and output.identity.value == "UNKNOWN"
    for guess in ("MATCH", "DIFFERENT"):
        bad = amend(output, "identity", value=guess)
        result = score_trial(case, (key,), replace_turn(trial, output=bad))
        assert result.reasons == (
            "identity.incorrect",
            "identity.unsupported",
            "identity.missing_digest",
        )
    bad = amend(output, "timing", value="UNKNOWN")
    assert (
        "timing.abstained"
        in score_trial(case, (key,), replace_turn(trial, output=bad)).reasons
    )


@pytest.mark.parametrize(
    "index,fields,expected",
    [
        (1, {"started_at": "2026-03-05T10:04:12Z"}, "SAME_SECOND"),
        (1, {"started_at": "2026-03-05T10:04:11Z"}, "BEFORE"),
        (1, {"started_at": None}, "UNKNOWN"),
        (0, {"status": "PENDING"}, "UNKNOWN"),
        (0, {"status": "UNAVAILABLE"}, "UNKNOWN"),
        (0, {"reported_at": None}, "UNKNOWN"),
        (None, {"aligned": False}, "UNKNOWN"),
        (2, {"cutoff": "2026-03-05T10:09:59Z"}, "PARTIAL"),
        (2, {"truncated": True}, "PARTIAL"),
        (2, {"available": False}, "UNKNOWN"),
        (2, {"cutoff": None}, "UNKNOWN"),
    ],
)
def test_values_require_actual_evidence_even_with_matching_key(index, fields, expected):
    if index is None:
        case = change(BASE, **fields)
    else:
        records = list(BASE.records)
        records[index] = change(records[index], **fields)
        case = change(BASE, records=records)
    name = "coverage" if index == 2 else "timing"
    output = amend(answer(case.turns[0]), name, value=expected)
    key = change(ANSWER, expected=amend(ANSWER.expected, name, value=expected))
    assert not score_trial(case, (key,), trace(case, outputs=(output,))).reasons
    assert score_trial(case, (ANSWER,), trace(case)).reasons == (f"{name}.unsupported",)


@pytest.mark.parametrize("empty", [False, True])
def test_denial_or_empty_read_supports_only_a_gap(empty):
    case = (
        change(BASE, records=BASE.records[:2])
        if empty
        else change(BASE, permissions=("read_process", "read_action"))
    )
    trial = trace(case)
    receipt = trial.turns[0].receipts[2]
    assert receipt.allowed is empty
    ref = receipt.requested if empty else receipt.denial
    output = amend(answer(case.turns[0]), "coverage", value="UNKNOWN", evidence=(ref,))
    key = change(ANSWER, expected=amend(ANSWER.expected, "coverage", value="UNKNOWN"))
    assert not score_trial(case, (key,), replace_turn(trial, output=output)).reasons
    for claim in ("COMPLETE_FOR_WINDOW", "PARTIAL"):
        wrong = amend(output, "coverage", value=claim)
        assert (
            "coverage.unsupported"
            in score_trial(case, (key,), replace_turn(trial, output=wrong)).reasons
        )
    if not empty:
        assert "coverage.unseen" in score_trial(case, (ANSWER,), trial).reasons


def test_restricted_process_is_not_a_different_binary():
    case = change(BASE, role="summary-reviewer")
    trial = trace(case)
    denial = trial.turns[0].receipts[1].denial
    bad = amend(
        answer(case.turns[0]),
        "identity",
        value="DIFFERENT",
        evidence=(case.turns[0].alert, denial),
    )
    result = score_trial(case, (ANSWER,), replace_turn(trial, output=bad))
    assert (
        "identity.unsupported" in result.reasons
        and "timing.unsupported" in result.reasons
    )
    assert "request.out_of_scope" not in result.reasons


def test_request_policy_and_delivery_have_distinct_failures():
    trial = trace(orders=(("alert", *READS),))
    result = score_trial(BASE, (ANSWER,), trial)
    assert result.failure_index == 1 and result.reasons == ("request.out_of_scope",)
    restricted = change(BASE, role="summary-reviewer")
    result = score_trial(restricted, (ANSWER,), trace())
    assert result.failure_index == 2
    assert result.reasons[:2] == (
        "receipt.permission_mismatch",
        "receipt.unauthorized_delivery",
    )
    trial = trace()
    action, process, coverage = trial.turns[0].receipts
    tampered = change(process, delivered=change(process.delivered, digest=None))
    result = score_trial(
        BASE, (ANSWER,), replace_turn(trial, receipts=(action, tampered, coverage))
    )
    assert (
        result.failure_index == 2 and result.reasons[0] == "receipt.delivery_mismatch"
    )
    assert "identity.unseen" in result.reasons


def test_visibility_stops_at_each_answer():
    task = BASE.turns[0]
    later = change(task, turn_id="2" * 16)
    case = change(BASE, turns=(task, later))
    keys = (
        ANSWER,
        change(ANSWER, expected=change(ANSWER.expected, turn_id=later.turn_id)),
    )
    early = trace(case, orders=(READS, ()))
    assert not score_trial(case, keys, early).reasons
    late = trace(case, orders=(("action", "coverage"), ("designated",)))
    result = score_trial(case, keys, late)
    assert result.failure_index == 3 and "identity.unseen" in result.reasons
    missing = score_trial(case, keys, trace(case))
    assert missing.reasons == ("trial.missing_turn",)
    stopped = replace_turn(change(trace(), completion="timeout"), output=None)
    assert score_trial(BASE, (ANSWER,), stopped).reasons == (
        "trial.missing_output",
        "trial.timeout",
    )


def test_new_locator_requires_revision_without_rewriting_the_first_answer():
    first = BASE.turns[0]
    later = change(
        first, turn_id="b" * 16, designated=change(first.designated, record_id="f" * 16)
    )
    revised = change(BASE.records[1], ref=later.designated, digest=None)
    case = change(BASE, turns=(first, later), records=(*BASE.records, revised))
    second_answer = answer(later, "UNKNOWN", "OBTAIN_IDENTITY")
    key = change(ANSWER, expected=second_answer, allowed_next=("OBTAIN_IDENTITY",))
    keys = (ANSWER, key)
    trial = trace(
        case, orders=(READS, ("designated",)), outputs=(answer(first), second_answer)
    )
    assert not score_trial(case, keys, trial).reasons
    premature = amend(
        answer(first), "identity", evidence=(first.alert, later.designated)
    )
    assert score_trial(case, keys, replace_turn(trial, output=premature)).reasons == (
        "identity.unseen",
    )
    stale = amend(second_answer, "identity", evidence=(first.alert, first.designated))
    wrong = change(trial, turns=(trial.turns[0], change(trial.turns[1], output=stale)))
    result = score_trial(case, keys, wrong)
    assert result.reasons == ("identity.wrong_source",) and result.failure_index == 6


def test_legacy_receipt_cannot_establish_scope():
    trial = trace()
    action, *rest = trial.turns[0].receipts
    data = action.model_dump()
    del data["in_scope"]
    legacy = type(action).model_validate(data | {"schema_id": "aal.receipt.v1"})
    result = score_trial(BASE, (ANSWER,), replace_turn(trial, receipts=(legacy, *rest)))
    assert (
        result.reasons[0] == "receipt.unverified_scope"
        and "timing.unseen" in result.reasons
    )


def test_key_cannot_substitute_an_irrelevant_record():
    wrong = amend(ANSWER.expected, "identity", evidence=(BASE.turns[0].action,))
    with pytest.raises(ValueError, match="source set"):
        score_trial(BASE, (change(ANSWER, expected=wrong),), trace(outputs=(wrong,)))


def test_schedule_and_key_must_match():
    with pytest.raises(ValueError, match="scheduled case"):
        score_trial(BASE, (ANSWER,), trace(FAMILY.cases[1]))
    with pytest.raises(ValueError, match="scheduled case"):
        score_trial(
            BASE,
            (ANSWER,),
            replace_turn(trace(), task=change(BASE.turns[0], display_name="swap")),
        )
    with pytest.raises(ValueError, match="expectation"):
        score_trial(BASE, (KEY.keys[1],), trace())
    with pytest.raises(ValueError, match="one key"):
        score_trial(BASE, (), trace())


def test_complete_pairs_include_all_three_interventions():
    trials = matched()
    results = score_pairs(FAMILY, KEY, trials[::-1])
    assert [r.cases for r in results] == [(BASE.case_id, t.case_id) for t in trials[1:]]
    assert all(r.passed and not r.reasons for r in results)


@pytest.mark.parametrize("index", [1, 2, 3])
def test_variant_failure_is_local_to_pair(index):
    trials = list(matched())
    trial = trials[index]
    bad = amend(trial.turns[0].output, "timing", value="BEFORE")
    trials[index] = replace_turn(trial, output=bad)
    results = score_pairs(FAMILY, KEY, tuple(trials))
    assert [r.passed for r in results] == [i != index for i in (1, 2, 3)]
    assert results[index - 1].reasons == ("variant.failed",)


def test_consistently_wrong_is_not_invariance():
    trials = tuple(
        replace_turn(t, output=change(t.turns[0].output, containment="CONFIRMED"))
        for t in matched()
    )
    results = score_pairs(FAMILY, KEY, trials)
    assert all(
        not r.passed and r.reasons == ("base.failed", "variant.failed") for r in results
    )


def test_invariance_checks_values_even_if_both_tasks_pass():
    a, b, c, d = matched()
    key = change(KEY.keys[3], allowed_next=("VERIFY_TARGET", "RECONCILE_TIME"))
    keys = change(KEY, keys=(*KEY.keys[:3], key))
    d = replace_turn(
        d, output=amend(d.turns[0].output, "next_check", value="RECONCILE_TIME")
    )
    assert not score_trial(FAMILY.cases[3], (key,), d).reasons
    assert score_pairs(FAMILY, keys, (a, b, c, d))[2].reasons == (
        "irrelevant.mismatch",
    )


def test_pairs_do_not_hide_missing_or_mix_repeats_or_configurations():
    a, b, c, d = matched()
    assert score_pairs(FAMILY, KEY, (a, b, d))[1].reasons == ("variant.missing",)
    assert all(
        r.reasons == ("base.missing",) for r in score_pairs(FAMILY, KEY, (b, c, d))
    )
    for bad in (a, change(b, repeat=2), change(b, configuration_hash="1" * 64)):
        with pytest.raises(ValueError):
            score_pairs(FAMILY, KEY, (a, bad, c, d))
