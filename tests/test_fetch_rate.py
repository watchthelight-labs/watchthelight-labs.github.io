# <wtl> project: watchthelight-labs.github.io | file: tests/test_fetch_rate.py | author: watchthelight </wtl>
import contextlib
import email.message
import io
import time
import unittest
import urllib.error
from unittest import mock

from sitegen import fetch


def http_error(code, **headers):
    h = email.message.Message()
    for k, v in headers.items():
        h[k.replace("_", "-")] = str(v)
    return urllib.error.HTTPError("https://api.github.com/x", code, "x", h, io.BytesIO(b"{}"))


class RateLimit(unittest.TestCase):
    def answer(self, *errors):
        """urlopen that raises the given errors in turn, then answers {}"""
        seq = list(errors)

        def urlopen(req, timeout=0):
            if seq:
                raise seq.pop(0)
            return contextlib.closing(io.BytesIO(b"{}"))
        return urlopen

    def get(self, *errors):
        gh = fetch.GitHub()
        slept = []
        with mock.patch("urllib.request.urlopen", self.answer(*errors)), mock.patch.object(time, "sleep", slept.append):
            return gh.get("/x"), slept

    def test_an_exhausted_rate_limit_waits_for_the_reset(self):
        reset = int(time.time()) + 30
        out, slept = self.get(http_error(403, x_ratelimit_remaining=0, x_ratelimit_reset=reset))
        self.assertEqual(out, {})
        self.assertTrue(20 <= slept[0] <= 40, slept)

    def test_retry_after_is_honoured(self):
        out, slept = self.get(http_error(429, retry_after=7))
        self.assertEqual(out, {})
        self.assertGreaterEqual(slept[0], 7)

    def test_a_forbidden_with_calls_left_is_not_retried(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.get(http_error(403, x_ratelimit_remaining=900))

    def test_a_wait_of_hours_is_not_taken(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.get(http_error(403, x_ratelimit_remaining=0, x_ratelimit_reset=int(time.time()) + 3000))

    def test_waits_stop_when_the_job_budget_is_used(self):
        gh = fetch.GitHub()
        slept = []
        errs = [http_error(429, retry_after=500)] * 3
        with mock.patch("urllib.request.urlopen", self.answer(*errs)), mock.patch.object(time, "sleep", slept.append):
            with self.assertRaises(urllib.error.HTTPError):
                gh.get("/x")
        self.assertLessEqual(sum(slept), fetch.TOTAL_WAIT)


if __name__ == "__main__":
    unittest.main()
