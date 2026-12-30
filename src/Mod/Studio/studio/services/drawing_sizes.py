# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sizes a shop needs to make a part, read from its shape (PLAN 7.3, docs/adr/0045).

`wanted` lists, for each view of a drawing, the holes and round parts to give a diameter, the rounded corners to give a
radius, and the places to measure to, all from the same corner: a hole's middle, a slot's ends, a step's face, a
pocket's bottom. A round part is measured from its middle instead, and holes evenly spaced round it are said once, with
how far out they are. Each is said once, in the view that shows it best. `drawing.set_sizes` puts them on the sheet.
"""

import math
from dataclasses import dataclass, field

import FreeCAD

from studio.services import blocks

V = FreeCAD.Vector
SAME = 1e-3  # mm: places nearer than this are one
# each view's own across and up, and the way it looks along: which of x, y, z
AXES = {"Front": (0, 2, 1), "Top": (0, 1, 2), "Right": (1, 2, 0), "Flat": (0, 1, 2)}


@dataclass
class Place:
    """A distance to give: from the corner (or a round part's middle) to `at`, across ("X") or up ("Y") a view."""

    view: str
    way: str
    at: float  # from the shape's low corner, mm
    hole: bool  # a hole's middle, else a face
    bend: bool = False  # a flat pattern's bend line


@dataclass
class Round:
    """Circles or arcs of one size in a view, said once."""

    view: str
    radius: float
    whole: bool  # all the way round: a diameter; else a rounded corner's or a slot's radius
    at: list  # [(across, up)] of each middle, from the shape's low corner
    thread: str = ""
    even: bool = False  # evenly spaced round the part's middle


@dataclass
class Wanted:
    places: list = field(default_factory=list)
    rounds: list = field(default_factory=list)
    middle: dict = field(default_factory=dict)  # {view: (across, up)}: where a round part is measured from
    out: list = field(default_factory=list)  # [(view, (across, up))]: a hole of an evenly spaced ring, for how far out

    def rows(self):
        """{(view, way): how many places}."""
        found = {}
        for place in self.places:
            found[place.view, place.way] = found.get((place.view, place.way), 0) + 1
        return found


class _Reader:
    def __init__(self, shape, threads, views):
        self.shape, self.threads, self.views = shape, threads, views
        box = shape.BoundBox
        self.low = box.XMin, box.YMin, box.ZMin
        self.high = box.XMax, box.YMax, box.ZMax
        self.wanted = Wanted()

    def read(self):
        rounds, _halves = blocks.round_faces(self.shape)
        whole = []
        for surface, faces, low, high in rounds:
            whole += [face.hashCode() for face in faces]
            self._whole_round(surface, faces, low, high)
        ends = self._corners(set(whole))
        self._steps(ends)
        for view in self.views:
            self._even_rings(view)
        for round_ in self.wanted.rounds:
            self._where(round_)
        self.wanted.places = self._once(self.wanted.places)
        return self.wanted

    # -- round -------------------------------------------------------------------------------------------------

    def _view_along(self, axis):
        """The view that looks along `axis`, or None: a slanted one is round in none of them."""
        for view in self.views:
            if abs(abs(axis[AXES[view][2]]) - 1) < 1e-9:
                return view
        return None

    def _in(self, view, point):
        across, up, _ = AXES[view]
        return point[across] - self.low[across], point[up] - self.low[up]

    def _extent(self, view):
        across, up, _ = AXES[view]
        return self.high[across] - self.low[across], self.high[up] - self.low[up]

    def _whole_round(self, surface, faces, low, high):
        axis = V(surface.Axis).normalize()
        view = self._view_along(axis)
        if view is None:
            return
        at = self._in(view, surface.Center)
        size, inward = 2 * surface.Radius, blocks.curves_inward(faces[0], surface)
        if not inward and all(abs(size - side) < SAME for side in self._extent(view)):
            self.wanted.middle[view] = at  # as large as the part: the overall size says it
        else:
            self._add_round(view, surface.Radius, True, at, self._thread(surface, axis) if inward else "")
        if inward:  # how deep it goes, whatever is at its bottom
            for end in (low, high):
                self._step(AXES[view][2], (surface.Center + axis * end)[AXES[view][2]], "Front", None)

    def _thread(self, surface, axis):
        for thread in self.threads:
            off = thread["at"] - surface.Center
            if (thread["kind"] == "threaded hole" and thread["axis"].cross(axis).Length < 1e-6
                    and (off - axis * off.dot(axis)).Length < 1e-4
                    and abs(2 * surface.Radius - thread["size"]) < 0.25 * thread["size"]):
                return thread["name"]
        return ""

    def _add_round(self, view, radius, whole, at, thread=""):
        for other in self.wanted.rounds:
            if (other.view, other.whole, other.thread) == (view, whole, thread) and abs(other.radius - radius) < SAME:
                if all(math.dist(at, a) > SAME for a in other.at):
                    other.at.append(at)
                return
        self.wanted.rounds.append(Round(view, radius, whole, [at], thread))

    def _corners(self, whole):
        """The faces going part of the way round; the half-round ones facing in, a slot's ends, are given a place.
        Returns those: the slot's flat sides need none."""
        ends = []
        for face in self.shape.Faces:
            surface = face.Surface
            if surface.TypeId != "Part::GeomCylinder" or face.hashCode() in whole:
                continue
            view = self._view_along(V(surface.Axis).normalize())
            if view is None:
                continue
            at = self._in(view, surface.Center)
            self._add_round(view, surface.Radius, False, at)
            u0, u1, _, _ = face.ParameterRange
            if u1 - u0 > math.pi - 1e-6 and blocks.curves_inward(face, surface):
                ends.append(face)
                self._place(view, at)
        return ends

    def _where(self, round_):
        if round_.whole and not round_.even:
            for at in round_.at:
                self._place(round_.view, at)

    def _place(self, view, at):
        middle = self.wanted.middle.get(view)
        for way, value, zero in zip("XY", at, middle or (0, 0)):
            if abs(value - zero) > SAME:
                self.wanted.places.append(Place(view, way, value, True))

    def _even_rings(self, view):
        """Holes of one size evenly spaced round a round part's middle."""
        middle = self.wanted.middle.get(view)
        if middle is None:
            return
        for round_ in self.wanted.rounds:
            if round_.view != view or not round_.whole or len(round_.at) < 3:
                continue
            outs = [math.dist(at, middle) for at in round_.at]
            turns = sorted(math.atan2(at[1] - middle[1], at[0] - middle[0]) for at in round_.at)
            steps = [b - a for a, b in zip(turns, turns[1:] + [turns[0] + 2 * math.pi])]
            if max(outs) - min(outs) < SAME and max(steps) - min(steps) < 1e-5:
                round_.even = True
                self.wanted.out.append((view, max(round_.at, key=lambda at: (round(at[0], 3), round(at[1], 3)))))

    # -- flat --------------------------------------------------------------------------------------------------

    def _steps(self, slot_ends):
        """Flat faces square to the part, inside its overall size: shoulders, pocket walls and bottoms."""
        beside = [edge for face in slot_ends for edge in face.Edges]
        for face in self.shape.Faces:
            if face.Surface.TypeId != "Part::GeomPlane":
                continue
            normal = face.Surface.Axis
            along = next((n for n in range(3) if abs(abs(normal[n]) - 1) < 1e-9), None)
            if along is None or any(e.isSame(b) for b in beside for e in face.Edges):
                continue  # slanted, or a slot's side: its ends say where it is
            self._step(along, face.Vertexes[0].Point[along] if face.Vertexes else face.CenterOfMass[along], None, face)

    def _step(self, along, value, view, face):
        """A place along x, y or z (0, 1, 2), in the view where `face` is seen best."""
        if min(value - self.low[along], self.high[along] - value) < SAME:
            return
        if "Flat" in self.views:  # a flat pattern, seen from above only
            view = "Flat"
            if along == 2:
                return
        elif view is None:
            box = face.BoundBox
            front = box.YMin - self.low[1] < SAME
            top = self.high[2] - box.ZMax < SAME
            right = "Right" in self.views and self.high[0] - box.XMax < SAME
            view = (("Top" if top and not front else "Front") if along == 0 else
                    ("Right" if right and not top else "Top") if along == 1 else
                    ("Right" if right and not front else "Front"))
        elif along != 2:  # a hole's bottom: seen from the side
            view = "Top" if along == 1 else "Front"
        way = "X" if AXES[view][0] == along else "Y"
        self.wanted.places.append(Place(view, way, value - self.low[along], False))

    def _once(self, places):
        """Each place in a view once, the nearest first."""
        kept = []
        for place in sorted(places, key=lambda p: (not p.hole and not p.bend, self._length(p))):
            if not any((k.view, k.way) == (place.view, place.way) and abs(k.at - place.at) < SAME for k in kept):
                kept.append(place)
        return sorted(kept, key=self._length)

    def _length(self, place):
        middle = self.wanted.middle.get(place.view)
        return abs(place.at - middle["XY".index(place.way)]) if middle else place.at


def wanted(shape, threads=(), views=("Front", "Top", "Right"), bends=()):
    """What to size on the drawing of `shape`, drawn in `views`; `threads`: as blocks.threads_on finds them; `bends`: a
    flat pattern's bend lines, (start, end) each."""
    reader = _Reader(shape, threads, views)
    for start, end in bends:
        for along in (0, 1):
            if abs(start[along] - end[along]) < SAME:
                reader.wanted.places.append(Place("Flat", "XY"[along], start[along] - reader.low[along], False, True))
    return reader.read()
