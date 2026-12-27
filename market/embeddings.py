"""Batch text vectors from the private llama.cpp embedding endpoint."""

import json
import math
from hashlib import sha256
from http.client import HTTPException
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


def request_batch(texts):
    url = settings.SELL_EMBED_ORIGIN.rstrip("/") + "/v1/embeddings"
    payload = {"model": settings.SELL_EMBED_MODEL, "input": texts}
    try:
        request = Request(url, json.dumps(payload).encode(), {"Content-Type": "application/json"})
        with build_opener(ProxyHandler({})).open(request, timeout=settings.SELL_EMBED_TIMEOUT) as response:
            data = json.loads(response.read(4_000_000))["data"]
        rows = sorted(data, key=lambda item: item["index"])
        if [row["index"] for row in rows] != list(range(len(texts))):
            raise ValueError("Unexpected embedding indices")
        vectors = [normalized_vector(row["embedding"]) for row in rows]
    except (HTTPException, OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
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
        cache_status = None
        cached = {}
        if not settings.SELL_EMBED_CACHE_TTL:
            cache_status = "bypass"
        else:
            try:
                cached = cache.get_many(key_by_text.values())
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
        for offset in range(0, len(missing), BATCH_SIZE):
            batch = missing[offset : offset + BATCH_SIZE]
            fresh = dict(zip(batch, request_batch(batch), strict=True))
            vectors.update(fresh)
            if cache_status is None:
                try:
                    cache.set_many(
                        {key_by_text[t]: json.dumps(v, separators=(",", ":")) for t, v in fresh.items()},
                        timeout=settings.SELL_EMBED_CACHE_TTL,
                    )
                except CACHE_ERRORS:
                    # Redis is an optimization. A valid model result is still usable.
                    pass
        return [vectors[text] for text in texts]
    finally:
        EMBEDDING_DURATION.observe(perf_counter() - started)
