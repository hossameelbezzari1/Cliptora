from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar


_current_run = ContextVar(
    "cliptora_current_workflow_run",
    default=None,
)


@contextmanager
def execution_identity(run_id: int):

    token = _current_run.set(int(run_id))

    try:
        yield

    finally:
        _current_run.reset(token)


def current_run_id():

    return _current_run.get()