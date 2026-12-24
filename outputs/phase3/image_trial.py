"""Run with isolated Python and no site packages in a disposable wheel directory."""

import io
import sys
from pathlib import Path


def smoke(target):
    candidate = Path("candidate").resolve()
    sys.path[:0] = [str(Path(__file__).resolve().parent), str(candidate)]
    import PIL
    import safe_images
    from PIL import Image

    if PIL.__version__ != target or not Path(PIL.__file__).resolve().is_relative_to(
        candidate
    ):
        raise ValueError
    for fmt in safe_images.FORMATS:
        stream = io.BytesIO()
        Image.new("RGB", (72, 36), "red").save(stream, fmt)
        data = stream.getvalue()
        for op in ("rgb", "reference", "thumbnail", "capture", "tool", "validate"):
            size, result = safe_images.process(data, op, fmt, 40000000)
            if size != (72, 36) or (op != "validate" and not result):
                raise ValueError
        try:
            safe_images.process(data[:10], "validate", fmt, 40000000)
        except ValueError:
            pass
        else:
            raise ValueError
    try:
        __import__("PIL.ImageMath")
    except ImportError:
        return
    raise RuntimeError


if __name__ == "__main__":
    smoke(sys.argv[1])
