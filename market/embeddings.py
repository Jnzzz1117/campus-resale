"""Batch text vectors from the private llama.cpp embedding endpoint."""

import json
import math
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from http.client import HTTPException
from threading import BoundedSemaphore
from time import perf_counter
from urllib.request import ProxyHandler, Request, build_opener

from django.conf import settings
from django.core.cache import cache
from redis.exceptions import RedisError

from .observability import EMBEDDING_CACHE, EMBEDDING_DURATION, EMBEDDING_REQUESTS

BATCH_SIZE = 64
DIMENSION = 512
QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："
CACHE_ERRORS = (RedisError, OSError, ValueError)
COOLDOWN_KEY = "shiji:embed:down:v1"
EMBED_WORKERS = 4
HTTP_POOL = ThreadPoolExecutor(max_workers=EMBED_WORKERS, thread_name_prefix="embed-http")
HTTP_SLOTS = BoundedSemaphore(EMBED_WORKERS)


class EmbeddingUnavailable(Exception):
    """The model endpoint could not provide a valid vector."""


def normalized_vector(values):
    if not isinstance(values, list) or len(values) != DIMENSION:
        raise ValueError("Wrong embedding dimension")
    if any(type(value) not in (float, int) or not math.isfinite(value) for value in values):
        raise ValueError("Invalid embedding number")
    norm = math.hypot(*values)
    if not 0 < norm < math.inf:
        raise ValueError("Invalid embedding norm")
    return [value / norm for value in values]


def read_vectors(request, timeout, count):
    with build_opener(ProxyHandler({})).open(request, timeout=timeout) as response:
        data = json.loads(response.read(4_000_000))["data"]
    rows = sorted(data, key=lambda item: item["index"])
    if [row["index"] for row in rows] != list(range(count)):
        raise ValueError("Unexpected embedding indices")
    return [normalized_vector(row["embedding"]) for row in rows]


def request_batch(texts):
    url = settings.SELL_EMBED_ORIGIN.rstrip("/") + "/v1/embeddings"
    payload = {"model": settings.SELL_EMBED_MODEL, "input": texts}
    if not HTTP_SLOTS.acquire(blocking=False):
        raise EmbeddingUnavailable("Embedding requests are busy")
    try:
        request = Request(url, json.dumps(payload).encode(), {"Content-Type": "application/json"})
        timeout = settings.SELL_EMBED_TIMEOUT
        future = HTTP_POOL.submit(read_vectors, request, timeout, len(texts))
    except (ValueError, RuntimeError) as exc:
        HTTP_SLOTS.release()
        raise EmbeddingUnavailable(type(exc).__name__) from exc
    future.add_done_callback(lambda _: HTTP_SLOTS.release())
    try:
        # urllib's socket timeout does not cap DNS lookup or the whole response.
        vectors = future.result(timeout=timeout)
    except (HTTPException, OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
        future.cancel()
        EMBEDDING_REQUESTS.labels("error").inc()
        raise EmbeddingUnavailable(type(exc).__name__) from exc
    EMBEDDING_REQUESTS.labels("ok").inc()
    return vectors


def cache_key(text):
    fingerprint = sha256(f"{settings.SELL_EMBED_MODEL}\n{text}".encode()).hexdigest()
    return f"shiji:embed:v1:{fingerprint}"


def embed_texts(texts):
    started = perf_counter()
    try:
        if not texts:
            return []
        key_by_text = {text: cache_key(text) for text in texts}
        ttl = settings.SELL_EMBED_CACHE_TTL
        cooldown = settings.SELL_EMBED_COOLDOWN
        cache_status = None if ttl else "bypass"
        keys = list(key_by_text.values()) if ttl else []
        if cooldown:
            keys.append(COOLDOWN_KEY)
        cached = {}
        if keys:
            try:
                cached = cache.get_many(keys)
            except CACHE_ERRORS:
                cache_status = "unavailable"
        vectors = {}
        for text, key in key_by_text.items():
            if key in cached:
                try:
                    vectors[text] = normalized_vector(json.loads(cached[key]))
                except (ValueError, TypeError, OverflowError):
                    continue
        for text in texts:
            EMBEDDING_CACHE.labels(cache_status or ("hit" if text in vectors else "miss")).inc()
        missing = [text for text in key_by_text if text not in vectors]
        if missing and cached.get(COOLDOWN_KEY):
            raise EmbeddingUnavailable("Embedding service is cooling down")
        for offset in range(0, len(missing), BATCH_SIZE):
            batch = missing[offset : offset + BATCH_SIZE]
            try:
                fresh = dict(zip(batch, request_batch(batch), strict=True))
            except EmbeddingUnavailable:
                if cooldown and cache_status != "unavailable":
                    try:
                        cache.set(COOLDOWN_KEY, True, timeout=cooldown)
                    except CACHE_ERRORS:
                        pass
                raise
            vectors.update(fresh)
            if cache_status != "unavailable":
                try:
                    if cooldown:
                        cache.delete(COOLDOWN_KEY)
                    if ttl:
                        cache.set_many(
                            {key_by_text[t]: json.dumps(v, separators=(",", ":")) for t, v in fresh.items()},
                            timeout=ttl,
                        )
                except CACHE_ERRORS:
                    # Redis is an optimization. A valid model result is still usable.
                    pass
        return [vectors[text] for text in texts]
    finally:
        EMBEDDING_DURATION.observe(perf_counter() - started)
