# SPDX-License-Identifier: LGPL-2.1-or-later
"""Placing and dragging a 3D spline's points in the view, as in Fusion (PLAN 4.5, docs/adr/0017). No Qt here.

The shell passes on the left mouse button's presses, drags and releases in the view's pixels and the panel's
edits, and implements `View` over FreeCAD's 3D view; this decides what they do:

- A press on a point's dot (the nearest within GRAB pixels) picks that point, and dragging moves it: over the
  model onto the model, elsewhere on the plane through it facing you, held where on the dot it was grabbed.
  A wobble of up to CLICK pixels doesn't move it.
- A click elsewhere (a press and a release at most CLICK pixels apart) places a point: on the curve, between
  its neighbours; on the model under the cursor; or else in space, on the plane through the last point (the
  first when adding at the start, the origin for the very first) facing you. New points go at the end, or at
  the start (`at_start`). A press elsewhere that drags is the view's (navigation): nothing happens here.
- Delete takes the picked point out; typed coordinates move a point; the loop switch closes or opens it.

Mistakes (two neighbouring points at one place, too few points left) change nothing and are named in
`problem`; the next good edit clears it. Points are in the document's coordinates (the view's); the shell
turns them into the spline's. `points_changed(done)` is called when they change, done False while a drag goes
on (show it) and True when an edit is finished (keep it); `picked()` when another point is picked.
"""

import math
from dataclasses import dataclass

import FreeCAD

from studio.services import spline3d

V = FreeCAD.Vector
GRAB = 10  # pixels: a press this close to a point's dot picks it
CLICK = 4  # pixels: a press and a release closer than this are a click; farther, a drag


class View:
    """What the editing needs of the 3D view: the shell's, over FreeCAD's, or the tests' fake."""

    def screen(self, point):
        """(x, y): where `point` is on the screen, in pixels."""
        raise NotImplementedError

    def ray(self, x, y):
        """(origin, direction): the line of sight under pixel (x, y)."""
        raise NotImplementedError

    def facing(self):
        """The direction the view looks in."""
        raise NotImplementedError

    def model_at(self, x, y):
        """The model's point under pixel (x, y), not the spline's own; None over empty space."""
        raise NotImplementedError

    def curve_at(self, x, y):
        """The point of the spline's curve under pixel (x, y), or None."""
        raise NotImplementedError


def on_plane(origin, direction, anchor, normal):
    """Where the line from `origin` along `direction` meets the plane through `anchor` with `normal`; None
    when it runs along the plane."""
    across = direction.dot(normal)
    if abs(across) < 1e-12:
        return None
    return origin + direction * ((anchor - origin).dot(normal) / across)


@dataclass
class _Drag:
    index: int
    start: tuple  # the press, in pixels
    anchor: FreeCAD.Vector  # the plane through the point, facing the view
    normal: FreeCAD.Vector
    offset: FreeCAD.Vector  # from where the dot was grabbed to its point
    moving: bool = False


class SplinePoints:
    """A 3D spline's points being placed and dragged (in the document's coordinates)."""

    def __init__(self, view, points=(), closed=False, origin=V(0, 0, 0), points_changed=None, picked=None):
        self.view = view
        self.points = [V(p) for p in points]
        self.closed = closed
        self.origin = V(origin)
        self.at_start = False
        self.selected = None
        self.problem = ""
        self._points_changed = points_changed or (lambda done: None)
        self._picked = picked or (lambda: None)
        self._press = None  # a press off the dots: (x, y)
        self._drag = None  # a press on a dot

    # -- the mouse -------------------------------------------------------------------------------------------

    @property
    def dragging(self):
        """Whether a press on a dot is held (the shell then passes on the cursor's moves)."""
        return self._drag is not None

    def press(self, x, y):
        index = self._dot_at(x, y)
        if index is None:
            self._press = (x, y)
            return
        self.select(index)
        point, normal = self.points[index], self.view.facing()
        grabbed = on_plane(*self.view.ray(x, y), point, normal)
        self._drag = _Drag(index, (x, y), point, normal, point - grabbed if grabbed is not None else V())

    def drag(self, x, y):
        drag = self._drag
        if drag is None:
            return
        if not drag.moving and max(abs(x - drag.start[0]), abs(y - drag.start[1])) <= CLICK:
            return
        drag.moving = True
        target = self.view.model_at(x, y)
        if target is None:
            hit = on_plane(*self.view.ray(x, y), drag.anchor, drag.normal)
            if hit is None:
                return
            target = hit + drag.offset
        points = list(self.points)
        points[drag.index] = V(target)
        self._edit(points, done=False)

    def release(self, x, y):
        drag, press = self._drag, self._press
        self._drag = self._press = None
        if drag is not None:
            if drag.moving:
                self._points_changed(True)
            return
        if press is not None and max(abs(x - press[0]), abs(y - press[1])) <= CLICK:
            self._click(x, y)

    def _click(self, x, y):
        on_curve = self.view.curve_at(x, y) if len(self.points) >= 2 else None
        if on_curve is not None:
            try:
                index = spline3d.insert_index(self.points, self.closed, on_curve)
            except ValueError as e:
                self.problem = str(e)
                return
            self._add(index, on_curve)
            return
        target = self.view.model_at(x, y)
        if target is None:
            anchor = (self.points[0] if self.at_start else self.points[-1]) if self.points else self.origin
            target = on_plane(*self.view.ray(x, y), anchor, self.view.facing())
            if target is None:
                return
        self._add(0 if self.at_start else len(self.points), target)

    def _dot_at(self, x, y):
        nearest = None
        for index, point in enumerate(self.points):
            sx, sy = self.view.screen(point)
            away = math.hypot(sx - x, sy - y)
            if away <= GRAB and (nearest is None or away < nearest[0]):
                nearest = (away, index)
        return None if nearest is None else nearest[1]

    # -- the panel -------------------------------------------------------------------------------------------

    def select(self, index):
        if index != self.selected:
            self.selected = index
            self._picked()

    def set_point(self, index, point):
        points = list(self.points)
        points[index] = V(point)
        self._edit(points)

    def delete(self):
        if self.selected is None:
            return
        points = list(self.points)
        del points[self.selected]
        if self._edit(points):
            self.select(min(self.selected, len(points) - 1) if points else None)

    def set_closed(self, closed):
        if closed != self.closed:
            self._edit(list(self.points), closed=closed)

    # -- every change ----------------------------------------------------------------------------------------

    def _add(self, index, point):
        points = list(self.points)
        points.insert(index, V(point))
        if self._edit(points):
            if index == self.selected:
                self._picked()  # the same number, another point
            else:
                self.select(index)

    def _edit(self, points, closed=None, done=True):
        """Takes `points` (and `closed`) if they make a spline: once it has enough points it keeps enough."""
        closed = self.closed if closed is None else closed
        try:
            if closed or len(self.points) >= spline3d.least(self.closed):
                spline3d.check(points, closed)
            else:
                spline3d.check_apart(points, closed)
        except ValueError as e:
            self.problem = str(e)
            return False
        self.points, self.closed, self.problem = points, closed, ""
        self._points_changed(done)
        return True
