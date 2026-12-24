"""Measured planar references and relationships in a manual CAD history."""
import math


def anchor(face):
    if not face.get("normal"):
        raise ValueError("This relationship requires a planar face")
    return {key: face[key] for key in ("body", "id", "normal", "descriptor")}


def locate(reference, rows):
    """Allow motion along the normal. Require a unique matching footprint."""
    normal = reference["normal"]
    desc = reference["descriptor"]
    candidates = []
    for face in rows:
        if face["body"] != reference["body"] or not face.get("normal"):
            continue
        if math.dist(normal, face["normal"]) > .00001:
            continue
        if face["id"] == reference["id"]:
            return face
        actual = face["descriptor"]
        delta = [a-b for a,b in zip(actual["center"], desc["center"])]
        travel = sum(n*d for n,d in zip(normal,delta))
        shift = [n*travel for n in normal]
        if (math.dist(delta,shift) < .0001 and abs(actual["area"]-desc["area"]) < .0001
            and all(abs(a-b-s)<.0001 for a,b,s in zip(actual["bounds"],desc["bounds"],shift*2))):
            candidates.append(face)
    if len(candidates) != 1:
        raise ValueError("Cannot uniquely track the planar face on "+reference["body"]+". Rebind the reference.")
    return candidates[0]


def gap(source, destination):
    if abs(sum(a*b for a,b in zip(source["normal"],destination["normal"]))) < .999999:
        raise ValueError("The reference planes must be parallel")
    return sum(n*(b-a) for n,a,b in zip(source["normal"], source["descriptor"]["center"], destination["descriptor"]["center"]))


def solve(bodies, links):
    from manual_geometry import (TopExp_Explorer, TopAbs_FACE, TopoDS, face_description,
                                 face_descriptor, planar_surface_frame, extrude_face)
    def measure(ref):
        rows = []
        it = TopExp_Explorer(bodies[ref["body"]], TopAbs_FACE)
        while it.More():
            f = TopoDS.Face_s(it.Current())
            frame = planar_surface_frame(f)
            if frame:
                normal = [(-v if frame["reversed"] else v) for v in frame["normal"]]
                rows.append(dict(id=face_descriptor(f), descriptor=face_description(f), body=ref["body"], normal=normal))
            it.Next()
        return locate(ref, rows)
    # Dependencies run driver first. Reject loops and conflicting assignments.
    remaining = list(links)
    drivers = [(op["source"]["body"],op["source"]["id"]) for op in remaining]
    if len(set(drivers)) != len(drivers):
        raise ValueError("A face may have only one alignment driver")
    while remaining:
        for op in remaining:
            dest = op["destination"]
            if (dest["body"],dest["id"]) not in drivers:
                break
        else:
            raise ValueError("Face alignment relationships form a cycle")
        source = measure(op["source"])
        distance = gap(source,measure(dest))
        if abs(distance) > .0001:
            ident = source["body"]
            bodies[ident],_ = extrude_face(bodies[ident],dict(face=source["id"],distance=distance))
        remaining.remove(op)
        drivers.remove((op["source"]["body"],op["source"]["id"]))
    for op in links:
        if abs(gap(measure(op["source"]),measure(op["destination"]))) > .0001:
            raise ValueError("Another constraint disturbed "+op["name"])
