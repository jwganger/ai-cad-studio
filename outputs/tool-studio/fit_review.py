"""Straight travel bounds. A candidate interval is not proof of contact."""

from collections.abc import Sequence
from math import isfinite


def envelope(
    fixed: Sequence[float], moving: Sequence[float], axis: str, travel: float
) -> tuple[float, float] | None:
    if axis not in ("+X", "-X", "+Y", "-Y", "+Z", "-Z") or not isfinite(travel) or travel < 0:
        raise ValueError("Check axis and travel")
    for box in (fixed, moving):
        if (
            len(box) != 6
            or not all(map(isfinite, box))
            or any(box[i] >= box[i + 3] for i in range(3))
        ):
            raise ValueError("Invalid bounds")
    i = "XYZ".index(axis[1])
    if any(fixed[j] >= moving[j + 3] or moving[j] >= fixed[j + 3] for j in range(3) if j != i):
        return None
    lo = fixed[i] - moving[i + 3]
    hi = fixed[i + 3] - moving[i]
    if axis[0] == "-":
        lo, hi = -hi, -lo
    lo, hi = max(0.0, lo), min(travel, hi)
    return (lo, hi) if lo < hi else None
