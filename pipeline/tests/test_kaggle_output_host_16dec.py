"""Kaggle output host jad-fix tests (16 Dec 2026, network-zero).

Live haal: gaana 17 min chala, output signed URL host
www.kaggleusercontent.com allowlist mein nahi tha — download ruka.
Fix: exact host allowlist mein, wildcard nahi; https + no
credential/port trick barkarar.
Run: python3 -m pytest pipeline/tests/test_kaggle_output_host_16dec.py -q
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import kaggle_api as ka


class MockResponse:
    def __init__(self, body):
        self._body = body

    def read(self, n=-1):
        return self._body if n is None or n < 0 else self._body[:n]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TestOutputHost(unittest.TestCase):
    def _opener(self, calls):
        def opener(req, **kw):
            calls.append(req)
            return MockResponse(b"ace-bytes")
        return opener

    def test_exact_live_host_downloads_no_auth(self):
        calls = []
        url = ("https://www.kaggleusercontent.com/kf/123/ace_out.zip"
               "?sig=abc")
        body = ka._download_signed(url, opener=self._opener(calls))
        self.assertEqual(body, b"ace-bytes")
        self.assertEqual(len(calls), 1)
        self.assertIsNone(calls[0].get_header("Authorization"))

    def test_old_hosts_still_ok(self):
        for url in ("https://storage.googleapis.com/b/ace_out.zip?s=1",
                    "https://www.kaggle.com/api/v1/x",
                    "https://api.kaggle.com/v1/x"):
            self.assertEqual(
                ka._download_signed(url, opener=self._opener([])),
                b"ace-bytes")

    def test_wildcard_and_lookalike_rejected(self):
        for url in (
                "https://evil.kaggleusercontent.com/ace_out.zip",
                "https://kaggleusercontent.com/ace_out.zip",
                "https://www.kaggleusercontent.com.evil.com/x",
                "https://notkaggle.com/x",
                "http://www.kaggleusercontent.com/ace_out.zip",
                "https://user:pass@www.kaggleusercontent.com/x",
                "https://www.kaggleusercontent.com:8443/x",
                "https://www.kaggleusercontent.com:bad/x"):
            with self.assertRaises(RuntimeError, msg=url):
                ka._download_signed(url, opener=self._opener([]))


if __name__ == "__main__":
    unittest.main()
