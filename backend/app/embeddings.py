"""Embedding provider interface for meaning-based knowledge search.

Providers: "openai_compatible" (any server implementing POST {base}/embeddings; the real path) and "test_double" (used only by automated tests to
exercise the plumbing: it is NOT semantic search; the app labels it as a test double wherever it is shown). With no provider configured, search is keyword-only.
The API key is read from the environment and never leaves the server.
"""
from __future__ import annotations

import hashlib
import math
import re

import httpx2 as httpx

from . import config

BATCH = 64


class EmbeddingError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def status() -> dict:
    p = config.EMBEDDING_PROVIDER
    if p == "openai_compatible":
        if not config.EMBEDDING_API_KEY:
            return {"provider": p, "configured": False, "model": config.EMBEDDING_MODEL, "message": "Embedding provider selected but PROPVERA_EMBEDDING_API_KEY is empty. Search uses keywords only."}
        return {"provider": p, "configured": True, "model": config.EMBEDDING_MODEL, "message": "Embedding provider configured. Live embedding call NOT tested in this build."}
    if p == "test_double":
        return {"provider": p, "configured": True, "model": "test-double", "message": "Test double active: vectors are NOT semantic."}
    return {"provider": "", "configured": False, "model": None, "message": "No embedding provider configured. Search matches keywords only."}


def enabled() -> bool:
    return status()["configured"]


_SYN = [{"heater", "furnace", "boiler", "heating"}, {"leak", "drip", "seepage"}, {"fridge", "refrigerator"}]  # test double only


def _double(text: str) -> list[float]:
    v = [0.0] * 64
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        for g in _SYN:
            if w in g:
                w = sorted(g)[0]
        v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 64] += 1.0
    return v


def embed(texts: list[str]) -> list[list[float]]:
    s = status()
    if not s["configured"]:
        raise EmbeddingError("not_configured", s["message"])
    if config.EMBEDDING_PROVIDER == "test_double":
        return [_double(t) for t in texts]
    out: list[list[float]] = []
    for i in range(0, len(texts), BATCH):
        try:
            r = httpx.post(config.EMBEDDING_BASE_URL.rstrip("/") + "/embeddings", json={"model": config.EMBEDDING_MODEL, "input": texts[i:i + BATCH]},
                           headers={"Authorization": f"Bearer {config.EMBEDDING_API_KEY}"}, timeout=30)
        except httpx.TimeoutException:
            raise EmbeddingError("timeout", "The embedding provider timed out.")
        except httpx.HTTPError:
            raise EmbeddingError("connection_error", "Could not reach the embedding provider.")
        if r.status_code in (401, 403):
            raise EmbeddingError("auth_failed", "The embedding provider rejected the key.")
        if r.status_code == 429:
            raise EmbeddingError("rate_limited", "The embedding provider rate limit was hit.")
        if r.status_code != 200:
            raise EmbeddingError("api_error", f"The embedding provider returned HTTP {r.status_code}.")
        try:
            out += [d["embedding"] for d in sorted(r.json()["data"], key=lambda d: d["index"])]
        except (KeyError, ValueError, TypeError):
            raise EmbeddingError("invalid_output", "The embedding provider returned an unreadable answer.")
    if len(out) != len(texts):
        raise EmbeddingError("invalid_output", "The embedding provider returned the wrong number of vectors.")
    return out


def cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        return 0.0
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else 0.0
