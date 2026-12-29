# SPDX-License-Identifier: LGPL-2.1-or-later
"""Joints like Fusion's (PLAN 5.4, docs/adr/0022).

A joint holds one of a design's parts to another, at a spot on each (a face, an edge, a hole's center: FreeCAD
works out the spot's frame, its Z the joint's axis), and lets it move only as its kind says. Fusion's kinds, in
Fusion's order, each made of FreeCAD's joint of the same motion (FreeCAD's "Fixed" is Fusion's Rigid):

- Rigid: not at all. Revolute: turning about the axis. Slider: sliding along it. Cylindrical: both.
- Ball: turning any way about the spot.
- Screw: turning and sliding together, by the thread's pitch (mm per turn). FreeCAD's screw joint, between the
  two parts themselves: a nut on a bolt (docs/CORE_PATCHES.md: FreeCAD's own drives a separate slider).

The second part moves to the first (FreeCAD's joint brings the spots together, then the assembly is solved),
the spots against each other as Fusion puts them: the parts side by side, not one inside the other
(face_each_other). Parts already lined up on a Revolute's, Cylindrical's or Slider's axis stay where they were built
(`as_built`: Fusion's As-built Joint; the engine's crankshaft, made in place through its bearings, moved to put the
spots together, POLISH #100): the joint's offset takes up how far apart the spots are. So do parts built in place that
touch, joined Rigid (a key in its keyway, a flywheel round a shaft's end: the faces that meet are hidden inside them).

`put_back`: parts moved on their joints (dragged, driven) go back where they were when joined. No GUI here: the
joint's view provider is added when the GUI is up.
"""

import FreeCAD

from studio.services import assembly

KINDS = {  # Fusion's kind: FreeCAD's joint type
    "Rigid": "Fixed",
    "Revolute": "Revolute",
    "Slider": "Slider",
    "Cylindrical": "Cylindrical",
    "Ball": "Ball",
    "Screw": "Screw",
}
PITCH = 1.0  # mm per turn, a screw's until set
ALONG_AN_AXIS = ("Revolute", "Cylindrical", "Slider")  # FreeCAD's kinds whose parts may stay as built
MOVING = ("Revolute", "Cylindrical", "Slider", "Ball", "Screw")  # FreeCAD's kinds that let a part move
LINED_UP = 1e-4  # mm, and radians: on one axis
TOUCHING = 1e-4  # mm: parts this close touch
INSIDE = 1e-3  # mm³: parts sharing more than this are one inside the other
PREVIEW_SECONDS = 2.0


def preview_motion(kind, reach):
    """How a `kind` joint's preview moves its part (Drive's formulas, over PREVIEW_SECONDS): there and back, so
    it ends where it began; a slide as far as `reach` (mm, a part's size). None for a kind with no one way to
    move: Rigid, and Ball, which turns any way (shown by dragging the part)."""
    swing = "sin(pi*time)"  # 0, out, 0, the other way, 0: over 2 s
    turn, slide = f"pi/4*{swing}", f"{reach:g}*{swing}"
    return {
        "Revolute": {"turn": turn},
        "Slider": {"slide": slide},
        "Cylindrical": {"turn": turn, "slide": slide},
        "Screw": {"turn": f"2*pi*{swing}"},  # a whole turn, sliding a pitch along
    }.get(kind)


class Drive:
    """A joint's motion worked out frame by frame by FreeCAD's solver (its simulation: a motion on the joint),
    for the joint's preview and to check it: `turn` and `slide` are formulas of `time` (seconds; a turn in
    radians, a slide in mm, from where the joint is), over `seconds`. `show(frame)` puts the parts where they
    are at that frame (0: where they were). Leaves nothing in the design once closed: the parts back where they
    were, the simulation's objects gone."""

    def __init__(self, joint, turn=None, slide=None, seconds=1.0, fps=30):
        import UtilsAssembly  # FreeCAD's Assembly

        self.made = next(o for o in joint.InListRecursive if o.TypeId == assembly.ASSEMBLY)
        doc = self.made.Document
        self._made_group = not any(o.TypeId == "Assembly::SimulationGroup" for o in self.made.OutList)
        self._group = UtilsAssembly.getSimulationGroup(self.made)
        self._objects = []
        simulation = self._group.newObject("App::FeaturePython", "StudioDrive")
        simulation.addExtension("App::GroupExtensionPython")
        for kind, name, value in (("App::PropertyTime", "aTimeStart", 0.0),
                                  ("App::PropertyTime", "bTimeEnd", seconds),
                                  ("App::PropertyTime", "cTimeStepOutput", 1.0 / fps),
                                  ("App::PropertyFloat", "fGlobalErrorTolerance", 1.0e-6),
                                  ("App::PropertyInteger", "jFramesPerSecond", fps)):
            simulation.addProperty(kind, name, "Simulation")
            setattr(simulation, name, value)
        self._objects.append(simulation)
        motions = []
        for kind, formula in (("Angular", turn), ("Linear", slide)):
            if formula:
                motion = self.made.newObject("App::FeaturePython", "StudioMotion")
                motion.addProperty("App::PropertyXLinkSubHidden", "Joint", "Motion")
                motion.addProperty("App::PropertyString", "Formula", "Motion")
                motion.addProperty("App::PropertyEnumeration", "MotionType", "Motion")
                motion.MotionType = ["Angular", "Linear"]
                motion.MotionType, motion.Joint = kind, joint
                motion.Formula = f"initialValue + {formula}"
                motions.append(motion)
                self._objects.append(motion)
        simulation.Group = motions
        self._doc = doc
        self.made.generateSimulation(simulation)
        self._frames = self.made.numberOfFrames()

    def __len__(self):
        return self._frames

    def show(self, frame):
        self.made.updateForFrame(frame)

    def close(self):
        if self._frames:
            self.show(0)
        for obj in reversed(self._objects):
            self._doc.removeObject(obj.Name)
        if self._made_group:
            self._doc.removeObject(self._group.Name)
        self._objects = []


def _reference(spot):
    """FreeCAD's joint reference for (a part, [an element] or [an element, a vertex]): the element, and where on
    it the spot is (a vertex; the element itself for its center: a face's, a circle's)."""
    part, elements = spot
    elements = [_by_part(part, element) for element in elements]
    return [part, elements if len(elements) == 2 else [elements[0], elements[0]]]


def _by_part(part, element):
    """`element` as FreeCAD's own joints keep it: a body's by the body ("Edge12"), not by its tip feature
    ("Hole002.Edge12"). FreeCAD reads a feature named there as the body anyway (fixBodyExtraFeatureInSub), but
    then its element names can't follow the body as it changes: a screw's joint went on to the next hole made in
    the plate, two screws in one hole (the user's try-out, 2026-12-05). A link to a body is the same: Clone's copy
    (engine batch 9), and a part in its own file, whose feature's own turn FreeCAD counted twice when named there
    (POLISH #195). A sketch's ("Sketch.Vertex1") is kept."""
    body = part.getLinkedObject() if getattr(part, "TypeId", "") == "App::Link" else part
    if getattr(body, "TypeId", "") != "PartDesign::Body" or "." not in element:
        return element
    import UtilsAssembly  # FreeCAD's Assembly

    plain = UtilsAssembly.fixBodyExtraFeatureInSub(part.Document.Name, f"{part.Name}.{element}")
    return plain[len(part.Name) + 1:] if plain.startswith(f"{part.Name}.") else element


def relink(doc):
    """The design's joints' references set again from their elements' names, after Ctrl+Z or redo. A later feature
    renews an element's inner (mapped) name in the joints naming it; when its name reads the same ("Edge10" before
    and after), FreeCAD's Ctrl+Z doesn't put the inner one back, and the part as it was can't find it: "Broken
    link" in red (the play test, 2026-12-06: Ctrl+Z after a pin's holes in plates held by screws). Set again from
    "Edge10" (a "?" marks one FreeCAD lost), it is found in the part as it is. Returns the joints set again."""
    import JointObject  # FreeCAD's Assembly

    done = []
    for joint in doc.Objects:
        if not isinstance(getattr(joint, "Proxy", None), JointObject.Joint):
            continue
        refs = {}
        for name in ("Reference1", "Reference2"):
            ref = getattr(joint, name, None)
            if ref and ref[0] is not None and ref[1]:
                refs[name] = (ref[0], [sub.replace("?", "") for sub in ref[1]])
        for name, (part, plain) in refs.items():
            # the same names again are taken as no change (the inner ones kept): something else first
            setattr(joint, name, (part, plain[:1] if len(plain) > 1 else []))
            setattr(joint, name, (part, plain))
        if refs:
            done.append(joint)
    return done


def mend(doc):
    """The design's joints whose spot on a part was lost as the part changed ("?Edge2": engine batch 10, the tappet's
    Helix deleted) named again by a face (or a circle) of the part that fits where the joint was, its frame kept
    exactly (its offset set to make up the difference): FreeCAD leaves a joint with a lost spot out of the solve,
    and the tappet swung round on its cam. Returns the joints mended."""
    import JointObject  # FreeCAD's Assembly

    return [joint for joint in doc.Objects
            if isinstance(getattr(joint, "Proxy", None), JointObject.Joint) and _mend(joint)]


def _mend(joint):
    """`joint`'s lost spots named again (`mend`); True if one was."""
    import UtilsAssembly  # FreeCAD's Assembly

    changed = False
    for index in (1, 2):
        ref = getattr(joint, f"Reference{index}", None)
        if not ref or ref[0] is None or not any(sub.startswith("?") for sub in ref[1]):
            continue
        frame = FreeCAD.Placement(getattr(joint, f"Placement{index}"))  # kept by FreeCAD, which can't find it
        sub = _fitting(ref[0], [sub.lstrip("?") for sub in ref[1]], frame)
        if sub is None:
            continue
        spot = (ref[0], [sub, sub])
        base = UtilsAssembly.findPlacement(spot, joint.JointType == "Distance")
        setattr(joint, f"Reference{index}", spot)
        setattr(joint, f"Offset{index}", base.inverse().multiply(frame))
        setattr(joint, f"Placement{index}", frame)
        changed = True
    return changed


_watched = set()  # the designs `watch` was asked to
_circles = {}  # (design, joint's ID, 1 or 2): the circle its spot is at, by its round face ("Edge3"), before a recompute


def watch(doc):
    """Before `doc` recomputes: its joints are put right as each is, before FreeCAD looks for its spots, so a joint
    whose part changed isn't in error on the way (engine batch 11, step 53: the bore made 1 5/8 in). A lost spot is
    named again where it was (`mend`); a spot at one of a face's circles stays at that circle: FreeCAD names it by
    the face ("Edge3" of Face39) but follows the part's own Edge3, so more edges on the part sent it to another
    circle, or to none ("Shape index 10 out of bound 3")."""
    joints = _joints(doc)
    if not joints:
        return
    _install()
    forget(doc)
    _watched.add(doc.Name)
    for joint in joints:
        for index in (1, 2):
            circle = _circle_named(joint, index)
            if circle is not None:
                _circles[doc.Name, joint.ID, index] = circle


def forget(doc):
    """`doc` recomputed: its joints' circles aren't kept to what they were (one may be picked anew)."""
    _watched.discard(doc.Name)
    for key in [k for k in _circles if k[0] == doc.Name]:
        del _circles[key]


def _joints(doc):
    return [obj for obj in doc.Objects if hasattr(obj, "JointType") and hasattr(obj, "Reference1")]


def _install():
    """FreeCAD's joints put right before they are worked out, once a session. FreeCAD keeps a joint's `execute` from
    when its Proxy is set, so the joints already there have theirs set again (left as touched as they were)."""
    import JointObject  # FreeCAD's Assembly

    if getattr(JointObject.Joint.execute, "studio", False):
        return
    JointObject.Joint.execute = _put_right_first(JointObject.Joint.execute)
    for doc in FreeCAD.listDocuments().values():
        for joint in _joints(doc):
            touched = "Touched" in joint.State
            joint.Proxy = joint.Proxy
            if not touched:
                joint.purgeTouched()


def _put_right_first(execute):
    def put_right_first(self, joint):
        try:
            if joint.Document.Name in _watched:
                _keep_circles(joint)
                _mend(joint)
        except Exception as e:  # noqa: BLE001 (FreeCAD then says what it finds)
            FreeCAD.Console.PrintLog(f"Studio: {joint.Label} couldn't be put right: {e}\n")
        return execute(self, joint)

    put_right_first.studio = True
    return put_right_first


def _circle_named(joint, index):
    """The circle a joint's spot is at when it is named by its face, or None."""
    ref = getattr(joint, f"Reference{index}", None)
    if not ref or ref[0] is None or len(ref[1]) != 2:
        return None
    face, circle = (sub.rpartition(".")[2] for sub in ref[1])
    return circle if face.startswith("Face") and circle.startswith("Edge") else None


def _keep_circles(joint):
    """The joint's spots at a face's circles back at the circles they were at before the recompute (`watch`)."""
    for index in (1, 2):
        now, before = _circle_named(joint, index), _circles.pop((joint.Document.Name, joint.ID, index), None)
        if now is None or before is None or now == before:
            continue
        part, (face, circle) = getattr(joint, f"Reference{index}")
        setattr(joint, f"Reference{index}", (part, [face, circle.rpartition(".")[0] + circle.rpartition(".")[1]
                                                    + before]))


def _fitting(part, plain, frame):
    """The name of an element of `part` (in its own frame) that a joint's `frame` sits on as it sat on the lost
    `plain` ones: a round face (or circle) round the frame's axis, or a flat face across it; the one of the same
    name first, then the one whose middle is nearest."""
    import Part

    shape = Part.getShape(part, "", transform=False)
    kind = "Edge" if plain and plain[0].startswith("Edge") else "Face"
    at, axis = frame.Base, frame.Rotation.multVec(FreeCAD.Vector(0, 0, 1))

    def fits(element):
        if kind == "Face":
            surface = element.Surface
            if surface.TypeId == "Part::GeomCylinder":
                return (abs(abs(surface.Axis.dot(axis)) - 1) < 1e-9
                        and (at - surface.Center).cross(surface.Axis).Length < 1e-6)
            if surface.TypeId == "Part::GeomPlane":
                normal = element.normalAt(0, 0)
                return abs(abs(normal.dot(axis)) - 1) < 1e-9 and abs((at - element.Vertexes[0].Point).dot(normal)) < 1e-6
            return False
        curve = element.Curve
        return (curve.TypeId == "Part::GeomCircle" and (curve.Center - at).Length < 1e-6
                and abs(abs(curve.Axis.dot(axis)) - 1) < 1e-9)

    elements = shape.Faces if kind == "Face" else shape.Edges
    named = plain[0] if plain else ""
    order = sorted(range(1, len(elements) + 1),
                   key=lambda n: (f"{kind}{n}" != named, (elements[n - 1].CenterOfMass - at).Length))
    for n in order:
        if fits(elements[n - 1]):
            return f"{kind}{n}"
    return None


def _in_its_own_file(part):
    linked = part.getLinkedObject() if getattr(part, "TypeId", "") == "App::Link" else None
    return linked is not None and linked.Document != part.Document


def migrate(doc):
    """The design's joints saved before 2026-12-05 (docs/adr/0033), naming a body's elements through its features
    ("Hole001.Edge12"), named as FreeCAD's own are ("Edge12"): what they point at now (FreeCAD reads them so), then
    followed as the body changes (polish #29: they went on jumping to other holes). Returns the joints changed."""
    import JointObject  # FreeCAD's Assembly

    changed = []
    for joint in doc.Objects:
        if not isinstance(getattr(joint, "Proxy", None), JointObject.Joint):
            continue
        fixed = {}
        for name in ("Reference1", "Reference2"):
            ref = getattr(joint, name, None)
            if not ref or ref[0] is None:
                continue
            part, subs = ref[0], list(ref[1])
            if _in_its_own_file(part):
                continue  # its offset makes up for the feature's turn, counted twice (the engine's spark plug)
            plain = [_by_part(part, sub) for sub in subs]
            if plain != subs:
                fixed[name] = (part, plain)
        for name, ref in fixed.items():
            setattr(joint, name, ref)
        if fixed:
            changed.append(joint)
    return changed


def outside(ref):
    """Which way a joint's spot (FreeCAD's joint reference) faces out of its part, in the design: a flat face's
    outside, and a circle's on a flat face (a hole's or a pin's end) that face's. None for a spot with no one
    way out: a corner, a straight edge, a round face, a part made of an array."""
    import Part
    import UtilsAssembly  # FreeCAD's Assembly

    part = UtilsAssembly.getObject(ref)
    element = UtilsAssembly.getElementName(ref[1][0]) if part is not None else None
    if not element or UtilsAssembly.isLinkArray(part) or hasattr(part, "ExpandArray"):
        return None
    shape = Part.getShape(part, noElementMap=True)  # where FreeCAD reads a spot's frame from
    try:
        spot = shape.getElement(element)
    except Exception:  # noqa: BLE001 (an element gone: no outside)
        return None
    if isinstance(spot, Part.Edge) and spot.Curve.TypeId == "Part::GeomCircle":
        flat = [f for f in shape.ancestorsOfType(spot, Part.Face) if f.Surface.TypeId == "Part::GeomPlane"]
        spot = flat[0] if len(flat) == 1 else None
    if not isinstance(spot, Part.Face) or spot.Surface.TypeId != "Part::GeomPlane":
        return None
    u0, u1, v0, v1 = spot.ParameterRange
    normal = spot.normalAt((u0 + u1) / 2, (v0 + v1) / 2)  # outward: the face's orientation counted
    in_part = part.Placement.Rotation.inverted().multVec(normal)  # the shape is placed as the part is
    # placed by the part, not by its feature named there ("Thread.Edge2" of a part linked from its own file): the
    # shape has the feature's turn already
    names = [ref[0].Name] + ref[1][0].split(".")[:-1]
    path = names[1:names.index(part.Name) + 1] if part.Name in names else []
    placed = UtilsAssembly.getGlobalPlacement((ref[0], ["".join(f"{name}." for name in path)]))
    return placed.Rotation.multVec(in_part)


def face_each_other(joint):
    """The joint's moving part turned round (FreeCAD's Reverse) if its spot faces out the same way as the other
    part's, once FreeCAD has brought them together: FreeCAD lines the spots' frames up the way they already
    point, and a flat face's frame points whichever way the face was made, so half the time one part went into
    the other. True if turned (then solve the assembly). Spots with no one way out are left as FreeCAD put
    them."""
    first, second = outside(joint.Reference1), outside(joint.Reference2)
    if first is None or second is None or first.dot(second) <= 0:
        return False
    joint.Proxy.flipOnePart(joint)
    return True


def _parts(joint):
    import UtilsAssembly  # FreeCAD's Assembly

    return UtilsAssembly.getMovingPart(joint.Reference1), UtilsAssembly.getMovingPart(joint.Reference2)


def _joins(joint):
    """The two parts `joint` joins, as a set; empty for one that isn't a joint between two parts."""
    if not hasattr(joint, "Reference1") or not joint.Reference1 or not joint.Reference2:
        return set()
    return {p for p in _parts(joint) if p is not None}


def is_met(joint, tolerance=1e-3):
    """Whether the assembly holds `joint` as its kind says: its spots together (on its axis for a slider,
    cylindrical or screw), their axes lined up (but a ball's). FreeCAD's other kinds aren't judged: True."""
    import UtilsAssembly  # FreeCAD's Assembly

    kind = joint.JointType
    if kind not in KINDS.values():
        return True
    first = UtilsAssembly.getJcsGlobalPlc(joint.Placement1, joint.Reference1)
    second = UtilsAssembly.getJcsGlobalPlc(joint.Placement2, joint.Reference2)
    z = FreeCAD.Vector(0, 0, 1)
    axis, other = first.Rotation.multVec(z), second.Rotation.multVec(z)
    apart = second.Base - first.Base
    on_axis = kind in ("Slider", "Cylindrical", "Screw")
    together = (apart.cross(axis).Length if on_axis else apart.Length) < tolerance
    lined_up = kind == "Ball" or axis.cross(other).Length < 1e-6
    return together and lined_up


def problem(joint):
    """Why `joint` can't be met, in a sentence for the user, or None (the Joint tool says it, and doesn't keep
    such a joint unless asked): both its parts grounded, so neither can move; the two parts already joined by
    another joint, which it would fight or repeat; or, the assembly solved, it isn't met: it fights the joints
    already there. Solves the assembly."""
    first, second = _parts(joint)
    if first is None or second is None:
        return None
    names = f"{first.Label} and {second.Label}"
    if assembly.is_grounded(first) and assembly.is_grounded(second):
        return f"{names} are both grounded, so neither can move. Unground one (Ground) to join them."
    pair = {first, second}
    made = next(o for o in joint.InListRecursive if o.TypeId == assembly.ASSEMBLY)
    others = [o.Label for o in assembly.joint_group(made).Group
              if o is not joint and not getattr(o, "Suppressed", False) and _joins(o) == pair]
    if others:
        return f"{names} are already joined ({', '.join(others)}): a second joint would fight or repeat it."
    if made.solve() != 0 or not is_met(joint):
        return f"It can't be met: it fights the joints already holding {names}."
    return None


def placements(doc):
    """Where each part of `doc` is now, to put them back (`as_built`)."""
    return {part.Name: FreeCAD.Placement(part.Placement) for part in assembly.parts(doc)}


def _put(doc, where):
    for name, placement in where.items():
        part = doc.getObject(name)
        if part is not None and not part.Placement.isSame(placement, 1e-12):
            part.Placement = placement


def lined_up(joint):
    """Whether the joint's two spots, as the parts are now, are on one axis: their Z's along one line."""
    import UtilsAssembly  # FreeCAD's Assembly

    first = UtilsAssembly.getJcsGlobalPlc(joint.Placement1, joint.Reference1)
    second = UtilsAssembly.getJcsGlobalPlc(joint.Placement2, joint.Reference2)
    z = FreeCAD.Vector(0, 0, 1)
    axis, other = first.Rotation.multVec(z), second.Rotation.multVec(z)
    return axis.cross(other).Length < LINED_UP and (second.Base - first.Base).cross(axis).Length < LINED_UP


def _spots(ref):
    """The spots a pick of `ref`'s element could mean: the one FreeCAD took (nearest the click) first, then, on a
    face, its middle and the middle of each circle round it."""
    import Part
    import UtilsAssembly  # FreeCAD's Assembly

    found = [ref]
    element = UtilsAssembly.getElementName(ref[1][0])
    obj = UtilsAssembly.getObject(ref)
    if not element.startswith("Face") or obj is None:
        return found
    face = Part.getShape(obj, noElementMap=True).getElement(element)
    names = [element] + [f"Edge{n}" for n, edge in enumerate(face.Edges, 1) if edge.Curve.TypeId == "Part::GeomCircle"]
    for name in names:  # "EdgeN": the face's own Nth edge, as FreeCAD names a circle's middle on a face
        spot = UtilsAssembly.swapElNameInSubname(ref[1][0], name)
        if spot != (ref[1][1] if len(ref[1]) > 1 else None):
            found.append([ref[0], [ref[1][0], spot]])
    return found


def _line_up_spots(joint):
    """Other spots on the elements picked that are on one axis as the parts are, the joint's then: FreeCAD takes
    the spot nearest the click, and a click on the cylinder's underside nearer a screw hole than the bore put the
    slider on the screw hole's axis, throwing the piston built in the bore over to it (engine batch 7, POLISH #112).
    True if found."""
    import itertools

    import UtilsAssembly  # FreeCAD's Assembly

    z = FreeCAD.Vector(0, 0, 1)
    for first, second in itertools.islice(itertools.product(_spots(joint.Reference1), _spots(joint.Reference2)), 1,
                                          None):
        one = UtilsAssembly.getJcsGlobalPlc(joint.Proxy.findPlacement(joint, first, 0), first)
        two = UtilsAssembly.getJcsGlobalPlc(joint.Proxy.findPlacement(joint, second, 1), second)
        axis = one.Rotation.multVec(z)
        if axis.cross(two.Rotation.multVec(z)).Length < LINED_UP and (two.Base - one.Base).cross(axis).Length < LINED_UP:
            joint.Reference1, joint.Reference2 = first, second
            joint.Proxy.updateJCSPlacements(joint)
            return True
    return False


def touching(first, second):
    """Whether parts `first` and `second`, as they are placed, touch without one being inside the other: built in
    place together (a key in its keyway, a flywheel's bore round a shaft)."""
    import Part

    one, other = Part.getShape(first), Part.getShape(second)
    if one.isNull() or other.isNull():
        return False
    reach = FreeCAD.BoundBox(one.BoundBox)
    reach.enlarge(TOUCHING)
    if not reach.intersect(other.BoundBox) or one.distToShape(other)[0] > TOUCHING:
        return False
    shared = one.common(other)
    return shared.isNull() or shared.Volume < INSIDE


def as_built(joint, before):
    """The parts put back where they were (`before`, from `placements`, ahead of FreeCAD bringing the spots
    together) if the spots were lined up there, or other spots on the elements picked were (`_line_up_spots`),
    and the joint's kind moves along an axis; or, Rigid, if the parts touch there (`touching`). The second spot's
    offset then meets the first where it is. True if so (the joint is met as the parts are)."""
    import UtilsAssembly  # FreeCAD's Assembly

    rigid = joint.JointType == "Fixed"
    if joint.JointType not in ALONG_AN_AXIS and not rigid or not joint.Reference1 or not joint.Reference2:
        return False
    doc = joint.Document
    now = placements(doc)
    _put(doc, before)
    # the spots worked out again where the parts are: FreeCAD frames a spot on a face curved every way (a loft's
    # side) square to the design, not the part, so the one worked out with the part brought to the other spot is
    # turned as the part was; the offset from it turned the intake runner a quarter (engine batch 8)
    joint.Proxy.updateJCSPlacements(joint)
    if rigid:  # touching because a Rigid between them put them so isn't built in place: its spots are meant
        kept = touching(*_parts(joint)) and not _held_to_each_other(joint)
    else:
        kept = lined_up(joint) or _line_up_spots(joint)
    if not kept:
        _put(doc, now)
        return False
    first = UtilsAssembly.getJcsGlobalPlc(joint.Placement1, joint.Reference1)
    second = UtilsAssembly.getJcsGlobalPlc(joint.Placement2, joint.Reference2)
    joint.Offset2 = joint.Offset2.multiply(second.inverse().multiply(first))
    # solved keeping these places as the ones FreeCAD goes back to: it had kept those before it brought the spots
    # together, and the next joint started put the crankshaft back there (turned a quarter, 5/16 in along)
    assembly.assembly_of(doc).solve(True)
    return True


def _held_together(held):
    """{part: the parts held rigidly with it, itself among them} from the joints `held` (Rigid ones)."""
    together = {}
    for joint in held:
        one, other = _parts(joint)
        group = together.get(one, {one}) | together.get(other, {other})
        for part in group:
            together[part] = group
    return together


def _held_to_each_other(joint):
    """Whether the parts `joint` joins are held rigidly together already, by other Rigid joints (POLISH #116's two
    holds that disagree, made by joining a part twice)."""
    one, other = _parts(joint)
    together = _held_together([j for j in _used(joint.Document) if j.JointType == "Fixed" and j.Name != joint.Name])
    return other in together.get(one, ())


def _spots_meet(moving, together, anchored):
    """The parts on each of the joints `moving` brought so its two spots meet (their frames one), with the parts held
    rigidly to them, outward from those `anchored`: the solver can't turn a part back a quarter turn through a joint
    held, and takes a half turn as met. A joint between parts already brought round (a loop) is left to the solve."""
    import UtilsAssembly  # FreeCAD's Assembly

    placed = set(anchored)
    waiting = list(moving)
    while waiting:
        for joint in waiting:
            one, other = _parts(joint)
            if (one in placed) != (other in placed):
                break
        else:
            return
        waiting.remove(joint)
        first = UtilsAssembly.getJcsGlobalPlc(joint.Placement1, joint.Reference1)
        second = UtilsAssembly.getJcsGlobalPlc(joint.Placement2, joint.Reference2)
        if one in placed:
            group, move = together.get(other, {other}), first.multiply(second.inverse())
        else:
            group, move = together.get(one, {one}), second.multiply(first.inverse())
        for part in group:
            part.Placement = move.multiply(part.Placement)
        placed |= group


def _used(doc):
    """The joints of `doc`'s assembly holding two parts, not suppressed."""
    made = assembly.assembly_of(doc)
    if made is None:
        return []
    return [j for j in assembly.joint_group(made).Group
            if getattr(j, "JointType", None) and not getattr(j, "Suppressed", False) and len(_joins(j)) == 2]


def can_put_back(doc):
    """Whether `doc` has a part moving on a joint (turning, sliding), to put back."""
    return any(j.JointType in MOVING for j in _used(doc))


def _followers(used):
    """The parts Follow Cam holds against a cam (studio.services.interactions.follow: its distance joint, the
    follower's face first)."""
    return {_parts(j)[0] for j in used if j.JointType == "Distance" and j.Name.startswith("Follow")}


def put_back(doc):
    """Every part moved on its joints (dragged, driven) put back where it was when they were made: each turning or
    sliding joint at its start (brought there from the grounded parts out, then the assembly solved with them all
    held, as Rigid ones are). Parts held by nothing stay where they are. A follower goes where its cam puts it: put
    where its slider was made, the engine's exhaust tappet came down on the far side of its cam, and the crankshaft
    stopped 7 degrees off top dead center (engine batch 9). True if any part moved."""
    used = _used(doc)
    if not any(j.JointType in MOVING for j in used):
        return False
    followers = _followers(used)
    moving = [j for j in used if j.JointType in MOVING and not set(_parts(j)) & followers]
    before = placements(doc)
    made = assembly.assembly_of(doc)
    if moving:  # else only followers move: their cams put them
        together = _held_together([j for j in used if j.JointType == "Fixed"])
        anchored = set()
        for part in assembly.parts(doc):
            if assembly.is_grounded(part):
                anchored |= together.get(part, {part})
        _spots_meet(moving, together, anchored or together.get(_parts(moving[0])[0], {_parts(moving[0])[0]}))
        kept = [(j, j.JointType, j.Label) for j in moving]
        try:
            for joint in moving:
                joint.JointType = "Fixed"
            made.solve()
        finally:
            for joint, kind, label in kept:
                joint.JointType = kind
                joint.Label = label  # FreeCAD renames a joint after its new kind
    made.solve()
    return any(not part.Placement.isSame(before[name], 1e-9)
               for name, part in ((n, doc.getObject(n)) for n in before) if part is not None)


def make(doc, kind, first, second, pitch=None):
    """A `kind` joint holding `second` to `first`, each (a part, [the spot: its element]); returns it."""
    if kind not in KINDS:
        raise ValueError(f"A joint is {', '.join(KINDS)}, not {kind}")
    made = assembly.assembly_of(doc)
    if made is None:
        raise ValueError("A joint holds a part to another: the design needs two parts (New Part, Insert Part)")
    assembly.mark(made)  # a design made before the mark: FreeCAD's joint would move the grounded part
    joint = assembly.new_joint(made, kind, KINDS[kind])
    joint.Label = kind
    if kind == "Screw":
        joint.Distance = PITCH if pitch is None else pitch
    before = placements(doc)
    joint.Proxy.setJointConnectors(joint, [_reference(first), _reference(second)])
    if as_built(joint, before):
        return joint
    if kind == "Screw":  # FreeCAD brings the spots together for its other kinds
        joint.Proxy.preSolve(joint)
    if face_each_other(joint) or kind == "Screw":
        made.solve()
    return joint
