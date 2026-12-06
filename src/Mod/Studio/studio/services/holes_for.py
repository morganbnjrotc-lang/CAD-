# SPDX-License-Identifier: LGPL-2.1-or-later
"""Screws and pins make their own holes (PLAN 5.12, docs/adr/0030).

A screw or a pin from the library (studio.services.library) put on a face of a part can cut its own hole there, as
the Hole feature does (it is one: Part Design's, in that part):

- a screw's hole is **threaded** (the screw fastens into this part) to the screw's length, or a **clearance** hole
  (it passes through this part: ISO 273's normal fit, through all); either one **counterbored** so the head is
  flush with the face, unless asked otherwise;
- a pin's hole is its size, as deep as the pin is long, so the pin is flush.

The part is moved to sit in its hole (a flush head down in its counterbore) and snapped there (its joint made).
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
COUNTERBORE = 1.0  # mm wider than the head
CLEARANCE = {  # ISO 273, normal fit (mm), and inch screws' (a 1/32 in looser)
    "M3": 3.4, "M4": 4.5, "M5": 5.5, "M6": 6.6, "M8": 9.0, "M10": 11.0, "M12": 13.5,
}


def ways(part):
    """The holes `part` (from the library) can make: ("threaded", "clearance") for a screw, ("pin",) for a pin."""
    from studio.services import library

    item = getattr(part, library.ITEM, "")
    return {"Socket head screw": ("threaded", "clearance"), "Dowel pin": ("pin",)}.get(item, ())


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
    local = body.getGlobalPlacement().inverse()
    at, into = local.multVec(origin), local.Rotation.multVec(V(inward)).normalize()
    sketch = body.newObject("Sketcher::SketchObject", "HoleSketch")
    sketch.MapMode = "Deactivated"
    sketch.Placement = FreeCAD.Placement(at, FreeCAD.Rotation(V(0, 0, 1), into * -1))  # facing out of the face
    import Part

    sketch.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 1.0))
    hole = body.newObject("PartDesign::Hole", "Hole")
    hole.Profile = sketch
    # global: the part is outside this one (a plain link there made FreeCAD warn "links are out of scope" at every
    # recompute, popping up for the user)
    for kind, name, text in (("App::PropertyLinkGlobal", FOR, "The screw or pin this hole was made for"),
                             ("App::PropertyString", HOW, "threaded, clearance or pin"),
                             ("App::PropertyBool", FLUSH, "The head flush with the face (counterbored)"),
                             ("App::PropertyVector", AT, "Where on the face, in the part"),
                             ("App::PropertyVector", IN, "Which way in, in the part")):
        hole.addProperty(kind, name, "Studio", f"A hole made for a screw or pin (PLAN 5.12): {text}")
        hole.setEditorMode(name, 2)
    setattr(hole, FOR, part)
    setattr(hole, HOW, how)
    setattr(hole, FLUSH, bool(flush))
    setattr(hole, AT, at)
    setattr(hole, IN, into)
    _fit(hole)
    _seat(hole)
    return hole


def holes_for(part):
    """The holes made for `part`."""
    return [o for o in part.Document.Objects if o.TypeId == "PartDesign::Hole" and getattr(o, FOR, None) == part]


def follow(part):
    """Every hole made for `part` made again to fit it as it is now (after library.resize), and the part seated."""
    for hole in holes_for(part):
        _fit(hole)
        _seat(hole)


def _fit(hole):
    """The hole's size, depth and counterbore from what it was made for."""
    from studio.services import library, shaft_threads

    part, how = getattr(hole, FOR), getattr(hole, HOW)
    size = getattr(part, library.SIZE)
    length = getattr(part, library.LENGTH).Value
    flush = getattr(hole, FLUSH)
    if how == "pin":
        hole.Threaded = False
        hole.Diameter = library.pin_diameter(size)
        hole.DepthType = "Dimension"
        hole.Depth = length
        hole.HoleCutType = "None"
        hole.DrillPoint = "Flat"
    else:
        screw = library.screw_of(part)
        if how == "threaded":
            standard, name = shaft_threads.nearest(screw.d, library.units_of(size))
            hole.Threaded = True
            hole.ThreadType = standard
            hole.ThreadSize = name
            hole.DepthType = "Dimension"
            hole.Depth = length + (screw.height if flush else 0.0)
        else:
            hole.Threaded = False
            hole.Diameter = CLEARANCE.get(size, screw.d + 0.8)
            hole.DepthType = "ThroughAll"
        if flush:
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
    if getattr(hole, HOW) != "pin" and getattr(hole, FLUSH):
        sink = library.screw_of(part).height
    library.place_at(part, at + into * sink, into)
    made = assembly.assembly_of(part.Document)
    for joint in list(assembly.joint_group(made).Group):  # the old seat's joint, if it is made again
        from studio.services import joints

        if joints._joins(joint) == {part, body}:
            part.Document.removeObject(joint.Name)
    snap.snap(part, near=1.0, by="root")
