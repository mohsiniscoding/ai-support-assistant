"""Pace requests to stay under an API's per-minute limits."""

import threading
import time
from collections import deque


class RateLimiter:
    """Keep requests and tokens under per-minute limits, on a rolling minute.

    Gemini counts every text in a batch as one request. Shared by all threads
    in this process.
    """

    WINDOW = 60.0

    def __init__(
        self,
        requests_per_minute,
        tokens_per_minute,
        clock=time.monotonic,
        sleep=time.sleep,
    ):
        self.requests_per_minute = requests_per_minute
        self.tokens_per_minute = tokens_per_minute
        self.clock = clock
        self.sleep = sleep
        self.sent = deque()  # (time, requests, tokens)
        self.lock = threading.Lock()

    def acquire(self, requests, tokens):
        while True:
            with self.lock:
                now = self.clock()
                while self.sent and now - self.sent[0][0] >= self.WINDOW:
                    self.sent.popleft()
                used_requests = sum(entry[1] for entry in self.sent)
                used_tokens = sum(entry[2] for entry in self.sent)
                fits = (
                    used_requests + requests <= self.requests_per_minute
                    and used_tokens + tokens <= self.tokens_per_minute
                )
                if fits or not self.sent:  # an oversized batch still goes when idle
                    self.sent.append((now, requests, tokens))
                    return
                wait = self.WINDOW - (now - self.sent[0][0])
            self.sleep(max(wait, 0.05))


_limiters = {}
_limiters_lock = threading.Lock()


def shared_limiter(model, requests_per_minute, tokens_per_minute):
    key = (model, requests_per_minute, tokens_per_minute)
    with _limiters_lock:
        if key not in _limiters:
            _limiters[key] = RateLimiter(requests_per_minute, tokens_per_minute)
        return _limiters[key]
