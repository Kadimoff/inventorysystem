"""Notification mail that never holds a request open.

Status changes (registration review, electronic application review) mirror
their in-app notice to the student's email. Sending inline made a bulk
approval wait on SMTP once per row: with a slow or failing server each send
can take up to ``EMAIL_TIMEOUT`` (20s), so a handful of rows outlasts the
reverse proxy's request timeout even though every decision had committed.

``after_commit(job)`` runs ``job`` once the surrounding transaction commits:

* network backends (SMTP and anything else) hand the job to one background
  thread per process, so the request returns as soon as the data is saved;
* in-memory and local backends (locmem in tests, console, dummy, file) run it
  inline: there is no network to wait for, and tests can read ``mail.outbox``
  straight away. ``NOTIFICATION_MAIL_ASYNC=False`` forces inline everywhere.

A job owns its own error handling (the callers log a warning naming the
record); the worker only guards against a job that raises anyway, so one bad
message never stops the queue.

Trade-off, on purpose: the queue lives in memory. A process restart drops mail
that has not been sent yet. Every decision is also written as an in-app
notification in the same transaction, so the student still sees it in the
portal; email is the mirror, not the record.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Callable

from django.conf import settings
from django.db import connections, transaction

logger = logging.getLogger(__name__)

INLINE_BACKENDS = (
    'django.core.mail.backends.locmem.EmailBackend',
    'django.core.mail.backends.console.EmailBackend',
    'django.core.mail.backends.dummy.EmailBackend',
    'django.core.mail.backends.filebased.EmailBackend',
)
QUEUE_LIMIT = 1000

_jobs: 'queue.Queue[Callable[[], None]]' = queue.Queue(maxsize=QUEUE_LIMIT)
_worker: threading.Thread | None = None
_worker_lock = threading.Lock()


def delivers_inline() -> bool:
    if not getattr(settings, 'NOTIFICATION_MAIL_ASYNC', True):
        return True
    return getattr(settings, 'EMAIL_BACKEND', '') in INLINE_BACKENDS


def after_commit(job: Callable[[], None]) -> None:
    """Run a mail job after the current transaction commits, off the request when SMTP is involved."""

    def dispatch():
        if delivers_inline():
            job()
        else:
            _enqueue(job)

    transaction.on_commit(dispatch)


def flush(timeout: float = 10.0) -> bool:
    """Wait until every queued job has run. Returns False if the timeout passed first."""
    deadline = time.monotonic() + timeout
    with _jobs.all_tasks_done:
        while _jobs.unfinished_tasks:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            _jobs.all_tasks_done.wait(remaining)
    return True


def _enqueue(job: Callable[[], None]) -> None:
    _ensure_worker()
    try:
        _jobs.put_nowait(job)
    except queue.Full:
        logger.warning('notification mail dropped: queue full (%s pending)', QUEUE_LIMIT)


def _ensure_worker() -> None:
    global _worker
    with _worker_lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_run, name='notification-mail', daemon=True)
            _worker.start()


def _run() -> None:
    while True:
        job = _jobs.get()
        try:
            job()
        except Exception:  # a job logs its own failures; this only keeps the worker alive
            logger.exception('notification mail job failed')
        finally:
            # a job that touched the database must not leave this thread holding a connection
            connections.close_all()
            _jobs.task_done()
