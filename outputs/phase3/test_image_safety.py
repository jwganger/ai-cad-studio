"""Synthetic image checks. No live database, network requests, or personal media."""

import ast, io, json, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import image_watch as watch
import safe_images as images
from PIL import Image


def sample(fmt="PNG", size=(32, 16), **opts):
    stream = io.BytesIO()
    Image.new("RGB", size, (20, 80, 100)).save(stream, fmt, **opts)
    return stream.getvalue()


class Safety(unittest.TestCase):
    def test_math_disabled(self):
        for name in ("PIL.ImageMath", "PIL._imagingmath"):
            with self.assertRaises(ImportError):
                __import__(name)

    def test_inputs(self):
        for fmt, mime in images.FORMATS.items():
            raw = sample(fmt)
            self.assertEqual(
                images.decode(raw, mime=mime, operation="validate"), (b"", (32, 16))
            )
            self.assertEqual(images.rgb(raw).size, (32, 16))
            with self.assertRaises(images.ImageRejected):
                images.decode(raw[:10])

    def test_pixels_and_type(self):
        raw = sample()
        with self.assertRaises(images.ImageRejected):
            images.decode(raw, limit=511)
        with self.assertRaises(images.ImageRejected):
            images.decode(raw, mime="image/jpeg")
        with (
            patch.object(images, "MAX_BYTES", 20),
            self.assertRaises(images.ImageRejected),
        ):
            images.decode(raw)
        with self.assertRaises(images.ImageRejected):
            images.decode(sample("TIFF"))

    def test_animation(self):
        raw = sample(
            "PNG", save_all=True, append_images=[Image.new("RGB", (32, 16), "blue")]
        )
        with self.assertRaises(images.ImageRejected):
            images.decode(raw)

    def test_corrupt_payload(self):
        data = bytearray(sample())
        data[len(data) // 2] ^= 1
        with self.assertRaises(images.ImageRejected):
            images.decode(bytes(data))

    def test_reference_and_thumbnail(self):
        data = sample()
        ref, size = images.decode(data, operation="reference")
        self.assertEqual(size, (32, 16))
        self.assertEqual(images.signature(ref[256:]), "JPEG")
        png, size = images.decode(data, operation="thumbnail")
        self.assertEqual(images.signature(png), "PNG")

    def test_orientation(self):
        exif = Image.Exif()
        exif[274] = 6
        data = sample("JPEG", exif=exif)
        for op in ("tool", "capture"):
            raw, size = images.decode(data, operation=op)
            self.assertEqual(size, (16, 32))
            self.assertEqual(images.rgb(raw).size, (16, 32))

    def test_worker_failures(self):
        for reason in (subprocess.TimeoutExpired("worker", 1), OSError("cannot start")):
            with (
                patch.object(images.subprocess, "run", side_effect=reason),
                self.assertRaises(images.ImageRejected),
            ):
                images.decode(sample())
        for code, output in [(1, b""), (0, b"gibberish"), (0, b"[3,4]\nshort")]:
            with (
                patch.object(
                    images.subprocess,
                    "run",
                    return_value=subprocess.CompletedProcess([], code, output),
                ),
                self.assertRaises(images.ImageRejected),
            ):
                images.decode(sample())
        self.assertEqual(images.rgb(sample()).size, (32, 16))

    def test_real_child_exit(self):
        actual = subprocess.run

        def exit_early(cmd, **kwargs):
            return actual([cmd[0], "-I", "-c", "import sys;sys.exit(9)"], **kwargs)

        with (
            patch.object(images.subprocess, "run", side_effect=exit_early),
            self.assertRaises(images.ImageRejected),
        ):
            images.decode(sample())
        self.assertEqual(images.rgb(sample()).size, (32, 16))

    def test_no_credentials(self):
        with patch.dict(
            images.os.environ,
            {"OPENAI_API_KEY": "dummy", "DASHBOARD_API_TOKEN": "dummy"},
        ):
            self.assertFalse(
                {"OPENAI_API_KEY", "DASHBOARD_API_TOKEN"} & images.environment().keys()
            )

    def test_upload(self):
        import app
        from tool_store import create

        with tempfile.TemporaryDirectory() as folder:
            store = app.ReleaseStore(Path(folder) / "store")
            try:
                pid = create(store, {"name": "Synthetic upload"})["id"]
                vid = store.project(pid)["head"]
                for mime, data, valid in [
                    ("image/jpeg", sample(), False),
                    ("image/png", b"bad", False),
                    ("image/png", sample(), True),
                ]:
                    ident = app.uid()
                    store.begin_upload(
                        dict(
                            id=ident,
                            project=pid,
                            version=vid,
                            total=len(data),
                            mime=mime,
                            kind="tool",
                        )
                    )
                    store.chunk(ident, 0, data)
                    if valid:
                        saved = store.finish(ident)
                        self.assertEqual(store.asset(saved["asset"]), data)
                        self.assertEqual(store.finish(ident), saved)
                    else:
                        with self.assertRaises(app.IntegrityError):
                            store.finish(ident)
                        self.assertFalse(
                            store.db.execute(
                                "SELECT 1 FROM p3_captures WHERE id=?", (ident,)
                            ).fetchone()
                        )
            finally:
                store.close()

    def test_no_direct_decoder(self):
        root = Path(__file__).resolve().parents[1]
        for group in ("device-master", "phase3", "tool-studio", "phase5"):
            for source in (root / group).glob("*.py"):
                if source.name.startswith("test") or source.name == "safe_images.py":
                    continue
                tree = ast.parse(source.read_bytes())
                for node in ast.walk(tree):
                    if isinstance(node, (ast.Import, ast.ImportFrom)):
                        self.assertNotIn("ImageMath", ast.unparse(node), source.name)
                    if (
                        isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "open"
                    ):
                        self.assertNotIn(
                            ast.unparse(node.func),
                            ("Image.open", "PIL.Image.open"),
                            source.name,
                        )


class Watch(unittest.TestCase):
    def test_advisory(self):
        for first, expect in [(None, "awaiting"), ("13.0.1", "patch smoke")]:
            report = {
                "ghsa_id": watch.ADVISORY,
                "vulnerabilities": [
                    {
                        "package": {"name": "pillow", "ecosystem": "pip"},
                        "first_patched_version": first,
                        "vulnerable_version_range": "<= 13.0.0",
                    }
                ],
            }
            with (
                patch.object(watch, "version", return_value="13.0.0"),
                patch.object(watch, "fetch", return_value=json.dumps(report)),
                patch.object(watch, "trial") as trial,
            ):
                self.assertTrue(watch.check()["status"].startswith(expect))
                self.assertEqual(trial.call_count, int(bool(first)))

    def test_offline(self):
        with patch.object(watch, "fetch", side_effect=TimeoutError):
            self.assertEqual(watch.check()["status"], "check unavailable")

    def test_daily(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(watch, "STATUS", Path(folder) / "result.json"),
            patch.object(watch, "fetch", side_effect=TimeoutError) as fetch,
            patch.object(watch.time, "sleep", side_effect=[None, InterruptedError]),
        ):
            with self.assertRaises(InterruptedError):
                watch.monitor()
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(watch.report()["status"], "check unavailable")
