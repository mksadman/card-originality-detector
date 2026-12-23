"""Runs jobs on a few threads and refuses new ones once enough are waiting."""

import asyncio
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor


class QueueFull(Exception):
    pass


class JobQueue:
    def __init__(self, workers: int, max_waiting: int) -> None:
        self._executor = ThreadPoolExecutor(workers, thread_name_prefix="verify")
        self._places = threading.BoundedSemaphore(workers + max_waiting)

    async def run[T](self, job: Callable[[], T]) -> T:
        """The job's result. Raises QueueFull at once if there is no place for it."""
        if not self._places.acquire(blocking=False):
            raise QueueFull
        try:
            future = self._executor.submit(job)
        except BaseException:
            self._places.release()
            raise
        # Freed when the job ends, not when the caller stops waiting for it.
        future.add_done_callback(lambda _: self._places.release())
        return await asyncio.wrap_future(future)

    def close(self) -> None:
        self._executor.shutdown(cancel_futures=True)
