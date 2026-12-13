"""In-memory sliding-window rate limiter for sensitive API endpoints."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import Request

from app.core.errors import AppError


class SlidingWindowRateLimiter:
    """Thread-safe per-client sliding-window rate limiter."""

    def __init__(self, max_requests: int, window_seconds: int, scope: str) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.scope = scope
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                raise AppError(
                    "rate_limit_exceeded",
                    f"Too many {self.scope} requests. Please wait before retrying.",
                    429,
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


auth_rate_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60, scope="authentication")
task_rate_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60, scope="task creation")
pr_rate_limiter = SlidingWindowRateLimiter(max_requests=15, window_seconds=60, scope="pull request")


def rate_limit_dependency(limiter: SlidingWindowRateLimiter):
    def _dep(request: Request) -> None:
        client_host = request.client.host if request.client else "unknown"
        limiter.check(f"{limiter.scope}:{client_host}")

    return _dep
