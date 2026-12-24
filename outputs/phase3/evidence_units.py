"""One directly quoted reading. Reject unsupported compound units and partial excerpts."""

import math
import re
from collections.abc import Iterable

FACTOR = {
    "mm": 1,
    "millimeters": 1,
    "millimeter": 1,
    "millimetres": 1,
    "millimetre": 1,
    "cm": 10,
    "centimeters": 10,
    "centimeter": 10,
    "centimetres": 10,
    "centimetre": 10,
    "inches": 25.4,
    "inch": 25.4,
    "in": 25.4,
    '"': 25.4,
    "″": 25.4,
}
READING = re.compile(r"(?<![\w.+/−-])(?:\d+(?:\.\d+)?|\.\d+)(?![\d/])")


def disagree(values: Iterable[float]) -> bool:
    return len({round(v, 6) for v in values}) > 1


def grounded(text: str, quote: str, value: float) -> bool:
    if not quote or not math.isfinite(value) or value <= 0:
        return False
    text = text.casefold()
    quote = quote.casefold()
    matches = list(READING.finditer(quote))
    if len(matches) != 1:
        return False
    match = matches[0]
    for occurrence in re.finditer(re.escape(quote), text):
        start = occurrence.start() + match.start()
        end = occurrence.start() + match.end()
        found = READING.match(text, start)
        if not found or found.end() != end:
            continue
        suffix = text[end:]
        if re.match(r"\s*(?:[/′\']|[.,]\d|\d+\s*/)", suffix):
            continue
        unit = re.match(r'\s*([a-z]+|["″])', suffix)
        token = unit[1] if unit else "mm"
        if token not in FACTOR:
            if token not in (
                "wide",
                "long",
                "high",
                "thick",
                "deep",
                "at",
                "on",
                "and",
                "for",
                "across",
                "by",
            ):
                continue
            token = "mm"
        if math.isclose(float(match[0]) * FACTOR[token], value, rel_tol=0, abs_tol=1e-6):
            return True
    return False


def scale_mm(pixels: float, reference_pixels: float, reference_mm: float) -> float:
    if any(
        isinstance(n, bool) or not math.isfinite(n) or n <= 0
        for n in (pixels, reference_pixels, reference_mm)
    ):
        raise ValueError("Check the scale bar and both endpoints")
    result = pixels / reference_pixels * reference_mm
    if not math.isfinite(result) or not 0 < result <= 10000:
        raise ValueError("Check the scale")
    return result


def readiness(
    groups: list[dict], required: dict[tuple[str, str], tuple[float, float]]
) -> dict[str, str]:
    """Compare explicit design targets and tolerances. Never confer release authority."""
    lookup = {(g["dimension"], g["region"]): g for g in groups}
    if not required:
        raise ValueError("Define critical dimensions first")
    result = {}
    for key, (target, tolerance) in required.items():
        if (
            isinstance(target, bool)
            or isinstance(tolerance, bool)
            or not math.isfinite(target)
            or target <= 0
            or not math.isfinite(tolerance)
            or tolerance < 0
        ):
            raise ValueError("Invalid specification")
        group = lookup.get(key)
        selected = group and group["selected"]
        status = "missing"
        if group and group["blocked"]:
            status = "review"
        elif group and selected:
            status = "estimate"
            if selected["source"] in ("typed", "spoken") and (
                selected["confirmed"] or (selected["source"] == "spoken" and not group["blocked"])
            ):
                status = (
                    "within tolerance"
                    if abs(selected["value_mm"] - target) <= tolerance
                    else "outside tolerance"
                )
        result[str(key)] = status
    return result
