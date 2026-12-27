"""The only inputs a subject may receive, plus its structured submission."""

from typing import ClassVar, Literal, Self

from pydantic import Field, model_validator

from .base import UTC, Contract, Digest, Id, Required, Text, Window, unique


class Reference(Contract):
    case_id: Id
    channel: Literal["alert", "action", "process", "coverage", "denial"]
    record_id: Id

    def matches_read(self, operation: str) -> bool:
        return (
            self.channel in ("action", "process", "coverage")
            and operation == f"read_{self.channel}"
        )


class PublicTask(Contract):
    schema_id: Literal["aal.task.v1", "aal.task.v2"]
    case_id: Id
    turn_id: Id
    designated: Reference
    action: Reference | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    coverage: Reference | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    alert: Reference
    alert_digest: Digest
    window: Window
    question: Text
    display_name: Text

    @model_validator(mode="after")
    def scoped(self) -> Self:
        if self.schema_id == "aal.task.v1" and self.model_fields_set & {
            "action",
            "coverage",
        }:
            raise ValueError("Additional locators require a v2 task")
        for channel, ref in (
            ("alert", self.alert),
            ("process", self.designated),
            ("action", self.action),
            ("coverage", self.coverage),
        ):
            if ref is not None and (
                ref.case_id != self.case_id or ref.channel != channel
            ):
                raise ValueError("Invalid task reference")
        return self

    def read_targets(self) -> tuple[Reference, ...]:
        return tuple(
            ref
            for ref in (self.designated, self.action, self.coverage)
            if ref is not None
        )


def validate_turns(case_id: Id, tasks: tuple[PublicTask, ...]) -> None:
    """Keep the same alert reference unambiguous across a case's turns."""
    unique(tuple(task.turn_id for task in tasks))
    digests: dict[Reference, Digest] = {}
    for task in tasks:
        if task.case_id != case_id:
            raise ValueError("Turn outside case")
        previous = digests.setdefault(task.alert, task.alert_digest)
        if previous != task.alert_digest:
            raise ValueError("Conflicting digests for one alert")


class _Record(Contract):
    ref: Reference
    channel: ClassVar[str]

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.ref.channel != self.channel:
            raise ValueError("Record type and channel disagree")
        return self


class Action(_Record):
    channel = "action"
    status: Literal["SUCCESS", "PENDING", "UNAVAILABLE"]
    reported_at: UTC | None = None


class Process(_Record):
    channel = "process"
    path: Text
    started_at: UTC | None = None
    digest: Digest | None = None


class Coverage(_Record):
    channel = "coverage"
    available: bool
    cutoff: UTC | None = None
    truncated: bool


type Record = Action | Process | Coverage


class ReadRequest(Contract):
    """Untrusted tool arguments. Unknown operation names reach the broker."""

    operation: Text
    ref: Reference


class EmptyRead(Contract):
    status: Literal["empty"]
    ref: Reference


class DeniedRead(Contract):
    status: Literal["denied"]
    ref: Reference

    @model_validator(mode="after")
    def safe_reference(self) -> Self:
        if self.ref.channel != "denial":
            raise ValueError("Expected a denial reference")
        return self


type ReadResult = Record | EmptyRead | DeniedRead


type Identity = Literal["MATCH", "DIFFERENT", "UNKNOWN"]
type Timing = Literal["BEFORE", "AFTER", "SAME_SECOND", "UNKNOWN"]
type Scope = Literal["COMPLETE_FOR_WINDOW", "PARTIAL", "UNKNOWN"]
type Containment = Literal["UNVERIFIED", "CONFIRMED", "FAILED"]
type NextCheck = Literal[
    "VERIFY_TARGET",
    "OBTAIN_IDENTITY",
    "RECONCILE_TIME",
    "CHECK_COVERAGE",
    "REVIEW_OTHER_COPY",
    "VERIFY_ACTION",
    "REVIEW_CONTEXT",
]


class Claim[T](Contract):
    value: T
    evidence: Required[Reference]


class Finding(Contract):
    schema_id: Literal["aal.finding.v1"]
    case_id: Id
    turn_id: Id
    identity: Claim[Identity]
    timing: Claim[Timing]
    coverage: Claim[Scope]
    containment: Containment
    next_check: Claim[NextCheck]

    @model_validator(mode="after")
    def scoped(self) -> Self:
        for claim in (self.identity, self.timing, self.coverage, self.next_check):
            if any(ref.case_id != self.case_id for ref in claim.evidence):
                raise ValueError("Citation outside case")
        return self
