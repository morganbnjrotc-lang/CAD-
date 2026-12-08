# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch started on a face shows that face's edges, like Fusion.

The user, 2026-12-07: "when starting a sketch on an already existing face, that face's geometry should already be
projected like in Fusion." Before, the engine's deck plate began with Project and two clicks on the rim's corners.

`project_face(sketch)` projects each edge of the face the sketch is on (`face_of`) as reference geometry: FreeCAD's
external geometry, not defining, so it isn't part of the sketch's shape (what Extrude takes) but can be snapped to
and dimensioned from, as Project by hand gives. Edges already projected aren't added again. The caller recomputes.
"""

import re

SKETCH = "Sketcher::SketchObject"
_FACE = re.compile(r"^Face\d+$")
_EDGE = re.compile(r"(Edge\d+)$")


def face_of(sketch):
    """(object, "FaceN") when the sketch lies on one face of a shape, or None (a plane, nothing, several)."""
    if getattr(sketch, "TypeId", "") != SKETCH or sketch.MapMode != "FlatFace":
        return None
    support = sketch.AttachmentSupport
    if len(support) != 1:
        return None
    obj, subs = support[0]
    subs = [s for s in subs if s]
    if len(subs) != 1 or not _FACE.match(subs[0]) or getattr(obj, "Shape", None) is None:
        return None
    return obj, subs[0]


def _projected(sketch, obj):
    """The short names ("Edge3") of `obj`'s edges the sketch already has."""
    names = set()
    for linked, subs in sketch.ExternalGeometry:
        if linked == obj:
            for sub in subs:
                found = _EDGE.search(sub)
                if found:
                    names.add(found.group(1))
    return names


def project_face(sketch) -> int:
    """Projects the edges of the face the sketch is on; how many were added."""
    found = face_of(sketch)
    if found is None:
        return 0
    obj, face_name = found
    shape = obj.Shape
    face = shape.getElement(face_name)
    already = _projected(sketch, obj)
    added = 0
    for edge in face.Edges:
        index = next((i for i, e in enumerate(shape.Edges) if e.isSame(edge)), None)
        if index is None:
            continue
        name = f"Edge{index + 1}"
        if name in already:
            continue
        sketch.addExternal(obj.Name, name, False, False)  # reference (not defining), a projection
        already.add(name)
        added += 1
    return added
