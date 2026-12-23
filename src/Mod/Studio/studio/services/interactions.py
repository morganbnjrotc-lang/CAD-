# SPDX-License-Identifier: LGPL-2.1-or-later
"""Interactions (PLAN 5.10, docs/adr/0028): parts that act on each other without being joined to each other.

- **Gears** turn by their tooth ratio (`mesh_gears`): FreeCAD's gear joint between the two gears, its radii their
  pitch circles' (teeth times module, halved); each gear turns on its own axle (a revolute joint). Gears whose
  axles are too far apart, or too close, for those pitch circles to touch are refused with the reason.
- **A follower stays against its cam** (`follow`): FreeCAD's distance joint at 0 between the follower's face and
  the cam's round face, so turning the cam pushes the follower along its slider and lets it back. Its face toward
  the cam is found when another of its faces is picked (the face on the cam is hidden by it).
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


def mesh_gears(a, teeth_a, b, teeth_b, module, interleave=False):
    """Gears `a` and `b` (each turning on an axle) made to turn together by their tooth ratio: FreeCAD's gear
    joint, returned. Raises ValueError when their pitch circles don't touch. `interleave`: their teeth are real
    ones (`teeth_a`, `teeth_b` of `module`), and the gear free on its axle is turned first so its teeth fall in the
    other's gaps (`_interleave`)."""
    axis_a, spot_a = _axle(a)
    axis_b, spot_b = _axle(b)
    r_a, r_b = pitch_diameter(teeth_a, module) / 2, pitch_diameter(teeth_b, module) / 2
    apart = _across_axis(axis_a, axis_b, a)
    if abs(apart - (r_a + r_b)) > MESH:
        raise ValueError(f"{a.Label} and {b.Label} are {apart:.2f} mm apart axle to axle; with {teeth_a} and "
                         f"{teeth_b} teeth of module {module:g} their pitch circles touch at {r_a + r_b:.2f} mm. "
                         "Move one so they mesh.")
    made = assembly.mark(assembly.assembly_of(a.Document))
    if interleave:
        _interleave(a, teeth_a, b, teeth_b, module)
        made.solve()
    joint = assembly.new_joint(made, "Gears", "Gears")
    joint.Label = "Gears"
    joint.Distance = r_a
    joint.Distance2 = r_b
    ref_a, ref_b = joints._reference(spot_a), joints._reference(spot_b)
    # FreeCAD turns each gear about its own frame's axis, the other way round from the other's: frames facing
    # opposite ways turned the pair the same way, as a belt does (engine batch 9: a bore's circle faces either way)
    if _frame_axis(ref_a).dot(_frame_axis(ref_b)) < 0:
        joint.Offset2 = FreeCAD.Placement(V(), FreeCAD.Rotation(V(1, 0, 0), 180))
    joint.Proxy.setJointConnectors(joint, [ref_a, ref_b])
    made.solve()
    return joint


def _interleave(a, teeth_a, b, teeth_b, module):
    """The gear of `a` and `b` that turns on its own axle (`b` first) turned so its teeth fall in the other's gaps:
    library gears meshed went through each other's teeth (engine batch 9). In a frame square to the axles (u from
    `a`'s axle towards `b`'s), a tooth's middle on each pitch circle (`_tooth_angle`); rolled together, the arcs from
    the line between the axles to a tooth of each add up to the same, and the teeth fall in each other's gaps when
    that is half a tooth's pitch (c, the circular pitch, pi times the module)."""
    holes = {g.Name: _bore(g) for g in (a, b)}
    n = V(holes[a.Name].direction).normalize()
    middles = {g.Name: holes[g.Name].origin - holes[g.Name].direction * (holes[g.Name].depth / 2) for g in (a, b)}
    between = middles[b.Name] - middles[a.Name]
    u = (between - n * between.dot(n)).normalize()
    v = n.cross(u)
    r_a, r_b = teeth_a * module / 2, teeth_b * module / 2
    alpha_a = _tooth_angle(a, middles[a.Name], u, v, r_a, 2 * math.pi / teeth_a)
    alpha_b = _tooth_angle(b, middles[b.Name], u, v, r_b, 2 * math.pi / teeth_b)
    if alpha_a is None or alpha_b is None:
        return
    c = math.pi * module
    off = c / 2 - (r_a * alpha_a + r_b * (alpha_b - math.pi))  # an arc to be made up, mod c
    off = (off + c / 2) % c - c / 2
    for gear, radius in ((b, r_b), (a, r_a)):
        axle = _turns_alone(gear)
        if axle is not None:
            center = middles[gear.Name]
            degrees = math.degrees(off / radius)
            turn = FreeCAD.Placement(center, FreeCAD.Rotation(n, degrees))
            gear.Placement = turn.multiply(FreeCAD.Placement(center * -1, FreeCAD.Rotation())).multiply(gear.Placement)
            _turn_zero(axle, gear, n, degrees)
            gear.Document.recompute()
            return


def _turn_zero(joint, part, axis, degrees):
    """`joint`'s frame on `part` turned back by what `part` was just turned (`degrees` about `axis`, in the design),
    so the joint stands where it stood: Put Back brings a turning joint to its zero, and the gear Mesh Gears had
    turned into the other's gaps went back through its teeth (engine batch 9)."""
    import UtilsAssembly  # FreeCAD's Assembly

    index = 1 if UtilsAssembly.getMovingPart(joint.Reference1) == part else 2
    frame = UtilsAssembly.getJcsGlobalPlc(getattr(joint, f"Placement{index}"), getattr(joint, f"Reference{index}"))
    along = 1 if frame.Rotation.multVec(V(0, 0, 1)).dot(axis) >= 0 else -1
    name = f"Offset{index}"
    setattr(joint, name, getattr(joint, name).multiply(
        FreeCAD.Placement(V(), FreeCAD.Rotation(V(0, 0, 1), -degrees * along))))


def _bore(part):
    return next(p for p in blocks.found(part) if p.kind in ("hole", "threaded hole") and p.spot is not None)


def _tooth_angle(part, center, u, v, radius, pitch):
    """The angle (in the frame u, v about `center`) of the middle of one of `part`'s teeth where its pitch circle
    (`radius`) crosses it: its edges found by halving, over one tooth's `pitch`. None if its solid doesn't come and
    go round the circle (no teeth there)."""
    import Part

    shape = Part.getShape(part)

    def inside(angle):
        return shape.isInside(center + (u * math.cos(angle) + v * math.sin(angle)) * radius, 1e-6, True)

    samples = 24
    seen = [inside(pitch * k / samples) for k in range(samples)]
    if all(seen) or not any(seen):
        return None

    def edge(k):  # between sample k (one way) and k + 1 (the other)
        lo, hi = pitch * k / samples, pitch * (k + 1) / samples
        was = seen[k]
        for _ in range(30):
            mid = (lo + hi) / 2
            if inside(mid) == was:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    starts = [k for k in range(samples) if not seen[k] and seen[(k + 1) % samples]]
    ends = [k for k in range(samples) if seen[k] and not seen[(k + 1) % samples]]
    if len(starts) != 1 or len(ends) != 1:
        return None
    start, end = edge(starts[0]), edge(ends[0])
    if end < start:
        end += pitch
    return (start + end) / 2


def _turns_alone(gear):
    """The joint `gear` turns on, on its own axle and held by nothing else (turning it moves nothing but it), or
    None."""
    made = assembly.assembly_of(gear.Document)
    held = [j for j in assembly.joint_group(made).Group
            if getattr(j, "JointType", None) in joints.KINDS.values() and not getattr(j, "Suppressed", False)
            and gear in joints._joins(j)]
    return held[0] if len(held) == 1 and held[0].JointType in ("Revolute", "Cylindrical") else None


def _frame_axis(ref):
    """The axis of FreeCAD's joint frame on a spot (`joints._reference`'s), in the design."""
    import UtilsAssembly  # FreeCAD's Assembly

    frame = UtilsAssembly.getJcsGlobalPlc(UtilsAssembly.findPlacement(ref, False), ref)
    return frame.Rotation.multVec(V(0, 0, 1))


def pitch_of(part):
    """A gear's pitch diameter (mm): a library gear's teeth times its module, or the size of a gear teeth point
    placed on it; None if it isn't known."""
    from studio.services import library

    if getattr(part, library.ITEM, "") == "Spur gear":
        module = library.module_of(getattr(part, library.SIZE))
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
    teeth = [_teeth(p) for p in (a, b)]
    if all(teeth) and teeth[0][1] == teeth[1][1]:  # real teeth of one size: put in each other's gaps
        return mesh_gears(a, teeth[0][0], b, teeth[1][0], module=teeth[0][1], interleave=True)
    return mesh_gears(a, pitch_a, b, pitch_b, module=1.0)


def _teeth(part):
    """A library gear's (teeth, module); None for any other gear."""
    from studio.services import library

    if getattr(part, library.ITEM, "") != "Spur gear":
        return None
    return part.StudioLibraryTeeth, library.module_of(getattr(part, library.SIZE))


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
    distance joint at 0, returned. Any face of the follower may be picked: its flat face toward the cam's axis is
    the one held (`_facing`)."""
    follower_sub = _facing(follower, follower_sub, cam, cam_sub)
    made = assembly.mark(assembly.assembly_of(cam.Document))
    joint = assembly.new_joint(made, "Follow", "Distance")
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
    # the cam held where it is while the follower comes to it: the solver turned it to meet the follower, and the
    # engine's crankshaft with it (engine batch 9)
    held = not assembly.is_grounded(cam) and assembly.set_grounded(cam, True)
    try:
        joint.Proxy.setJointConnectors(joint, [flat, joints._reference((cam, [cam_sub]))])
        made.solve()
    finally:
        if held:
            assembly.set_grounded(cam, False)
    made.solve()
    return joint


def follower_and_cam(first, second):
    """Two picks, each (a part, "Feature.FaceN"), as (the follower's, the cam's): the cam's is the round one, the
    follower picked first when both are (its stem's side and the cam)."""
    import Part

    def round_(pick):
        part, sub = pick
        face = Part.getShape(part).getElement(joints._reference((part, [sub]))[1][0])
        return face.Surface.TypeId == "Part::GeomCylinder"

    return (second, first) if round_(first) and not round_(second) else (first, second)


def _facing(follower, follower_sub, cam, cam_sub):
    """The follower's flat face toward the cam: square to the cam's axis, the cam on its outer side, facing it
    most squarely (the nearest of those that do it as well); the one picked if it is that. The engine's tappet
    (batch 9): its foot's underside sits on the cam, hidden by it, and can't be clicked; its exhaust cam is a
    quarter turn round, its middle off to the side of the tappet's line, so the foot faces past it."""
    import Part

    round_ = Part.getShape(cam).getElement(joints._reference((cam, [cam_sub]))[1][0])
    if round_.Surface.TypeId != "Part::GeomCylinder":
        raise ValueError(f"Pick the cam's round face: {cam.Label}'s picked face isn't round")
    center, axis = round_.Surface.Center, V(round_.Surface.Axis).normalize()
    shape = Part.getShape(follower)

    def toward(face):
        """(How squarely the flat face faces the cam's axis, how far it is) if it faces it, else None."""
        if face.Surface.TypeId != "Part::GeomPlane":
            return None
        u0, u1, v0, v1 = face.ParameterRange
        normal = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)  # outward: the face's orientation counted
        if abs(normal.dot(axis)) > 1e-6:  # not square to the cam's axis: it can't lie on its round face
            return None
        middle = face.CenterOfMass
        across = (center - middle) - axis * (center - middle).dot(axis)
        if across.Length < 1e-9 or normal.dot(across) <= 0:
            return None
        return round(normal.dot(across) / across.Length, 6), across.Length

    faces = [(toward(face), f"Face{n}") for n, face in enumerate(shape.Faces, 1)]
    faces = [(how, name) for how, name in faces if how is not None]
    if not faces:
        raise ValueError(f"{follower.Label} has no flat face toward {cam.Label}'s round face to follow it with")
    best = max(how[0] for how, _name in faces)
    picked = joints._reference((follower, [follower_sub]))[1][0]
    if any(name == picked and how[0] == best for how, name in faces):
        return follower_sub
    return min((how[1], name) for how, name in faces if how[0] == best)[1]


# -- contact ------------------------------------------------------------------------------------------------------


def overlaps(part, shape, placement, other, other_shape, other_placement):
    """Whether `part` (its `shape` in its own frame, at `placement`) runs into `other` (likewise): one cut with the
    other, more than touching left. Exact, and slow (0.4 s a gear): the app checks by meshes instead
    (StudioGui.contact_hit, studio.shell.interactions)."""
    placed_shape = shape.transformed(placement.toMatrix())
    return placed_shape.common(other_shape.transformed(other_placement.toMatrix())).Volume > TOUCH


def _placed_box(box, placement):
    """`box` (a part's, in its own frame) round the part at `placement`."""
    corners = [placement.multVec(FreeCAD.Vector(x, y, z)) for x in (box.XMin, box.XMax) for y in (box.YMin, box.YMax)
               for z in (box.ZMin, box.ZMax)]
    placed_box = FreeCAD.BoundBox()
    for corner in corners:
        placed_box.add(corner)
    return placed_box


def stop_at_contact(doc, before, grabbed=None, touches=overlaps, memo=None):
    """After a drag step: the parts that moved since `before` ({name: placement}) are moved back along the way
    they came to where they first touch another part (one they aren't joined to). Returns the parts stopped.
    `grabbed`: the part dragged; when it is on no joint it is being put somewhere (it may pass over others on its
    way, to snap where it fits), so nothing is stopped: contact is a mechanism's. `touches`: whether two parts run
    into each other, as `overlaps`. `memo`: a dict kept for a drag, where the parts' places last found touching
    nothing are remembered: a step from there doesn't look at where it started again."""
    import Part

    if grabbed is not None and not _on_a_joint(grabbed):
        return []
    # a library spring squashes (Play draws it so): its solid, as built, isn't run into (engine batch 10)
    parts = [p for p in assembly.parts(doc) if getattr(p, "StudioLibraryItem", "") != "Compression spring"]
    moved = [p for p in parts if p.Name in before and not p.Placement.isSame(before[p.Name], 1e-9)]
    if not moved:
        return []
    made = assembly.assembly_of(doc)
    joined = _joined_pairs(made)
    still = [p for p in parts if p not in moved]
    after = {p.Name: FreeCAD.Placement(p.Placement) for p in moved}
    local = {p.Name: Part.getShape(p, transform=False) for p in parts}  # each in its own frame
    boxes = {p.Name: _placed_box(local[p.Name].BoundBox, p.Placement) for p in still}

    def placed(part, fraction):
        start, end = before[part.Name], after[part.Name]
        rotation = start.Rotation.slerp(end.Rotation, fraction)
        return FreeCAD.Placement(start.Base + (end.Base - start.Base) * fraction, rotation)

    def hits(fraction):
        for part in moved:
            at = placed(part, fraction)
            box = _placed_box(local[part.Name].BoundBox, at)
            for other in still:
                if frozenset((part.Name, other.Name)) in joined:
                    continue
                if not box.intersect(boxes[other.Name]):
                    continue
                if touches(part, local[part.Name], at, other, local[other.Name], other.Placement):
                    return True
        return False

    def known_clear():
        clear_places = (memo or {}).get("clear", {})
        return all(p.Name in clear_places and clear_places[p.Name].isSame(before[p.Name], 1e-12)
                   for p in parts if p.Name in before)

    def remember_clear():
        if memo is not None:
            memo["clear"] = {p.Name: FreeCAD.Placement(p.Placement) for p in parts}

    if not known_clear() and hits(0.0):  # already into something before this step: leave it be (it was so before)
        if memo is not None:
            memo.pop("clear", None)
        return []
    def steps_for(part):  # how many to look at on the way: each part by how far it went for its size
        box = local[part.Name].BoundBox
        # how far its farthest point went: a corner of its box (its origin may be far off: a library key's, turned
        # with the crankshaft, went 15 mm a step while the key itself went 1)
        corners = [FreeCAD.Vector(x, y, z) for x in (box.XMin, box.XMax) for y in (box.YMin, box.YMax)
                   for z in (box.ZMin, box.ZMax)]
        reach = max((after[part.Name].multVec(c) - before[part.Name].multVec(c)).Length for c in corners)
        turn = abs(math.degrees(after[part.Name].Rotation.multiply(before[part.Name].Rotation.inverted()).Angle))
        turn = min(turn, 360 - turn)  # the short way round: 6 degrees came out as 354
        return max(math.ceil(reach / max(min(box.XLength, box.YLength, box.ZLength) * 0.4, 1e-3)), math.ceil(turn / 5))

    samples = min(64, max(1, max(steps_for(p) for p in moved)))
    clear = 0.0
    blocked = None
    for n in range(1, samples + 1):
        fraction = n / samples
        if hits(fraction):
            blocked = fraction
            break
        clear = fraction
    if blocked is None:
        remember_clear()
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
    remember_clear()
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
