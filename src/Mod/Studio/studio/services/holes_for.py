# SPDX-License-Identifier: LGPL-2.1-or-later
"""Screws and pins make their own holes (PLAN 5.12, docs/adr/0030).

A screw or a pin from the library (studio.services.library) put on a face of a part can cut its own hole there, as
the Hole feature does (it is one: Part Design's, in that part):

- a screw's hole is **threaded** (the screw fastens into this part) to the screw's length, or a **clearance** hole
  (it passes through this part: ISO 273's normal fit, through all); a socket head's **counterbored** so the head is
  flush with the face, unless asked otherwise; a countersunk screw's **countersunk**, its head's cone and angle
  (90°, 82° for an inch screw), always flush;
- a pin's hole is its size, as deep as the pin is long, so the pin is flush.

The part is moved to sit in its hole (a flush head down in its counterbore) and snapped there (its joint made).

**Through several parts** (polish #20, the user's play test: plates held together by screws, a cam on a pin
through both plates): every other part the screw or pin then goes through gets its hole too, where it goes in. A
threaded screw threads into the last part it reaches, through clearance holes in the others, which its head then
clamps (held fast to it, as fasten clamps under a nut); a clearance screw turns in each (a nut clamps them all); a
pin is pressed into the parts at its ends and those between turn on it (a cam between two plates). Other screws and
pins in its way aren't cut.
The hole remembers what it was made for and **follows it**: a screw made again at another size or length
(library.resize) gets its hole made again to match (`follow`).
"""

import FreeCAD

from studio.services import assembly

V = FreeCAD.Vector
FOR = "StudioHoleFor"  # on a hole: the part it was made for
HOW = "StudioHoleHow"  # "threaded", "clearance" or "pin"
FLUSH = "StudioHoleFlush"
AT = "StudioHoleAt"  # where on the face (in the part holding it) and which way in
IN = "StudioHoleIn"
ROLE = "StudioHoleRole"
FASTENERS = ("Socket head screw", "Countersunk screw", "Dowel pin")  # never cut by another going through  # "seat": where it was put (its head's); "through": a part it goes on through
COUNTERBORE = 1.0  # mm wider than the head
CLEARANCE = {  # ISO 273, normal fit (mm), and inch screws' (a 1/32 in looser)
    "M3": 3.4, "M4": 4.5, "M5": 5.5, "M6": 6.6, "M8": 9.0, "M10": 11.0, "M12": 13.5,
}


def ways(part):
    """The holes `part` (from the library) can make: ("threaded", "clearance") for a screw, ("pin",) for a pin."""
    from studio.services import library

    item = getattr(part, library.ITEM, "")
    return {"Socket head screw": ("threaded", "clearance"), "Countersunk screw": ("threaded", "clearance"),
            "Dowel pin": ("pin",)}.get(item, ())


def make(body, part, origin, inward, how=None, flush=True):
    """`part` (a screw or pin from the library) put on `body`'s face at `origin` (in the design) going in along
    `inward`, its hole cut in `body`: `how` ("threaded", "clearance", "pin"; the first it can make when None). The
    part sits in it, snapped (its joint made). Returns the hole."""
    possible = ways(part)
    if not possible:
        raise ValueError(f"{part.Label} makes no hole of its own: screws and pins from the library do")
    how = how or possible[0]
    if how not in possible:
        raise ValueError(f"{part.Label} makes a {' or '.join(possible)} hole, not a {how} one")
    if assembly.part_of(body) != body or body == part:
        raise ValueError("A hole goes in another part of the design")
    # put where it will sit first: the parts it goes through are those in its way there
    library_place(part, V(origin) + V(inward).normalize() * _sink(part, how, flush), inward)
    pierced = _pierced(part, body, origin, inward)
    seat_how = "clearance" if how == "threaded" and pierced else how  # it threads into the last
    hole = _new_hole(body, part, origin, inward, seat_how, flush, "seat")
    _seat(hole)  # before the others' holes: a pin's far end at another's mouth would do as well
    through = []
    for n, (depth, other) in enumerate(pierced):
        last = n == len(pierced) - 1
        other_how = "pin" if how == "pin" else "threaded" if how == "threaded" and last else "clearance"
        through.append(_new_hole(other, part, V(origin) + V(inward).normalize() * depth, inward, other_how, False,
                                 "through"))
    part.Document.recompute()
    for n, other_hole in enumerate(through):
        # a pin is pressed into the parts at its ends, those between turn on it
        _join_through(other_hole, "Rigid" if how == "pin" and n == len(through) - 1 else None)
    if how == "pin" and pierced:
        _hold(part, body)
    if how == "threaded" and pierced:  # its head clamps what it passes through onto the part it threads into
        _clamp_above(part, [body] + [other for _, other in pierced[:-1]])
    return hole


def library_place(part, origin, inward):
    from studio.services import library

    library.place_at(part, origin, inward)


def _sink(part, how, flush):
    """How far below the face a part's root sits: a flush or countersunk head's height; 0 for a pin."""
    from studio.services import library

    if how == "pin" or not (flush or library.is_countersunk(part)):
        return 0.0
    return library.screw_of(part).height


def _reach(part):
    """(its shank's radius, how far its shank goes from its root): a screw's thread, a pin."""
    from studio.services import library

    size, length = getattr(part, library.SIZE), getattr(part, library.LENGTH).Value
    if getattr(part, library.ITEM) == "Dowel pin":
        return library.pin_diameter(size) / 2, length
    screw = library.screw_of(part)
    return screw.d / 2, length - screw.height if library.is_countersunk(part) else length


def _pierced(part, body, origin, inward):
    """[(depth below the face where it goes in, part)] of the other parts the part's shank goes through, nearest
    first."""
    import Part

    radius, reach = _reach(part)
    into = V(inward).normalize()
    root = part.getGlobalPlacement().Base
    frame = FreeCAD.Placement(root, FreeCAD.Rotation(V(0, 0, 1), into))
    shank = Part.makeCylinder(radius * 0.98, reach)  # a hair thinner: a part it only touches isn't gone through
    shank.Placement = frame
    found = []
    from studio.services import library

    for other in assembly.parts(part.Document):
        if other in (part, body) or getattr(other, library.ITEM, "") in FASTENERS:
            continue
        shape = Part.getShape(other)
        if shape.isNull() or not shape.Solids or not shape.BoundBox.isValid() or                 not shape.BoundBox.intersect(shank.BoundBox):
            continue  # nothing solid there (a part emptied by Ctrl+Z)
        common = shank.common(shape)
        if common.isNull() or common.Volume < 1e-3:
            continue
        local = common.copy()
        local.Placement = frame.inverse().multiply(local.Placement)
        found.append(((root - V(origin)).dot(into) + local.BoundBox.ZMin, other))
    return sorted(found, key=lambda pair: pair[0])


def _new_hole(body, part, origin, inward, how, flush, role):
    """A hole in `body` for `part`, at `origin` (in the design) going in along `inward`, fitted."""
    import Part

    local = body.getGlobalPlacement().inverse()
    at, into = local.multVec(origin), local.Rotation.multVec(V(inward)).normalize()
    sketch = body.newObject("Sketcher::SketchObject", "HoleSketch")
    sketch.MapMode = "Deactivated"
    sketch.Placement = FreeCAD.Placement(at, FreeCAD.Rotation(V(0, 0, 1), into * -1))  # facing out of the face
    sketch.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 1.0))
    hole = body.newObject("PartDesign::Hole", "Hole")
    hole.Profile = sketch
    # global: the part is outside this one (a plain link there made FreeCAD warn "links are out of scope" at every
    # recompute, popping up for the user)
    for kind, name, text in (("App::PropertyLinkGlobal", FOR, "The screw or pin this hole was made for"),
                             ("App::PropertyString", HOW, "threaded, clearance or pin"),
                             ("App::PropertyBool", FLUSH, "The head flush with the face (counterbored)"),
                             ("App::PropertyVector", AT, "Where on the face, in the part"),
                             ("App::PropertyVector", IN, "Which way in, in the part"),
                             ("App::PropertyString", ROLE, "seat (where it was put) or through (a part it goes on "
                                                           "through)")):
        hole.addProperty(kind, name, "Studio", f"A hole made for a screw or pin (PLAN 5.12): {text}")
        hole.setEditorMode(name, 2)
    setattr(hole, FOR, part)
    setattr(hole, HOW, how)
    setattr(hole, FLUSH, bool(flush))
    setattr(hole, AT, at)
    setattr(hole, IN, into)
    setattr(hole, ROLE, role)
    _fit(hole)
    return hole


def _through(hole):
    return getattr(hole, ROLE, "seat") == "through"


def _join_through(hole, kind=None):
    """The part joined to a part it goes through, where it goes in: fastened into a threaded hole, turning in a
    clearance or pin hole, or `kind` (nothing moves)."""
    from dataclasses import replace

    import Part

    from studio.services import blocks, fasten, snap

    part, body = getattr(hole, FOR), hole.getParentGeoFeatureGroup()
    place = body.getGlobalPlacement()
    at, into = place.multVec(getattr(hole, AT)), place.Rotation.multVec(getattr(hole, IN))
    spot = _edge_at(body, Part.getShape(body), at)
    if spot is None:
        return None
    how = getattr(hole, HOW)
    if how == "pin":
        ends = [p for p in blocks.found(part) if p.kind == "pin" and p.spot is not None]
        if not ends:
            return None
        male = replace(ends[0], origin=at, direction=V(into))
        female = blocks.Point("hole", hole.Diameter.Value, at, V(into) * -1, spot=spot)
    else:
        thread = fasten.thread_of(part)
        if thread is None:
            return None
        male = replace(thread, origin=at)
        female = blocks.Point("threaded hole" if how == "threaded" else "hole",
                              thread.size if how == "threaded" else hole.Diameter.Value, at, V(into) * -1, spot=spot)
    kind = kind or snap.joint_for(male, female)
    return snap.join(kind, body, female, part, male) if kind is not None else None


def _hold(part, body):
    """The part's seat in `body` made fast (Rigid) where it is: a pin pressed in."""
    from studio.services import joints, snap

    made = assembly.assembly_of(part.Document)
    for joint in list(assembly.joint_group(made).Group):
        if snap.is_snapped(joint) and joints._joins(joint) == {part, body} and joint.StudioSnapKind != "Rigid":
            fixed, hole, moving, end = snap._made_from(joint)
            if hole is None or end is None:
                continue
            part.Document.removeObject(joint.Name)
            snap.join("Rigid", fixed, hole, moving, end)


def _edge_at(body, shape, center):
    """(body, [a round edge centered at `center`]), the smallest: the hole's own edge where the part goes in."""
    best = None
    for n, edge in enumerate(shape.Edges, 1):
        curve = edge.Curve
        if curve.TypeId == "Part::GeomCircle" and (curve.Center - center).Length < 1e-4:
            if best is None or curve.Radius < best[0]:
                best = (curve.Radius, n)
    if best is None:
        return None
    from studio.services import blocks

    return body, [blocks._sub(body, f"Edge{best[1]}")]


def _clamp_above(part, parts):
    from studio.services import fasten

    thread = fasten.thread_of(part)
    if thread is not None:
        fasten._clamp(part, thread, parts)


def holes_for(part):
    """The holes made for `part`."""
    return [o for o in part.Document.Objects if o.TypeId == "PartDesign::Hole" and getattr(o, FOR, None) == part]


def follow(part):
    """Every hole made for `part` made again to fit it as it is now (after library.resize), and the part seated."""
    holes = holes_for(part)
    for hole in holes:  # where it sits first: a hole it goes through is as deep as it reaches from there
        if not _through(hole):
            _fit(hole)
            _seat(hole)
    for hole in holes:
        if _through(hole):
            _fit(hole)
    threaded_through = [h for h in holes if _through(h) and getattr(h, HOW) == "threaded"]
    if threaded_through:
        held = [h.getParentGeoFeatureGroup() for h in holes if getattr(h, HOW) != "threaded"]
        _clamp_above(part, held)


def _fit(hole):
    """The hole's size, depth and counterbore from what it was made for."""
    from studio.services import library, shaft_threads

    part, how = getattr(hole, FOR), getattr(hole, HOW)
    size = getattr(part, library.SIZE)
    length = getattr(part, library.LENGTH).Value
    flush = getattr(hole, FLUSH)
    through = _through(hole)
    if through:  # as deep as the part reaches from where it goes in here
        body = hole.getParentGeoFeatureGroup()
        place = body.getGlobalPlacement()
        at, into = place.multVec(getattr(hole, AT)), place.Rotation.multVec(getattr(hole, IN))
        _, reach = _reach(part)
        tip = part.getGlobalPlacement().multVec(V(0, 0, reach))
        length = max(0.1, (tip - at).dot(into))
    if how == "pin":
        hole.Threaded = False
        hole.Diameter = library.pin_diameter(size)
        hole.DepthType = "Dimension"
        hole.Depth = length
        hole.HoleCutType = "None"
        hole.DrillPoint = "Flat"
    else:
        screw = library.screw_of(part)
        countersunk = library.is_countersunk(part)
        if how == "threaded":
            standard, name = shaft_threads.nearest(screw.d, library.units_of(size))
            hole.Threaded = True
            hole.ThreadType = standard
            hole.ThreadSize = name
            hole.DepthType = "Dimension"
            # a countersunk screw's length is overall, from the face; a socket head's under its head
            hole.Depth = length if through or countersunk else length + (screw.height if flush else 0.0)
        else:
            hole.Threaded = False
            hole.Diameter = CLEARANCE.get(size, screw.d + 0.8)
            hole.DepthType = "ThroughAll"
        if through:  # the head is in the part it was put on
            hole.HoleCutType = "None"
        elif countersunk:  # the head's own cone: it fits it, flush
            hole.HoleCutType = "Countersink"
            hole.HoleCutCountersinkAngle = screw.angle
            hole.HoleCutDiameter = screw.head
            hole.HoleCutDepth = 0.0
        elif flush:
            hole.HoleCutType = "Counterbore"
            hole.HoleCutDiameter = screw.head + COUNTERBORE
            hole.HoleCutDepth = screw.height
        else:
            hole.HoleCutType = "None"
    hole.Document.recompute()


def _seat(hole):
    """The part it was made for put in it: a flush screw's head down in its counterbore, a pin all the way in;
    snapped there."""
    from studio.services import library, snap

    part = getattr(hole, FOR)
    body = hole.getParentGeoFeatureGroup()
    place = body.getGlobalPlacement()
    at, into = place.multVec(getattr(hole, AT)), place.Rotation.multVec(getattr(hole, IN))
    sink = 0.0
    if getattr(hole, HOW) != "pin" and (getattr(hole, FLUSH) or library.is_countersunk(part)):
        sink = library.screw_of(part).height
    library.place_at(part, at + into * sink, into)
    made = assembly.assembly_of(part.Document)
    for joint in list(assembly.joint_group(made).Group):  # the old seat's joint, if it is made again
        from studio.services import joints

        if joints._joins(joint) == {part, body}:
            part.Document.removeObject(joint.Name)
    if library.is_countersunk(part):
        _join_where_it_sits(part, body, hole, at, into, sink)
    else:
        snap.snap(part, near=1.0, by="root", among=[body])


def _join_where_it_sits(part, body, hole, at, into, sink):
    """A countersunk screw joined where it sits, its thread's root on the hole's axis `sink` below the face. Its
    hole's bore starts above or below that (a countersink narrows to the bore), and isn't a building block mouth
    (the countersink's cone opens it), so the hole's point is made here: at the root, facing out, taking the
    countersink's edge on the face for the joint."""
    import Part

    from studio.services import blocks, fasten, snap

    thread = fasten.thread_of(part)
    threaded = getattr(hole, HOW) == "threaded"
    spot = blocks._spot(body, Part.getShape(body), at, hole.HoleCutDiameter.Value / 2)
    if thread is None or spot is None:
        return None
    mouth = blocks.Point("threaded hole" if threaded else "hole", thread.size if threaded else hole.Diameter.Value,
                         at + into * sink, V(into) * -1, spot=spot)
    kind = snap.joint_for(thread, mouth)
    return snap.join(kind, body, mouth, part, thread) if kind is not None else None
