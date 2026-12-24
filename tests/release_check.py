"""Read-only publication and private promotion checks. Output never includes matches."""

import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

BASE = "dad4824c450903bcb97c90b36840f07ac1af36c5"


def git(*args):
    return subprocess.check_output(["git", *args])


def scan(name, data):
    path = Path(name)
    if (
        path.suffix.lower()
        in {
            ".sqlite",
            ".db",
            ".dpapi",
            ".pem",
            ".key",
            ".pfx",
            ".step",
            ".stp",
            ".stl",
            ".3mf",
            ".f3d",
            ".mp4",
            ".mov",
            ".jpg",
            ".jpeg",
            ".zip",
            ".bak",
        }
        or path.name.startswith(".env")
        and path.name != ".env.example"
    ):
        return "restricted file"
    for pattern in [
        rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
        rb"\b(?:ghp_|github_pat_|sk-proj-|sk-live-|sk-)[A-Za-z0-9_-]{24,}",
        rb"(?i)\b(?:postgres(?:ql)?|mysql)://[^/\s]+:[^\s/]+@",
        rb"\bAKIA[A-Z0-9]{16}\b",
        rb'(?i)(?:api_key|password|client_secret|bridge_token)\s*[:=]\s*["\x27][^"\'\r\n]{24,}["\x27]',
    ]:
        if re.search(pattern, data):
            return "credential review"
    return None


def compare(private):
    counts = Counter()
    changed = git("diff", "--name-only", "-z", BASE, "--", "outputs").decode().split("\0")
    old = set(git("ls-tree", "-r", "--name-only", BASE).decode().splitlines())

    def norm(data):
        return data.replace(b"\r\n", b"\n")

    for name in filter(None, changed):
        target = private / name
        if not target.is_file():
            kind = "missing" if name in old else "new"
        elif norm(target.read_bytes()) == norm(Path(name).read_bytes()):
            kind = "same"
        elif name in old and norm(git("show", BASE + ":" + name)) == norm(target.read_bytes()):
            kind = "base matches"
        else:
            kind = "manual merge"
        if kind in ("missing", "manual merge"):
            print(kind, name)
        counts[kind] += 1
    print(dict(counts))
    return counts


if __name__ == "__main__":
    blocked = 0
    files = git("ls-files", "-z").decode().split("\0")
    for name in filter(None, files):
        issue = scan(name, Path(name).read_bytes())
        if issue:
            print(issue, name)
            blocked += 1
    print("Tracked files", len(files) - 1, "review flags", blocked)
    if len(sys.argv) > 1:
        compare(Path(sys.argv[1]))
    sys.exit(bool(blocked))
