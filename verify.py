"""Run portfolio tests from tracked source in a disposable, offline-data workspace."""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parent
py = sys.executable


def run(folder, *args):
    subprocess.run([py, *args], cwd=folder, check=True, timeout=1400)


def browser(folder):
    shutil.copytree(
        root / "outputs/phase2/node_modules/three",
        folder / "outputs/phase2/node_modules/three",
    )
    os.environ.update(
        DESIGN_DATA=str(folder / "work/demo"),
        DESIGN_PORT="8879",
        NODE_PATH=str(root / "outputs/tool-studio/qa/node_modules"),
    )
    os.environ.pop("DESIGN_LAN_IP", None)
    run(folder, "tests/seed.py")
    for attempt in range(2):
        started = time.perf_counter()
        proc = subprocess.Popen([py, "outputs/phase3/app.py"], cwd=folder)
        try:
            for _ in range(150):
                if proc.poll() is not None:
                    raise RuntimeError("Isolated service failed")
                try:
                    with urllib.request.urlopen(
                        "http://127.0.0.1:8879/api/health", timeout=5
                    ) as response:
                        assert json.load(response)["ready"]
                    break
                except OSError:
                    time.sleep(0.2)
            else:
                raise TimeoutError("Startup")
            ident = (folder / "work/dimension-test-project.txt").read_text()
            with urllib.request.urlopen(
                "http://127.0.0.1:8879/api/tool?project=" + ident, timeout=10
            ) as response:
                assert json.load(response)["current"]
            print(
                "Start to verified project (seconds)",
                round(time.perf_counter() - started, 3),
                flush=True,
            )
            if attempt:
                run(folder, "outputs/tool-studio/run_regressions.py")
        finally:
            proc.terminate()
            proc.wait(timeout=10)
    db = sqlite3.connect(folder / "work/demo/record.sqlite")
    try:
        assert db.execute("pragma integrity_check").fetchall() == [("ok",)]
        assert not db.execute("pragma foreign_key_check").fetchall()
    finally:
        db.close()


def main():
    with tempfile.TemporaryDirectory(prefix="studio-qa-") as temp:
        folder = Path(temp).resolve()
        files = subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode().split("\0")
        for name in filter(None, files):
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / name, target)
        for setting in ("DESIGN_PORT", "DESIGN_DATA"):
            os.environ.pop(setting, None)
        os.environ.update(
            OPENAI_API_KEY="",
            DESIGN_LAN_IP="127.0.0.2",
            DESIGN_DISABLE_DAILY="1",
            OneDrive=str(folder / "offline"),
            OneDriveConsumer=str(folder / "offline"),
            PYTHONPATH=os.pathsep.join(
                [str(folder / "outputs/phase1"), os.environ.get("QA_LIB", "")]
            ),
        )
        if "--browser" in sys.argv:
            browser(folder)
        else:
            for name in (
                "phase1/tests",
                "phase2",
                "phase3",
                "phase4",
                "phase5",
                "device-master",
                "tool-studio",
            ):
                run(folder, "tests/portable.py", "outputs/" + name)
            run(folder, "studio-slicer/test_painted_support.py")
            run(folder, "outputs/tool-studio/run_regressions.py", "--native-only")


if __name__ == "__main__":
    main()
