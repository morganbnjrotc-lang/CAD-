# SPDX-License-Identifier: LGPL-2.1-or-later
"""Snap together (PLAN 5.9, docs/adr/0027).

A part brought near another snaps where their building block points (studio.services.blocks) fit, and the joint
is made for it:

- a pin into a hole of its size: Revolute, the pin turning in its hole;
- a screw into a threaded hole of its size: Rigid, fastened, its head flush on the face (the screw's point is where
  its threads start, under its head);
- a screw through a plain hole of its size: Revolute;
- a tongue into a slot (or a groove) of its width: Slider, along the slot.

"Of its size": within half a millimeter or a tenth of the hole's size, whichever is more (a screw and a threaded
hole: the same thread size); a screw goes through any plain hole from its own size to a coarse clearance (a quarter
more and half a millimeter: ISO 273's, and an inch screw's 1/32 in, which the tenth missed, so an inch screw in its
clearance hole was never joined). The pin's (screw's, tongue's) point goes to the hole's mouth, the pin pointing in.
A part goes in from the side it is on, its end flush with that face (the user, 2026-12-04: a pin let go over a
plate went in from below and stood up through it; "it should remain flush with the plate unless stated
otherwise"); then the nearest fitting pair wins, within `near` (20 mm, or three times their size). Parts already
joined to each other aren't snapped again.

After a snap (the box the app shows, studio.shell.snap): `adjust` sets how far the part stands out of the face
(0: flush; less than 0: deeper in), `flip` puts it in from the other side of a hole that goes through (`can_flip`).
A snap remembers on its joint what it was made from (hidden properties) for these. The joint is FreeCAD's, its frames set exactly through FreeCAD's joint offsets (on the
spots' own frames), so it follows the parts as they change.
"""

import FreeCAD

from studio.services import assembly, blocks, joints

V = FreeCAD.Vector
MALE = ("pin", "screw", "tongue")
FEMALE = ("hole", "threaded hole", "slot", "groove")
NEAR = 20.0  # mm
NEAR_SIZES = 3.0  # or this many times the points' size


def _fits(male, female):
    return abs(male - female) <= max(0.5, 0.1 * female)


def _passes(screw, hole):
    """A screw goes through a plain hole of its size or any clearance up to a coarse one."""
    return screw - 0.1 <= hole <= screw * 1.25 + 0.5


def joint_for(a, b):
    """The joint two building block points make when snapped (Fusion's kind: "Revolute", "Rigid", "Slider"), or
    None if they don't fit."""
    male, female = (a, b) if a.kind in MALE else (b, a)
    if male.kind not in MALE or female.kind not in FEMALE:
        return None
    if male.kind == "screw" and female.kind == "threaded hole":
        return "Rigid" if abs(male.size - female.size) < 1e-3 else None
    if male.kind == "screw" and female.kind == "hole":
        return "Revolute" if _passes(male.size, female.size) else None
    if male.kind == "pin" and female.kind == "hole":
        return "Revolute" if _fits(male.size, female.size) else None
    if male.kind == "tongue" and female.kind in ("slot", "groove"):
        return "Slider" if _fits(male.size, female.size) else None
    return None


def nearest(part, near=None, by="tip", among=None):
    """(distance, kind, the part's point, the other part, its point) for the nearest fitting pair, or None.
    `near`: how far apart they may be (None: `NEAR` or `NEAR_SIZES` times their size; 0: any distance). `by`:
    "tip", a pin's (screw's, tongue's) end that goes in first is measured to the hole's mouth, as when a part is
    let go over a hole; "root", where it would sit, as when it was put at the hole. `among`: only these parts (a
    screw seated in the part it was put on, not one it goes on through)."""
    doc = part.Document
    made = assembly.assembly_of(doc)
    if made is None:
        return None
    joined = _joined_to(made, part)
    own = [p for p in blocks.points(part) if p.spot is not None]
    middles = {}
    best = None
    for other in assembly.parts(doc) if among is None else among:
        if other == part or other in joined:
            continue
        for theirs in blocks.points(other):
            if theirs.spot is None:
                continue
            for mine in own:
                kind = joint_for(mine, theirs)
                if kind is None:
                    continue
                apart = (_end(mine, by) - _end(theirs, by)).Length
                reach = near if near is not None else max(NEAR, NEAR_SIZES * max(mine.size, theirs.size))
                if reach != 0 and apart > reach:
                    continue
                male_part = part if mine.kind in MALE else other
                if male_part not in middles:
                    middles[male_part] = male_part.Shape.BoundBox.Center
                rank = (_side(middles[male_part], mine, theirs),) + _rank(apart, kind, mine, theirs)
                if best is None or rank < best[0]:
                    best = (rank, apart, kind, mine, other, theirs)
    return None if best is None else best[1:]


def _rank(apart, kind, mine, theirs):
    """Nearest first; at the same distance, a screw fastened in its thread before a head in its counterbore, then
    a pair already pointing at each other."""
    male = mine if mine.kind in MALE else theirs
    fastened = 0 if kind == "Rigid" else 1 if male.kind == "screw" else 2
    facing = 0 if mine.direction.dot(theirs.direction) < -0.5 else 1  # a pin already pointing into the hole
    return (round(apart, 2), fastened, facing)


def _side(middle, mine, theirs):
    """0 when the pin's (screw's, tongue's) part is on the outside of the hole's mouth (its middle beyond the
    face), else how far inside it is: a part goes in from the side it is on."""
    female = theirs if theirs.kind in FEMALE else mine
    beyond = (middle - female.origin).dot(female.direction)
    return round(max(0.0, -beyond), 1)


def _end(point, by):
    if by == "tip" and point.kind in MALE:
        return point.origin + point.direction * point.depth
    return point.origin


def snap(part, near=None, by="tip", among=None):
    """`part` snapped to the nearest fitting building block point of another part (`nearest`): the joint made
    and returned, or None. A grounded part isn't moved."""
    if assembly.is_grounded(part):
        return None
    found = nearest(part, near, by, among)
    if found is None:
        return None
    _, kind, mine, other, theirs = found
    return join(kind, other, theirs, part, mine)


def join(kind, fixed_part, fixed, moving_part, moving):
    """A `kind` joint holding `moving_part`'s point `moving` at `fixed_part`'s point `fixed`: a pin's root at a
    hole's mouth pointing in, a tongue along its slot. `moving_part` moves."""
    import JointObject  # FreeCAD's Assembly
    import UtilsAssembly

    made = assembly.mark(assembly.assembly_of(fixed_part.Document))
    before = (fixed_part.getGlobalPlacement(), moving_part.getGlobalPlacement())  # where the points were found
    refs = {fixed_part.Name: joints._reference(fixed.spot), moving_part.Name: joints._reference(moving.spot)}
    offsets = {fixed_part.Name: _offset(refs[fixed_part.Name], _frame(kind, fixed)),
               moving_part.Name: _offset(refs[moving_part.Name], _frame(kind, moving))}
    joint = assembly.joint_group(made).newObject("App::FeaturePython", kind)
    JointObject.Joint(joint, JointObject.JointTypes.index(joints.KINDS[kind]))
    joint.Label = kind
    first = UtilsAssembly.getMovingPart(refs[fixed_part.Name])
    joint.Offset1 = offsets[fixed_part.Name]  # before the spots: FreeCAD reads both when they are given
    joint.Offset2 = offsets[moving_part.Name]
    was = FreeCAD.Placement(moving_part.Placement)
    joint.Proxy.setJointConnectors(joint, [refs[fixed_part.Name], refs[moving_part.Name]])
    now_first = UtilsAssembly.getMovingPart(joint.Reference1)
    if now_first is not None and first is not None and now_first != first:  # FreeCAD put the free part second
        joint.Offset1, joint.Offset2 = offsets[now_first.Name], offsets[UtilsAssembly.getMovingPart(joint.Reference2).Name]
    made.solve()
    if not _pointing_in(moving_part, was, moving, fixed):  # FreeCAD's solve may turn a symmetric joint round
        joint.Proxy.flipOnePart(joint)
        made.solve()
    _remember(joint, kind, before, fixed, moving, offsets[fixed_part.Name])
    joint.StudioSnapFixed = fixed_part.Name
    return joint


SNAP = (  # on a snap's joint: what it was made from (hidden)
    ("App::PropertyString", "StudioSnapKind", "The joint's kind (Fusion's)"),
    ("App::PropertyString", "StudioSnapFixed", "The part it was snapped to"),
    ("App::PropertyVector", "StudioSnapHole", "Its point (in that part)"),
    ("App::PropertyVector", "StudioSnapHoleDir", "Which way that point faces (in that part)"),
    ("App::PropertyVector", "StudioSnapEnd", "The snapped part's point (in it)"),
    ("App::PropertyVector", "StudioSnapEndDir", "Which way it points (in it)"),
    ("App::PropertyPlacement", "StudioSnapBase", "The joint's frame on the part snapped to, flush"),
    ("App::PropertyFloat", "StudioSnapOffset", "How far it stands out of the face (mm; 0: flush)"),
)


def _remember(joint, kind, before, fixed, moving, base):
    """What `joint` was made from, the points in their parts' own terms (`before`: the parts' places when the
    points were found)."""
    for type_, name, text in SNAP:
        if not hasattr(joint, name):
            joint.addProperty(type_, name, "Studio", f"Snap together (PLAN 5.9): {text}")
            joint.setEditorMode(name, 2)
    to_fixed, to_moving = before[0].inverse(), before[1].inverse()
    joint.StudioSnapKind = kind
    joint.StudioSnapHole = to_fixed.multVec(fixed.origin)
    joint.StudioSnapHoleDir = to_fixed.Rotation.multVec(fixed.direction)
    joint.StudioSnapEnd = to_moving.multVec(moving.origin)
    joint.StudioSnapEndDir = to_moving.Rotation.multVec(moving.direction)
    joint.StudioSnapBase = base
    joint.StudioSnapOffset = 0.0


def is_snapped(joint):
    return bool(getattr(joint, "StudioSnapFixed", ""))


def offset_of(joint):
    """How far a snapped part stands out of the face (mm): 0 flush, less than 0 deeper in."""
    return float(getattr(joint, "StudioSnapOffset", 0.0))


def adjust(joint, offset):
    """The snapped part standing `offset` mm out of the face (0: flush; less than 0: deeper in): along the hole,
    or out of the slot for a tongue."""
    import UtilsAssembly  # FreeCAD's Assembly

    fixed = joint.Document.getObject(joint.StudioSnapFixed)
    shift = V(offset, 0, 0) if joint.StudioSnapKind == "Slider" else V(0, 0, offset)  # a slider's frame: X out
    placed = joint.StudioSnapBase.multiply(FreeCAD.Placement(shift, FreeCAD.Rotation()))
    if UtilsAssembly.getMovingPart(joint.Reference1) == fixed:
        joint.Offset1 = placed
    else:
        joint.Offset2 = placed
    joint.StudioSnapOffset = float(offset)
    assembly.assembly_of(joint.Document).solve()


def can_flip(joint):
    """Whether the snapped part can go in from the other side (the hole or slot goes through)."""
    fixed, hole, _, _ = _made_from(joint)
    return hole is not None and _other_side(fixed, hole) is not None


def flip(joint):
    """The snapped part put in from the other side of its hole (or slot), as far out of that face: the new
    joint, made in place of `joint`."""
    fixed, hole, moving, end = _made_from(joint)
    other = _other_side(fixed, hole) if hole is not None else None
    if other is None or end is None:
        raise ValueError(f"{moving.Label} has one way into {fixed.Label}: the hole doesn't go through")
    kind, offset = joint.StudioSnapKind, offset_of(joint)
    joint.Document.removeObject(joint.Name)
    made = join(kind, fixed, other, moving, end)
    if offset:
        adjust(made, offset)
    return made


def take_off(part):
    """`part`'s snapped joints taken away, what each was made from kept for `put_back`: a part built anew
    (library.resize) can't keep joints naming its old faces and edges (FreeCAD: "Broken link", polish #33)."""
    made = assembly.assembly_of(part.Document)
    held = []
    if made is None:
        return held
    for joint in list(assembly.joint_group(made).Group):
        if not is_snapped(joint) or part not in joints._joins(joint):
            continue
        fixed = joint.Document.getObject(joint.StudioSnapFixed)
        others = joints._joins(joint) - {fixed}
        if fixed is None or len(others) != 1:
            continue
        held.append((joint.StudioSnapKind, fixed.Name, V(joint.StudioSnapHole), V(joint.StudioSnapHoleDir),
                     next(iter(others)).Name, V(joint.StudioSnapEnd), V(joint.StudioSnapEndDir), offset_of(joint)))
        joint.Document.removeObject(joint.Name)
    return held


def put_back(doc, held):
    """The joints `take_off` took made again where they were, on the parts as they are now; a pair joined again
    meanwhile (a screw seated in its hole again) is left. Returns the joints made."""
    made = []
    for kind, fixed_name, hole, hole_dir, moving_name, end, end_dir, offset in held:
        fixed, moving = doc.getObject(fixed_name), doc.getObject(moving_name)
        if fixed is None or moving is None or _joined_to(assembly.assembly_of(doc), moving) & {fixed}:
            continue
        theirs, mine = point_along(fixed, hole, hole_dir), point_along(moving, end, end_dir)
        if theirs is None or mine is None:
            continue
        joint = join(kind, fixed, theirs, moving, mine)
        if offset:
            adjust(joint, offset)
        made.append(joint)
    return made


def point_along(part, origin, direction):
    """`part`'s building block point at `origin` facing `direction` (both in the part's own terms), or one facing that
    way whose axis goes through `origin`, moved there (a nut's seat on a screw's thread); None if there's neither."""
    from dataclasses import replace

    exact = _point_at(part, origin, direction)
    if exact is not None:
        return exact
    place = part.getGlobalPlacement()
    at, way = place.multVec(origin), place.Rotation.multVec(direction)
    for point in blocks.points(part):
        if point.spot is not None and (point.direction - way).Length < 1e-4 and                 (at - point.origin).cross(way).Length < 1e-4:
            return replace(point, origin=at)
    return None


def _made_from(joint):
    """(the part snapped to, its point, the snapped part, its point) as they are now."""
    doc = joint.Document
    fixed = doc.getObject(joint.StudioSnapFixed)
    moving = next(iter(joints._joins(joint) - {fixed}))
    return (fixed, _point_at(fixed, joint.StudioSnapHole, joint.StudioSnapHoleDir), moving,
            _point_at(moving, joint.StudioSnapEnd, joint.StudioSnapEndDir))


def _point_at(part, origin, direction):
    place = part.getGlobalPlacement()
    at, way = place.multVec(origin), place.Rotation.multVec(direction)
    for point in blocks.points(part):
        if point.spot is not None and (point.origin - at).Length < 1e-4 and (point.direction - way).Length < 1e-4:
            return point
    return None


def _other_side(part, hole):
    """The other mouth of `hole` (a hole or slot through `part`), or None."""
    for point in blocks.points(part):
        if point.spot is None or point.kind != hole.kind or abs(point.size - hole.size) > 1e-6:
            continue
        if point.direction.dot(hole.direction) > -0.999:
            continue
        apart = point.origin - hole.origin
        if apart.Length > 1e-6 and apart.cross(hole.direction).Length < 1e-4:
            return point
    return None


def _pointing_in(part, was, point, other):
    """Whether `point` of `part` (as it was at `was`) now points against `other` (into the hole, or the pin into
    it), as snapping means."""
    moved = part.Placement.multiply(was.inverse())
    return moved.Rotation.multVec(point.direction).dot(other.direction) < -0.9


def _frame(kind, point):
    """Where the joint's frame goes on a point, in the design: at the point; its Z out of a hole (into a pin, so the
    two line up with the pin pointing in), or along a slot for a slider (its X then out of the slot)."""
    out = V(point.direction) if point.kind in FEMALE else V(point.direction) * -1
    if kind == "Slider" and point.along is not None:
        z = V(point.along).normalize()
        x = out
    else:
        z = out
        x = _across(z)
    y = z.cross(x)
    rotation = FreeCAD.Rotation(x, y, z, "ZXY")
    return FreeCAD.Placement(point.origin, rotation)


def _across(z):
    """A direction square to `z`, the same for the same `z`."""
    helper = V(1, 0, 0) if abs(z.x) < 0.9 else V(0, 1, 0)
    return z.cross(helper).cross(z).normalize()


def _offset(ref, frame):
    """FreeCAD's joint offset putting its frame for `ref` (its spot's own frame) at `frame` (in the design)."""
    import UtilsAssembly  # FreeCAD's Assembly

    spot = UtilsAssembly.findPlacement(ref, False)  # in the part, as FreeCAD reads it
    part_place = UtilsAssembly.getJcsGlobalPlc(FreeCAD.Placement(), ref)  # the part's frame in the design
    return spot.inverse().multiply(part_place.inverse().multiply(frame))


def _joined_to(made, part):
    found = set()
    for joint in assembly.joint_group(made).Group:
        pair = joints._joins(joint)
        if part in pair:
            found |= pair - {part}
    return found
