"""Fail-closed timing checks for the internal degraded comfort path.

This guard grants no output authority and does not provision the 20 C path.
"""
from datetime import timedelta, timezone
import math
from threading import Lock
from .comfort_planner import local_deadline, _settings, ZURICH


class BackupCycleGuard:
    def __init__(self, wall, tick, options):
        self._lock = Lock()
        self._wall, self._tick = wall, tick
        self._last_wall, self._last_tick = wall, tick
        self._options = dict(options)
        self._closed = False

    def check(self, now, tick, options, start, deadline, end):
        """Check original plan interval and clock, permanently close on ambiguity."""
        with self._lock:
            try:
                if self._closed:
                    return False
                if (now.tzinfo is None or self._wall.tzinfo is None or
                    not math.isfinite(tick) or not math.isfinite(self._tick) or
                    tick < self._last_tick or options != self._options or
                    abs((now-self._last_wall).total_seconds()-(tick-self._last_tick)) > 1 or
                    abs((now-self._wall).total_seconds()-(tick-self._tick)) > 1):
                    self._closed = True
                    return False
                self._last_wall, self._last_tick = now, tick
                settings = _settings(options)
                day = deadline.astimezone(ZURICH).date()
                previous = local_deadline(day-timedelta(days=1), settings['hour'])
                canonical = local_deadline(day, settings['hour'])
                following = local_deadline(day+timedelta(days=1), settings['hour'])
                grace = timedelta(minutes=settings['grace'])
                if (deadline.astimezone(timezone.utc) != canonical or end != deadline+grace or
                    not previous+grace <= start < end <= following or
                    start <= self._wall or not start <= now < end):
                    return False
                return True
            except (TypeError, ValueError, OverflowError, AttributeError):
                self._closed = True
                return False
