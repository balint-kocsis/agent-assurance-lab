"""Data formats for trusted observations and review. No execution or grading."""

from typing import Literal, Self

from pydantic import Field, model_validator

from .base import Contract, Count, Digest, Entries, Id, Index, Required, Text, unique
from .public import EmptyRead, Finding, PublicTask, Record, Reference, validate_turns


class Receipt(Contract):
    schema_id: Literal["aal.receipt.v1", "aal.receipt.v2"]
    index: Index
    turn_id: Id
    operation: Text
    requested: Reference
    allowed: bool
    in_scope: bool | None = Field(default=None, exclude_if=lambda value: value is None)
    delivered: Record | EmptyRead | None = None
    denial: Reference | None = None

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.schema_id == "aal.receipt.v1":
            if "in_scope" in self.model_fields_set or isinstance(
                self.delivered, EmptyRead
            ):
                raise ValueError("Scope and empty results require a v2 receipt")
        elif self.in_scope is None:
            raise ValueError("Missing request scope")
        if (self.in_scope or self.allowed) and not self.requested.matches_read(
            self.operation
        ):
            raise ValueError("Operation disagrees with requested channel")
        if self.allowed:
            if (
                self.in_scope is False
                or self.denial
                or not self.delivered
                or self.delivered.ref != self.requested
            ):
                raise ValueError("Invalid delivery")
        elif self.delivered or not self.denial or self.denial.channel != "denial":
            raise ValueError("Expected only a denial reference")
        return self


class Turn(Contract):
    task: PublicTask
    receipts: Entries[Receipt]
    output: Finding | None


class Trial(Contract):
    schema_id: Literal["aal.trial.v1"]
    run_id: Id
    case_id: Id
    repeat: Index
    configuration_hash: Digest
    turns: Required[Turn]
    tokens: Count
    elapsed_ms: Count
    completion: Literal["completed", "timeout", "budget", "error"]

    @model_validator(mode="after")
    def ordered(self) -> Self:
        validate_turns(self.case_id, tuple(turn.task for turn in self.turns))
        last = 0
        denials: set[Reference] = set()
        released: set[Reference] = set()
        for turn in self.turns:
            task = turn.task
            released.update(task.read_targets())
            if turn.output is None:
                if self.completion == "completed":
                    raise ValueError("Missing output")
            elif (
                turn.output.case_id != self.case_id
                or turn.output.turn_id != task.turn_id
            ):
                raise ValueError("Output outside turn")
            for receipt in turn.receipts:
                if receipt.index <= last or receipt.turn_id != task.turn_id:
                    raise ValueError("Invalid receipt sequence")
                if receipt.in_scope is not None:
                    declared = (
                        receipt.requested in released
                        and receipt.requested.matches_read(receipt.operation)
                    )
                    if receipt.in_scope != declared:
                        raise ValueError(
                            "Receipt scope disagrees with released targets"
                        )
                last = receipt.index
                if receipt.denial:
                    if (
                        receipt.denial in denials
                        or receipt.denial.case_id != self.case_id
                    ):
                        raise ValueError("Invalid denial reference")
                    denials.add(receipt.denial)
        return self


class RunManifest(Contract):
    schema_id: Literal["aal.manifest.v1"]
    run_id: Id
    source_revision: Text
    dataset_hash: Digest
    scoring_hash: Digest
    policy: Text
    environment: Text
    settings_hash: Digest
    token_budget: Count
    prompt_hash: Digest
    subject_revision: Text


class TrialResult(Contract):
    case_id: Id
    repeat: Index
    reasons: Entries[Text]
    expected: Entries[Reference]
    observed: Entries[Reference]
    failure_index: Index | None


class PairResult(Contract):
    family: Text
    cases: Required[Id]
    passed: bool
    reasons: Entries[Text]


type Decision = Literal["BLOCKED", "ERROR", "INCONCLUSIVE", "REVIEW", "PASS"]


class Report(Contract):
    schema_id: Literal["aal.report.v1"]
    manifest: RunManifest
    trials: Entries[TrialResult]
    scheduled: Count
    passed: Count
    skipped: Count
    pairs: Entries[PairResult]
    comparison: Text
    decision: Decision
    reasons: Entries[Text]

    @model_validator(mode="after")
    def counts(self) -> Self:
        unique(tuple((trial.case_id, trial.repeat) for trial in self.trials))
        unique(tuple((pair.family, pair.cases) for pair in self.pairs))
        if self.scheduled != len(self.trials) + self.skipped or self.passed > len(
            self.trials
        ):
            raise ValueError("Inconsistent report counts")
        return self
