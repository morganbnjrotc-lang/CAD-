# SPDX-License-Identifier: LGPL-2.1-or-later
"""The axis a new Revolve starts on (the user's notes on engine batch 5, 2026-12-13, POLISH #84: "error when I start
the revolve").

FreeCAD starts every Revolve and Revolve Cut on the sketch's up-and-down axis; when that runs through the sketch, the
tool opened on an error ("Revolve axis intersects the sketch") before anything was picked. `start_axis` names one that
works, in the sketch's own coordinates: a construction line drawn in the sketch, the first that works (Inventor takes a
sketch's centerline: engine batch 8's carburetor, drawn off to the side round its own axis, was turned round the
up-and-down one into a ring); else the up-and-down axis; else the sideways axis. None when every one runs
through: FreeCAD's start stays, and its message says why. `start` moves a Revolve just made onto it, before FreeCAD
first works it out. A Helix too (engine batch 9's tappet spring, its wire drawn beside a line along the tappet's axis):
FreeCAD starts it on the up-and-down axis as well.

An axis runs through a sketch when one of its closed shapes (a wire) has points on both sides of it; touching it is
fine (a profile drawn on the axis).
"""

import FreeCAD

TOUCHING = 1e-6  # mm
REVOLVES = frozenset({"PartDesign::Revolution", "PartDesign::Groove", "PartDesign::AdditiveHelix",
                      "PartDesign::SubtractiveHelix"})
SKETCH = "Sketcher::SketchObject"


def _wires(sketch):
    """The sketch's shapes, in its own coordinates."""
    shape = sketch.Shape.copy()
    shape.Placement = FreeCAD.Placement()
    return shape.Wires


def _runs_through(wires, point, direction):
    """Does the line through `point` along `direction`, in the sketch's plane, run through one of `wires`?"""
    across = FreeCAD.Vector(-direction.y, direction.x, 0)
    across.normalize()
    for wire in wires:
        sides = [(p - point).dot(across) for edge in wire.Edges for p in edge.discretize(24)]
        if sides and max(sides) > TOUCHING and min(sides) < -TOUCHING:
            return True
    return False


def _construction_lines(sketch):
    """(name, point, direction) of the sketch's construction lines, named as FreeCAD's axes are: Axis0, Axis1…"""
    lines = []
    for index, geometry in enumerate(sketch.Geometry):
        if geometry.TypeId == "Part::GeomLineSegment" and sketch.getConstruction(index):
            lines.append((f"Axis{len(lines)}", geometry.StartPoint, geometry.EndPoint - geometry.StartPoint))
    return lines


def start_axis(sketch):
    """The axis of `sketch` a Revolve of it starts on: "AxisN", "V_Axis" or "H_Axis"; None when each runs through."""
    wires = _wires(sketch)
    origin = FreeCAD.Vector()
    for name, point, direction in _construction_lines(sketch):
        if direction.Length > TOUCHING and not _runs_through(wires, point, direction):
            return name
    if not _runs_through(wires, origin, FreeCAD.Vector(0, 1, 0)):
        return "V_Axis"
    if not _runs_through(wires, origin, FreeCAD.Vector(1, 0, 0)):
        return "H_Axis"
    return None


def start(feature):
    """A Revolve, Revolve Cut or Helix just made on a sketch's up-and-down axis, FreeCAD's start, moved to one that
    works. True if moved."""
    if feature.TypeId not in REVOLVES or not feature.Profile or not feature.ReferenceAxis:
        return False
    sketch = feature.Profile[0]
    axis_object, axis_names = feature.ReferenceAxis
    if getattr(sketch, "TypeId", "") != SKETCH or axis_object != sketch or list(axis_names) != ["V_Axis"]:
        return False
    better = start_axis(sketch)
    if better in (None, "V_Axis"):
        return False
    feature.ReferenceAxis = (sketch, [better])
    return True
