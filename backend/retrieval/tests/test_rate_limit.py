from django.test import SimpleTestCase

from retrieval.rate_limit import RateLimiter


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(round(seconds, 2))
        self.now += seconds


class RateLimiterTests(SimpleTestCase):
    def limiter(self, requests=10, tokens=1000):
        self.clock = FakeClock()
        return RateLimiter(
            requests, tokens, clock=self.clock.time, sleep=self.clock.sleep
        )

    def test_waits_when_the_request_limit_is_reached(self):
        limiter = self.limiter(requests=10)
        limiter.acquire(6, 10)
        self.clock.now = 20
        limiter.acquire(
            6, 10
        )  # 12 requests in the window: must wait for the first batch to expire
        self.assertEqual(self.clock.sleeps, [40.0])

    def test_waits_when_the_token_limit_is_reached(self):
        limiter = self.limiter(tokens=1000)
        limiter.acquire(1, 800)
        limiter.acquire(1, 300)
        self.assertEqual(self.clock.sleeps, [60.0])

    def test_no_wait_under_the_limits(self):
        limiter = self.limiter()
        for _ in range(5):
            limiter.acquire(2, 200)
        self.assertEqual(self.clock.sleeps, [])

    def test_an_oversized_batch_still_goes_when_idle(self):
        limiter = self.limiter(requests=10)
        limiter.acquire(50, 10)
        self.assertEqual(self.clock.sleeps, [])
