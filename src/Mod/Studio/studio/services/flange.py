# SPDX-License-Identifier: LGPL-2.1-or-later
"""A wall folded up from a sheet's edge, like Fusion's Flange (PLAN 6, docs/adr/0044).

A sheet is any thin plate of one thickness (an Extrude as thin as the metal will do); its thickness is read from it.
Each edge picked, a straight one along the sheet's rim, gets a bend and a wall, folding toward the face whose edge it
is: the top's edge folds up, the bottom's down. `length` is what a rule reads on the folded part: from the outside of
the sheet to the wall's end (past a right angle, from the bend's outside), so the bend takes some of it.

Where the wall stops short of the edge's end (`start`, `end`) the sheet beside the bend is cut free, or the metal would
tear there: a notch as wide as the metal is thick and as deep as the bend, square or round (`relief`). An unfolded
part shows these where the shop has to cut them.

`position` says where the bend goes: "Inside", taken out of the sheet, so the part keeps the outside size it was drawn
at; or "Outside", added past the edge. Edges picked together that meet at a corner have their walls cut to a miter,
`gap` apart, so a box closes; with no gap (None) the corner stays open.
"""

import math

import FreeCAD
import Part

V = FreeCAD.Vector
GROUP = "Flange"
KIND = "PartDesign::FeatureAdditivePython"
RELIEFS = ("Rectangle", "Round", "None")
POSITIONS = ("Outside", "Inside")
STRAIGHT_ON = math.cos(math.radians(1))
LINE, PLANE = "Part::GeomLine", "Part::GeomPlane"


class _Rim:
    """An edge along a sheet's rim: from `start`, `along` it for `long`; `out` of the sheet and `up`, the way it folds;
    `thick`, the sheet there."""

    def __init__(self, shape, name):
        try:
            edge = shape.getElement(name)
        except Exception:  # noqa: BLE001 (an element gone)
            edge = None
        if not isinstance(edge, Part.Edge):
            raise ValueError("Pick a straight edge along the sheet's rim.")
        if edge.Curve.TypeId != LINE:
            raise ValueError("A flange folds along a straight edge, and that one is curved.")
        sides = shape.ancestorsOfType(edge, Part.Face)
        if len(sides) != 2 or any(f.Surface.TypeId != PLANE for f in sides):
            raise ValueError("Pick a straight edge between two flat faces, along the sheet's rim.")
        a, b = edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)
        self.start, self.long, self.along = a, (b - a).Length, (b - a).normalize()
        sides = [(self._deep(f, a), f) for f in sides]
        (self.thick, rim), (deep, sheet) = sorted(sides, key=lambda s: s[0])
        self.out, self.up, self.deep = rim.normalAt(0, 0), sheet.normalAt(0, 0), deep
        if self.thick > 0.5 * self.long or self.thick > 0.9 * deep:
            raise ValueError("Pick an edge along the sheet's face, not one across its thickness.")
        if abs(self.out.dot(self.up)) > 1e-4:
            raise ValueError("The sheet's rim is slanted there, so a flange can't fold up from it.")

    def _deep(self, face, point):
        """How far a face goes from the edge."""
        across = face.normalAt(0, 0).cross(self.along)
        far = [(v.Point - point).dot(across) for v in face.Vertexes]
        return max(abs(min(far)), abs(max(far)))

    def at(self, along, out, up):
        return self.start + self.along * along + self.out * out + self.up * up


def thickness(shape, name):
    """The sheet's thickness at an edge along its rim."""
    return _Rim(shape, name).thick


def _prism(corners, way):
    return Part.Face(Part.makePolygon(corners + corners[:1])).extrude(way)


def _wall(rim, length, angle, radius, first, last):
    wide = last - first
    outside = radius + rim.thick
    straight = length - outside * math.tan(math.radians(min(angle, 90)) / 2)
    if straight <= 1e-6:
        least = FreeCAD.Units.Quantity(length - straight, FreeCAD.Units.Length).UserString
        raise ValueError(f"The bend alone takes {least}: make the flange longer than that.")
    along = rim.along * wide
    section = Part.Face(Part.makePolygon([rim.at(first, 0, 0), rim.at(first, 0, -rim.thick),
                                          rim.at(last, 0, -rim.thick), rim.at(last, 0, 0), rim.at(first, 0, 0)]))
    axis = (rim.up * -1).cross(rim.out)
    center = rim.at(first, 0, radius)
    if radius > 1e-6:
        bend = section.revolve(center, axis, angle)
    else:  # a sharp inside: a wedge of a cylinder
        bend = section.revolve(rim.at(first, 0, 0), axis, angle)
    flat = _prism([rim.at(first, 0, 0), rim.at(first, 0, -rim.thick), rim.at(first, straight, -rim.thick),
                   rim.at(first, straight, 0)], along)
    turn = FreeCAD.Rotation(axis, angle)
    flat.Placement = FreeCAD.Placement(center - turn.multVec(center), turn).multiply(flat.Placement)
    return [bend, flat]


class _End:
    """How a wall ends: `at` along the rim, `short` of the edge's end, and `cut`: the (point, normal) of the plane it is
    cut to at a corner it shares, or None."""

    def __init__(self, at, short=0.0, cut=None):
        self.at, self.short, self.cut = at, short, cut


def _corner(rim, other, side):
    """Whether `other` meets `rim` at its end `side` (0, 1), at `other`'s own end: that end, or None."""
    here = rim.at(side * rim.long, 0, 0)
    for end in (0, 1):
        away = other.at(end * other.long, 0, 0) - here
        level = away.dot(rim.up)
        if (away - rim.up * level).Length < 1e-4 and abs(level) < rim.thick + 1e-4:
            return end
    return None


def _ends(rims, setbacks, shorts, length, gap):
    """Each rim's two _Ends."""
    found = []
    for n, rim in enumerate(rims):
        pair = []
        for side in (0, 1):
            way = 1 if side else -1
            pair.append(_End((rim.long if side else 0) - way * shorts[side], shorts[side]))
            for m, other in enumerate(rims):
                end = _corner(rim, other, side) if m != n else None
                if end is None or max(rim.out.dot(other.out), -rim.out.dot(other.out)) > STRAIGHT_ON:
                    continue
                away = rim.along * way
                if away.dot(other.out) < 0:
                    if min(shorts[side], shorts[end]) < length:
                        raise ValueError("Two of those edges meet at an inside corner, where both walls would need the "
                                         "same metal. Fold one, press OK, then fold the other, stopped short of it.")
                    continue
                if shorts[side] > 1e-6 or shorts[end] > 1e-6:
                    continue
                # where the two bends' lines cross, from the edge's end
                past = (setbacks[n] * rim.out.dot(other.out) - setbacks[m]) / away.dot(other.out)
                at = (rim.long if side else 0) + way * past
                same = rim.up.dot(other.up) > 0
                if gap is None or not same:
                    pair[-1] = _End(at - way * (0 if gap is None else gap / 2))
                    continue
                middle = (rim.out + other.out).normalize()
                normal = rim.up.cross(middle).normalize()
                normal = normal if normal.dot(away) > 0 else normal * -1
                reach = 1 + 2 * (length + rim.thick) * abs(away.dot(middle)) / rim.out.dot(middle)
                point = rim.at(at, -setbacks[n], 0)
                pair[-1] = _End(at + way * reach, cut=(point - normal * (gap / 2), normal))
        found.append(pair)
    return found


def _kept(shape, cut, big):
    """`shape`'s part behind a plane."""
    point, normal = cut
    block = Part.makeBox(2 * big, 2 * big, big, V(-big, -big, -big))
    block.Placement = FreeCAD.Placement(point, FreeCAD.Rotation(V(0, 0, 1), normal))
    return shape.common(block)


def _notch(rim, relief, at, way, deep):
    """The metal beside a bend's end cut free: from `at` along the rim, `way` (1 or -1) away from the wall."""
    wide = rim.thick
    over = 1.0  # past the rim, so the cut is clean
    a, b = at, at + way * wide
    end = deep - wide / 2 if relief == "Round" else deep
    down = rim.up * -rim.thick
    cut = _prism([rim.at(a, over, 0), rim.at(b, over, 0), rim.at(b, -end, 0), rim.at(a, -end, 0)], down)
    if relief == "Round":
        cut = cut.fuse(Part.makeCylinder(wide / 2, rim.thick, rim.at((a + b) / 2, -end, 0), rim.up * -1))
    return cut


def tool(shape, subs, length, angle=90.0, radius=1.0, start=0.0, end=0.0, relief="Rectangle", position="Outside",
         gap=None):
    """(what a flange on `subs` ("Edge4", …) of `shape` adds, what it cuts first or None)."""
    if not subs:
        raise ValueError("Pick an edge of the sheet to fold a wall up from.")
    if not 0 < angle <= 180:
        raise ValueError("The angle is how far the wall folds from flat: more than 0°, up to 180°.")
    if radius < 0:
        raise ValueError("The bend's radius can't be less than 0.")
    if gap is not None and gap < 0:
        raise ValueError("The gap at a corner can't be less than 0.")
    rims = [_Rim(shape, name) for name in subs]
    if start < 0 or end < 0 or any(rim.long - start - end < 1e-3 for rim in rims):
        raise ValueError("There is nothing left of the edge between the start and the end.")
    inside = position == "Inside"
    setbacks = [(radius + rim.thick) * math.tan(math.radians(min(angle, 90)) / 2) if inside else 0.0 for rim in rims]
    if any(back > rim.deep - 1e-3 for back, rim in zip(setbacks, rims)):
        raise ValueError("The bend takes more metal than the sheet has there: make its radius smaller.")
    big = 2 * (shape.BoundBox.DiagonalLength + length + radius) + 100
    adds, cuts = [], []
    for rim, back, (first, last) in zip(rims, setbacks, _ends(rims, setbacks, (start, end), length, gap)):
        if last.at - first.at < 1e-3:
            raise ValueError("There is nothing left of the edge between its corners.")
        if back:
            a, b = (first.at if first.short else 0.0), (last.at if last.short else rim.long)
            cuts.append(_prism([rim.at(a, 1, 0), rim.at(b, 1, 0), rim.at(b, -back, 0), rim.at(a, -back, 0)],
                               rim.up * -rim.thick))
        if relief != "None":
            deep = back + rim.thick if inside else radius + rim.thick
            cuts += [_notch(rim, relief, stop.at, way, deep) for stop, way in ((first, -1), (last, 1))
                     if stop.short > 1e-6]
        rim.start = rim.at(0, -back, 0)
        walls = _wall(rim, length, angle, radius, first.at, last.at)
        for stop in (first, last):
            if stop.cut is not None:
                walls = [_kept(wall, stop.cut, big) for wall in walls]
        adds += walls
    return adds[0].multiFuse(adds[1:]), (cuts[0].multiFuse(cuts[1:]) if len(cuts) > 1 else cuts[0]) if cuts else None


class FlangeFeature:
    """The proxy of a Flange (PartDesign::FeatureAdditivePython)."""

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

        add("App::PropertyLinkSub", "Edges", "The edges of the sheet a wall folds up from")
        add("App::PropertyLength", "Length", "From the outside of the sheet to the wall's end", 20.0)
        add("App::PropertyAngle", "Angle", "How far the wall folds from flat", 90.0)
        add("App::PropertyLength", "Radius", "The bend's inside radius", 1.0)
        add("App::PropertyBool", "OwnRadius", "The radius was typed for this bend: it stays when the part's metal changes",
            False)
        add("App::PropertyLength", "Start", "How far from the edge's one end the wall starts", 0.0)
        add("App::PropertyLength", "End", "How far from the edge's other end the wall stops", 0.0)
        if not hasattr(obj, "Relief"):
            obj.addProperty("App::PropertyEnumeration", "Relief", GROUP,
                            "The notch beside the bend where the wall stops short of the edge's end")
            obj.Relief = list(RELIEFS)
        if not hasattr(obj, "Position"):
            obj.addProperty("App::PropertyEnumeration", "Position", GROUP,
                            "Inside: the part keeps its outside size; Outside: the bend is added past the edge")
            obj.Position = list(POSITIONS)
        add("App::PropertyBool", "Closed", "Walls that meet at a corner are cut to a miter there", False)
        add("App::PropertyLength", "Gap", "How far apart walls are at a closed corner", 0.5)

    def execute(self, obj):
        if obj.BaseFeature is None or obj.Edges is None:
            raise ValueError("Pick an edge of the sheet to fold a wall up from.")
        base = obj.BaseFeature.Shape.copy()
        adds, cuts = tool(obj.Edges[0].Shape, list(obj.Edges[1]), obj.Length.Value, obj.Angle.Value,
                          obj.Radius.Value, obj.Start.Value, obj.End.Value, obj.Relief, obj.Position,
                          obj.Gap.Value if obj.Closed else None)
        if cuts is not None:
            base = base.cut(cuts)
        result = base.fuse(adds).removeSplitter()
        if not result.isValid() or len(result.Solids) != 1:
            raise RuntimeError("The flange couldn't be joined to the sheet.")
        obj.AddSubShape = adds
        obj.Shape = result

    def onDocumentRestored(self, obj):
        self.add_properties(obj)

    def dumps(self):
        return None

    def loads(self, state):
        return None


def make(body, feature, subs, length=20.0, angle=90.0, radius=1.0, start=0.0, end=0.0, relief="Rectangle",
         position="Outside", gap=None):
    """A Flange in `body` on `feature`'s edges `subs`."""
    tool(feature.Shape, subs, length, angle, radius, start, end, relief, position, gap)  # says what is wrong before anything is made
    made = body.newObject(KIND, "Flange")
    FlangeFeature(made)
    made.Edges = (feature, list(subs))
    made.Length, made.Angle, made.Radius = length, angle, radius
    made.Start, made.End, made.Relief = start, end, relief
    made.Position, made.Closed = position, gap is not None
    if gap is not None:
        made.Gap = gap
    return made
