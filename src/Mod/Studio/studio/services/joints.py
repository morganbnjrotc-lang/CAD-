# SPDX-License-Identifier: LGPL-2.1-or-later
"""Joints like Fusion's (PLAN 5.4, docs/adr/0022).

A joint holds one of a design's parts to another, at a spot on each (a face, an edge, a hole's center: FreeCAD
works out the spot's frame, its Z the joint's axis), and lets it move only as its kind says. Fusion's kinds, in
Fusion's order, each made of FreeCAD's joint of the same motion (FreeCAD's "Fixed" is Fusion's Rigid):

- Rigid: not at all. Revolute: turning about the axis. Slider: sliding along it. Cylindrical: both.
- Ball: turning any way about the spot.
- Screw: turning and sliding together, by the thread's pitch (mm per turn). FreeCAD's screw joint, between the
  two parts themselves: a nut on a bolt (docs/CORE_PATCHES.md: FreeCAD's own drives a separate slider).

The second part moves to the first (FreeCAD's joint brings the spots together, then the assembly is solved).
No GUI here: the joint's view provider is added when the GUI is up.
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
    elements = list(elements)
    return [part, elements if len(elements) == 2 else [elements[0], elements[0]]]


def make(doc, kind, first, second, pitch=None):
    """A `kind` joint holding `second` to `first`, each (a part, [the spot: its element]); returns it."""
    if kind not in KINDS:
        raise ValueError(f"A joint is {', '.join(KINDS)}, not {kind}")
    made = assembly.assembly_of(doc)
    if made is None:
        raise ValueError("A joint holds a part to another: the design needs two parts (New Part, Insert Part)")
    import JointObject  # FreeCAD's Assembly

    joint = assembly.joint_group(made).newObject("App::FeaturePython", kind)
    JointObject.Joint(joint, JointObject.JointTypes.index(KINDS[kind]))
    joint.Label = kind
    if kind == "Screw":
        joint.Distance = PITCH if pitch is None else pitch
    joint.Proxy.setJointConnectors(joint, [_reference(first), _reference(second)])
    if kind == "Screw":  # FreeCAD brings the spots together for its other kinds
        joint.Proxy.preSolve(joint)
        made.solve()
    return joint
