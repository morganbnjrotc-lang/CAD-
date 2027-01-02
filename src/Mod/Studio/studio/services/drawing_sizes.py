# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sizes a shop needs to make a part, read from its shape (PLAN 7.3, docs/adr/0045).

`wanted` lists, for each view of a drawing, the holes and round parts to give a diameter, the rounded corners to give a
radius, and the places to measure to, all from the same corner: a hole's middle, a slot's ends, a step's face, a
pocket's bottom. A round part is measured from its middle instead, and holes evenly spaced round it are said once, with
how far out they are. Each is said once, in the view that shows it best. `drawing.set_sizes` puts them on the sheet.

A hole is read whole, from its mouth to its bottom (`Hole`): drilled through or so deep, counterbored, countersunk,
threaded. Its note says all of it (studio.services.hole_notes), so its bottom gets no size of its own. Its middle is
marked where it is seen round, and its axis where it is seen from the side.
"""

import math
from dataclasses import dataclass, field

import FreeCAD

from studio.services import blocks

V = FreeCAD.Vector
SAME = 1e-3  # mm: places nearer than this are one
# each view's own across and up, and the way it looks along: which of x, y, z
AXES = {"Front": (0, 2, 1), "Top": (0, 1, 2), "Right": (1, 2, 0), "Flat": (0, 1, 2)}
TOWARD = {"Front": -1, "Top": 1, "Right": 1, "Flat": 1}  # which way along it the viewer is


@dataclass
class Place:
    """A distance to give: from the corner (or a round part's middle) to `at`, across ("X") or up ("Y") a view."""

    view: str
    way: str
    at: float  # from the shape's low corner, mm
    hole: bool  # a hole's middle, else a face
    bend: bool = False  # a flat pattern's bend line


@dataclass(frozen=True)
class Thread:
    """A hole's thread: its name ("1/4-20 UNC-2B"), and how deep it goes, None: as deep as the hole."""

    name: str
    depth: float = None


@dataclass(frozen=True)
class Hole:
    """What there is to say of a hole besides its diameter, in mm."""

    depth: float = None  # from the part's face to the end of its full width; None: through
    bore: tuple = ()  # a counterbore's (diameter, depth)
    sink: tuple = ()  # a countersink's (diameter, angle in degrees)
    far: bool = False  # it goes in from the side away from the viewer


@dataclass
class Round:
    """Circles or arcs of one size in a view, said once."""

    view: str
    radius: float
    whole: bool  # all the way round: a diameter; else a rounded corner's or a slot's radius
    at: list  # [(across, up)] of each middle, from the shape's low corner
    thread: Thread = None
    even: bool = False  # evenly spaced round the part's middle
    ring: float = 0.0  # then how wide the circle they are on is
    hole: Hole = None
    faces: list = field(default_factory=list)  # the whole rounds': one of the shape's faces for each of `at`


@dataclass
class _Cut:
    """A stretch of a hole along its axis, toward the viewer: round, or a cone (two radii)."""

    low: float
    high: float
    low_radius: float
    high_radius: float
    faces: list
    cylinder: int = None  # which of blocks.round_faces


@dataclass
class Wanted:
    places: list = field(default_factory=list)
    rounds: list = field(default_factory=list)
    middle: dict = field(default_factory=dict)  # {view: (across, up)}: where a round part is measured from
    out: list = field(default_factory=list)  # [(view, (across, up))]: a hole of an evenly spaced ring, for how far out
    marks: dict = field(default_factory=dict)  # {view: {(across, up): radius}}: a round thing's middle, the widest there
    axes: dict = field(default_factory=dict)  # {view: {(way, at): [low, high]}}: its axis from the side

    def rows(self):
        """{(view, way): how many places}."""
        found = {}
        for place in self.places:
            found[place.view, place.way] = found.get((place.view, place.way), 0) + 1
        return found


def _said(*values):
    return tuple(round(value, 4) for value in values)


def _width(cut):
    return max(cut.low_radius, cut.high_radius)


def _stacks(cuts):
    """Cuts on one line as the holes they make: those that touch, end to end, low to high."""
    stacks = []
    for cut in sorted(cuts, key=lambda c: (c.low, c.high)):
        if stacks and abs(stacks[-1][-1].high - cut.low) < SAME:
            stacks[-1].append(cut)
        else:
            stacks.append([cut])
    return stacks


class _Reader:
    def __init__(self, shape, threads, views):
        self.shape, self.threads, self.views = shape, threads, views
        box = shape.BoundBox
        self.low = box.XMin, box.YMin, box.ZMin
        self.high = box.XMax, box.YMax, box.ZMax
        self.wanted = Wanted()
        self.flats = None

    def read(self):
        rounds, _halves = blocks.round_faces(self.shape)
        whole = []
        self.floors = {}  # {(which of x, y, z, where): the edges there of holes whose note says how deep}
        said = self._holes(rounds)
        for n, (surface, faces, low, high) in enumerate(rounds):
            whole += [face.hashCode() for face in faces]
            self._center_lines(surface, low, high)
            if n not in said:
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
        if not inward and all(abs(size - side) < SAME for side in self._extent(view)) and self._outline_is(view, at, size):
            self.wanted.middle[view] = at  # as large as the part: the overall size says it
        else:
            self._add_round(view, surface.Radius, True, at, self._thread(surface, axis) if inward else None, None, faces[0])
        if inward:  # how deep it goes, whatever is at its bottom
            for end in (low, high):
                self._step(AXES[view][2], (surface.Center + axis * end)[AXES[view][2]], "Front", None)

    def _outline_is(self, view, at, size):
        """Whether all of the part is inside a circle as large as it is: not a square with a boss as wide on it."""
        return all(math.dist(self._in(view, point), at) < size / 2 + 0.01 for edge in self.shape.Edges
                   for point in edge.discretize(Number=2 if edge.Curve.TypeId == "Part::GeomLine" else 9))

    def _thread(self, surface, axis):
        for thread in self.threads:
            off = thread["at"] - surface.Center
            if (thread["kind"] == "threaded hole" and thread["axis"].cross(axis).Length < 1e-6
                    and (off - axis * off.dot(axis)).Length < 1e-4
                    and abs(2 * surface.Radius - thread["size"]) < 0.25 * thread["size"]):
                return Thread(thread.get("said", thread["name"]), thread.get("depth"))
        return None

    def _add_round(self, view, radius, whole, at, thread=None, hole=None, face=None):
        for other in self.wanted.rounds:
            if ((other.view, other.whole, other.thread, other.hole) == (view, whole, thread, hole)
                    and abs(other.radius - radius) < SAME):
                if all(math.dist(at, a) > SAME for a in other.at):
                    other.at.append(at)
                    other.faces.append(face)
                return
        self.wanted.rounds.append(Round(view, radius, whole, [at], thread, hole=hole, faces=[face]))

    # -- holes, mouth to bottom --------------------------------------------------------------------------------

    def _holes(self, rounds):
        """The holes a note says all of, each a Round with its Hole; which of `rounds` they take."""
        lines = {}
        for n, (surface, faces, low, high) in enumerate(rounds):
            axis = V(surface.Axis).normalize()
            view = self._view_along(axis)
            if view is not None and blocks.curves_inward(faces[0], surface):
                ends = sorted(self._along(view, surface.Center + axis * end) for end in (low, high))
                self._line(lines, view, surface.Center).append(_Cut(*ends, surface.Radius, surface.Radius, faces, n))
        if not lines:
            return set()
        for view, center, cut in self._cones():
            self._line(lines, view, center).append(cut)
        said = set()
        for (view, _), (center, cuts) in lines.items():
            for stack in _stacks(cuts):
                said |= self._hole(view, center, stack, rounds)
        return said

    def _along(self, view, point):
        return point[AXES[view][2]] * TOWARD[view]

    def _line(self, lines, view, center):
        at = self._in(view, center)
        return lines.setdefault((view, tuple(round(n, 2) for n in at)), (center, []))[1]

    def _cones(self):
        """The cones cut into it all the way round: [(view, a point on its axis, _Cut)]."""
        found = {}
        for face in self.shape.Faces:
            surface = face.Surface
            if surface.TypeId != "Part::GeomCone" or not blocks.curves_inward(face, surface):
                continue
            axis = V(surface.Axis).normalize()
            view = self._view_along(axis)
            if view is None:
                continue
            ends = {}  # {where along the axis: its radius there}
            for edge in face.Edges:
                if edge.Length > SAME and edge.Curve.TypeId == "Part::GeomCircle":
                    ends[round(self._along(view, edge.Curve.Center), 4)] = edge.Curve.Radius
            if len(ends) == 1:
                ends[round(self._along(view, surface.Apex), 4)] = 0.0
            if len(ends) != 2:
                continue
            (low, low_radius), (high, high_radius) = sorted(ends.items())
            turn = face.ParameterRange[1] - face.ParameterRange[0]
            key = view, round(surface.Apex.x, 3), round(surface.Apex.y, 3), round(surface.Apex.z, 3), low, high
            was = found.setdefault(key, [view, surface.Apex, _Cut(low, high, low_radius, high_radius, []), 0.0])
            was[2].faces.append(face)
            was[3] += turn
        return [(view, apex, cut) for view, apex, cut, turn in found.values() if turn > 2 * math.pi - 1e-6]

    def _hole(self, view, center, stack, rounds):
        """One hole's Round, if a note has words for it; which of `rounds` it takes."""
        low, high = stack[0].low, stack[-1].high
        closed = [radius < SAME or self._closed(view, center, cut, end, past) for radius, cut, end, past in (
            (stack[0].low_radius, stack[0], low, -0.01), (stack[-1].high_radius, stack[-1], high, 0.01))]
        if all(closed):
            return set()
        far = closed[1] or not closed[0] and _width(stack[0]) > _width(stack[-1]) + SAME
        cuts = [_Cut(-c.high, -c.low, c.high_radius, c.low_radius, c.faces, c.cylinder) for c in stack] if far \
            else stack[::-1]  # from its mouth in: high is out
        mouth, through = cuts[0].high, not any(closed)
        if cuts[-1].low_radius < SAME:
            cuts = cuts[:-1]  # a drill's point
        bore = sink = ()
        if len(cuts) == 2 and cuts[0].cylinder is not None:
            bore = _said(2 * cuts[0].low_radius, cuts[0].high - cuts[0].low)
        elif len(cuts) == 2 and abs(cuts[0].low_radius - cuts[1].high_radius) < SAME:
            angle = 2 * math.degrees(math.atan2(cuts[0].high_radius - cuts[0].low_radius, cuts[0].high - cuts[0].low))
            sink = _said(2 * cuts[0].high_radius, angle)
        elif len(cuts) != 1:
            return set()
        main = cuts[-1]
        if main.cylinder is None or bore and bore[0] < 2 * main.low_radius or sink and sink[1] <= 0:
            return set()
        surface, faces, _, _ = rounds[main.cylinder]
        hole = Hole(None if through else _said(mouth - main.low)[0], bore, sink, far and not (through and len(cuts) == 1))
        self._add_round(view, surface.Radius, True, self._in(view, surface.Center),
                        self._thread(surface, V(surface.Axis).normalize()), hole, faces[0])
        edges = [edge for cut in stack for face in cut.faces for edge in face.Edges]
        for cut in stack:
            for end in (cut.low, cut.high):
                self.floors.setdefault((AXES[view][2], round(end * TOWARD[view], 3)), []).extend(edges)
        return {cut.cylinder for cut in stack if cut.cylinder is not None}

    def _closed(self, view, center, cut, end, past):
        """Whether `cut` has a bottom at its `end`, `past` which the part goes on (toward the viewer: +). Told by the flat
        face there where there is one: asking whether a point is in the part takes 7 ms, a plate has hundreds of holes."""
        along, at = AXES[view][2], end * TOWARD[view]
        if min(at - self.low[along], self.high[along] - at) < SAME:
            return False
        edges = [edge for face in cut.faces for edge in face.Edges]
        for outer, inner in self._flats().get((along, round(at, 3)), ()):
            if any(edge.isSame(other) for edge in edges for other in outer):
                return True  # a round floor: the hole's end goes round it
            if any(edge.isSame(other) for edge in edges for other in inner):
                return False  # a face with the hole in it
        point = V(center)
        point[along] = (end + past) * TOWARD[view]
        return self.shape.isInside(point, 1e-6, False)

    def _flats(self):
        """{(which of x, y, z, where): [(the edges round a flat face there, those of the holes in it)]}"""
        if self.flats is None:
            self.flats = {}
            for face in self.shape.Faces:
                if face.Surface.TypeId == "Part::GeomPlane" and face.Vertexes:
                    normal = face.Surface.Axis
                    along = next((n for n in range(3) if abs(abs(normal[n]) - 1) < 1e-9), None)
                    if along is not None:
                        rings = [wire.Edges for wire in face.Wires]
                        outer = face.OuterWire.Edges
                        inner = [e for ring in rings if not ring[0].isSame(outer[0]) for e in ring]
                        key = along, round(face.Vertexes[0].Point[along], 3)
                        self.flats.setdefault(key, []).append((outer, inner))
        return self.flats

    def _center_lines(self, surface, low, high):
        axis = V(surface.Axis).normalize()
        seen = self._view_along(axis)
        if seen is None:
            return
        along, ends = AXES[seen][2], [surface.Center + axis * end for end in (low, high)]
        for view in self.views:
            at = self._in(view, surface.Center)
            if AXES[view][2] == along:
                marks = self.wanted.marks.setdefault(view, {})
                key = tuple(round(n, 4) for n in at)
                marks[key] = max(marks.get(key, 0), surface.Radius)
                continue
            way = 0 if AXES[view][0] == along else 1
            span = sorted(self._in(view, end)[way] for end in ends)
            lines = self.wanted.axes.setdefault(view, {})
            key = "XY"[way], round(at[1 - way], 4)
            was = lines.get(key, span)
            lines[key] = [min(was[0], span[0]), max(was[1], span[1])]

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
                round_.even, round_.ring = True, 2 * max(outs)
                if round_.hole is None:  # its note says it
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
            value = face.Vertexes[0].Point[along] if face.Vertexes else face.CenterOfMass[along]
            there = self.floors.get((along, round(value, 3)))
            if there and all(any(edge.isSame(other) for other in there) for edge in face.Edges):
                continue  # a hole's floor: its note says how deep
            self._step(along, value, None, face)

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
