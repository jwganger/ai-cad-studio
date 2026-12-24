"""Build the dimension fixture from the same published reducer as the cut tests."""

import json
import os
import sys
from pathlib import Path
from unittest.mock import patch


def seed():
    root = Path.cwd()
    sys.path.insert(0, str(root / "outputs/phase3"))
    import app
    from manual_cad import worker
    from tool_store import create, dispatch, read

    assert app.DATA.resolve().parent == root / "work" and not app.DATA.exists()
    assert os.environ.get("DESIGN_PORT") == "8879"
    s = app.store()
    d = create(s, {"name": "Synthetic dimensioned reducer"})
    ops = json.loads(Path("work/circle-cut-fixture.json").read_text())["operations"][:1]
    with patch("manual_cad.threading.Thread") as thread:
        d = dispatch(
            s,
            dict(action="tool_manual", project=d["id"], serial=d["serial"], operations=ops),
        )
    s.close()
    worker(*thread.call_args.kwargs["args"])
    s = app.store()
    d = read(s, d["id"])
    assert d["work"]["status"] == "ready", d["work"]["error"]
    d = dispatch(
        s, dict(action="tool_decide", project=d["id"], serial=d["serial"], decision="keep")
    )
    s.close()
    Path("work/dimension-test-project.txt").write_text(d["id"])


if __name__ == "__main__":
    seed()
