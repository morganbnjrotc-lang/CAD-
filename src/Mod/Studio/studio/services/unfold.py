# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sheet metal laid flat (PLAN 6, docs/adr/0044).

A sheet metal shape is one even thickness: flat pieces joined by bends (parts of cylinders). `Sheet` walks it from one
flat face, over the edges it goes on smoothly across, so it stays on one side of the sheet. Each bend is unrolled about
its neutral line, the line in the metal that neither stretches nor squeezes: `k` (the K factor) of the thickness out
from the inside of the bend, so a bend of angle a and inside radius r is a * (r + k * thickness) long laid flat.

`flat()` is the flat pattern: one face on the XY plane, its longest side level, with a line down the middle of each
bend. `skin(part)` is the surface partway there (0 folded, 1 flat) as triangles, for the animation: every bend opens
evenly, keeping its neutral length, so nothing stretches on the way.
"""

import math
from dataclasses import dataclass, field

import FreeCAD
import Part

V = FreeCAD.Vector
K_FACTOR = 0.44  # mild steel and aluminum bent in air; a shop gives its own
SMOOTH = 1 - 1e-5  # two faces' normals along an edge the sheet goes on across
PLANE, CYLINDER = "Part::GeomPlane", "Part::GeomCylinder"
FINE = 0.02  # mm: how near the animation's triangles are


@dataclass
class Bend:
    """A bend: `angle` in degrees, `radius` its inside radius, `up`: toward the side looked at."""

    angle: float
    radius: float
    up: bool


@dataclass
class BendLine:
    start: V
    end: V
    angle: float
    radius: float
    up: bool


@dataclass
class _Roll:
    """A bend's own coordinates: `at` a point where it starts, `rad` out from the axis there, `along` the way it goes,
    `axis` what it turns about; `r` the radius of the side walked on, `neutral` the neutral line's."""

    at: V
    rad: V
    along: V
    axis: V
    r: float
    neutral: float
    inside: float

    def uv(self, point):
        """(angle from the start, along the axis) of a point on the bend."""
        out = point - (self.at - self.rad * self.r)
        angle = math.atan2(out.dot(self.along), out.dot(self.rad))
        return (angle if angle > -1e-4 else angle + 2 * math.pi), out.dot(self.axis)

    def point(self, angle, high, part, deep=0.0):
        """Where that point is partway flat, `deep` below the side walked on."""
        shut = 1.0 - part
        level = self.at + self.axis * high
        sink = math.copysign(deep, self.r - self.neutral)  # below the outside is nearer the axis
        if shut < 1e-6:
            return level + self.along * (self.neutral * angle) - self.rad * sink
        wide = self.neutral / shut + (self.r - self.neutral)
        turn = angle * shut
        return level - self.rad * wide + (self.rad * math.cos(turn) + self.along * math.sin(turn)) * (wide - sink)

    def after(self, angle, part):
        """How what comes after the bend moves, from folded."""
        turn = angle * (1.0 - part)
        back = FreeCAD.Rotation(self.axis, math.degrees(turn - angle))
        center = self.at - self.rad * self.r
        out = self.rad * math.cos(angle) + self.along * math.sin(angle)
        return FreeCAD.Placement(self.point(angle, 0, part) - back.multVec(center + out * self.r), back)


@dataclass
class Piece:
    """A face of the side walked on; what it was reached from, and through which bend's end."""

    face: Part.Face
    parent: int = -1
    roll: _Roll = None  # a bend's own coordinates
    entry: float = 0.0  # reached from a bend: the angle on it
    bend: Bend = None
    sweep: float = 0.0
    mesh: list = field(default=None, repr=False)
    highs: tuple = None  # a bend's ends along its axis


def _normal(face, point):
    return face.normalAt(*face.Surface.parameter(point))


def _inner_point(face):
    """A point well inside a flat face."""
    points, triangles = face.tessellate(1.0)
    a, b, c = max(triangles, key=lambda t: (points[t[1]] - points[t[0]]).cross(points[t[2]] - points[t[0]]).Length)
    return (points[a] + points[b] + points[c]) / 3


def _along(seams, p, q):
    """Whether the short line from `p` to `q` lies along one of `seams`."""
    for a, b in seams:
        way = b - a
        if (max((x - a).cross(way).Length for x in (p, q)) < 1e-4 * way.Length
                and -1e-4 < ((p + q) / 2 - a).dot(way) < way.Length ** 2 + 1e-4):
            return True
    return False


def _seen_from(normal):
    return round(normal.z, 6), round(-normal.y, 6), round(normal.x, 6)


class Sheet:
    """`shape`'s sheet, walked from `face` ("Face3"; its largest flat face otherwise)."""

    def __init__(self, shape, face=None, k=K_FACTOR):
        self.k = k
        flats = [f for f in shape.Faces if f.Surface.TypeId == PLANE]
        base = shape.getElement(face) if face else None
        if base is None and flats:  # of the largest, the one on top or in front: "up" is then up
            largest = max(f.Area for f in flats)
            base = max((f for f in flats if f.Area > (1 - 1e-6) * largest), key=lambda f: _seen_from(f.normalAt(0, 0)))
        if base is None or base.Surface.TypeId != PLANE:
            raise ValueError("Sheet metal starts from a flat face, and this has none there.")
        inner = _inner_point(base)
        self.base_normal = base.normalAt(0, 0)
        self.thickness = self._thickness(shape, inner)
        if self.thickness > 0.5 * math.sqrt(base.Area):
            raise ValueError("That is too thick to be sheet metal.")
        self.pieces = [Piece(base)]
        self._walk(shape)
        self.bends = [piece.bend for piece in self.pieces if piece.bend is not None]
        self._check(shape)

    def _thickness(self, shape, inner):
        reach = shape.BoundBox.DiagonalLength + 1
        inside = Part.makeLine(inner, inner - self.base_normal * reach).common(shape)
        ends = [(inner - v.Point).dot(self.base_normal) for e in inside.Edges for v in e.Vertexes
                if min((inner - w.Point).Length for w in e.Vertexes) < 1e-3]
        if not ends:
            raise ValueError("That face isn't on a solid.")
        return max(ends)

    def _walk(self, shape):
        seen = [self.pieces[0].face]
        at = 0
        while at < len(self.pieces):
            piece = self.pieces[at]
            for edge in piece.face.Edges:
                if edge.Curve.TypeId != "Part::GeomLine":
                    continue
                middle = edge.valueAt(sum(edge.ParameterRange) / 2)
                normal = _normal(piece.face, middle)
                for face in shape.ancestorsOfType(edge, Part.Face):
                    if any(face.isSame(old) for old in seen):
                        continue
                    if _normal(face, middle).dot(normal) < SMOOTH:
                        continue  # round the edge of the sheet
                    seen.append(face)
                    self.pieces.append(self._piece(face, at, middle, normal, edge))
            at += 1

    def _piece(self, face, parent, middle, normal, edge):
        entry = 0.0
        if self.pieces[parent].roll is not None:
            entry = self.pieces[parent].roll.uv(middle)[0]
        if face.Surface.TypeId == PLANE:
            return Piece(face, parent, entry=entry)
        if face.Surface.TypeId != CYLINDER:
            raise ValueError("It has a curved face that isn't a plain bend, so it can't be laid flat.")
        surface = face.Surface
        axis = V(surface.Axis).normalize()
        out = middle - surface.Center
        rad = (out - axis * out.dot(axis)).normalize()
        along = axis.cross(rad)
        u0, u1, v0, v1 = face.ParameterRange
        if (face.valueAt((u0 + u1) / 2, (v0 + v1) / 2) - middle).dot(along) < 0:
            axis, along = axis * -1, along * -1
        outside = normal.dot(rad) > 0
        inside = surface.Radius - self.thickness if outside else surface.Radius
        if inside < -1e-6:
            raise ValueError("A round edge is smaller than the sheet is thick, so it isn't a bend.")
        roll = _Roll(middle, rad, along, axis, surface.Radius, inside + self.k * self.thickness, inside)
        sweep = u1 - u0
        return Piece(face, parent, roll, entry, Bend(math.degrees(sweep), inside, not outside), sweep)

    def _check(self, shape):
        """One even thickness: the walk accounts for all of the solid."""
        metal = 0.0
        for piece in self.pieces:
            middle = 1.0
            if piece.roll is not None:  # the metal of a bend is its middle line's length by the thickness
                middle = (piece.roll.inside + self.thickness / 2) / piece.roll.r
            metal += piece.face.Area * middle * self.thickness
        if abs(metal - shape.Volume) > 0.05 * shape.Volume:
            raise ValueError("It isn't one thickness all over, joined by bends, so it can't be laid flat.")

    # -- partway -----------------------------------------------------------------------------------------------

    def placement(self, index, part):
        """How piece `index` moves from folded to `part` of the way flat (a bend: how its start does)."""
        piece = self.pieces[index]
        if piece.parent < 0:
            return FreeCAD.Placement()
        before = self.placement(piece.parent, part)
        roll = self.pieces[piece.parent].roll
        return before if roll is None else before.multiply(roll.after(piece.entry, part))

    def skin(self, part):
        """The whole surface `part` of the way flat: (points, triangles by index), the triangles the same each time."""
        points, triangles = [], []
        for index, piece in enumerate(self.pieces):
            spots, faces, rim = self._meshed(index)
            move, start = self.placement(index, part), len(points)
            if piece.roll is None:
                down = _normal(piece.face, spots[0]) * -self.thickness
                points += [move.multVec(p) for p in spots] + [move.multVec(p + down) for p in spots]
            else:
                for deep in (0.0, self.thickness):
                    points += [move.multVec(piece.roll.point(a, high, part, deep)) for a, high in spots]
            under = start + len(spots)
            triangles += [(start + a, start + b, start + c) for a, b, c in faces]
            triangles += [(under + c, under + b, under + a) for a, b, c in faces]
            for a, b in rim:
                triangles += [(start + a, under + a, under + b), (start + a, under + b, start + b)]
        return points, triangles

    def bend_lines(self, part):
        """The line down each bend's middle `part` of the way flat, one on each side of the metal: BendLines."""
        lines = []
        for index, piece in enumerate(self.pieces):
            if piece.roll is None:
                continue
            move = self.placement(index, part)
            for deep in (0.0, self.thickness):
                a, b = (move.multVec(piece.roll.point(piece.sweep / 2, high, part, deep)) for high in self._highs(piece))
                lines.append(BendLine(a, b, piece.bend.angle, piece.bend.radius, piece.bend.up))
        return lines

    @staticmethod
    def _highs(piece):
        """How far along its axis a bend's middle line starts and ends on the metal."""
        if piece.highs is None:
            roll = piece.roll
            ends = [roll.uv(v.Point)[1] for v in piece.face.Vertexes]
            line = Part.makeLine(*(roll.point(piece.sweep / 2, high, 0.0) for high in (min(ends) - 1, max(ends) + 1)))
            there = [roll.uv(v.Point)[1] for v in line.common(piece.face).Vertexes] or ends
            piece.highs = min(there), max(there)
        return piece.highs

    def outline(self):
        """The sheet's rim on both its sides, as pairs of `skin`'s points: not where a bend begins or ends."""
        pairs, start = [], 0
        for index in range(len(self.pieces)):
            spots, _, rim = self._meshed(index)
            for a, b in rim:
                pairs += [(start + a, start + b), (start + len(spots) + a, start + len(spots) + b)]
            start += 2 * len(spots)
        return pairs

    def _meshed(self, index):
        """Piece `index`'s mesh: its points (a bend's by angle and height), triangles, and rim, a point pair each."""
        piece = self.pieces[index]
        if piece.mesh is None:
            spots, faces = piece.face.tessellate(FINE)
            sides = [(t[i], t[(i + 1) % 3]) for t in faces for i in range(3)]
            there, seams = set(sides), self._seams(index)
            rim = [(a, b) for a, b in sides if (b, a) not in there and not _along(seams, spots[a], spots[b])]
            piece.mesh = [piece.roll.uv(p) for p in spots] if piece.roll is not None else spots, faces, rim
        return piece.mesh

    def _seams(self, index):
        """The ends of the straight edges where piece `index` meets the next ones."""
        piece = self.pieces[index]
        beside = [p.face for n, p in enumerate(self.pieces) if p.parent == index or n == piece.parent]
        return [[v.Point for v in e.Vertexes] for e in piece.face.Edges
                if any(e.isSame(o) for face in beside for o in face.Edges)]

    # -- flat --------------------------------------------------------------------------------------------------

    def flat(self):
        """The flat pattern."""
        faces, lines = [], []
        for index, piece in enumerate(self.pieces):
            move = self.placement(index, 1.0)
            if piece.roll is None:
                face = piece.face.copy()
                face.Placement = move.multiply(face.Placement)
            else:
                face, line = self._unrolled(piece)
                face.Placement = move
                lines.append(BendLine(move.multVec(line[0]), move.multVec(line[1]), piece.bend.angle,
                                      piece.bend.radius, piece.bend.up))
            faces.append(face)
        whole = faces[0].multiFuse(faces[1:]).removeSplitter() if len(faces) > 1 else faces[0]
        laid = sum(f.Area for f in faces)
        overlaps = whole.Area < laid - max(1e-2, 1e-4 * laid)  # a curved edge's area is worked out that near
        level = self._level(whole).inverse()
        whole = whole.copy()
        whole.Placement = level.multiply(whole.Placement)
        for line in lines:
            line.start, line.end = level.multVec(line.start), level.multVec(line.end)
        return Flat(whole.Faces[0] if len(whole.Faces) == 1 else whole, lines, self.thickness, overlaps)

    def _unrolled(self, piece):
        """A bend's face unrolled, and the line down its middle."""
        roll = piece.roll
        wires = []

        def there(point):
            angle, high = roll.uv(point)
            return roll.point(angle, high, 1.0)

        for wire in piece.face.Wires:
            edges = []
            for edge in wire.Edges:
                a, b = edge.ParameterRange
                straight = edge.Curve.TypeId == "Part::GeomLine" or (
                    edge.Curve.TypeId == "Part::GeomCircle" and abs(edge.Curve.Axis.dot(roll.axis)) > SMOOTH)
                if straight:
                    edges.append(Part.makeLine(there(edge.valueAt(a)), there(edge.valueAt(b))))
                    continue
                curve = Part.BSplineCurve()
                curve.interpolate([there(p) for p in edge.discretize(Number=97)])  # evenly along it
                edges.append(curve.toShape())
            wires.append(Part.Wire(Part.__sortEdges__(edges)))
        face = Part.makeFace(wires, "Part::FaceMakerBullseye")
        if face.normalAt(0, 0).dot(roll.rad) * (roll.r - roll.neutral) < 0:
            face.reverse()  # facing the way the pieces beside it do, or they don't merge into one face
        middle = roll.at + roll.along * (roll.neutral * piece.sweep / 2)
        return face, tuple(middle + roll.axis * high for high in self._highs(piece))

    def _level(self, shape):
        """The frame the flat pattern is drawn in: its longest straight side level."""
        sides = [e for e in shape.Edges if e.Curve.TypeId == "Part::GeomLine"]
        side = max(sides, key=lambda e: e.Length, default=None)
        x = (side.valueAt(side.LastParameter) - side.valueAt(side.FirstParameter)).normalize() if side else V(1, 0, 0)
        if side is None and abs(self.base_normal.x) > 0.9:
            x = V(0, 1, 0)
        turn = FreeCAD.Rotation(x, V(), self.base_normal, "ZXY")
        back = turn.inverted()
        local = [back.multVec(v.Point) for v in shape.Vertexes]
        corner = V(min(p.x for p in local), min(p.y for p in local), local[0].z) if local else V()
        return FreeCAD.Placement(turn.multVec(corner), turn)


@dataclass
class Flat:
    """The flat pattern on the XY plane: its `face`, the `bends`' lines, and whether it `overlaps` itself (then it
    can't be cut from one sheet)."""

    face: Part.Shape
    bends: list
    thickness: float
    overlaps: bool = False

    def solid(self):
        return self.face.extrude(V(0, 0, -self.thickness))
