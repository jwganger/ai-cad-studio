"""Local request telemetry. Never log URLs, exception messages, IDs or payloads."""

import ipaddress
import json
import logging
import shutil
import sqlite3
import time
from datetime import datetime, timezone
from functools import lru_cache
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, BinaryIO, Callable


def lan_allowed(address: str) -> bool:
    ip = ipaddress.IPv4Address(address)
    if not any(
        ip in ipaddress.ip_network(net)
        for net in ("127.0.0.0/8", "10.0.0.0/8", "192.168.0.0/16", "172.16.0.0/12")
    ):
        raise ValueError("Choose a private IPv4 interface for phone pairing")
    return True


def body(stream: BinaryIO, length: int) -> dict:
    raw = stream.read(length)
    if len(raw) != length:
        raise ValueError("Incomplete request")

    def unique(pairs: list) -> dict:
        result = {}
        for k, v in pairs:
            if k in result:
                raise ValueError("Repeated field")
            result[k] = v
        return result

    obj = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(obj, dict):
        raise ValueError("Expected an object")
    json.dumps(obj, allow_nan=False)
    return obj


@lru_cache(maxsize=4)
def sink(folder: Path) -> logging.Logger:
    folder.mkdir(parents=True, exist_ok=True)
    logger = logging.Logger("studio")
    logger.addHandler(
        RotatingFileHandler(
            folder / "operations.log", maxBytes=1000000, backupCount=3, encoding="utf8"
        )
    )
    return logger


def event(folder: Path, operation: str, status: int, start: float) -> None:
    elapsed = round((time.monotonic() - start) * 1000)
    if status < 400 and elapsed < 2000:
        return
    area = next(
        (
            word
            for word in (
                "export",
                "capture",
                "upload",
                "chunk",
                "video",
                "geometry",
                "generate",
                "slice",
                "reference",
                "ai",
                "health",
                "measure",
                "design",
                "tool",
            )
            if word in operation.lower()
        ),
        "request",
    )
    try:
        sink(folder).warning(
            json.dumps(
                dict(
                    utc=datetime.now(timezone.utc).isoformat(),
                    area=area,
                    status=status,
                    elapsed_ms=elapsed,
                )
            )
        )
    except OSError:
        pass


def health(data: Path, configured: bool, budget: Callable[[], dict]) -> dict[str, Any]:
    state: dict[str, Any] = dict(
        database=False,
        geometry=False,
        backup="unknown",
        provider="configured, not contacted" if configured else "unconfigured",
        free_mb=shutil.disk_usage(data.parent).free // 1048576,
    )
    try:
        db = sqlite3.connect(
            (data / "record.sqlite").resolve().as_uri() + "?mode=ro",
            uri=True,
            timeout=0.5,
        )
        try:
            row = db.execute(
                "SELECT status,finished FROM backup_runs ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            state["backup"] = list(row) if row else "no recorded backup"
            state["interrupted"] = sum(
                db.execute(
                    "SELECT COUNT(*) FROM " + table + " WHERE status='interrupted'"
                ).fetchone()[0]
                for table in ("p2_jobs", "p3_work", "p4_jobs", "p5_jobs")
            )
            state["database"] = True
        finally:
            db.close()
    except sqlite3.Error:
        pass
    try:
        import cadquery as cq

        probe = cq.Workplane().box(1, 1, 1).val()
        state["geometry"] = isinstance(probe, cq.Shape) and probe.isValid()
    except Exception:
        pass
    try:
        summary = budget()
        state["budget"] = {k: summary[k] for k in ("limit_usd", "remaining_usd", "warning")}
    except Exception:
        state["budget"] = "unavailable"
    try:
        import psutil

        state["rss_mb"] = psutil.Process().memory_info().rss // 1048576
    except Exception:
        state["rss_mb"] = None
    state["ready"] = state["database"] and state["geometry"]
    return state
