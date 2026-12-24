"""Isolated local microbenchmarks with a slow reference implementation for equivalence."""

import json
import sqlite3
import statistics
import tempfile
import time
from pathlib import Path

import cadquery as cq
import psutil
import trimesh
from media import extract, run
from PIL import Image
from print_review import mesh_review
from project_groups import group_jobs


def baseline(jobs):
    # Original parent walk, retained as a performance and correctness oracle.
    by_id = {j["id"]: j for j in jobs}
    requests = {k: json.loads(j["request"]) for k, j in by_id.items()}

    def root(key):
        seen = []
        while key in by_id:
            if key in seen:
                return min(seen[seen.index(key) :])
            seen.append(key)
            parent = requests[key].get("parent_job")
            if parent not in by_id:
                return key
            key = parent
        return key

    groups = {}
    for job in sorted(jobs, key=lambda j: (j["created"], j["id"]), reverse=True):
        groups.setdefault(root(job["id"]), []).append(job)
    return groups


def timed(metrics, key, fn, *args, **kwargs):
    start = time.perf_counter()
    result = fn(*args, **kwargs)
    metrics[key] = round((time.perf_counter() - start) * 1000, 3)
    return result


def run_all(folder):
    wall = time.perf_counter()
    cpu = time.process_time()
    data = {}
    for n in (25, 150, 500):
        jobs = [
            dict(id=str(i), created=i, request=json.dumps(dict(parent_job=str(i - 1))))
            for i in range(n)
        ]
        metrics = {}
        assert baseline(jobs) == group_jobs(jobs)
        for method in (baseline, group_jobs):
            timings = []
            for _ in range(3):
                timed(metrics, "ms", method, jobs)
                timings.append(metrics.pop("ms"))
            metrics[method.__name__] = statistics.median(timings)
        data[f"chain_{n}"] = metrics
    for n in (1, 8, 32):
        metrics = {}
        shape = timed(
            metrics,
            "create",
            lambda n=n: (
                cq.Workplane()
                .box(100, 40, 8, centered=False)
                .cut(
                    cq.Workplane()
                    .pushPoints([(5 + (i % 8) * 12, 5 + (i // 8) * 10) for i in range(n)])
                    .circle(2)
                    .extrude(9)
                )
            ),
        )
        revised = timed(metrics, "modify", lambda shape=shape: shape.edges("|Z").fillet(0.6))
        assert revised.val().isValid()
        timed(metrics, "tessellate", revised.val().tessellate, 0.05)
        step = str(folder / "component.step")
        stl = str(folder / "part.stl")
        timed(metrics, "save_step", cq.exporters.export, revised, step)
        reopened = timed(metrics, "load_step", cq.importers.importStep, step)
        assert abs(reopened.val().Volume() - revised.val().Volume()) < 0.0001
        timed(metrics, "export_stl", cq.exporters.export, reopened, stl)
        mesh = timed(metrics, "load_stl", trimesh.load_mesh, stl)
        assert not timed(metrics, "validate", mesh_review, mesh, (100, 40, 8), 0.01)
        metrics["triangles"] = len(mesh.faces)
        data[f"holes_{n}"] = metrics
    db = sqlite3.connect(folder / "demo.sqlite")
    db.execute("create table designs(id integer primary key, payload text)")

    def save():
        with db:
            db.executemany(
                "insert into designs(payload) values(?)",
                [(json.dumps(job),) for job in jobs],
            )

    timed(data, "commit_500", save)
    assert len(timed(data, "read_500", lambda: list(db.execute("select * from designs")))) == 500
    db.close()
    image = folder / "demo.png"
    Image.new("RGB", (3000, 2000), "white").save(image)

    def resize():
        with Image.open(image) as photo:
            photo.thumbnail((800, 800))

    timed(data, "image_thumbnail", resize)
    movie = folder / "demo.mp4"
    run(
        [
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=320x240:rate=10",
            "-t",
            "2",
            "-pix_fmt",
            "yuv420p",
            str(movie),
        ]
    )
    assert timed(data, "decode_video", extract, movie, folder / "frames")["frames"]
    data.update(
        cpu_seconds=round(time.process_time() - cpu, 3),
        wall_seconds=round(time.perf_counter() - wall, 3),
        rss_mb=psutil.Process().memory_info().rss // 1048576,
    )
    return data


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(run_all(Path(tmp)), indent=2))
