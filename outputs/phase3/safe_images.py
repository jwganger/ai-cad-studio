"""Studio's only decoder for external still images. The child receives bytes, never a path."""

import io
import json
import os
import subprocess
import sys
import threading
import warnings
from pathlib import Path

FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
MAX_BYTES = 100 * 1024 * 1024
PIXELS = 40_000_000
LIMIT = threading.BoundedSemaphore(2)
MESSAGE = (
    "Image rejected. Use a single, intact JPEG, PNG or WebP within the size limit."
)


def block_math():
    # Fail closed even on an indirect import. Leave the installed package intact.
    for part in ("ImageMath", "_imagingmath"):
        sys.modules["PIL." + part] = None
        if "PIL" in sys.modules:
            vars(sys.modules["PIL"]).pop(part, None)


block_math()


class ImageRejected(ValueError):
    pass


def environment():
    return {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "SYSTEMROOT",
            "WINDIR",
            "TEMP",
            "TMP",
            "SYSTEMDRIVE",
            "NUMBER_OF_PROCESSORS",
        }
    }


def signature(raw):
    if raw.startswith(b"\xff\xd8\xff") and raw.endswith(b"\xff\xd9"):
        return "JPEG"
    if raw.startswith(b"\x89PNG\r\n\x1a\n") and raw.endswith(
        b"\x00\x00\x00\x00IEND\xaeB\x60\x82"
    ):
        return "PNG"
    if (
        raw.startswith(b"RIFF")
        and raw[8:12] == b"WEBP"
        and int.from_bytes(raw[4:8], "little") == len(raw) - 8
    ):
        return "WEBP"
    raise ImageRejected(MESSAGE)


def decode(raw, *, mime=None, operation="rgb", limit=PIXELS):
    if not 0 < len(raw) <= MAX_BYTES or not 0 < limit <= PIXELS:
        raise ImageRejected(MESSAGE)
    fmt = signature(raw)
    if mime is not None and FORMATS[fmt] != mime:
        raise ImageRejected(
            "Image format differs from its upload type. Export the photo again."
        )
    if operation not in (
        "validate",
        "rgb",
        "tool",
        "capture",
        "reference",
        "thumbnail",
    ):
        raise ValueError("Unknown image operation")
    if not LIMIT.acquire(timeout=8):
        raise ImageRejected("Photo processing is busy. Retry shortly.")
    try:
        exe = Path(sys.executable)
        if sys.platform == "win32":
            exe = exe.with_name("python.exe")
        try:
            result = subprocess.run(
                [
                    str(exe),
                    "-I",
                    "-B",
                    str(Path(__file__).resolve()),
                    operation,
                    fmt,
                    str(limit),
                ],
                input=raw,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=25,
                env=environment(),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ImageRejected(
                "Photo processing stopped. Try a smaller image."
            ) from exc
        if result.returncode == 2:
            raise ImageRejected(MESSAGE)
        if result.returncode:
            raise ImageRejected(
                "The photo worker stopped. Retry with a different image."
            )
        try:
            header, content = result.stdout.split(b"\n", 1)
            if len(header) > 512:
                raise ValueError
            w, h = json.loads(header)
            if type(w) != int or type(h) != int or min(w, h) < 1 or w * h > limit:
                raise ValueError
            if operation == "rgb" and len(content) != w * h * 3:
                raise ValueError
            if operation == "validate" and content:
                raise ValueError
            if operation == "reference" and (
                len(content) < 257 or set(content[:256]) - set(b"01")
            ):
                raise ValueError
            if operation not in ("validate", "rgb") and signature(
                content[256:] if operation == "reference" else content
            ) != ("PNG" if operation == "thumbnail" else "JPEG"):
                raise ValueError
        except (ValueError, TypeError) as exc:
            raise ImageRejected(MESSAGE) from exc
        return content, (w, h)
    finally:
        LIMIT.release()


def rgb(raw, limit=PIXELS):
    from PIL import Image

    content, size = decode(raw, limit=limit)
    return Image.frombytes("RGB", size, content)


def process(raw, operation, fmt, limit):
    from PIL import Image, ImageOps

    if not 0 < len(raw) <= MAX_BYTES or fmt != signature(raw):
        raise ValueError
    warnings.simplefilter("error", Image.DecompressionBombWarning)
    Image.MAX_IMAGE_PIXELS = limit

    def opened():
        return Image.open(io.BytesIO(raw), formats=[fmt])

    with opened() as probe:
        if (
            probe.format != fmt
            or probe.width * probe.height > limit
            or getattr(probe, "n_frames", 1) != 1
        ):
            raise ValueError
        probe.verify()
    with opened() as image:
        image.load()
        if operation == "validate":
            return image.size, b""
        if operation == "thumbnail":
            image.thumbnail((240, 180))
            out = io.BytesIO()
            image.save(out, "PNG")
            return image.size, out.getvalue()
        if operation != "rgb":
            image = ImageOps.exif_transpose(image)
        image = image.convert("RGB")
        size = image.size
        if operation == "rgb":
            return size, image.tobytes()
        image.thumbnail((1024, 1024))

        def encode(q):
            out = io.BytesIO()
            image.save(out, "JPEG", quality=q)
            return out.getvalue()

        data = encode({"capture": 80, "tool": 82, "reference": 85}[operation])
        if operation == "tool" and len(data) > 500000:
            data = encode(60)
        if operation == "reference":
            pixels = ImageOps.fit(image, (16, 16)).convert("L").tobytes()
            avg = sum(pixels) / len(pixels)
            data = bytes(49 if v > avg else 48 for v in pixels) + data
            size = image.size
        return size, data


if __name__ == "__main__":
    try:
        op, fmt, n = sys.argv[1:]
        size, payload = process(sys.stdin.buffer.read(MAX_BYTES + 1), op, fmt, int(n))
        sys.stdout.buffer.write(json.dumps(size).encode() + b"\n")
        sys.stdout.buffer.write(payload)
    except Exception:
        sys.exit(2)
