# SPDX-License-Identifier: LGPL-2.1-or-later
"""Interactions (PLAN 5.10, docs/adr/0028): parts that act on each other without being joined to each other.

- **Gears** turn by their tooth ratio (`mesh_gears`): FreeCAD's gear joint between the two gears, its radii their
  pitch circles' (teeth times module, halved); each gear turns on its own axle (a revolute joint). Gears whose
  axles are too far apart, or too close, for those pitch circles to touch are refused with the reason.
- **A follower stays against its cam** (`follow`): FreeCAD's distance joint at 0 between the follower's face and
  the cam's round face, so turning the cam pushes the follower along its slider and lets it back.
- **A part never passes through another** when dragged (`stop_at_contact`): after each step of a drag, the parts
  it moved are checked against the others along the way they went; where one would go into another it stops
  where they touch. Parts joined to each other may overlap (a pin pressed into its hole).
"""

import math

import FreeCAD

from studio.services import assembly, blocks, joints

V = FreeCAD.Vector
TOUCH = 1e-3  # mm³ of overlap that still counts as touching
MESH = 0.5  # mm: how far off the gears' pitch circles may be from touching


def pitch_diameter(teeth, module):
    return teeth * module


def mesh_gears(a, teeth_a, b, teeth_b, module):
    """Gears `a` and `b` (each turning on an axle) made to turn together by their tooth ratio: FreeCAD's gear
    joint, returned. Raises ValueError when their pitch circles don't touch."""
    import JointObject  # FreeCAD's Assembly

    axis_a, spot_a = _axle(a)
    axis_b, spot_b = _axle(b)
    r_a, r_b = pitch_diameter(teeth_a, module) / 2, pitch_diameter(teeth_b, module) / 2
    apart = _across_axis(axis_a, axis_b, a)
    if abs(apart - (r_a + r_b)) > MESH:
        raise ValueError(f"{a.Label} and {b.Label} are {apart:.2f} mm apart axle to axle; with {teeth_a} and "
                         f"{teeth_b} teeth of module {module:g} their pitch circles touch at {r_a + r_b:.2f} mm. "
                         "Move one so they mesh.")
    made = assembly.mark(assembly.assembly_of(a.Document))
    joint = assembly.joint_group(made).newObject("App::FeaturePython", "Gears")
    JointObject.Joint(joint, JointObject.JointTypes.index("Gears"))
    joint.Label = "Gears"
    joint.Distance = r_a
    joint.Distance2 = r_b
    joint.Proxy.setJointConnectors(joint, [joints._reference(spot_a), joints._reference(spot_b)])
    made.solve()
    return joint


def pitch_of(part):
    """A gear's pitch diameter (mm): a library gear's teeth times its module, or the size of a gear teeth point
    placed on it; None if it isn't known."""
    from studio.services import library

    if getattr(part, library.ITEM, "") == "Spur gear":
        module = float(getattr(part, library.SIZE).split()[1])
        return part.StudioLibraryTeeth * module
    teeth = [p for p in blocks.placed(part) if p.kind == "gear teeth"]
    return teeth[0].size if teeth else None


def mesh(a, b):
    """Gears `a` and `b` turning together by their pitch circles (`pitch_of`): FreeCAD's gear joint, returned."""
    pitch_a, pitch_b = pitch_of(a), pitch_of(b)
    missing = [p.Label for p, pitch in ((a, pitch_a), (b, pitch_b)) if not pitch]
    if missing:
        what = "isn't a gear" if len(missing) == 1 else "aren't gears"
        raise ValueError(f"{' and '.join(missing)} {what}: a gear from the library, or a part with a gear teeth "
                         "point (its size the pitch diameter), turns another")
    return mesh_gears(a, pitch_a, b, pitch_b, module=1.0)


def _axle(part):
    """A gear's axle: (a point on it, the spot of its bore's circle), from its bore (a hole found on it)."""
    holes = [p for p in blocks.found(part) if p.kind in ("hole", "threaded hole") and p.spot is not None]
    if not holes:
        raise ValueError(f"{part.Label} has no bore to turn on: a gear needs a round hole on its axle")
    return holes[0].origin, holes[0].spot


def _across_axis(at_a, at_b, a):
    """How far apart two parallel axles are, square to them (the gear's own axis: its bore's direction)."""
    axis = next(p.direction for p in blocks.found(a) if p.kind in ("hole", "threaded hole"))
    apart = at_b - at_a
    return (apart - axis * apart.dot(axis)).Length


def follow(follower, follower_sub, cam, cam_sub):
    """`follower`'s face (`follower_sub`, "Feature.Face1") held against `cam`'s round face (`cam_sub`): FreeCAD's
    distance joint at 0, returned."""
    import JointObject  # FreeCAD's Assembly

    made = assembly.mark(assembly.assembly_of(cam.Document))
    joint = assembly.joint_group(made).newObject("App::FeaturePython", "Follow")
    JointObject.Joint(joint, JointObject.JointTypes.index("Distance"))
    joint.Label = "Follows"
    joint.Distance = 0.0
    # the flat face first: FreeCAD takes the round face's radius from the second spot, and holds the cam's axis
    # that far along the flat face's frame: its frame turned to face out of the follower, so the cam stays outside
    import UtilsAssembly

    flat = joints._reference((follower, [follower_sub]))
    out = joints.outside(flat)
    frame = UtilsAssembly.getJcsGlobalPlc(UtilsAssembly.findPlacement(flat, False), flat)
    if out is not None and frame.Rotation.multVec(V(0, 0, 1)).dot(out) < 0:
        joint.Offset1 = FreeCAD.Placement(V(), FreeCAD.Rotation(V(1, 0, 0), 180))
    joint.Proxy.setJointConnectors(joint, [flat, joints._reference((cam, [cam_sub]))])
    made.solve()
    return joint


# -- contact ------------------------------------------------------------------------------------------------------


def stop_at_contact(doc, before, grabbed=None):
    """After a drag step: the parts that moved since `before` ({name: placement}) are moved back along the way
    they came to where they first touch another part (one they aren't joined to). Returns the parts stopped.
    `grabbed`: the part dragged; when it is on no joint it is being put somewhere (it may pass over others on its
    way, to snap where it fits), so nothing is stopped: contact is a mechanism's."""
    import Part

    if grabbed is not None and not _on_a_joint(grabbed):
        return []
    parts = assembly.parts(doc)
    moved = [p for p in parts if p.Name in before and not p.Placement.isSame(before[p.Name], 1e-9)]
    if not moved:
        return []
    made = assembly.assembly_of(doc)
    joined = _joined_pairs(made)
    still = [p for p in parts if p not in moved]
    after = {p.Name: FreeCAD.Placement(p.Placement) for p in moved}
    shapes = {p.Name: Part.getShape(p) for p in parts}
    local = {p.Name: shapes[p.Name].transformed(p.Placement.inverse().toMatrix()) for p in moved}

    def placed(part, fraction):
        start, end = before[part.Name], after[part.Name]
        rotation = start.Rotation.slerp(end.Rotation, fraction)
        return FreeCAD.Placement(start.Base + (end.Base - start.Base) * fraction, rotation)

    def hits(fraction):
        for part in moved:
            shape = local[part.Name].transformed(placed(part, fraction).toMatrix())
            for other in still:
                if frozenset((part.Name, other.Name)) in joined:
                    continue
                if not shape.BoundBox.intersect(shapes[other.Name].BoundBox):
                    continue
                if shape.common(shapes[other.Name]).Volume > TOUCH:
                    return True
        return False

    if hits(0.0):  # already into something before this step: leave it be (it was so before)
        return []
    reach = max((after[p.Name].Base - before[p.Name].Base).Length for p in moved)
    turn = max(abs(math.degrees(after[p.Name].Rotation.multiply(before[p.Name].Rotation.inverted()).Angle))
               for p in moved)
    smallest = min(min(shapes[p.Name].BoundBox.XLength, shapes[p.Name].BoundBox.YLength,
                       shapes[p.Name].BoundBox.ZLength) for p in moved)
    samples = min(64, max(1, math.ceil(reach / max(smallest * 0.4, 1e-3)), math.ceil(turn / 5)))
    clear = 0.0
    blocked = None
    for n in range(1, samples + 1):
        fraction = n / samples
        if hits(fraction):
            blocked = fraction
            break
        clear = fraction
    if blocked is None:
        return []
    for _ in range(14):  # where between the last clear sample and the first blocked one they touch
        middle = (clear + blocked) / 2
        if hits(middle):
            blocked = middle
        else:
            clear = middle
    for part in moved:
        part.Placement = placed(part, clear)
        part.purgeTouched()
    return moved


def _on_a_joint(part):
    made = assembly.assembly_of(part.Document)
    return made is not None and any(part in joints._joins(j) for j in assembly.joint_group(made).Group)


def _joined_pairs(made):
    pairs = set()
    if made is None:
        return pairs
    for joint in assembly.joint_group(made).Group:
        pair = joints._joins(joint)
        if len(pair) == 2:
            pairs.add(frozenset(p.Name for p in pair))
    return pairs
