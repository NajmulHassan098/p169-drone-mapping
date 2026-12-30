from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request


class RateLimiter:
    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def check(self, request: Request, key: str, limit: int, window_seconds: int) -> None:
        identity = f"{key}:{request.client.host if request.client else 'unknown'}"
        now = time.monotonic()
        events = self._events[identity]
        while events and now - events[0] > window_seconds:
            events.popleft()
        if len(events) >= limit:
            raise HTTPException(status_code=429, detail="Too many attempts. Please wait and try again.")
        events.append(now)


signin_limiter = RateLimiter()
reset_limiter = RateLimiter()
