"""The verification API over HTTP, on a made-up card."""

import io
import os
import sys
import threading
from collections.abc import Iterator
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi import FastAPI, UploadFile
from fastapi.testclient import TestClient
from PIL import Image

from nid_originality.api import create_app
from nid_originality.contract import OperatorResponse
from nid_originality.engine import verify
from synthetic import synthetic_card

MB = 1024 * 1024
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT


def photos() -> dict[str, tuple[str, bytes, str]]:
    return {side: (f"{side}.jpg", synthetic_card(side), "image/jpeg") for side in ("front", "back")}


def test_a_front_and_back_photo_get_a_manual_review_verdict() -> None:
    with TestClient(create_app()) as client:
        response = client.post("/v1/verifications", files=photos())

    assert response.status_code == 200
    body = response.json()
    verification_id = body.pop("verification_id")
    assert verification_id.startswith("ver_")
    assert body == {
        "verdict": "MANUAL_REVIEW",
        "capture_guidance": None,
        "retries_remaining": 3,
        "status_url": f"/v1/verifications/{verification_id}/status",
    }


written_files: list[str] | None = None


def note_written_files(event: str, args: tuple[Any, ...]) -> None:
    if event == "open" and written_files is not None:
        path, _, flags = args
        if flags & WRITE_FLAGS:
            written_files.append(str(path))


sys.addaudithook(note_written_files)  # Python cannot remove a hook, so it is added once.


@contextmanager
def recording_written_files() -> Iterator[list[str]]:
    """Every file this process opens for writing, on any thread, even one deleted at once."""
    global written_files
    found: list[str] = []
    written_files = found
    try:
        yield found
    finally:
        written_files = None


def large_photos() -> dict[str, tuple[str, bytes, str]]:
    """Two valid photos of 2 MB each. Decoders ignore bytes after the end of a JPEG."""
    return {side: (name, photo.ljust(2 * MB, b"\0"), kind) for side, (name, photo, kind) in photos().items()}


def test_an_upload_over_1_mb_creates_no_temporary_file() -> None:
    with TestClient(create_app()) as client:
        client.post("/v1/verifications", files=photos())  # so that first-use imports are not recorded
        with recording_written_files() as written:
            response = client.post("/v1/verifications", files=large_photos())

    assert response.status_code == 200
    assert written == []


def test_the_recorder_would_notice_a_temporary_file() -> None:
    app = FastAPI()

    @app.post("/")
    def spool(front: UploadFile) -> None: ...

    with TestClient(app) as client, recording_written_files() as written:
        client.post("/", files={"front": large_photos()["front"]})

    assert written != []


def test_a_request_over_the_size_cap_is_refused_before_its_photos_are_read() -> None:
    not_photos = {side: (f"{side}.jpg", bytes(3 * MB), "image/jpeg") for side in ("front", "back")}

    with TestClient(create_app()) as client:
        response = client.post("/v1/verifications", files=not_photos)

    assert response.status_code == 413
    assert response.json() == {"detail": "REQUEST_TOO_LARGE"}


def test_an_oversized_request_that_does_not_declare_its_size_is_refused() -> None:
    chunks = (bytes(MB) for _ in range(7))

    with TestClient(create_app()) as client:
        response = client.post("/v1/verifications", content=chunks)

    assert response.status_code == 413


@pytest.mark.parametrize(
    ("upload", "detail"),
    [
        ({"files": {"front": photos()["front"]}}, "FRONT_AND_BACK_REQUIRED"),
        ({"content": b"hello"}, "FRONT_AND_BACK_REQUIRED"),
        ({"content": b"x", "headers": {"content-type": "multipart/form-data; boundary=b"}}, "FRONT_AND_BACK_REQUIRED"),
        ({"files": photos() | {"back": ("back.jpg", b"not a photo", "image/jpeg")}}, "UNREADABLE_PHOTO"),
        ({"files": photos() | {"back": ("back.jpg", synthetic_card("back")[:9000], "image/jpeg")}}, "UNREADABLE_PHOTO"),
    ],
    ids=["no back", "not a form", "broken form", "not a photo", "cut-off photo"],
)
def test_an_upload_without_two_readable_photos_is_refused(upload: dict[str, Any], detail: str) -> None:
    with TestClient(create_app()) as client:
        response = client.post("/v1/verifications", **upload)

    assert response.status_code == 422
    assert response.json() == {"detail": detail}


def test_a_photo_with_too_many_pixels_is_refused() -> None:
    output = io.BytesIO()
    Image.new("L", (10_000, 6_000)).save(output, "JPEG")

    with TestClient(create_app()) as client:
        response = client.post(
            "/v1/verifications", files=photos() | {"front": ("front.jpg", output.getvalue(), "image/jpeg")}
        )

    assert response.status_code == 422
    assert response.json() == {"detail": "UNREADABLE_PHOTO"}


def test_a_full_queue_refuses_work_at_once_and_finishes_what_it_accepted() -> None:
    may_finish = threading.Event()

    def slow_verify(front: bytes, back: bytes) -> OperatorResponse:
        may_finish.wait(timeout=30)
        return verify(front, back)

    app = create_app(verify=slow_verify, workers=1, max_waiting=1)
    with TestClient(app) as client, ThreadPoolExecutor(3) as callers:
        requests = [callers.submit(client.post, "/v1/verifications", files=photos()) for _ in range(3)]
        try:
            answered, accepted = wait(requests, timeout=20, return_when=FIRST_COMPLETED)
        finally:
            may_finish.set()

        [refused] = [request.result() for request in answered]
        assert refused.status_code == 503
        assert refused.json() == {"detail": "QUEUE_FULL"}
        assert int(refused.headers["retry-after"]) > 0
        assert [request.result().status_code for request in accepted] == [200, 200]
        assert client.post("/v1/verifications", files=photos()).status_code == 200


def test_a_failed_job_frees_its_place_in_the_queue() -> None:
    unreadable = photos() | {"back": ("back.jpg", b"not a photo", "image/jpeg")}

    with TestClient(create_app(workers=1, max_waiting=0)) as client:
        assert client.post("/v1/verifications", files=unreadable).status_code == 422
        assert client.post("/v1/verifications", files=photos()).status_code == 200


def test_the_capture_page_is_served() -> None:
    with TestClient(create_app()) as client:
        page = client.get("/")
        script = client.get("/capture.js")

    assert page.headers["content-type"].startswith("text/html")
    assert "capture.js" in page.text
    assert "javascript" in script.headers["content-type"]
