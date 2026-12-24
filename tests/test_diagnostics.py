import io
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

from diagnostics import body, event, health, lan_allowed, sink


class Diagnostics(unittest.TestCase):
    def test_network(self):
        self.assertTrue(lan_allowed("192.168.1.1"))
        for value in ["0.0.0.0", "8.8.8.8", "not-an-ip"]:
            with self.assertRaises(ValueError):
                lan_allowed(value)

    def test_body(self):
        self.assertEqual(body(io.BytesIO(b"{}"), 2), {})
        for bad in [b"[]", b'{"x":NaN}', b'{"x":1e999}', b'{"x":0,"x":1}']:
            with self.assertRaises(ValueError):
                body(io.BytesIO(bad), len(bad))
        with self.assertRaises(ValueError):
            body(io.BytesIO(b"{}"), 3)

    def test_local(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            self.assertFalse(health(path, False, lambda: {})["ready"])
            self.assertFalse((path / "record.sqlite").exists())
            db = sqlite3.connect(path / "record.sqlite")
            db.execute("create table backup_runs(status,finished)")
            for table in ("p2_jobs", "p3_work", "p4_jobs", "p5_jobs"):
                db.execute("create table " + table + "(status)")
            db.close()
            safe = health(
                path,
                True,
                lambda: dict(limit_usd=20, remaining_usd=15, warning=0, calls=["private"]),
            )
            self.assertTrue(safe["ready"])
            self.assertNotIn("private", json.dumps(safe))
            event(path, "private capture", 500, time.monotonic())
            event(path, "private", 200, time.monotonic())
            event(path, "private", 200, time.monotonic() - 5)
            for handler in sink(path).handlers:
                handler.close()
            data = (path / "operations.log").read_text()
            self.assertNotIn("private", data)
            self.assertEqual(len(data.splitlines()), 2)
