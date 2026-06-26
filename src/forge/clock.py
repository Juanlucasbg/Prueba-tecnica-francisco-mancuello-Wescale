"""Time as an injectable port.

The only reason this exists is testability: the daily budget guard needs a
"today" boundary, and a fake clock lets tests exercise it without waiting for
real midnight.
"""
from datetime import datetime, timezone
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime:
        ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)
