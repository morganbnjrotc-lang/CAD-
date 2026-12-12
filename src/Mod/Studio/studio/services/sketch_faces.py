# SPDX-License-Identifier: LGPL-2.1-or-later
"""The flat face beside an edge, to sketch on (the user, engine batch 3, 2026-12-11: "selecting the brim ... should be
easier"). A click near a thin face (the cylinder's brim, a ring a third of an inch wide) takes its edge, and FreeCAD
starts no sketch on an edge: Studio sketches on the flat face next to it, the one facing the viewer the most."""


def face_beside(shape, edge_name: str, toward):
    """The name ("Face3") of the flat face of `shape` next to its edge `edge_name` that faces `toward` (a vector from the
    part to the viewer) the most; None if `edge_name` is no edge of it or has no flat face beside it."""
    if not edge_name.startswith("Edge"):
        return None
    try:
        edge = shape.getElement(edge_name)
    except Exception:
        return None
    best, best_facing = None, None
    for number, face in enumerate(shape.Faces, 1):
        if face.Surface.TypeId != "Part::GeomPlane" or not any(e.isSame(edge) for e in face.Edges):
            continue
        u0, u1, v0, v1 = face.ParameterRange
        facing = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2).dot(toward)  # outward: the face's orientation counts
        if best is None or facing > best_facing:
            best, best_facing = f"Face{number}", facing
    return best
