"""Serve generated draft progress to ASGI and WSGI clients."""

import asyncio
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from queue import Empty, Queue
from time import perf_counter

from django.core.handlers.asgi import ASGIRequest
from django.db import close_old_connections, connections
from django.http import StreamingHttpResponse

from .sell_agent import start_draft

HEARTBEAT_SECONDS = 15
PING = ": ping\n\n"
LOGGER = logging.getLogger(__name__)
POOL = ThreadPoolExecutor(thread_name_prefix="sell-draft")


def frame(event, data):
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n"


def produce(owner, payload, emit):
    started = perf_counter()
    ok = False
    close_old_connections()
    try:
        draft = start_draft(owner, *payload, on_event=emit)
        emit("draft", {"id": draft.pk, "engine": draft.engine, "next": f"/sell/{draft.pk}/"})
        ok = True
    except Exception as exc:
        LOGGER.warning("Draft stream failed: %s", type(exc).__name__)
        emit("error", {"code": "internal", "message": "草稿暂未保存，请稍后重试。"})
    finally:
        connections.close_all()
        emit("done", {"ok": ok, "total_ms": round((perf_counter() - started) * 1000)})


def sync_events(owner, payload):
    queue = Queue()
    job = POOL.submit(produce, owner, payload, lambda event, data: queue.put((event, data)))
    try:
        while True:
            try:
                event, data = queue.get(timeout=HEARTBEAT_SECONDS)
            except Empty:
                yield PING
                continue
            yield frame(event, data)
            if event == "done":
                return
    finally:
        job.cancel()


async def async_events(owner, payload):
    loop = asyncio.get_running_loop()
    queue = asyncio.Queue()

    def emit(event, data):
        if not loop.is_closed():
            try:
                loop.call_soon_threadsafe(queue.put_nowait, (event, data))
            except RuntimeError:
                # A disconnected client's event loop may close before the worker finishes.
                pass

    job = loop.run_in_executor(POOL, produce, owner, payload, emit)
    try:
        while True:
            try:
                event, data = await asyncio.wait_for(queue.get(), timeout=HEARTBEAT_SECONDS)
            except TimeoutError:
                yield PING
                continue
            yield frame(event, data)
            if event == "done":
                return
    finally:
        job.cancel()


def stream_draft(request, owner, payload):
    iterator = async_events if isinstance(request, ASGIRequest) else sync_events
    response = StreamingHttpResponse(
        iterator(owner, payload), content_type="text/event-stream; charset=utf-8"
    )
    response["Cache-Control"] = "no-cache, no-store, private"
    response["X-Accel-Buffering"] = "no"
    return response
