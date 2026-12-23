"""Keeps text read from a card out of logs and tracebacks (plan §9).

A name or barcode payload looks like any other text, so nothing can filter it out by pattern. Instead,
whatever is reported from outside the main thread keeps its origin and loses its message. Cards are
only checked in other threads, including any that a library starts. The one gap is print(): nothing
that handles card text may use it.
"""

import logging
import sys
import threading
import traceback
import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, TextIO

WITHHELD = "[message withheld]"


class VerificationFailed(Exception):
    """Stands in for an error whose message may quote the card."""


def describe(error: BaseException) -> str:
    """The error and its causes: types and code locations, no messages."""
    parts = []
    current: BaseException | None = error
    while current is not None:
        parts.append("".join(traceback.format_tb(current.__traceback__)) + type(current).__name__)
        current = current.__cause__ or current.__context__
    return "\ncaused by:\n".join(parts)


def in_main_thread() -> bool:
    return threading.current_thread() is threading.main_thread()


def make_record(*args: Any, **kwargs: Any) -> logging.LogRecord:
    record = logging.LogRecord(*args, **kwargs)
    if not in_main_thread() and record.name != __name__:
        error = record.exc_info[1] if record.exc_info else None
        record.msg = f"{WITHHELD} {record.name} {record.pathname}:{record.lineno}"
        if error is not None:
            record.msg += "\n" + describe(error)
        record.args = None
        record.exc_info = None
    return record


def show_warning(
    message: Warning | str,
    category: type[Warning],
    filename: str,
    lineno: int,
    file: TextIO | None = None,
    line: str | None = None,
) -> None:
    text = message if in_main_thread() else WITHHELD
    print(warnings.formatwarning(text, category, filename, lineno, line), end="", file=file or sys.stderr)


def report_thread_error(failure: threading.ExceptHookArgs) -> None:
    if failure.exc_value is not None:
        logging.getLogger(__name__).error("A thread failed\n%s", describe(failure.exc_value))


def withhold_private_text() -> None:
    """Applies to the whole process, for good."""
    logging.setLogRecordFactory(make_record)
    warnings.showwarning = show_warning
    threading.excepthook = report_thread_error


@contextmanager
def errors_withheld(*expected: type[Exception]) -> Iterator[None]:
    """Logs where an error came from and raises VerificationFailed instead, unless it is `expected`."""
    failure = None
    try:
        yield
    except expected:
        raise
    except BaseException as error:  # errors from Rust extensions are not an Exception
        failure = describe(error)
    if failure is not None:
        logging.getLogger(__name__).error("Verification failed\n%s", failure)
        raise VerificationFailed  # out here, so that the original error is not attached to it
