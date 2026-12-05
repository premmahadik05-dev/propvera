"""In-memory sliding-window rate limiter (single process). Replace with Redis if you run several workers."""
from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Callable

from fastapi import HTTPException, Request, status

from . import config

_BUCKETS: dict[str, deque] = defaultdict(deque)


def reset() -> None:
    _BUCKETS.clear()


def hit(key: str, limit: int, window_seconds: int) -> bool:
    """Record a hit; return False when the limit is exceeded."""
    now = time.monotonic()
    q = _BUCKETS[key]
    while q and now - q[0] > window_seconds:
        q.popleft()
    if len(q) >= limit:
        return False
    q.append(now)
    return True


def peek_blocked(key: str, limit: int, window_seconds: int) -> bool:
    now = time.monotonic()
    q = _BUCKETS[key]
    while q and now - q[0] > window_seconds:
        q.popleft()
    return len(q) >= limit


def record(key: str) -> None:
    _BUCKETS[key].append(time.monotonic())


def clear(key: str) -> None:
    _BUCKETS.pop(key, None)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "-"


def limiter(name: str, limit_attr: str, window_seconds: int = 60) -> Callable:
    """FastAPI dependency: per-client-IP limit read from config at request time."""
    def dep(request: Request):
        limit = getattr(config, limit_attr)
        if not hit(f"{name}|{client_ip(request)}", limit, window_seconds):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests. Please slow down and try again shortly.",
                                headers={"Retry-After": str(window_seconds)})
    return dep
