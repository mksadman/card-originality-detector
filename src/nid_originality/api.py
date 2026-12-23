"""The verification service.

    uvicorn --factory nid_originality.api:create_app

Phones allow the camera only over HTTPS; phone.ps1 provides that.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from python_multipart.exceptions import FormParserError
from python_multipart.multipart import File, FormParser, parse_options_header

from nid_originality import engine
from nid_originality.contract import ClientResponse, OperatorResponse
from nid_originality.job_queue import JobQueue, QueueFull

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


def create_app(
    verify: Callable[[bytes, bytes], OperatorResponse] = engine.verify, workers: int = 1, max_waiting: int = 8
) -> FastAPI:
    queue = JobQueue(workers, max_waiting)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        queue.close()

    # The built-in docs pages load scripts from a public CDN.
    app = FastAPI(title="NID card originality", docs_url=None, redoc_url=None, lifespan=lifespan)

    @app.post("/v1/verifications")
    async def create_verification(request: Request) -> ClientResponse:
        front, back = parse_photos(request.headers.get("content-type", ""), await read_body(request))
        try:
            return ClientResponse.from_operator(await queue.run(partial(verify, front, back)))
        except engine.UnreadablePhoto as error:
            raise HTTPException(422, "UNREADABLE_PHOTO") from error
        except QueueFull as error:
            raise HTTPException(503, "QUEUE_FULL", {"Retry-After": str(RETRY_AFTER_SECONDS)}) from error

    app.mount("/", StaticFiles(directory=WEB, html=True))
    return app
