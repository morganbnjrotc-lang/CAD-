# SPDX-License-Identifier: LGPL-2.1-or-later
"""Nuts and washers on a screw, tightened (PLAN 5.12; the user, 2026-12-05: washers and nuts "default to the
appropriate size when going onto a fastener", and "the nuts/bolts clamp down like they would in real life").

`onto(screw, item)` puts a hex nut or a washer on a screw made from the library, or on a part's own thread (a Thread
on a shaft: the engine's crankshaft's end, batch 8; its first one):
- in the screw's size (or the size given, if it fits the screw: a nut its thread, a washer's hole round it); a nut on
  a part's own thread has that thread (3/8-24, fine: not the library's coarse one);
- on its thread, run down from the screw's end till it seats on whatever is there: the part the screw comes out
  of, a washer or nut already on it, else the screw's head (what is round the thread, between the screw and the
  nut's or washer's outside, farthest down it);
- fastened on the screw (a Rigid joint, frames where it is: nothing moves);
- what the screw goes through is clamped, as a tightened nut does: the screw's turning joint (Revolute, a screw
  through a plain hole, from a snap) with each part it goes through is made fastened, and a part it goes through
  with no joint to it gets one; nothing moves. Joints the user made by hand are left as they are.
A screw too short for it there is refused, saying how much comes out; nothing is made.

`screw_at(doc, origin, direction)`: the library screw whose thread lies along `direction` through `origin` (as at a
picked sketch point a screw was put at), or None.
"""

from dataclasses import replace

import FreeCAD

from studio.services import assembly, blocks, joints, library, snap

V = FreeCAD.Vector
ONTO = ("Hex nut", "Washer")
SCREWS = ("Socket head screw", "Countersunk screw")
SQUARE = 1e-3  # how far from parallel (the sine) two axes may be
TOUCH = 1e-6  # mm


def is_library_screw(part):
    return part is not None and library.is_library_part(part) and getattr(part, library.ITEM) in SCREWS


def own_thread(part):
    """The first Thread on a shaft of `part`, a part of the design's own (not the library's), or None."""
    from studio.services import threads

    if part is None or library.is_library_part(part):
        return None
    return next((f for f in getattr(part, "Group", []) if threads.is_shaft_thread(f)), None)


def is_screw(part):
    """Whether `part` takes a nut or a washer: a library screw, or a part with a thread of its own."""
    return is_library_screw(part) or own_thread(part) is not None


def thread_of(screw):
    """The screw's thread as a building block point: its root, under the head (a part's own: the end of its round
    face away from where the thread is), pointing to its end; `depth` its length."""
    found = [p for p in blocks.found(screw) if p.kind == "screw" and p.spot is not None]
    if len(found) < 2 or is_library_screw(screw):
        return found[0] if found else None
    threaded = _threaded_middle(screw)  # a rod loose at both ends: a point at each
    return min(found, key=lambda p: (p.origin + p.direction * p.depth - threaded).Length)


def _threaded_middle(part):
    """The middle of the part's own thread, on its axis, in the design."""
    from studio.services import shaft_threads

    thread = own_thread(part)
    feature, (name,) = thread.Face[0], thread.Face[1][:1]
    face = feature.Shape.getElement(name)
    start, end = shaft_threads.span(thread, face)
    surface = face.Surface
    return part.getGlobalPlacement().multVec(surface.Center + surface.Axis * ((start + end) / 2))


def size_of(screw):
    """The library size of a nut or washer for `screw`: a library screw's own, or its thread's ("3/8"; "M8" for
    "M8x1.25")."""
    if is_library_screw(screw):
        return getattr(screw, library.SIZE)
    return own_thread(screw).ThreadSize.split("x")[0]


def _head(screw):
    return library.screw_of(screw).height if is_library_screw(screw) else 0.0


def threads(doc):
    """[(screw, its thread)] of the design's library screws (to look up many spots at once)."""
    found = []
    for part in assembly.parts(doc):
        if is_screw(part):
            thread = thread_of(part)
            if thread is not None:
                found.append((part, thread))
    return found


def screw_at(doc, origin, direction, among=None):
    """`among`: `threads(doc)`, if already found."""
    way = V(direction)
    if way.Length < TOUCH:
        return None
    way.normalize()
    for part, thread in threads(doc) if among is None else among:
        if thread.direction.cross(way).Length > SQUARE:
            continue
        apart = origin - thread.origin
        along = apart.dot(thread.direction)
        head = _head(part)
        if apart.cross(thread.direction).Length <= max(0.5, thread.size / 2) and \
                -head - 0.5 <= along <= thread.depth + 0.5:
            return part
    return None


def onto(screw, item, size=None):
    """A `item` ("Hex nut", "Washer") of `size` (None: the screw's) on `screw`, run down tight; returns it."""
    if item not in ONTO:
        raise ValueError(f"What goes on a screw is a hex nut or a washer, not a {item.lower()}")
    if not is_screw(screw):
        raise ValueError(f"{screw.Label} has no thread: a nut or washer goes on a screw, or on a part's Thread")
    thread = thread_of(screw)
    if thread is None:
        raise ValueError(f"{screw.Label} has no thread to go on")
    size = size_of(screw) if size is None else size
    inside, outside, thick = _fits(screw, thread, item, size)
    seat, on, through = _seat(screw, thread, inside, outside)
    out = thread.depth - seat
    what = "nut" if item == "Hex nut" else "washer"
    if out < thick - TOUCH:
        units = library.units_of(size)
        if out <= TOUCH:
            raise ValueError(f"{screw.Label} ends inside {on.Label}: none of its thread comes out for a {what}. "
                             f"Pick a longer screw")
        raise ValueError(f"{screw.Label} comes {_length(out, units)} out of {on.Label if on else 'its head'}: too "
                         f"short for a {_length(thick, units)} {what}. Pick a longer screw")
    part = library.make(screw.Document, item, size)
    if item == "Hex nut" and not is_library_screw(screw):
        _thread_as(part, own_thread(screw))
    at = thread.origin + thread.direction * seat
    library.place_at(part, at, thread.direction)  # made pointing up from z = 0: its underside on the seat
    mouth = _mouth(part, at, thread.direction * -1)
    if mouth is None:
        raise ValueError(f"The {part.Label} has no hole facing up the screw at {at}")
    snap.join("Rigid", screw, replace(thread, origin=at), part, mouth)
    _clamp(screw, thread, through)
    return part


def _fits(screw, thread, item, size):
    """(the screw's radius, the nut's or washer's outside radius, its thickness), or a refusal: a nut must be the
    screw's thread, a washer's hole must take it."""
    d = library.screw_of(screw).d if is_library_screw(screw) else thread.size
    if item == "Hex nut":
        if size != size_of(screw):
            raise ValueError(f"A {size} nut doesn't fit {screw.Label}: its thread takes a {size_of(screw)} nut")
        if size not in library.ITEMS["Hex nut"]:
            raise ValueError(f"The library has no hex nut for {screw.Label}'s {own_thread(screw).ThreadSize} thread")
        row = library._row(library.NUTS, size)
        return d / 2, row.flats / 2, row.height
    if size not in library.ITEMS["Washer"]:
        raise ValueError(f"The library has no {size} washer")
    row = library._row(library.WASHERS, size)
    if row.inner < d:
        raise ValueError(f"A {size} washer's hole is too small for {screw.Label}")
    return d / 2, row.outer / 2, row.thick


def _thread_as(nut, thread):
    """The nut's threaded hole made the shaft `thread`'s: its standard and size (a 3/8-24 shaft takes a 3/8-24 nut)."""
    hole = next((f for f in nut.Group if f.TypeId == "PartDesign::Hole" and f.Threaded), None)
    if hole is None or hole.ThreadType == thread.ThreadType:
        return
    hole.ThreadType = thread.ThreadType
    hole.ThreadSize = thread.ThreadSize
    nut.Document.recompute()


def _seat(screw, thread, inside, outside):
    """How far down the thread (mm from its root) a nut or washer coming from the screw's end stops; the part it
    stops on (None: the head); every part round the thread there (what the screw goes through)."""
    import Part

    frame = FreeCAD.Placement(thread.origin, FreeCAD.Rotation(V(0, 0, 1), thread.direction))
    ring = Part.makeCylinder(outside, thread.depth).cut(Part.makeCylinder(inside, thread.depth))
    ring.Placement = frame
    seat, on, through = 0.0, None, []
    for part in assembly.parts(screw.Document):
        if part == screw:
            continue
        shape = Part.getShape(part)
        if shape.isNull() or not shape.BoundBox.intersect(ring.BoundBox):
            continue
        common = ring.common(shape)
        if common.isNull() or common.Volume < TOUCH:
            continue
        local = common.copy()
        local.Placement = frame.inverse().multiply(local.Placement)
        through.append(part)
        if local.BoundBox.ZMax > seat:
            seat, on = local.BoundBox.ZMax, part
    return seat, on, through


def _mouth(part, at, facing):
    for point in blocks.found(part):
        if point.kind in ("hole", "threaded hole") and point.spot is not None and \
                (point.origin - at).Length < 1e-4 and point.direction.dot(facing) > 1 - SQUARE:
            return point
    return None


def _clamp(screw, thread, through):
    made = assembly.assembly_of(screw.Document)
    for part in through:
        between = [j for j in assembly.joint_group(made).Group
                   if hasattr(j, "JointType") and joints._joins(j) == {screw, part}]
        for joint in list(between):
            if snap.is_snapped(joint) and joint.StudioSnapKind == "Revolute":  # it turned in its hole: clamped now
                screw.Document.removeObject(joint.Name)
                between.remove(joint)
        if between:  # fastened already (a threaded hole, a nut), or a joint the user made
            continue
        entry = _entry(part, thread)
        if entry is not None:
            along = (entry.origin - thread.origin).dot(thread.direction)
            snap.join("Rigid", part, entry, screw, replace(thread, origin=thread.origin + thread.direction * along))


def _entry(part, thread):
    """`part`'s hole the screw goes into (its mouth facing the screw's head, on the screw's axis), or None. A
    countersunk hole's bore isn't a building block mouth (its cone opens it): then its round edge nearest the head
    on the axis, as a mouth there."""
    for point in blocks.points(part):
        if point.kind not in ("hole", "threaded hole") or point.spot is None:
            continue
        if point.direction.dot(thread.direction) > -1 + SQUARE:
            continue
        if (point.origin - thread.origin).cross(thread.direction).Length < 1e-3:
            return point
    import Part

    best = None
    for n, edge in enumerate(Part.getShape(part).Edges, 1):
        curve = blocks.circle_of(edge)
        if curve is None or (curve.Center - thread.origin).cross(thread.direction).Length > 1e-3:
            continue
        along = (curve.Center - thread.origin).dot(thread.direction)
        if best is None or along < best[0]:
            best = (along, n, V(curve.Center))
    if best is None:
        return None
    return blocks.Point("hole", thread.size * 1.1, best[2], thread.direction * -1,
                        spot=(part, [blocks._sub(part, f"Edge{best[1]}")]))


def _length(mm, units):
    return f"{round(mm / library.IN, 3):g} in" if units == "inches" else f"{round(mm, 2):g} mm"
