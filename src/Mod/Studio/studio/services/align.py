# SPDX-License-Identifier: LGPL-2.1-or-later
"""Align (POLISH #197, docs/adr/0043): a part, or a whole assembly imported as a reference, brought to another by a
spot clicked on each, as Fusion's Align does.

A spot is a point, and the way it faces: a flat face's middle, or the middle of a hole in it if the click is nearer
that; a circle's middle (a hole's rim), facing out of the flat face it is in; inside a hole, its nearer rim; a
straight edge's nearest end or middle, along the edge; a corner, facing no way.

What was clicked first moves (`Align.moving`), whole: the import, not the piece of it clicked. That is the outermost
thing the first spot is in and the second is not, so two imports kept in one container move in it. A part held in the
design's assembly (grounded, or joined to another) stays, and the other comes to it. Its place is all that changes: no
joint is made, and nothing follows later.

The spots meet, faces against each other (`flip`: the same way), and it turns no more than that takes; right round, it
stays upright. A corner only slides it. Then `gap` along the way the staying spot faces, `turn` (degrees) about it, and
`line_up`: a second spot on each settles the turn, sides flush or points as near as they come.
"""

import math
import re

import FreeCAD
import Part

from studio.services import assembly

V = FreeCAD.Vector
_ELEMENT = re.compile(r"(?:^|\.)((?:Edge|Vertex|Face)\d+)$")
_SAME = 1e-7
_FOLDER = "App::DocumentObjectGroup"
PICK = "Click a flat face, an edge, a hole or a corner."


class Spot:
    """`point` and `direction` (None for a corner) in the design; `faces_out`: the direction is out of the part, not
    just along an axis; `side`: a flat face itself; `path`: [(object, its name in the path)] from the design in."""

    def __init__(self, path, point, direction=None, faces_out=False, side=False):
        self.path = path
        self.point = V(point)
        self.direction = V(direction).normalize() if direction is not None else None
        self.faces_out = faces_out
        self.side = side

    @property
    def on(self):
        """The name of what was clicked, for people."""
        return self.path[-1][0].Label


def _path(root, sub):
    names = [root.Name] + sub.split(".")
    return list(zip(root.getSubObjectList(sub), names))


def _flat(face):
    """The outward direction of a flat face, or None. A file's flat face may be a spline surface that is flat."""
    if face.Surface.TypeId != "Part::GeomPlane" and face.findPlane() is None:
        return None
    u0, u1, v0, v1 = face.ParameterRange
    return face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)


def _middle(face):
    u0, u1, v0, v1 = face.ParameterRange
    return face.valueAt((u0 + u1) / 2, (v0 + v1) / 2)


def _circles(face):
    return [edge for edge in face.Edges if edge.Curve.TypeId == "Part::GeomCircle"]


def _nearest(point, among, first):
    return first if point is None else min(among, key=lambda p: (p - point).Length)


def _rim(path, shape, edge):
    """A circle: facing out of the one flat face it is in, else along its axis."""
    center = edge.Curve.Center
    outs = [out for out in map(_flat, shape.ancestorsOfType(edge, Part.Face)) if out is not None]
    if len(outs) == 1:
        return Spot(path, center, outs[0], faces_out=True)
    return Spot(path, center, edge.Curve.Axis)


def spot(root, sub, point=None):
    """The spot a click on `sub` of `root` (as FreeCAD's selection gives them, unresolved) at `point` means."""
    found = _ELEMENT.search(sub)
    if not found:
        raise ValueError(PICK)
    element = found.group(1)
    shape = Part.getShape(root, sub[: found.start(1)], needSubElement=False, noElementMap=True)
    path = _path(root, sub)
    if shape.isNull() or not path:
        raise ValueError(PICK)
    piece = shape.getElement(element)
    if isinstance(piece, Part.Vertex):
        return Spot(path, piece.Point)
    if isinstance(piece, Part.Edge):
        if piece.Curve.TypeId == "Part::GeomCircle":
            return _rim(path, shape, piece)
        if piece.Curve.TypeId != "Part::GeomLine":
            raise ValueError(PICK)
        a, b = (piece.valueAt(p) for p in piece.ParameterRange)
        return Spot(path, _nearest(point, [(a + b) / 2, a, b], (a + b) / 2), b - a)
    out = _flat(piece)
    if out is not None:
        middle = _middle(piece)
        among = [middle] + [edge.Curve.Center for edge in _circles(piece)]
        return Spot(path, _nearest(point, among, middle), out, faces_out=True, side=True)
    rims = _circles(piece)
    if rims:
        edge = rims[0] if point is None else min(rims, key=lambda e: (e.Curve.Center - point).Length)
        return _rim(path, shape, edge)
    if hasattr(piece.Surface, "Axis"):
        return Spot(path, _on_axis(piece), piece.Surface.Axis)
    raise ValueError(PICK)


def _on_axis(face):
    """The middle of a round face, on its axis."""
    surface = face.Surface
    axis = V(surface.Axis).normalize()
    center = surface.Center if hasattr(surface, "Center") else surface.Position
    return center + axis * (face.CenterOfMass - center).dot(axis)


def _across(direction):
    """A direction square to `direction`: up, as near as that goes, so a half turn about it keeps things upright; for
    up itself, X."""
    up = V(0, 0, 1)
    level = up - direction * up.dot(direction)
    if level.Length > 0.1:
        return level.normalize()
    side = V(1, 0, 0) - direction * direction.x
    return side.normalize()


def _onto(a, b):
    """The least turn that takes direction `a` to `b`."""
    if a.dot(b) < -1 + 1e-9:
        return FreeCAD.Rotation(_across(b), 180)
    return FreeCAD.Rotation(a, b)


def _about(point, rotation):
    return FreeCAD.Placement(point - rotation.multVec(point), rotation)


def _held(obj):
    """Whether something else says where `obj` is: it is grounded, joined, or attached."""
    if getattr(obj, "MapMode", "Deactivated") != "Deactivated":
        return True
    made = obj.getParentGeoFeatureGroup()
    if made is None or made.TypeId != assembly.ASSEMBLY:
        return False
    if assembly.is_grounded(obj):
        return True
    import UtilsAssembly  # FreeCAD's Assembly

    group = assembly.joint_group(made)
    return any(obj in (UtilsAssembly.getMovingPart(joint.Reference1), UtilsAssembly.getMovingPart(joint.Reference2))
               for joint in (group.Group if group is not None else [])
               if hasattr(joint, "Reference1") and not getattr(joint, "Suppressed", False))


def _apart(first, second):
    """(what holds both spots or None, what the first is in there, what the second is), folders of the tree left out."""
    def solid(path):
        return [step for step in path if step[0].TypeId != _FOLDER]

    one, two = solid(first.path), solid(second.path)
    same = 0
    while same < min(len(one), len(two)) and one[same][0] == two[same][0]:
        same += 1
    # what is in a part linked from another file is that file's to move
    linked = next((obj for obj, _ in one[:same] if obj.TypeId == "App::Link"), None)
    inside = linked or (one[same - 1][0] if same else None)
    if linked is not None or same == len(one) or same == len(two) or (
            inside is not None and inside.TypeId not in ("App::Part", assembly.ASSEMBLY)):
        raise ValueError(f"Both spots are on {inside.Label}. "
                         "Click one on what should move, and one on what it goes to.")
    return one[:same], one[same][0], two[same][0]


def both_held(first, second):
    """Whether neither thing two spots are on can move."""
    try:
        _, mine, theirs = _apart(first, second)
    except ValueError:
        return False
    return _held(mine) and _held(theirs)


class Align:
    def __init__(self, first, second):
        inside, mine, theirs = _apart(first, second)
        if _held(mine):
            if _held(theirs):
                raise ValueError(f"{mine.Label} and {theirs.Label} are both held (grounded, or by joints), so neither "
                                 "can move. Free one first.")
            first, second, mine, theirs = second, first, theirs, mine
        self.moving, self.staying = mine, theirs
        self._from, self._to = first, second
        self._frame = _frame_of(inside, first)
        self._was = FreeCAD.Placement(mine.Placement)
        self.flip = False
        self.gap = 0.0
        self.turn = 0.0

    @property
    def target(self):
        """The spot on what stays."""
        return self._to

    def side_of(self, spot_there):
        """Which of the two a further spot is on (`moving` or `staying`); said if on neither."""
        for obj, _ in spot_there.path:
            if obj in (self.moving, self.staying):
                return obj
        raise ValueError(f"That isn't on {self.moving.Label} or {self.staying.Label}. "
                         "Align Another starts on something else.")

    def _axis(self):
        """What the turn and the gap are about: the way the staying spot faces, else the moving one, else up."""
        return self._to.direction or self._from.direction or V(0, 0, 1)

    def motion(self):
        """How it moves, in the design."""
        mine, theirs = self._from, self._to
        turned = FreeCAD.Rotation()
        if mine.direction is not None and theirs.direction is not None:
            goal = theirs.direction
            against = mine.faces_out and theirs.faces_out
            if against or mine.direction.dot(goal) < -_SAME:
                goal = goal * -1
            turned = _onto(mine.direction, goal)
        axis = self._axis()
        if self.flip:
            turned = FreeCAD.Rotation(_across(axis), 180).multiply(turned)
        turned = FreeCAD.Rotation(axis, self.turn).multiply(turned)
        to = theirs.point + axis * self.gap
        return FreeCAD.Placement(to - turned.multVec(mine.point), turned)

    def _put(self, placement):
        if not self.moving.Placement.isSame(placement, 1e-12):
            self.moving.Placement = placement

    def apply(self):
        """Puts it there."""
        frame = self._frame
        self._put(frame.inverse().multiply(self.motion()).multiply(frame).multiply(self._was))

    def put_back(self):
        self._put(self._was)

    def line_up(self, first, second):
        """Turns it so a second pair of spots, one on each (as they are now, after `apply`), line up."""
        mine, theirs = self.side_of(first), self.side_of(second)
        if mine == self.staying:
            first, second, mine, theirs = second, first, theirs, mine
        if mine != self.moving or theirs != self.staying:
            raise ValueError(f"Click one more spot on {self.moving.Label}, and where it goes on {self.staying.Label}.")
        axis = self._axis()
        center = self._to.point

        def flat(vector):
            return vector - axis * vector.dot(axis)

        if first.side and second.side and flat(first.direction).Length > 0.1 and flat(second.direction).Length > 0.1:
            a, b = flat(first.direction), flat(second.direction)
        else:
            a, b = flat(first.point - center), flat(second.point - center)
        if a.Length < 1e-4 or b.Length < 1e-4:
            raise ValueError("Those are in the middle of the turn, so they can't settle it. Click spots farther out.")
        self.turn += math.degrees(math.atan2(axis.dot(a.cross(b)), a.dot(b)))


def _frame_of(inside, spot_in):
    """The frame of what holds the thing that moves, in the design's."""
    if not inside:
        return FreeCAD.Placement()
    root = spot_in.path[0][0]
    names = "".join(name + "." for _, name in spot_in.path[1:])
    depth = next(i for i, (obj, _) in enumerate(spot_in.path) if obj == inside[-1][0])
    if depth == 0:
        return root.Placement
    return root.getSubObject("".join(name + "." for name in names.split(".")[:depth]), retType=3)
