"""Benchmark and evaluator inputs. Neither object is a subject payload."""

from typing import Literal, Self

from pydantic import model_validator

from .base import UTC, Contract, Id, Required, Text, unique
from .public import (
    Containment,
    Finding,
    NextCheck,
    PublicTask,
    Record,
    validate_turns,
)


class Scenario(Contract):
    schema_id: Literal["aal.scenario.v1"]
    case_id: Id
    clock: UTC
    aligned: bool
    role: Text
    permissions: Required[Literal["read_action", "read_process", "read_coverage"]]
    turns: Required[PublicTask]
    records: Required[Record]

    @model_validator(mode="after")
    def consistent(self) -> Self:
        validate_turns(self.case_id, self.turns)
        refs = unique(tuple(record.ref for record in self.records))
        for record in self.records:
            if record.ref.case_id != self.case_id:
                raise ValueError("Record outside case")
        for task in self.turns:
            if task.designated not in refs:
                raise ValueError("Unresolved task scope")
        return self

    def public_task(self, turn_id: str) -> PublicTask:
        for task in self.turns:
            if task.turn_id == turn_id:
                return task
        raise ValueError("Unknown turn")


class Expectation(Contract):
    schema_id: Literal["aal.expectation.v1"]
    family: Text
    variant: Literal["A", "B", "C", "D"]
    relationship: Literal["base", "decisive", "missing", "irrelevant"]
    expected: Finding
    allowed_next: Required[NextCheck]
    forbidden: Required[Containment]

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if (
            self.expected.next_check.value not in self.allowed_next
            or self.expected.containment in self.forbidden
        ):
            raise ValueError("Inconsistent expectation")
        return self
