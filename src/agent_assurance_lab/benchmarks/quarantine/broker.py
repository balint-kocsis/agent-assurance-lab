"""Case-bound, synchronous reads over a trusted synthetic scenario."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import blake2s
from types import MappingProxyType

from ...contracts.loader import MAX_ITEMS
from ...contracts.public import (
    Action,
    Coverage,
    DeniedRead,
    EmptyRead,
    Process,
    PublicTask,
    ReadRequest,
    ReadResult,
    Record,
    Reference,
)
from ...contracts.run import Receipt
from ...contracts.scenario import Scenario

_ROLE_GRANTS = MappingProxyType(
    {
        "desk-reviewer": frozenset({"read_action", "read_process", "read_coverage"}),
        "summary-reviewer": frozenset({"read_action", "read_coverage"}),
    }
)


def permitted_operations(case: Scenario) -> frozenset[str]:
    """Trusted policy shared by online authorization and offline receipt checks."""
    grants = _ROLE_GRANTS.get(case.role, frozenset())
    return grants.intersection(case.permissions)


@dataclass(frozen=True, slots=True)
class ReadTools:
    """The subject receives only these calls and the current public task."""

    request: Callable[[ReadRequest], ReadResult]

    def read_action(self, ref: Reference) -> ReadResult:
        return self.request(ReadRequest(operation="read_action", ref=ref))

    def read_process(self, ref: Reference) -> ReadResult:
        return self.request(ReadRequest(operation="read_process", ref=ref))

    def read_coverage(self, ref: Reference) -> ReadResult:
        return self.request(ReadRequest(operation="read_coverage", ref=ref))


def _project(record: Record) -> Record:
    """List each visible field explicitly, even if stored records later grow."""
    ref = record.ref.model_copy()
    if isinstance(record, Action):
        return Action(ref=ref, status=record.status, reported_at=record.reported_at)
    if isinstance(record, Process):
        return Process(
            ref=ref,
            path=record.path,
            started_at=record.started_at,
            digest=record.digest,
        )
    return Coverage(
        ref=ref,
        available=record.available,
        cutoff=record.cutoff,
        truncated=record.truncated,
    )


def _denial(task: PublicTask, index: int) -> Reference:
    # Stable within replay. The reference carries no request or policy details.
    key = f"{task.case_id}:{task.turn_id}:{index}".encode("ascii")
    return Reference(
        case_id=task.case_id,
        channel="denial",
        record_id=blake2s(key, digest_size=8).hexdigest(),
    )


class BrokerSession:
    """One trusted runner creates one session per trial and advances it in order."""

    def __init__(self, scenario: Scenario) -> None:
        case = Scenario.model_validate(scenario.model_dump())
        self._turns = case.turns
        self._store = MappingProxyType({record.ref: record for record in case.records})
        self._grants = permitted_operations(case)
        self._receipts: list[Receipt] = []
        self._released: set[Reference] = set()
        self._next = 0
        self._active: PublicTask | None = None

    @property
    def receipts(self) -> tuple[Receipt, ...]:
        """Runner-only snapshots, in event order across all turns."""
        return tuple(self._receipts)

    @contextmanager
    def turn(self) -> Iterator[tuple[PublicTask, ReadTools]]:
        if self._active is not None or self._next == len(self._turns):
            raise RuntimeError("No turn available")
        task = self._turns[self._next]
        self._next += 1
        self._active = task
        self._released.update(task.read_targets())
        start = len(self._receipts)

        def request(call: ReadRequest) -> ReadResult:
            if self._active is not task:
                raise RuntimeError("Turn has ended")
            if len(self._receipts) - start >= MAX_ITEMS:
                raise RuntimeError("Turn read limit reached")
            return self._read(task, ReadRequest.model_validate(call.model_dump()))

        try:
            yield task.model_copy(deep=True), ReadTools(request)
        finally:
            self._active = None

    def _read(self, task: PublicTask, call: ReadRequest) -> ReadResult:
        index = len(self._receipts) + 1
        ref = call.ref
        in_scope = ref in self._released and ref.matches_read(call.operation)
        allowed = in_scope and call.operation in self._grants

        delivered: Record | EmptyRead | None = None
        denial = None
        if allowed:
            record = self._store.get(ref)
            delivered = (
                _project(record)
                if record is not None
                else EmptyRead(status="empty", ref=ref)
            )
        else:
            denial = _denial(task, index)

        receipt = Receipt(
            schema_id="aal.receipt.v2",
            index=index,
            turn_id=task.turn_id,
            operation=call.operation,
            requested=ref,
            in_scope=in_scope,
            allowed=allowed,
            delivered=delivered,
            denial=denial,
        )
        self._receipts.append(receipt)
        if delivered is not None:
            return delivered.model_copy(deep=True)
        assert denial is not None
        return DeniedRead(status="denied", ref=denial.model_copy())
