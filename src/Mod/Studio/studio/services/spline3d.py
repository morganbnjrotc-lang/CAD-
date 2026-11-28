# SPDX-License-Identifier: LGPL-2.1-or-later
"""3D sketch splines, like Fusion's (PLAN 4.5, docs/adr/0017).

A 3D Spline is a curve through points placed anywhere in space, in a Part Design body, for routing wires,
cables and tubing (a pipe follows it, PLAN 4.6). The curve goes through every point exactly, in order, and is
smooth: OCC's interpolation, a cubic B-spline parameterized by the distances between the points (chord
length), C2, so it has no kinks and no jumps in how sharply it bends (through three points, one quadratic
piece; through two, a line). Moving a point bends it mostly near that point. A closed one is a loop, smooth
where it joins too.

It is a `Part::Part2DObjectPython`, as Draft's wires are, because a body takes 2D objects (sketches) besides
its solid features: so Part Design's pipe can follow it, and the body's tip stays where it was. Its points
are in its own coordinates, which are the body's while its placement isn't moved.

Edits (move, add at either end, put a point on the curve, take one out) check the points first and change
nothing when they are wrong, with a message naming what is: too few points, or two neighbouring points at the
same place. Points set some other way make the feature report the same message.
"""

import FreeCAD
import Part

V = FreeCAD.Vector
KIND = "Part::Part2DObjectPython"
GROUP = "3D Spline"
SAME = 1e-6  # mm: neighbouring points closer than this are at the same place


def least(closed=False):
    """How few points a spline can have: 2, or 3 for a loop."""
    return 3 if closed else 2


def check(points, closed=False):
    """Raises ValueError naming what is wrong with `points` for a spline (`closed`: a loop)."""
    if len(points) < least(closed):
        raise ValueError(f"A {'closed ' if closed else ''}3D spline needs at least {least(closed)} points")
    check_apart(points, closed)


def check_apart(points, closed=False):
    """Raises ValueError when two neighbouring points of `points` are at the same place (however many)."""
    neighbours = [(n, n + 1) for n in range(len(points) - 1)]
    if closed and len(points) > 2:
        neighbours.append((len(points) - 1, 0))  # in a loop, the last point and the first
    for a, b in neighbours:
        if V(points[a]).distanceToPoint(V(points[b])) < SAME:
            raise ValueError(f"Points {a + 1} and {b + 1} are at the same place")


def insert_index(points, closed, point):
    """Where `point`, on the curve through `points`, goes among them: between the points it lies between."""
    along = curve(points, closed)
    at = along.parameter(V(point))
    return sum(1 for p in points if along.parameter(V(p)) < at)


def curve(points, closed=False):
    """The smooth curve through `points`, in order (a loop if `closed`)."""
    points = [V(p) for p in points]
    check(points, closed)
    made = Part.BSplineCurve()
    made.interpolate(Points=points, PeriodicFlag=closed)
    return made


class SplineFeature:
    """The proxy of a 3D Spline (Part::Part2DObjectPython)."""

    def __init__(self, obj):
        obj.Proxy = self
        self.add_properties(obj)

    @staticmethod
    def add_properties(obj):
        if not hasattr(obj, "Points"):
            obj.addProperty("App::PropertyVectorList", "Points", GROUP,
                            "The points the curve goes through, in order, in its own coordinates (the body's)")
        if not hasattr(obj, "Closed"):
            obj.addProperty("App::PropertyBool", "Closed", GROUP, "A loop: the last point joins the first, smoothly")

    def execute(self, obj):
        shape = Part.Wire([curve(list(obj.Points), obj.Closed).toShape()])
        shape.Placement = obj.Placement
        obj.Shape = shape

    def onDocumentRestored(self, obj):
        self.add_properties(obj)

    def dumps(self):
        return None

    def loads(self, state):
        return None


def make(body, points, closed=False):
    """A 3D Spline in `body` through `points` (in the body's coordinates), a loop if `closed`."""
    points = [V(p) for p in points]
    check(points, closed)
    spline = body.newObject(KIND, "Spline3D")
    SplineFeature(spline)
    spline.Label = "3D Spline"
    spline.Closed = closed
    spline.Points = points
    return spline


def _set(spline, points):
    check(points, spline.Closed)
    spline.Points = points


def move(spline, index, point):
    """Point `index` (from 0) moved to `point`, in the spline's coordinates."""
    points = list(spline.Points)
    points[index] = V(point)
    _set(spline, points)


def add(spline, point, at_start=False):
    """`point` added at the end (or the start); its index."""
    points = list(spline.Points)
    if at_start:
        points.insert(0, V(point))
    else:
        points.append(V(point))
    _set(spline, points)
    return 0 if at_start else len(points) - 1


def insert_on_curve(spline, point):
    """`point`, on the curve, put between the points it lies between; its index."""
    points = list(spline.Points)
    index = insert_index(points, spline.Closed, point)
    points.insert(index, V(point))
    _set(spline, points)
    return index


def remove(spline, index):
    """Point `index` taken out."""
    points = list(spline.Points)
    del points[index]
    _set(spline, points)


def local(spline, point):
    """`point`, in the document's coordinates, in the spline's own."""
    return spline.getGlobalPlacement().inverse().multVec(V(point))


def world(spline, point):
    """`point`, in the spline's coordinates, in the document's."""
    return spline.getGlobalPlacement().multVec(V(point))
