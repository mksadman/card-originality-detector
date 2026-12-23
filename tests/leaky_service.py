"""Run by test_audit.py: a service whose check leaks card text in every way a library might."""

import logging
import sys
import threading
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from nid_originality.api import create_app
from nid_originality.engine import Verification
from synthetic import photos

log = logging.getLogger("some.ocr.library")


class Panic(BaseException):
    """Like the errors of Rust extensions, which are not an Exception."""


def crash(text: str) -> None:
    raise ValueError(text)


def leaky_verify(front: bytes, back: bytes) -> Verification:
    log.warning("read %s", "PRIVATE-LOG")
    warnings.warn("PRIVATE-WARNING", stacklevel=1)
    with ThreadPoolExecutor(1) as pool:
        pool.submit(log.warning, "PRIVATE-POOL-LOG").result()
    thread = threading.Thread(target=crash, args=("PRIVATE-THREAD-ERROR",))
    thread.start()
    thread.join()
    raise Panic("PRIVATE-PANIC")


if __name__ == "__main__":
    secrets, audit_db = sys.argv[1:]
    app = create_app(verify=leaky_verify, secrets=Path(secrets), audit_db=Path(audit_db))
    with TestClient(app) as client:
        print(client.post("/v1/verifications", files=photos()).json())
