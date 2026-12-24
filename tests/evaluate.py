"""Offline replay. Scores proposed values and review logic separately."""

import json
import statistics
import time
from pathlib import Path

from evidence_units import disagree, grounded
from visual_measurements import PROMPT_VERSION


def replay(case: dict) -> dict:
    record = case["input"]
    answer = case["mock"]
    mm = answer["mm"]
    quote = record["quote"]
    conflict = disagree(record["readings"])
    missing = not (
        record["clear"] and record["readings"] and mm is not None and grounded(quote, quote, mm)
    )
    return dict(
        conflict=conflict,
        missing=missing,
        propose=not conflict and not missing,
        approved=False,
    )


def evaluate(cases: list[dict]) -> dict:
    start = time.perf_counter()
    rows = [replay(c) for c in cases]
    errors = [
        abs(c["truth"]["mm"] - c["mock"]["mm"])
        for c in cases
        if c["truth"]["mm"] is not None and c["mock"]["mm"] is not None
    ]

    def recall(key):
        matches = [row[key] for row, c in zip(rows, cases, strict=True) if c["truth"][key]]
        return sum(matches) / len(matches) if matches else None

    unsafe = [
        row
        for row, c in zip(rows, cases, strict=True)
        if c["truth"]["conflict"] or c["truth"]["missing"]
    ]
    return dict(
        source="synthetic replay",
        prompt=PROMPT_VERSION,
        model="mock-v1",
        cases=len(rows),
        scored_dimensions=len(errors),
        max_mm=max(errors, default=None),
        mae_mm=statistics.mean(errors) if errors else None,
        feature_matches=sum(c["mock"]["feature"] == c["truth"]["feature"] for c in cases),
        conflict_recall=recall("conflict"),
        missing_recall=recall("missing"),
        unsafe_proposals=sum(row["propose"] for row in unsafe),
        unsafe_cases=len(unsafe),
        fit_approvals=sum(row["approved"] for row in rows),
        repeat_matches=sum(replay(c) == row for c, row in zip(cases, rows, strict=True)),
        expense_usd=0,
        live_cost_per_completion=None,
        elapsed_ms=round((time.perf_counter() - start) * 1000, 3),
    )


def dataset():
    return json.loads(Path(__file__).with_name("observations.json").read_text())


if __name__ == "__main__":
    print(json.dumps(evaluate(dataset()), indent=2))
