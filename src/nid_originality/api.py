"""The verification service.

    uvicorn --factory nid_originality.api:create_app
    uvicorn --factory nid_originality.api:create_review_app --port 8001

The second serves the evidence, without a login, so its port must stay on this computer.
Phones allow the camera only over HTTPS; phone.ps1 provides that.
"""

import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from python_multipart.exceptions import FormParserError
from python_multipart.multipart import File, FormParser, parse_options_header

from nid_originality import engine
from nid_originality.audit import AuditLog, audit_database, load_hmac_key, secrets_folder
from nid_originality.contract import ClientResponse, OperatorResponse
from nid_originality.job_queue import JobQueue, QueueFull
from nid_originality.private_logs import VerificationFailed, errors_withheld, withhold_private_text
from nid_originality.rate_limit import RateLimit, RateLimited, network

MAX_REQUEST_BYTES = 6 * 1024 * 1024
RETRY_AFTER_SECONDS = 5
WEB = Path(__file__).parent / "web"


async def read_body(request: Request) -> bytes:
    too_large = HTTPException(413, "REQUEST_TOO_LARGE")
    declared = request.headers.get("content-length", "")
    if declared.isdecimal() and int(declared) > MAX_REQUEST_BYTES:
        raise too_large
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_REQUEST_BYTES:
            raise too_large
        body += chunk
    return bytes(body)


def parse_photos(content_type: str, body: bytes) -> tuple[bytes, bytes]:
    """The front and back photo. Keeps them in memory, unlike Starlette's UploadFile."""
    photos: dict[str, bytes] = {}

    def keep(file: File) -> None:
        file.file_object.seek(0)
        photos[(file.field_name or b"").decode("latin-1")] = file.file_object.read()
        file.close()

    media_type, options = parse_options_header(content_type)
    try:
        parser = FormParser(
            media_type.decode("latin-1"),
            None,
            keep,
            boundary=options.get(b"boundary"),
            config={"MAX_MEMORY_FILE_SIZE": float("inf")},  # the default writes files over 1 MB to disk
        )
        parser.write(body)
        parser.finalize()
        return photos["front"], photos["back"]
    except (FormParserError, KeyError) as error:
        raise HTTPException(422, "FRONT_AND_BACK_REQUIRED") from error


def open_audit_log(secrets: Path | None, audit_db: Path | None) -> AuditLog:
    return AuditLog(audit_db or audit_database(), load_hmac_key(secrets or secrets_folder()))


def create_app(
    verify: Callable[[bytes, bytes], engine.Verification] = engine.verify,
    workers: int = 1,
    max_waiting: int = 8,
    secrets: Path | None = None,
    audit_db: Path | None = None,
    per_ip: int = 30,
    clock: Callable[[], float] = time.monotonic,
) -> FastAPI:
    withhold_private_text()
    audit = open_audit_log(secrets, audit_db)
    ip_limit = RateLimit(per_ip, clock)
    queue = JobQueue(workers, max_waiting)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        queue.close()

    def limit_rate(request: Request) -> None:
        try:
            ip_limit.count(network(request.client.host if request.client else ""))
        except RateLimited as error:
            raise HTTPException(429, "RATE_LIMITED", {"Retry-After": str(error.retry_after)}) from error

    def verify_and_record(front: bytes, back: bytes) -> OperatorResponse:
        with errors_withheld(engine.UnreadablePhoto):
            verification = verify(front, back)
            audit.write(verification)
            return verification.response

    # The schema would show anyone what the checks look for.
    app = FastAPI(title="NID card originality", openapi_url=None, lifespan=lifespan)

    @app.post("/v1/verifications", dependencies=[Depends(limit_rate)])
    async def create_verification(request: Request) -> ClientResponse:
        front, back = parse_photos(request.headers.get("content-type", ""), await read_body(request))
        try:
            return ClientResponse.from_operator(await queue.run(partial(verify_and_record, front, back)))
        except engine.UnreadablePhoto as error:
            raise HTTPException(422, "UNREADABLE_PHOTO") from error
        except VerificationFailed as error:
            raise HTTPException(500, "VERIFICATION_FAILED") from error
        except QueueFull as error:
            raise HTTPException(503, "QUEUE_FULL", {"Retry-After": str(RETRY_AFTER_SECONDS)}) from error

    app.mount("/", StaticFiles(directory=WEB, html=True))
    return app


def create_review_app(secrets: Path | None = None, audit_db: Path | None = None) -> FastAPI:
    """What only the people running the service may see. Never expose its port."""
    withhold_private_text()
    audit = open_audit_log(secrets, audit_db)
    app = FastAPI(title="NID card originality review", openapi_url=None)

    @app.get("/v1/operator/verifications/{verification_id}")
    def read_verification(verification_id: str) -> OperatorResponse:
        record = audit.find(verification_id)
        if record is None:
            raise HTTPException(404, "UNKNOWN_VERIFICATION")
        return record.response

    return app
