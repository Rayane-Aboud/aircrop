"""
Hybrid logical clock (HLC).

Every change gets a timestamp that

* follows wall-clock time when clocks are sane, so "the latest edit wins"
  means what people expect, and
* never goes backwards and stays ordered across machines even when a laptop
  clock is wrong: receiving a change from the future moves our clock forward.

A timestamp is a fixed-width string ``"<ms:15>:<counter:05>:<node>"``, so
comparing two timestamps is plain string comparison (also in SQL). ``node``
breaks ties between machines deterministically.
"""

import threading
import time

_MS_WIDTH = 15
_COUNTER_WIDTH = 5
_MAX_COUNTER = 10 ** _COUNTER_WIDTH - 1
# A remote timestamp further ahead of our wall clock than this is refused,
# so one laptop with a clock set to 2099 can't poison everyone's clocks.
MAX_DRIFT_MS = 24 * 3600 * 1000


class ClockDriftError(ValueError):
    pass


def format_ts(ms, counter, node):
    return f'{ms:0{_MS_WIDTH}d}:{counter:0{_COUNTER_WIDTH}d}:{node}'


def parse_ts(ts):
    try:
        ms, counter, node = ts.split(':', 2)
        if len(ms) != _MS_WIDTH or len(counter) != _COUNTER_WIDTH or not node:
            raise ValueError
        return int(ms), int(counter), node
    except (AttributeError, ValueError):
        raise ValueError(f'not an HLC timestamp: {ts!r}') from None


class HybridLogicalClock:
    def __init__(self, node, wall=None):
        self.node = node
        self._wall = wall or (lambda: int(time.time() * 1000))
        self._ms = 0
        self._counter = 0
        self._lock = threading.Lock()

    def _tick(self, ms):
        if ms > self._ms:
            self._ms, self._counter = ms, 0
        else:
            self._counter += 1
            if self._counter > _MAX_COUNTER:   # >100k events in one ms: borrow the next ms
                self._ms, self._counter = self._ms + 1, 0

    def now(self):
        """A new timestamp, later than every one this clock has produced or seen."""
        with self._lock:
            self._tick(self._wall())
            return format_ts(self._ms, self._counter, self.node)

    def receive(self, ts):
        """Merge a remote timestamp so later local events sort after it."""
        ms, counter, _ = parse_ts(ts)
        with self._lock:
            wall = self._wall()
            if ms - wall > MAX_DRIFT_MS:
                raise ClockDriftError(f'timestamp {ts} is too far in the future')
            if ms > self._ms:
                self._ms, self._counter = ms, counter
            elif ms == self._ms:
                self._counter = max(self._counter, counter)

    def observe_local(self, ts):
        """Seed from a timestamp stored before a restart (never moves back)."""
        ms, counter, _ = parse_ts(ts)
        with self._lock:
            if (ms, counter) > (self._ms, self._counter):
                self._ms, self._counter = ms, counter
