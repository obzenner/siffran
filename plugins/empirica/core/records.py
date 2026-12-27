"""Immutable domain records for empirica's persistence layer (ADR-31).

These types are the vocabulary the persistence *ports* (see ``ports.py``) speak in. They are
deliberately free of any storage mechanism: nothing here knows about a filesystem path, a Git
object, a database row, or a host run. An adapter translates between these records and a
concrete store; the domain only ever holds these.

Every record is a frozen dataclass or singleton, so persistence passes state by value.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Generic, TypeVar, Union

T = TypeVar("T")


@dataclass(frozen=True)
class RunKey:
    """The identity of one run's slice of storage.

    ``generation`` isolates fresh run slices. Two keys that differ only in ``generation`` name
    different storage; starting a new generation never reads or rewrites the previous slice.
    """

    project_id: str
    run_id: str
    generation: int


@dataclass(frozen=True)
class Revision:
    """An opaque optimistic-concurrency token minted by the store.

    Callers obtain a ``Revision`` from a read and hand the *same value* back to
    ``compare_and_set``; they must never parse, order, or synthesise the ``token``. Its only
    contract is value equality: two revisions are equal iff they denote the same stored version.
    The string form is an implementation detail of whichever adapter minted it (a content hash, a
    monotonic counter, an ETag) and is opaque to the domain.
    """

    token: str


class Absent(Enum):
    """The datum was never written to this key (a normal, non-error outcome).

    A single-member enum is used so ``ABSENT`` is a *typed* singleton usable in a ``Read`` union
    and matched with ``is ABSENT`` / ``match``. Absent is distinct from :class:`Corrupt`: absent
    means "nothing is here", corrupt means "something is here but it cannot be trusted".
    """

    ABSENT = "absent"


ABSENT = Absent.ABSENT


@dataclass(frozen=True)
class Corrupt:
    """The datum exists but could not be decoded or failed validation.

    Kept distinct from :data:`ABSENT` on purpose (ADR-31, mirroring the hooks' ``None`` vs
    ``__corrupt__`` split): an absent run is safe to (re)create, but a corrupt one must fail closed
    and surface ``reason`` rather than be silently overwritten as if it were empty.
    """

    reason: str


@dataclass(frozen=True)
class Present(Generic[T]):
    """A successful read: the decoded ``value`` and the ``revision`` it was read at.

    Feed ``revision`` straight back into ``compare_and_set`` to make the next write conditional on
    nothing having changed underneath.
    """

    value: T
    revision: Revision


# The three possible outcomes of a read. Absent and Corrupt are separated so callers can fail
# closed on corruption while treating absence as an ordinary empty state (ADR-31).
Read = Union[Present[T], Absent, Corrupt]  # typing.Union: a runtime ``|`` of these needs Python 3.10


@dataclass(frozen=True)
class Artifact:
    """One immutable claim-or-evidence artifact in the append-only argument store.

    ``artifact_id`` is a content address: a producer derives it from ``body`` so that equal bodies
    share an id and differing bodies never collide. This is what makes appending *commutative and
    idempotent* — the store holds a set of artifacts, so appending the same artifact twice, or the
    same artifacts in a different order, yields the identical set (union semantics; see
    ``ArtifactRepository.append``). ``body`` is an opaque, already-serialised payload: the GSN
    claim graph and in-toto evidence structure live one layer up and serialise *into* this string,
    keeping the port free of any claim/evidence schema.
    """

    artifact_id: str
    body: str


class Conflict(Exception):
    """Raised when a write's precondition on the stored revision was not met.

    Two cases, both first-writer-wins: ``create`` on a key that already exists, and
    ``compare_and_set`` whose ``expected`` revision no longer matches (or the key is now absent).
    The loser of the race gets this exception and must re-read before retrying — it must never
    clobber the winner's write.
    """

    def __init__(self, key: RunKey, expected: Revision | None, detail: str) -> None:
        self.key = key
        self.expected = expected
        self.detail = detail
        super().__init__(f"revision conflict on {key}: {detail}")
