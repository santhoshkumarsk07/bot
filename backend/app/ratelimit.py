"""Minimal in-process sliding-window rate limiter.

Good enough for a single API process (dev / small deployments). For multiple
replicas behind a load balancer, back this with a shared store (e.g. Redis)
so the window is global rather than per-process.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from .config import get_settings

_lock = threading.Lock()
_hits: dict[str, deque] = defaultdict(deque)


def _allow(key: str, limit: int, window_seconds: int = 60) -> bool:
    now = time.time()
    with _lock:
        dq = _hits[key]
        while dq and now - dq[0] > window_seconds:
            dq.popleft()
        if len(dq) >= limit:
            return False
        dq.append(now)
        return True


def auth_rate_limit(request: Request) -> None:
    """FastAPI dependency: throttle auth endpoints per client IP."""
    settings = get_settings()
    client_ip = request.client.host if request.client else "unknown"
    key = f"auth:{client_ip}:{request.url.path}"
    if not _allow(key, settings.auth_rate_limit_per_minute):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please slow down and try again shortly.",
        )
