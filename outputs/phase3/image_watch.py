"""Read-only daily advisory check and disposable official wheel compatibility trial."""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import safe_images
from packaging.specifiers import SpecifierSet
from packaging.tags import sys_tags
from packaging.utils import parse_wheel_filename
from packaging.version import Version

ADVISORY = "GHSA-rr9w-vmjp-9cg9"
HERE = Path(__file__).resolve().parent
STATUS = HERE.parents[1] / "work" / "diagnostics" / "pillow-status.json"


def fetch(url, limit=2_000_000):
    request = Request(url, headers={"User-Agent": "Studio-image-update-check/1"})
    with urlopen(request, timeout=15) as response:
        if response.geturl() != url:
            raise ValueError("Unexpected redirect")
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Response size")
        return data


def trial(target):
    release = Version(target)
    if (
        release.is_prerelease
        or release.is_devrelease
        or not re.fullmatch(r"\d+\.\d+\.\d+", target)
    ):
        raise ValueError
    index = json.loads(fetch(f"https://pypi.org/pypi/pillow/{target}/json"))
    tags = set(sys_tags())
    for item in index["urls"]:
        if item["yanked"] or item["packagetype"] != "bdist_wheel":
            continue
        name, v, _, platforms = parse_wheel_filename(item["filename"])
        if name != "pillow" or v != release or tags.isdisjoint(platforms):
            continue
        url = item["url"]
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or parsed.netloc != "files.pythonhosted.org"
            or Path(parsed.path).name != item["filename"]
        ):
            raise ValueError
        data = fetch(url, 32 * 1024 * 1024)
        if hashlib.sha256(data).hexdigest() != item["digests"]["sha256"]:
            raise ValueError
        with tempfile.TemporaryDirectory(prefix="cc-pillow-") as folder:
            wheel = Path(folder) / item["filename"]
            wheel.write_bytes(data)
            exe = Path(sys.executable)
            if os.name == "nt":
                exe = exe.with_name("python.exe")

            def run(*args):
                subprocess.run(
                    [str(exe), "-I", "-B", *args],
                    timeout=100,
                    check=True,
                    cwd=folder,
                    env=safe_images.environment(),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )

            run(
                "-m",
                "pip",
                "--isolated",
                "--disable-pip-version-check",
                "install",
                "--no-deps",
                "--no-index",
                "--no-cache-dir",
                "--no-compile",
                "--target",
                "candidate",
                str(wheel),
            )
            run("-S", str(HERE / "image_trial.py"), target)
        return
    raise ValueError("No compatible official wheel")


def check():
    installed = version("Pillow")
    result = dict(
        installed=installed,
        advisory=ADVISORY,
        checked=datetime.now(timezone.utc).isoformat(),
        status="check unavailable",
    )
    try:
        info = json.loads(fetch("https://api.github.com/advisories/" + ADVISORY))
        if info["ghsa_id"] != ADVISORY or info.get("withdrawn_at"):
            raise ValueError
        matched = [
            v
            for v in info["vulnerabilities"]
            if v["package"]["name"].lower() == "pillow"
            and v["package"]["ecosystem"].lower() == "pip"
        ]
        if not matched:
            raise ValueError
        affected = [
            v
            for v in matched
            if Version(installed) in SpecifierSet(v["vulnerable_version_range"])
        ]
        if not affected:
            result["status"] = "installed version outside affected range"
        elif any(not v.get("first_patched_version") for v in affected):
            result["status"] = "awaiting published fix"
        else:
            first = max(Version(v["first_patched_version"]) for v in affected)
            if first <= Version(installed) or any(
                first in SpecifierSet(v["vulnerable_version_range"]) for v in matched
            ):
                raise ValueError
            result.update(
                candidate=str(first), status="patch trial failed or wheel unavailable"
            )
            trial(str(first))
            result["status"] = "patch smoke tests passed, installation review needed"
    except Exception:
        pass
    return result


def report():
    try:
        return json.loads(STATUS.read_bytes())
    except (ValueError, OSError):
        return {"status": "check pending"}


def monitor():
    while True:
        try:
            previous = report()
            checked = (
                datetime.fromisoformat(previous["checked"]).timestamp()
                if previous.get("checked")
                else 0
            )
            if (
                previous.get("installed") != version("Pillow")
                or time.time() - checked >= 86400
                or checked > time.time()
            ):
                current = check()
                STATUS.parent.mkdir(exist_ok=True, parents=True)
                with tempfile.NamedTemporaryFile(dir=STATUS.parent, delete=False) as f:
                    f.write(json.dumps(current).encode())
                os.replace(f.name, STATUS)
        except Exception:
            pass
        time.sleep(3600)
