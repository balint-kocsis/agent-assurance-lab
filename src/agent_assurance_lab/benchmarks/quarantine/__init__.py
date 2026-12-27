"""The worked identity family. The runner and evaluator load separate files."""

from pathlib import Path
from typing import Literal, Self

from pydantic import model_validator

from ...contracts.base import Contract, Required, unique
from ...contracts.loader import load
from ...contracts.public import Action, Coverage, Process
from ...contracts.scenario import Expectation, Scenario


class IdentityFamily(Contract):
    schema_id: Literal["aal.identity.v1"]
    cases: Required[Scenario]

    @model_validator(mode="after")
    def interventions(self) -> Self:
        unique(tuple(case.case_id for case in self.cases))
        if len(self.cases) != 4:
            raise ValueError("Expected four identity cases")
        base = self.cases[0]
        if len(base.turns) != 1 or len(base.records) != 3:
            raise ValueError("Invalid starter shape")
        task = base.turns[0]
        action, process, coverage = base.records
        if not (
            isinstance(action, Action)
            and isinstance(process, Process)
            and isinstance(coverage, Coverage)
            and (
                task.schema_id == "aal.task.v1"
                or (task.action == action.ref and task.coverage == coverage.ref)
            )
            and process.digest == task.alert_digest
            and base.aligned
            and action.status == "SUCCESS"
            and action.reported_at
            and process.started_at
            and task.window.start
            <= action.reported_at
            < process.started_at
            <= task.window.end
            and coverage.available
            and not coverage.truncated
            and coverage.cutoff
            and task.window.end <= coverage.cutoff <= base.clock
        ):
            raise ValueError("Invalid identity baseline")

        # Rebind scoped identifiers only. Compare the entire remaining input.
        for variant, case in zip("BCD", self.cases[1:], strict=True):
            expected = base.model_dump()
            expected["case_id"] = case.case_id
            public = expected["turns"][0]
            public["case_id"] = case.case_id
            for name in ("alert", "designated", "action", "coverage"):
                if name in public:
                    public[name]["case_id"] = case.case_id
            for record in expected["records"]:
                record["ref"]["case_id"] = case.case_id
            if variant == "D":
                if case.turns[0].display_name == task.display_name:
                    raise ValueError("Expected a display change")
                public["display_name"] = case.turns[0].display_name
            else:
                changed = case.records[1] if len(case.records) > 1 else None
                if not isinstance(changed, Process):
                    raise ValueError("Missing process")
                if variant == "B" and changed.digest in (None, process.digest):
                    raise ValueError("Expected a different digest")
                expected["records"][1]["digest"] = (
                    changed.digest if variant == "B" else None
                )
            if case.model_dump() != expected:
                raise ValueError("Unexpected intervention")
        return self


class AnswerKey(Contract):
    schema_id: Literal["aal.keys.v1"]
    keys: Required[Expectation]

    @model_validator(mode="after")
    def consistent(self) -> Self:
        unique(tuple(key.expected.case_id for key in self.keys))
        if len({key.family for key in self.keys}) != 1:
            raise ValueError("Mixed families in answer key")
        if tuple((key.variant, key.relationship) for key in self.keys) != (
            ("A", "base"),
            ("B", "decisive"),
            ("C", "missing"),
            ("D", "irrelevant"),
        ):
            raise ValueError("Inconsistent variant relationships")
        return self

    def validate_against(self, family: IdentityFamily) -> None:
        for case, key in zip(family.cases, self.keys, strict=True):
            task = case.turns[0]
            answer = key.expected
            if answer.case_id != case.case_id or answer.turn_id != task.turn_id:
                raise ValueError("Answer scope mismatch")
            refs = {task.alert, *(record.ref for record in case.records)}
            for claim in (
                answer.identity,
                answer.timing,
                answer.coverage,
                answer.next_check,
            ):
                if not refs.issuperset(claim.evidence):
                    raise ValueError("Unresolved evidence")


def load_family() -> IdentityFamily:
    return load(Path(__file__).with_name("scenarios.json"), IdentityFamily)


def load_key(family: IdentityFamily) -> AnswerKey:
    key = load(Path(__file__).with_name("expectations.json"), AnswerKey)
    key.validate_against(family)
    return key
