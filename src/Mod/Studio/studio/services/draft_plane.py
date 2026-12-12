# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a draft hinges (engine batch 4, 2026-12-12). FreeCAD's Draft with no neutral plane picked hinges on the global
XY plane: Draft on the cylinder head's spark plug boss, 5 in above it, tilted the sides about a line far below and gave
an invalid solid (and everything after it failed). Inventor's Face Draft hinges where the faces meet the part: the flat
face they stand on. Of the flat faces beside the first face drafted, square to it, the biggest: a boss's base rather
than its top, a block's bottom rather than its neighbouring sides."""


def neutral_face(shape, face_names):
    """The name ("Face3") of the flat face of `shape` the faces `face_names` stand on, or None."""
    if not face_names:
        return None
    try:
        first = shape.getElement(face_names[0])
    except Exception:
        return None
    first_normal = _normal(first) if first.Surface.TypeId == "Part::GeomPlane" else None
    best, best_area = None, 0.0
    for number, face in enumerate(shape.Faces, 1):
        name = f"Face{number}"
        if name in face_names or face.Surface.TypeId != "Part::GeomPlane":
            continue
        if not any(edge.isSame(other) for edge in face.Edges for other in first.Edges):
            continue
        if first_normal is not None and abs(_normal(face).dot(first_normal)) > 1e-6:
            continue  # not square to it
        if face.Area > best_area:
            best, best_area = name, face.Area
    return best


def _normal(face):
    u0, u1, v0, v1 = face.ParameterRange
    return face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)
