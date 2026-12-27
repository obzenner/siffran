"""Strict Empirica v2 functional core.

Public behavior is implemented by ``evaluation`` and ``projection``. This package exports only
the host-neutral records and ports used at composition boundaries.

The interpreter floor is checked first, before any module that an older Python cannot load: every entry point reaches
this package (``adapters/__init__.py`` imports it first). Keep these lines free of syntax newer than Python 3.0.
"""
import sys

PYTHON_FLOOR = (3, 9)  # stock macOS /usr/bin/python3; the runtime imports the standard library only (ADR-0074)
if sys.version_info < PYTHON_FLOOR:
    raise SystemExit(
        "empirica needs Python %d.%d or newer, but %s is Python %d.%d: put a newer python3 first on PATH, "
        "then start a new session." % (PYTHON_FLOOR + (sys.executable or "python3",) + tuple(sys.version_info[:2])))

from .ports import ArtifactRepository, RunRepository  # noqa: E402 - after the interpreter floor
from .records import ABSENT, Absent, Artifact, Conflict, Corrupt, Present, Read, Revision, RunKey  # noqa: E402

__all__ = [
    "ABSENT", "Absent", "Artifact", "ArtifactRepository", "Conflict", "Corrupt",
    "Present", "Read", "Revision", "RunKey", "RunRepository",
]
