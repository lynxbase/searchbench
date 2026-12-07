#!/usr/bin/env python3
"""Tests of the progress wait of ingest.py.

Run: python3 lynxdb/test_ingest.py
"""
import os
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ingest  # noqa: E402


class WaitTest(unittest.TestCase):
    def test_first_worker_ending_early_keeps_the_interval(self):
        threads = [threading.Thread(target=lambda: None), threading.Thread(target=time.sleep, args=(0.35,))]
        for t in threads:
            t.start()
        lines = []
        start = time.monotonic()
        ingest.wait(threads, 0.1, lambda: lines.append(time.monotonic()))
        took = time.monotonic() - start
        self.assertLessEqual(len(lines), 3)
        for a, b in zip([start] + lines, lines):
            self.assertGreaterEqual(b - a, 0.09)  # a timed join may return a little early
        self.assertLess(took, 0.35 + 0.1)


if __name__ == "__main__":
    unittest.main()
