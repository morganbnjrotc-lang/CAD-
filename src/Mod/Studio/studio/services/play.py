# SPDX-License-Identifier: LGPL-2.1-or-later
"""Play: a design's motion worked out first, then shown (PLAN 5R.7, engine batch 10; POLISH #157).

The user's try of engine batch 9: dragging the flywheel round stuttered, "even on a good computer there will be
stutters, maybe we should have some sort of sim mode that does all the calculation and then gives you an
animation"; and "will the springs be springy?". Play turns the part picked on its joint (the flywheel, held to the
crankshaft, turns on the crankshaft's bearing) with FreeCAD's solver working out each frame first (its simulation,
studio.services.joints.Drive, as the joint preview's motion); then each frame is only a matter of putting the parts
where they are. A spring from the library (studio.services.library) is squashed by the part across from its top
(the tappet spring by the guide's arm), down to as short as it can be, and grows back to its free length when let
go. It leaves nothing in the design: the parts back where they were, no step to undo.
"""

import math

import FreeCAD

from studio.services import assembly, joints, library

V = FreeCAD.Vector
TURNING = ("Revolute", "Cylindrical")  # FreeCAD's joint kinds a part turns on
SECONDS_PER_TURN = 2.0
FPS = 30
SHORTEST = 0.3  # a spring squashed to this of its built length is coil on coil (its pitch is four wires)


def _joints_of(made):
    group = assembly.joint_group(made) if made is not None else None
    return [j for j in (group.Group if group is not None else [])
            if hasattr(j, "JointType") and not getattr(j, "Suppressed", False)]


def _held_with(part, every):
    """The names of the parts held rigidly to `part` (FreeCAD's Fixed joints), `part`'s own among them."""
    held, todo = {part.Name}, [part]
    while todo:
        here = todo.pop()
        for joint in every:
            if joint.JointType != "Fixed":
                continue
            ends = joints._joins(joint)
            if here in ends:
                for other in ends:
                    if other.Name not in held:
                        held.add(other.Name)
                        todo.append(other)
    return held


def driver(part):
    """The joint `part` turns on: its own, or that of the part it is held rigidly to (the flywheel's: the
    crankshaft's on its bearing). Of several, the one on a part that stays put (not the crank pin's in the rod)."""
    made = assembly.assembly_of(part.Document)
    every = _joints_of(made)
    group = _held_with(part, every)
    grounded = set()
    for p in assembly.parts(part.Document):
        if assembly.is_grounded(p):
            grounded |= _held_with(p, every)
    turning = []
    if not group & grounded:
        for joint in every:
            if joint.JointType in TURNING:
                inside = [p for p in joints._joins(joint) if p.Name in group]
                if len(inside) == 1 and len(joints._joins(joint)) == 2:
                    turning.append(joint)
    if not turning:
        raise ValueError(f"{part.Label} turns on no joint: pick a part that turns (a crank, a flywheel) to play")
    staying = [j for j in turning if any(p.Name in grounded for p in joints._joins(j))]
    return (staying or turning)[0]


def placement_of(part):
    """Where `part` is in the design (a link, Clone's copy, has no global placement of its own)."""
    if hasattr(part, "getGlobalPlacement"):
        return part.getGlobalPlacement()
    parent = part.getParentGeoFeatureGroup()
    return parent.getGlobalPlacement().multiply(part.Placement) if parent is not None else part.Placement


def springs(doc):
    """The design's springs from the library."""
    return [p for p in assembly.parts(doc) if getattr(p, library.ITEM, "") == "Compression spring"]


class Spring:
    """A library spring and the part across from its top, as they are now: how squashed it is as they move."""

    def __init__(self, spring):
        self.part = spring
        self.built = getattr(spring, library.LENGTH).Value
        self.free = library.free_length(spring)
        outside = library.pin_diameter(getattr(spring, library.SIZE))
        wire = outside * library.SPRING["wire"]
        place = placement_of(spring)
        up = place.Rotation.multVec(V(0, 0, 1))
        start = place.multVec(V(0, 0, self.built - wire))  # in its top seat: a part already into it counts
        _, self.presser, met = library.room_from(spring.Document, start, up, (outside - wire) / 2,
                                                 2 * self.free + wire, skip=(spring,))
        self._met = placement_of(self.presser).inverse().multVec(met) if self.presser is not None else None

    def factor(self):
        """Its length now over its built length: 1 as built, less squashed, more let go (no longer than free)."""
        if self.presser is None or self.built <= 0:
            return 1.0
        met = placement_of(self.presser).multVec(self._met)
        top = placement_of(self.part).inverse().multVec(met).z
        return max(SHORTEST, min(self.free, top) / self.built)


class Play:
    """`part` turned `turns` times over `seconds` (two a turn when not said), worked out first: `len()` frames,
    `show(frame)` puts the parts where they are then (0: where they were), `squashes()` says how squashed each
    spring is there. `close()` when done."""

    def __init__(self, part, turns=1.0, seconds=None, fps=FPS):
        self.joint = driver(part)
        self.doc = part.Document
        seconds = float(seconds or abs(turns) * SECONDS_PER_TURN)
        self.springs = [Spring(s) for s in springs(self.doc)]  # as they are, before anything moves
        self._undo = bool(self.doc.UndoMode)
        if self._undo:
            self.doc.openTransaction("Play")
        try:
            self._drive = joints.Drive(self.joint, turn=f"{2 * math.pi * turns / seconds!r}*time", seconds=seconds,
                                       fps=fps)
        except Exception:
            if self._undo:
                self.doc.abortTransaction()
            raise
        if not len(self._drive):
            self.close()
            raise ValueError(f"{part.Label} can't turn: the solver found no way to move it")

    def __len__(self):
        return len(self._drive) if self._drive is not None else 0

    def show(self, frame):
        self._drive.show(frame)

    def squashes(self):
        """{a spring's name: its length now over its built length}."""
        return {s.part.Name: s.factor() for s in self.springs}

    def close(self):
        if self._drive is None:
            return
        drive, self._drive = self._drive, None
        try:
            drive.close()
        finally:
            if self._undo:
                self.doc.abortTransaction()
