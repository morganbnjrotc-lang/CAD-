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
hole: the same thread size). The pin's (screw's, tongue's) point goes to the hole's mouth, the pin pointing in.
The nearest fitting pair wins, within `near` (20 mm, or three times their size); parts already joined to each
other aren't snapped again. The joint is FreeCAD's, its frames set exactly through FreeCAD's joint offsets (on the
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


def joint_for(a, b):
    """The joint two building block points make when snapped (Fusion's kind: "Revolute", "Rigid", "Slider"), or
    None if they don't fit."""
    male, female = (a, b) if a.kind in MALE else (b, a)
    if male.kind not in MALE or female.kind not in FEMALE:
        return None
    if male.kind == "screw" and female.kind == "threaded hole":
        return "Rigid" if abs(male.size - female.size) < 1e-3 else None
    if male.kind in ("pin", "screw") and female.kind == "hole":
        return "Revolute" if _fits(male.size, female.size) else None
    if male.kind == "tongue" and female.kind in ("slot", "groove"):
        return "Slider" if _fits(male.size, female.size) else None
    return None


def nearest(part, near=None, by="tip"):
    """(distance, kind, the part's point, the other part, its point) for the nearest fitting pair, or None.
    `near`: how far apart they may be (None: `NEAR` or `NEAR_SIZES` times their size; 0: any distance). `by`:
    "tip", a pin's (screw's, tongue's) end that goes in first is measured to the hole's mouth, as when a part is
    let go over a hole; "root", where it would sit, as when it was put at the hole."""
    doc = part.Document
    made = assembly.assembly_of(doc)
    if made is None:
        return None
    joined = _joined_to(made, part)
    own = [p for p in blocks.points(part) if p.spot is not None]
    best = None
    for other in assembly.parts(doc):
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
                rank = _rank(apart, kind, mine, theirs)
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


def _end(point, by):
    if by == "tip" and point.kind in MALE:
        return point.origin + point.direction * point.depth
    return point.origin


def snap(part, near=None, by="tip"):
    """`part` snapped to the nearest fitting building block point of another part (`nearest`): the joint made
    and returned, or None. A grounded part isn't moved."""
    if assembly.is_grounded(part):
        return None
    found = nearest(part, near, by)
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
    return joint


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
