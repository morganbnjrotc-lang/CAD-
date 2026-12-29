# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sheet folded along a sketched line, like Fusion's Bend (PLAN 6.4, docs/adr/0044).

The line is the middle of the bend. The bend takes its length out of the sheet on both sides of it (`k`, the K factor,
says how much: see `unfold`), so the part laid flat again is the sheet it was, with the line where it was drawn.

A line folds the piece of sheet it is drawn on right across, however short it is; beside a slot, only the side it is on.
Several lines fold at once, each piece going along with the folds between it and the one that stays put: the largest,
or the one at `held`. The sheet folds toward the side the sketch is seen from, or away from it (`down`). Holes and
slanted sides in the way of the bend are bent with the metal round them.
"""

import math

import FreeCAD
import Part

from studio.services import unfold

V = FreeCAD.Vector
GROUP = "Fold"
KIND = "PartDesign::FeatureAdditivePython"
NEAR = 1e-6
STEP = 1e-3  # mm: how far past a face to look for what is there
FINE = 33  # points along a curved or slanted side bent round
NO_LINE = "Sketch a straight line across the sheet, where it should fold."


class _Bend:
    """A fold's own coordinates, entered from one side: `start` on the inside of the bend-to-be where the bend begins,
    `out` across the line, `up` the way it folds, `axis` along the line."""

    def __init__(self, middle, axis, up, half, angle, radius, thick):
        self.axis, self.up, self.out = axis, up, up.cross(axis)
        self.half, self.angle, self.radius, self.thick = half, angle, radius, thick
        self.middle = middle
        self.start = middle - self.out * half
        self.center = self.start + up * radius

    def turned(self):
        """The same fold entered from its other side."""
        return _Bend(self.middle, self.axis * -1, self.up, self.half, self.angle, self.radius, self.thick)

    def beyond(self):
        """How what is past the bend moves."""
        turn = FreeCAD.Rotation(self.axis, self.angle)
        return FreeCAD.Placement(self.center - turn.multVec(self.center + self.out * (2 * self.half)), turn)

    def flat(self, point):
        """(across, along) of a point of the sheet."""
        away = point - self.start
        return away.dot(self.out), away.dot(self.axis)

    def bent(self, across, along, deep):
        """Where the sheet's point at (across, along) goes, `deep` from the axis."""
        turn = math.radians(self.angle) * across / (2 * self.half)
        return self.center + self.axis * along + (self.out * math.sin(turn) - self.up * math.cos(turn)) * deep

    def unbent(self, point):
        away = point - self.center
        turn = math.atan2(away.dot(self.out), -away.dot(self.up))
        turn = turn if turn > -NEAR else turn + 2 * math.pi
        return self.start + self.out * (turn / math.radians(self.angle) * 2 * self.half) + self.axis * away.dot(self.axis)

    def solid(self, face):
        """`face`, the bend's strip of the sheet, bent: a slice of a pipe, cut by the strip's other sides."""
        near, far = self.radius, self.radius + self.thick
        along = [self.flat(p)[1] for e in face.Edges for p in e.discretize(Number=FINE)]
        low, high = min(along), max(along)
        corners = [self.bent(0, a, d) for a, d in ((low, near), (low, far), (high, far), (high, near))]
        whole = Part.Face(Part.makePolygon(corners + corners[:1])).revolve(self.center, self.axis, self.angle)
        sides = [side for e in face.Edges for side in self._sides(e, low, high)]
        if not sides:
            return whole
        _, parts = whole.generalFuse(sides)
        kept = [s for part in parts[0] for s in part.Solids if self._on(face, s)]
        if not kept:
            raise ValueError("The sheet's shape there couldn't be bent. Move the line a little.")
        return kept[0] if len(kept) == 1 else kept[0].multiFuse(kept[1:])

    def _sides(self, edge, low, high):
        """The faces through the metal that one of the strip's sides becomes; none where the slice already ends."""
        near, far = 0.9 * self.radius, self.radius + self.thick + 0.1 * self.radius
        a, b = edge.ParameterRange
        (x1, z1), (x2, z2) = self.flat(edge.valueAt(a)), self.flat(edge.valueAt(b))
        straight = edge.Curve.TypeId == "Part::GeomLine"
        if straight and abs(x1 - x2) < NEAR:
            if min(abs(x1), abs(x1 - 2 * self.half)) < STEP:
                return []
            corners = [self.bent(x1, z, d) for z, d in ((z1, near), (z1, far), (z2, far), (z2, near))]
            return [Part.Face(Part.makePolygon(corners + corners[:1]))]
        if straight and abs(z1 - z2) < NEAR:
            if min(abs(z1 - low), abs(z1 - high)) < NEAR:
                return []
            line = Part.makeLine(self.bent(min(x1, x2), z1, near), self.bent(min(x1, x2), z1, far))
            return [line.revolve(self.center, self.axis, self.angle * abs(x2 - x1) / (2 * self.half))]
        faces = []
        for first, last in ((a, (a + b) / 2), ((a + b) / 2, b)):  # a whole circle in two, so neither closes on itself
            spots = [self.flat(edge.valueAt(first + (last - first) * n / (FINE - 1))) for n in range(FINE)]
            rails = []
            for deep in (near, far):
                curve = Part.BSplineCurve()
                curve.interpolate([self.bent(x, z, deep) for x, z in spots])
                rails.append(curve.toShape())
            faces.append(Part.makeRuledSurface(*rails))
        return faces

    def _on(self, face, solid):
        """Whether a piece of the slice is metal: its outside, laid flat again, is on the strip."""
        outer = max((f for f in solid.Faces if f.Surface.TypeId == unfold.CYLINDER
                     and abs(f.Surface.Radius - self.radius - self.thick) < STEP), key=lambda f: f.Area, default=None)
        return outer is not None and face.isInside(self.unbent(unfold._inner_point(outer)), STEP, True)


class _Strip:
    """The metal a fold takes: the `solid`, its `face` on the inside of the bend, and the pieces of sheet (by number)
    `before` and `after` it, as `bend` is entered."""

    def __init__(self, bend, solid, face):
        self.bend, self.solid, self.face = bend, solid, face
        self.before, self.after = set(), set()

    def meet(self, pieces):
        for face in self.solid.Faces:
            if face.Surface.TypeId != unfold.PLANE:
                continue
            way = face.normalAt(0, 0).dot(self.bend.out)
            spot = unfold._inner_point(face)
            across = self.bend.flat(spot)[0]
            if abs(way) < 1 - NEAR or abs(across - (0 if way < 0 else 2 * self.bend.half)) > STEP:
                continue
            spot += self.bend.out * math.copysign(2 * STEP, way)
            (self.before if way < 0 else self.after).update(
                n for n, piece in enumerate(pieces) if piece.isInside(spot, STEP / 10, True))


def _touches(line, shape):
    return sum(e.Length for e in line.common(shape).Edges) > STEP


def _sheet(shape, lines, normal):
    """(a point on the side of the sheet facing `normal`, its thickness) where `lines` are."""
    best = None
    for face in shape.Faces:
        if face.Surface.TypeId != unfold.PLANE or abs(face.normalAt(0, 0).dot(normal)) < 1 - NEAR:
            continue
        spot = face.Vertexes[0].Point if face.Vertexes else unfold._inner_point(face)
        off = (spot - lines[0][0]).dot(normal)
        if all(_touches(Part.makeLine(a + normal * off, b + normal * off), face) for a, b in lines):
            rank = round(abs(off), 6), -face.Area
            if best is None or rank < best[0]:
                best = rank, face
    if best is None:
        raise ValueError("The line isn't on the sheet: draw it on the sheet's flat face, across where it should fold.")
    face = best[1]
    inner, out = unfold._inner_point(face), face.normalAt(0, 0)
    inside = Part.makeLine(inner, inner - out * (shape.BoundBox.DiagonalLength + 1)).common(shape)
    thick = max((inner - v.Point).dot(out) for e in inside.Edges for v in e.Vertexes
                if min((inner - w.Point).Length for w in e.Vertexes) < STEP)
    if thick > 0.5 * math.sqrt(face.Area):
        raise ValueError("That is too thick to be sheet metal.")
    return (inner if out.dot(normal) > 0 else inner + normal * thick), thick


def _parted(shape, lines, normal, angle, radius, down, k):
    """(the pieces of sheet between the folds, the _Strips)."""
    if not 0 < angle <= 180:
        raise ValueError("The angle is how far the sheet folds from flat: more than 0°, up to 180°.")
    if radius <= 0:
        raise ValueError("The bend's radius has to be more than 0.")
    if not lines:
        raise ValueError(NO_LINE)
    top, thick = _sheet(shape, lines, normal)
    up = normal * -1 if down else V(normal)
    inside = top - normal * thick if down else top
    half = math.radians(angle) * (radius + k * thick) / 2
    big = 2 * shape.BoundBox.DiagonalLength + 10
    strips = []
    for a, b in lines:
        a, b = (p - up * (p - inside).dot(up) for p in (a, b))
        bend = _Bend(a, (b - a).normalize(), up, half, angle, radius, thick)
        slab = Part.makeBox(2 * half, big, big, V(0, -big / 2, -big / 2))
        slab.Placement = FreeCAD.Placement(bend.start, FreeCAD.Rotation(bend.out, bend.axis, V(), "XYZ"))
        core = Part.makeLine(a - up * (thick / 2), b - up * (thick / 2))
        for solid in shape.common(slab).Solids:
            if _touches(core, solid):
                _add(strips, _strip(bend, solid, inside))
    if not strips:
        raise ValueError("The line isn't on the sheet: draw it across where it should fold.")
    pieces = shape.cut([s.solid for s in strips]).Solids
    for strip in strips:
        strip.meet(pieces)
        if not strip.before or not strip.after:
            room = FreeCAD.Units.Quantity(half, FreeCAD.Units.Length).UserString
            raise ValueError(f"The line is too near the sheet's edge: the bend takes {room} on each side of it.")
        if strip.before & strip.after:
            raise ValueError("The sheet goes on round the end of that fold, so it can't bend there. Cut it free first, "
                             "or draw the line where it goes right across.")
    return pieces, strips


def _strip(bend, solid, inside):
    faces = [f for f in solid.Faces if f.Surface.TypeId == unfold.PLANE and f.normalAt(0, 0).dot(bend.up) > 1 - NEAR
             and abs((f.Vertexes[0].Point - inside).dot(bend.up)) < STEP]
    if len(faces) != 1 or abs(faces[0].Area * bend.thick - solid.Volume) > 1e-3 * solid.Volume:
        raise ValueError("Something is in the way of the bend: a wall, or a hole that isn't straight through. The sheet "
                         "has to be flat where it folds.")
    return _Strip(bend, solid, faces[0])


def _add(strips, new):
    for old in strips:
        shared = old.solid.common(new.solid).Volume
        if shared < 1e-6 * new.solid.Volume:
            continue
        if shared > (1 - 1e-6) * new.solid.Volume and old.bend.axis.cross(new.bend.axis).Length < NEAR:
            return  # one line drawn in two parts
        raise ValueError("Two of the lines cross, or are too near each other for both bends.")
    strips.append(new)


def _spot(piece, lines):
    """A point that tells a piece of sheet from the others wherever the lines are dragged: as far from them as it goes."""
    drawn = [Part.makeLine(a, b) for a, b in lines]
    points = [v.Point for v in piece.Vertexes] + [piece.CenterOfMass]
    return max(points, key=lambda p: round(min(line.distToShape(Part.Vertex(p))[0] for line in drawn), 3))


def _held(pieces, held):
    if held is None:
        return max(range(len(pieces)), key=lambda n: pieces[n].Volume)
    return min(range(len(pieces)), key=lambda n: pieces[n].distToShape(Part.Vertex(held))[0])


def spots(shape, lines, normal, angle=90.0, radius=1.0, down=False, k=unfold.K_FACTOR):
    """A point on each piece of sheet that could stay put, the largest piece's first."""
    pieces, _ = _parted(shape, lines, normal, angle, radius, down, k)
    return [_spot(piece, lines) for piece in sorted(pieces, key=lambda p: -p.Volume)]


def folded(shape, lines, normal, angle=90.0, radius=1.0, down=False, held=None, k=unfold.K_FACTOR):
    """`shape`, a sheet, folded along `lines` ((start, end), …) drawn on it, as seen from where `normal` points."""
    pieces, strips = _parted(shape, lines, normal, angle, radius, down, k)
    first = _held(pieces, held)
    moves, bent, waiting, left = {first: FreeCAD.Placement()}, [], [first], list(strips)
    while waiting:
        at = waiting.pop(0)
        for strip in [s for s in left if at in s.before | s.after]:
            left.remove(strip)
            forward = at in strip.before
            bend = strip.bend if forward else strip.bend.turned()
            solid = bend.solid(strip.face)
            solid.Placement = moves[at].multiply(solid.Placement)
            bent.append(solid)
            far = moves[at].multiply(bend.beyond())
            for side, move in ((strip.before if forward else strip.after, moves[at]),
                               (strip.after if forward else strip.before, far)):
                for n in side:
                    if n not in moves:
                        moves[n] = move
                        waiting.append(n)
                    elif not moves[n].isSame(move, 1e-6):
                        raise ValueError("The sheet goes on round those folds, so it can't bend there.")
    parts = list(bent)
    for n, move in moves.items():
        piece = pieces[n].copy()
        piece.Placement = move.multiply(piece.Placement)
        parts.append(piece)
    whole = parts[0].multiFuse(parts[1:])
    if whole.Volume < sum(p.Volume for p in parts) * (1 - 1e-5):
        raise ValueError("Folded that far, the sheet runs into itself.")
    return whole.removeSplitter()


def drawn(sketch, subs=()):
    """The straight lines of a sketch as (start, end), or of its edges `subs`."""
    edges = [sketch.Shape.getElement(s) for s in subs if s] or sketch.Shape.Edges
    found = [(e.valueAt(e.FirstParameter), e.valueAt(e.LastParameter)) for e in edges
             if e.Curve.TypeId == "Part::GeomLine"]
    if not found:
        raise ValueError(NO_LINE)
    return found


def seen_from(sketch):
    return sketch.Placement.Rotation.multVec(V(0, 0, 1))


def thickness(shape, sketch, subs=()):
    """The sheet's thickness where the lines are."""
    return _sheet(shape, drawn(sketch, subs), seen_from(sketch))[1]


def ready_sketch(body):
    """The last sketch in `body` that nothing is made from yet and whose lines are on its sheet, or None."""
    if body.Tip is None or not body.Tip.isDerivedFrom("PartDesign::Feature"):
        return None
    for obj in reversed(body.Group):
        if obj.isDerivedFrom("Sketcher::SketchObject") and all(o == body for o in obj.InList):
            try:
                thickness(body.Tip.Shape, obj)
                return obj
            except ValueError:
                continue
    return None


class FoldFeature:
    """The proxy of a Fold (PartDesign::FeatureAdditivePython)."""

    def __init__(self, obj):
        obj.Proxy = self
        self.add_properties(obj)

    @staticmethod
    def add_properties(obj):
        def add(kind, name, doc, value=None):
            if not hasattr(obj, name):
                obj.addProperty(kind, name, GROUP, doc)
                if value is not None:
                    setattr(obj, name, value)

        add("App::PropertyLinkSub", "Line", "The sketch whose lines the sheet folds along, or some of its lines")
        add("App::PropertyAngle", "Angle", "How far the sheet folds from flat", 90.0)
        add("App::PropertyLength", "Radius", "The bend's inside radius", 1.0)
        add("App::PropertyBool", "OwnRadius", "The radius was typed for this bend: it stays when the part's metal changes",
            False)
        add("App::PropertyBool", "Down", "Folds away from the side the sketch is seen from", False)
        add("App::PropertyVector", "Held", "A point on the piece of the sheet that stays put")
        add("App::PropertyFloat", "KFactor", "Where in the metal the line is that doesn't stretch, from the inside of the "
                                             "bend (0 to 1)", unfold.K_FACTOR)

    def execute(self, obj):
        if obj.BaseFeature is None or obj.Line is None:
            raise ValueError(NO_LINE)
        result = folded(obj.BaseFeature.Shape, *_asked(obj), held=obj.Held, k=obj.KFactor)
        if not result.isValid() or len(result.Solids) != 1:
            raise RuntimeError("The sheet couldn't be folded there.")
        obj.AddSubShape = result
        obj.Shape = result

    def onDocumentRestored(self, obj):
        self.add_properties(obj)

    def dumps(self):
        return None

    def loads(self, state):
        return None


def _asked(obj):
    sketch, subs = obj.Line
    return drawn(sketch, subs), seen_from(sketch), obj.Angle.Value, obj.Radius.Value, obj.Down


def make(body, feature, sketch, subs=(), angle=90.0, radius=1.0, down=False, k=unfold.K_FACTOR):
    """A Fold in `body` of `feature`'s sheet along `sketch`'s lines (`subs`: only those), the largest piece staying."""
    lines, normal = drawn(sketch, subs), seen_from(sketch)
    folded(feature.Shape, lines, normal, angle, radius, down, k=k)  # says what is wrong before anything is made
    held = spots(feature.Shape, lines, normal, angle, radius, down, k)[0]
    made = body.newObject(KIND, "Fold")
    FoldFeature(made)
    made.Line = (sketch, list(subs))
    made.Angle, made.Radius, made.Down, made.Held, made.KFactor = angle, radius, down, held, k
    return made


def hold_next(obj):
    """Another piece of the sheet stays put."""
    lines, normal, angle, radius, down = _asked(obj)
    there = spots(obj.BaseFeature.Shape, lines, normal, angle, radius, down, obj.KFactor)
    pieces, _ = _parted(obj.BaseFeature.Shape, lines, normal, angle, radius, down, obj.KFactor)
    pieces.sort(key=lambda p: -p.Volume)
    obj.Held = there[(_held(pieces, obj.Held) + 1) % len(there)]


def check(obj, subs=None, angle=90.0, radius=1.0, down=False):
    """Says what is wrong with a Fold's new settings (ValueError) before it takes them."""
    sketch, old = obj.Line
    folded(obj.BaseFeature.Shape, drawn(sketch, old if subs is None else subs), seen_from(sketch), angle, radius, down,
           obj.Held, obj.KFactor)
