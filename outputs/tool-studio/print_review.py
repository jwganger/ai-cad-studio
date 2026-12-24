"""Advisory review against explicit process limits. No defaults or release authority."""

from dataclasses import dataclass
from math import isfinite

import numpy as np
import trimesh


@dataclass(frozen=True)
class Process:
    material: str
    build: tuple[float, float, float]
    nozzle: float
    minimum_wall: float
    bridge: float
    overhang: float
    minimum_contact: float
    hardware_gap: float
    support_fraction: float

    def __post_init__(self) -> None:
        if (
            not self.material.strip()
            or len(self.build) != 3
            or not all(isfinite(v) and v > 0 for v in (*self.build, self.nozzle, self.minimum_wall))
            or not all(
                isfinite(v) and v >= 0
                for v in (
                    self.bridge,
                    self.overhang,
                    self.minimum_contact,
                    self.hardware_gap,
                    self.support_fraction,
                )
            )
            or self.overhang > 90
            or self.support_fraction > 1
        ):
            raise ValueError("Invalid process limits")


def intersection_review(mesh: trimesh.Trimesh, budget: int = 2000000) -> str:
    """Sweep a broad phase, then check nonadjacent triangles. Bound dense scans."""
    from vtkmodules.vtkCommonDataModel import vtkTriangle

    if mesh.is_empty or not np.isfinite(mesh.vertices).all():
        raise ValueError("Invalid mesh")
    triangles = mesh.triangles
    low = triangles.min(axis=1)
    high = triangles.max(axis=1)
    axis = int(np.argmax(mesh.extents))
    order = low[:, axis].argsort()
    starts = low[order, axis]
    ends = np.searchsorted(starts, high[order, axis], side="right")
    faces = mesh.faces
    for k, i in enumerate(order):
        candidates = order[k + 1 : ends[k]]
        budget -= len(candidates)
        if budget < 0:
            return "incomplete"
        overlap = ((low[candidates] <= high[i]) & (high[candidates] >= low[i])).all(axis=1)
        for j in candidates[overlap]:
            if any(v in faces[i] for v in faces[j]):
                continue
            if vtkTriangle.TrianglesIntersect(*triangles[i], *triangles[j]):
                return "crossing"
    return "no nonadjacent crossing detected"


def mesh_review(
    mesh: trimesh.Trimesh,
    expected: tuple[float, float, float],
    tolerance: float,
    expected_bodies: int = 1,
) -> list[str]:
    if (
        not isinstance(mesh, trimesh.Trimesh)
        or mesh.is_empty
        or not np.isfinite(mesh.vertices).all()
    ):
        raise ValueError("Missing or invalid triangles")
    if (
        len(expected) != 3
        or not all(isfinite(n) and n > 0 for n in expected)
        or not isfinite(tolerance)
        or tolerance < 0
        or type(expected_bodies) is not int
        or expected_bodies < 1
    ):
        raise ValueError("Invalid comparison")
    issues = []
    if not mesh.is_watertight:
        issues.append("open or non-manifold edges")
    if not mesh.is_winding_consistent or mesh.volume <= 0:
        issues.append("check normals")
    if not mesh.nondegenerate_faces().all():
        issues.append("degenerate triangles")
    if not mesh.unique_faces().all():
        issues.append("duplicate triangles")
    if mesh.body_count != expected_bodies:
        issues.append("check disconnected bodies or internal shells")
    if not np.allclose(mesh.extents, expected, rtol=0, atol=tolerance):
        issues.append("check units, orientation and dimensions")
    if not issues:
        import manifold3d as md

        solid = md.Manifold(
            md.Mesh(
                np.ascontiguousarray(mesh.vertices, dtype=np.float32),
                np.ascontiguousarray(mesh.faces, dtype=np.uint32),
            )
        )
        if solid.status() != md.Error.NoError:
            issues.append("solid reconstruction failed")
        elif hasattr(solid, "genus") and solid.genus() < 0 and expected_bodies == 1:
            issues.append("check topology")
    return issues


def review(
    mesh: trimesh.Trimesh,
    profile: Process,
    observed: dict[str, float],
    allowed_materials: set[str],
) -> dict:
    findings = []
    if profile.material not in allowed_materials:
        findings.append("Check approved material")
    if any(a > b for a, b in zip(mesh.extents, profile.build, strict=True)):
        findings.append("Reorient or split to fit bed")
    bottom = mesh.bounds[0, 2]
    on_bed = np.max(mesh.triangles[:, :, 2], axis=1) <= bottom + 1e-6
    contact = float(mesh.area_faces[on_bed].sum())
    if contact < profile.minimum_contact:
        findings.append("Increase bed contact")
    risk = (mesh.face_normals[:, 2] < -np.sin(np.deg2rad(profile.overhang))) & ~on_bed
    fraction = float(mesh.area_faces[risk].sum() / mesh.area) if mesh.area else 1.0
    if fraction > profile.support_fraction:
        findings.append("Inspect downward faces, chamfer or reorient")
    limits = {
        "wall": profile.minimum_wall,
        "feature": profile.nozzle,
        "hardware_gap": profile.hardware_gap,
        "bridge": profile.bridge,
        "cross_layer_load": 0,
        "sharp_transition": 0,
        "assembly_interference": 0,
    }
    missing = sorted(set(limits) - observed.keys())
    for name, limit in limits.items():
        if name not in observed:
            continue
        value = observed[name]
        if isinstance(value, bool) or not isfinite(value) or value < 0:
            raise ValueError("Invalid observation")
        if value < limit if name in ("wall", "feature", "hardware_gap") else value > limit:
            findings.append(name)
    return dict(
        contact_mm2=contact,
        downward_fraction=fraction,
        review=findings,
        unknown=missing,
        production_approved=False,
    )


def inspect_file(path, expected, tolerance):
    if path.suffix.lower() != ".stl" or not path.is_file():
        raise ValueError("Select a local STL")
    with path.open("rb") as stream:
        mesh = trimesh.load_mesh(stream, file_type="stl")
    issues = mesh_review(mesh, expected, tolerance)
    crossing = intersection_review(mesh)
    return {"issues": issues, "intersection_review": crossing, "production_approved": False}


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser(
        description="Review a trusted local STL against explicit millimetre bounds"
    )
    parser.add_argument("file", type=Path)
    parser.add_argument("--xyz", type=float, nargs=3, required=True)
    parser.add_argument("--tolerance", type=float, required=True)
    args = parser.parse_args()
    result = inspect_file(args.file, tuple(args.xyz), args.tolerance)
    print(json.dumps(result))
    raise SystemExit(
        int(
            bool(result["issues"])
            or result["intersection_review"] != "no nonadjacent crossing detected"
        )
    )
