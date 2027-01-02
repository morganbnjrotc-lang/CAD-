# SPDX-License-Identifier: LGPL-2.1-or-later
"""A drawing of a part made in one click (PLAN 7.2, docs/adr/0045), of TechDraw's own pages and views.

`make` puts a page in the design with the part's front, top and right side in line and a picture of it in the corner,
laid out by `drawing_layout` at the largest standard scale that fits, and fills in the title block: the part's name, its
metal, the scale, the date. A right side that would be a plain rectangle, which says nothing the other views don't, is
left out. The views follow the part; one that has outgrown the sheet is fitted again by `lay_out`, on another sheet too.

A drawing in inches is written as ASME's standards have it: .250 and not 0.25, every number read from the bottom of the
sheet, a hole's whole note with its symbols, the general tolerances in the title block. One in millimeters is ISO's.
"""

import datetime
import math
import os

import FreeCAD
import Part

from studio.services import drawing_layout as layout
from studio.services import center_lines, drawing_sizes, hole_notes, metals

V = FreeCAD.Vector
GROUP = "Drawing"
FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "Resources", "sheets")
VIEWS = ("Front", "Top", "Right")
PICTURE_FROM = V(1, -1, 1)  # the front, the right and the top seen at once
SIZES = ("None", "Basic", "Thorough")  # "Basic": how long, deep and high it is; "Thorough": what a shop needs, too
OVERALL = (("Front", "X", "Long"), ("Front", "Y", "High"), ("Top", "Y", "Deep"))
FLAT_OVERALL = (("Flat", "X", "Long"), ("Flat", "Y", "Wide"))  # a flat pattern's (studio.services.flat_drawing)
SIZE_OUT = 10.5  # mm on paper from a view to its first size: ASME Y14.5 wants 10 or more
SAME = 1e-4
DRAWN = 0.01  # mm: how near a drawn line's end is to the shape's own
INCH_WORDS = {"Units": "DIMENSIONS ARE IN INCHES", "Tolerances": "TOLERANCES: .XX ±.01  .XXX ±.005",
              "Angles": "ANGLES ±1°", "Standard": "INTERPRET PER ASME Y14.5-2018"}
MM_WORDS = {"Units": "DIMENSIONS ARE IN MILLIMETERS", "Tolerances": "TOLERANCES: ISO 2768-m", "Angles": "", "Standard": ""}
LETTER = layout.HIGH, 2.9, 3.4  # mm on paper: how high a size's words are, how wide a digit, a letter of a note


def is_drawing(obj):
    return obj.isDerivedFrom("TechDraw::DrawPage") and hasattr(obj, "SheetSize")


def shape_of(obj):
    """`obj`'s shape where it is in the design."""
    shape = Part.getShape(obj)
    if shape.isNull() or not shape.Faces and not shape.Edges:
        return None
    if hasattr(obj, "getGlobalPlacement") and hasattr(obj, "Placement"):
        above = obj.getGlobalPlacement().multiply(obj.Placement.inverse())
        shape = shape.copy()
        shape.Placement = above.multiply(shape.Placement)
    return shape


def whole(sources):
    """`sources` as one shape where they are in the design."""
    shapes = [s for s in map(shape_of, sources) if s is not None]
    if not shapes:
        raise ValueError("There is nothing to draw yet: make a part first.")
    return shapes[0] if len(shapes) == 1 else Part.makeCompound(shapes)


def box_of(shape):
    """(long, deep, high)."""
    return _size(shape)


def _size(shape):
    box = shape.BoundBox
    return tuple(max(side, 1e-3) for side in (box.XLength, box.YLength, box.ZLength))


def _plain_from_the_right(shape):
    """Whether the right side is a plain rectangle, nothing hidden in it: every edge is along its outline."""
    box = shape.BoundBox
    for edge in shape.Edges:
        if edge.Length < SAME:
            continue
        for p in edge.discretize(Number=2 if edge.Curve.TypeId == "Part::GeomLine" else 9):
            if min(abs(p.y - box.YMin), abs(p.y - box.YMax), abs(p.z - box.ZMin), abs(p.z - box.ZMax)) > 1e-3:
                return False
        if edge.Curve.TypeId == "Part::GeomLine":  # both ends on the outline: is it across it?
            m = edge.valueAt(sum(edge.ParameterRange) / 2)
            if min(abs(m.y - box.YMin), abs(m.y - box.YMax), abs(m.z - box.ZMin), abs(m.z - box.ZMax)) > 1e-3:
                return False
    return True


def views(page):
    """{"Front": view, …, "Picture": view} of a drawing; a flat pattern's has "Flat" and "Picture"."""
    found = {"Flat": page.FlatView} if is_flat(page) else {view.Type: view for view in page.InLine.Views}
    if page.Picture is not None:
        found["Picture"] = page.Picture
    return found


def is_flat(page):
    """Whether it draws a sheet metal part laid flat (studio.services.flat_drawing)."""
    return getattr(page, "FlatView", None) is not None


def _name(page, view):
    return next(name for name, other in views(page).items() if other == view)


def as_it_lies(obj):
    """Its shape however it is turned in the design."""
    shape = obj.Shape.copy()
    shape.Placement = FreeCAD.Placement()
    return shape


def _shown(page):
    """The shape its views show; a flat pattern's as it lies, however it is turned in the design."""
    return as_it_lies(page.DrawingOf[0]) if is_flat(page) else whole(page.DrawingOf)


def _overalls(page):
    return FLAT_OVERALL if is_flat(page) else OVERALL


def center(view):
    """(x, y) of a view's middle on the sheet, from its bottom left."""
    x, y = view.X.Value, view.Y.Value
    if view.TypeId == "TechDraw::DrawProjGroupItem":
        group = next(o for o in view.InList if o.TypeId == "TechDraw::DrawProjGroup")
        x, y = x + group.X.Value, y + group.Y.Value
    return x, y


def _material(sources):
    metal = metals.of(sources[0]) if len(sources) == 1 else None
    return f"{metal.metal}, {metal.name}" if metal is not None else ""


def blank(doc, sources, sheet, label, inches):
    """A page on `sheet`, nothing on it yet, that remembers what it draws."""
    page = doc.addObject("TechDraw::DrawPage", "Drawing")
    page.Label = label
    page.addProperty("App::PropertyLinkListGlobal", "DrawingOf", GROUP, "The parts it shows")
    page.addProperty("App::PropertyString", "SheetSize", GROUP, "The sheet it is on")
    page.addProperty("App::PropertyBool", "Inches", GROUP, "Its scales are those used with inches")
    page.addProperty("App::PropertyLinkHidden", "InLine", GROUP, "Its front, top and right side views")
    page.addProperty("App::PropertyLinkHidden", "Picture", GROUP, "Its picture of the part")
    page.addProperty("App::PropertyString", "Sizes", GROUP, "How many sizes were put on it: None, Basic or Thorough")
    page.addProperty("App::PropertyInteger", "SizesLeftOut", GROUP, "Sizes the sheet had no room for")
    page.addProperty("App::PropertyLinkListHidden", "SizesMade", GROUP, "The sizes put on it by themselves")
    _and_its_marks(page)
    page.DrawingOf, page.SheetSize, page.Inches, page.Sizes = sources, sheet, inches, "None"
    page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Sheet")
    _put_on(page, layout.SHEETS[sheet])
    return page


def _and_its_marks(page):
    page.addProperty("App::PropertyLinkListHidden", "Marks", GROUP, "Its center lines, a view's each")
    page.addProperty("App::PropertyLinkHidden", "Notes", GROUP, "What reads the words of its holes from the part")


def add_center_lines(page):
    there = {name: view for name, view in views(page).items() if name != "Picture"}
    page.Marks = center_lines.add(page, there)
    for view in there.values():
        shown = getattr(view, "ViewObject", None)
        if shown is not None:
            shown.ArcCenterMarks = False  # its own, on rounded corners too


def add_picture(page, sources):
    """The part seen from its corner."""
    picture = page.Document.addObject("TechDraw::DrawViewPart", "Picture")
    page.addView(picture)
    page.Picture = picture
    picture.Source = sources
    picture.Direction, picture.XDirection = PICTURE_FROM, V(1, 1, 0)
    picture.ScaleType = "Custom"
    picture.SmoothVisible = False


def usual(inches):
    """The title block's words that are the same on every drawing, until someone changes them."""
    return {"DrawnBy": "", "Checked": "", "DrawingNo": "", "Rev": "-", **(INCH_WORDS if inches else MM_WORDS)}


def fill_in(page, title, sources, words=None):
    """The title block; `words`: {field: text} in place of the usual."""
    _say(page, **{**usual(page.Inches), **(words or {})}, Title=title, Material=_material(sources),
         Date=datetime.date.today().isoformat(), Sheet="1 of 1")


def make(sources, sheet="Letter", title="", inches=True, sizes="None", words=None):
    """A drawing of `sources` (parts, assemblies) on `sheet`: its TechDraw page. `sizes`: see SIZES; `words`: of the
    title block, in place of the usual."""
    shape = whole(sources)  # says there is nothing before anything is made
    doc = sources[0].Document
    title = title or (sources[0].Label if len(sources) == 1 else doc.Label)
    page = blank(doc, sources, sheet, f"{title} drawing", inches)
    group = doc.addObject("TechDraw::DrawProjGroup", "Views")
    page.addView(group)
    page.InLine = group
    group.Source = sources
    group.ScaleType = "Custom"
    group.AutoDistribute = False
    group.addProjection("Front")
    group.Anchor.Direction, group.Anchor.XDirection = V(0, -1, 0), V(1, 0, 0)
    group.addProjection("Top")
    if not _plain_from_the_right(shape):
        group.addProjection("Right")
    for view in group.Views:
        view.HardHidden = True
        view.SmoothVisible = False  # where a rounded corner starts is no edge to a shop
    add_picture(page, sources)
    add_center_lines(page)
    fill_in(page, title, sources, words)
    lay_out(page)
    if sizes != "None":
        set_sizes(page, sizes)
    return page


def sizes(page):
    """The sizes put on a drawing by themselves (TechDraw dimensions)."""
    return [size for size in page.SizesMade if size is not None]


def set_sizes(page, level):
    """Puts sizes on the drawing, one of SIZES, in place of those put on before; the user's own stay."""
    if level not in SIZES:
        raise ValueError(f"Sizes are one of {', '.join(SIZES)}.")
    doc = page.Document
    old = sizes(page)
    page.SizesMade = []
    for size in old:
        page.removeView(size)
        doc.removeObject(size.Name)
    hole_notes.untie(page)
    page.Sizes, page.SizesLeftOut = level, 0
    shape = _shown(page)
    if level != "Thorough":
        _fit(page, shape, _rooms(page, level))
        if level == "Basic":
            page.SizesMade = _overall(page)
            _place_overall(page, shape, sizes(page))
        return
    sheet = layout.SHEETS[page.SheetSize]
    names = tuple(name for name in views(page) if name != "Picture")
    bends = list(zip(page.Bends.Starts, page.Bends.Ends)) if is_flat(page) else ()
    wanted = drawing_sizes.wanted(shape, threads(page.DrawingOf), names, bends)
    rows = wanted.rows()
    for view, way, _ in _overalls(page):
        rows[view, way] = rows.get((view, way), 0) + 1
    rows = layout.trimmed(rows, sheet, page.Inches)
    _fit(page, shape, layout.rooms(rows, page.Inches))
    extra = {side: n - (side in [o[:2] for o in _overalls(page)]) for side, n in rows.items()}  # rows but the overall size's
    overall = _overall(page)
    thorough = _Thorough(page, shape, wanted, extra, overall)
    page.SizesMade = overall + thorough.made
    page.Notes = hole_notes.tie(page, shape, wanted, thorough.holes)
    if getattr(page.Notes, "ViewObject", None) is not None:
        page.Notes.ViewObject.ShowInTree = False  # it comes and goes with the drawing


def out_of_date(page):
    """Whether the part has changed so that the sizes on the drawing no longer say all of it, until it is laid out again."""
    return getattr(getattr(page, "Notes", None), "OutOfDate", False)


def _rooms(page, level):
    return layout.rooms({}, page.Inches) if level == "Basic" else layout.Rooms()


def threads(sources):
    from studio.services import blocks

    return [thread for source in sources if hasattr(source, "Group") for thread in blocks.threads_on(source)]


def _new_size(page, kind, label, references, before="", after=""):
    size = page.Document.addObject("TechDraw::DrawViewDimension", "Dimension")
    page.addView(size)
    size.Type = kind
    size.References2D = references
    size.Label = label
    size.FormatSpec = f"{before}{_number(page)}{after}"
    _style(size, page, kind in ("Diameter", "Radius"))
    return size


def _style(size, page, leader=False):
    """Inches: every number level, in its line; a leader's words level in millimeters too, however it runs."""
    if getattr(size, "ViewObject", None) is not None and (page.Inches or leader):
        if size.Type == "Diameter":
            size.ViewObject.RenderingExtent = "Confined"  # a leader to the circle, not a line across it
        size.ViewObject.StandardAndStyle = ("ASME " if page.Inches else "ISO ") + (
            "Referencing" if leader else "Inlined")


def _number(page):
    return "%.3n" if page.Inches else "%.2w"  # %n: as %f, without the zero before the point (docs/CORE_PATCHES.md)


def _overall(page):
    """How long, deep and high it is: long under the front, the others to the left."""
    import TechDraw

    there = views(page)
    page.Document.recompute([o for o in (page.InLine, *there.values()) if o is not None])  # a size is taken from what is drawn
    made = []
    for name, way, label in _overalls(page):
        size = TechDraw.makeExtentDim(there[name], [], "XY".index(way))
        size.Label = label
        size.FormatSpec = _number(page)
        _style(size, page)
        made.append(size)
    return made


def _place_overall(page, whole, made):
    """Each beside its view, on the side `drawing_layout` left room."""
    taken = {}
    for size in made:
        view = size.References2D[0][0]
        way = "X" if size.Type == "DistanceX" else "Y"
        half = _extent(page, whole, view, way) * view.Scale / 2
        boxes, _ = _put_in_rows(page, view, way, [(size, -half, half)], [0], taken.get(view.Name, []))
        taken.setdefault(view.Name, []).extend(boxes)


def _extent(page, whole, view, way):
    return _size(whole)[drawing_sizes.AXES[_name(page, view)]["XY".index(way)]]


def _put_in_rows(page, view, way, sized, rows, taken):
    """`sized` ([(a size, from, to)], on paper from the view's middle) in `rows` (0: the nearest) beside it, their numbers
    off each other and off `taken`: (the numbers' boxes, points along the lines)."""
    side = -1 if layout.SHEETS[page.SheetSize].third_angle else 1
    other = _extent(page, _shown(page), view, "Y" if way == "X" else "X") * view.Scale
    lines = [layout.Line(low, high, side * (other / 2 + SIZE_OUT + layout.row(way, page.Inches) * row),
                         LETTER[1] * len(hole_notes.number((high - low) / view.Scale, page.Inches)))
             for (_, low, high), row in zip(sized, rows)]
    boxes, points = [], []
    for (size, _, _), line, at in zip(sized, lines, layout.numbers(lines, way, page.Inches, taken)):
        shown = getattr(size, "ViewObject", None)
        if shown is not None:  # FreeCAD pulls a number near the middle of its line onto it, on others again
            shown.AllowSnap = abs(at - (line.low + line.high) / 2) < 1e-6
        size.X, size.Y = (at, line.out) if way == "X" else (line.out, at)
        boxes.append(layout.number_box(line, at, way, page.Inches))
        along = [line.low + (line.high - line.low) * n / 40 for n in range(41)]
        points += [(a, line.out) if way == "X" else (line.out, a) for a in along]
        out = [side * (other / 2 + n * 1.5) for n in range(int((abs(line.out) - other / 2) / 1.5) + 1)]
        points += [(end, o) if way == "X" else (o, end) for end in (line.low, line.high) for o in out]
    return boxes, points


class _Drawn:
    """What TechDraw drew of a view: its corners and circles, in mm from the shape's low corner, across and up."""

    def __init__(self, view):
        self.view = view
        self.edges = self._all(view.getEdgeByIndex)
        box = Part.makeCompound(self.edges).BoundBox
        self.low = box.XMin, box.YMin
        self.corners = [self._from_low(v.Point) for v in self._all(view.getVertexByIndex)]

    @staticmethod
    def _all(get):
        found = []
        while True:
            try:
                found.append(get(len(found)))
            except ValueError:
                return found

    def _from_low(self, point):
        return point.x - self.low[0], point.y - self.low[1]

    def corner(self, fits, side):
        """The corner that `fits`, the one nearest the row of sizes on `side` (0 across, 1 up; -1 low, 1 high)."""
        axis, end = side
        found = [(end * -at[axis], n) for n, at in enumerate(self.corners) if fits(at)]
        return (self.view, f"Vertex{min(found)[1]}") if found else None

    def circle(self, at, radius, whole):
        for n, edge in enumerate(self.edges):
            curve = edge.Curve
            if (curve.TypeId == "Part::GeomCircle" and abs(curve.Radius - radius) < DRAWN
                    and edge.isClosed() == whole and math.dist(self._from_low(curve.Center), at) < DRAWN):
                return self.view, f"Edge{n}"
        return None

    def points(self):
        """Along what is drawn, on paper from the view's middle: for keeping words off it."""
        scale = self.view.Scale
        found = []
        for edge in self.edges:
            for p in edge.discretize(Number=max(2, min(400, int(edge.Length * scale / 1.5) + 2))):
                found.append((p.x * scale, p.y * scale))
        return found


class _Thorough:
    """The sizes of `wanted` made and put in their places."""

    def __init__(self, page, whole, wanted, rows, overall):
        self.page, self.wanted, self.made = page, wanted, []
        self.holes = []  # [(a size, the Round its note is of, the middle its arrow is at)]
        self.side = -1 if layout.SHEETS[page.SheetSize].third_angle else 1
        left_out = 0
        for name, view in views(page).items():
            if name == "Picture":
                continue
            if hasattr(view, "waitForHlr"):
                view.waitForHlr()  # in the app its lines are found in the background
            self.name, self.view, self.drawn = name, view, _Drawn(view)
            self.size = _extent(page, whole, view, "X"), _extent(page, whole, view, "Y")
            self.lines, self.words = self.drawn.points(), []
            if name == "Flat":
                from studio.services import flat_drawing

                self.words = [spot.box for spot in flat_drawing.spots(page)]
            for way in "XY":
                places = [p for p in wanted.places if (p.view, p.way) == (name, way)]
                kept = sorted(places, key=lambda p: not p.hole and not p.bend)[:max(0, rows.get((name, way), 0))]
                sized = [entry for p in places if p in kept and (entry := self._place(p))]
                left_out += len(places) - len(sized)
                spots = list(range(len(sized)))
                half = self.size["XY".index(way)] * view.Scale / 2
                for size in overall:  # the farthest out
                    if size.References2D[0][0] == view and size.Type == f"Distance{way}":
                        sized.append((size, -half, half))
                        spots.append(rows.get((name, way), 0))
                boxes, points = _put_in_rows(page, view, way, sized, spots, self.words)
                self.words += boxes
                self.lines += points
            for round_ in wanted.rounds:
                if round_.view == name and not self._round(round_):
                    left_out += 1
            for where, at in wanted.out:
                if where == name and not self._out(at):
                    left_out += 1
        page.SizesLeftOut = left_out

    def _paper(self, at):
        """A spot of the shape, on paper from the view's middle."""
        return tuple((a - s / 2) * self.view.Scale for a, s in zip(at, self.size))

    def _place(self, place):
        """Its size, and where that is from and to on paper; None: TechDraw drew no such corner."""
        axis = "XY".index(place.way)
        near = 1 - axis, self.side
        middle = self.wanted.middle.get(place.view)
        start = middle[axis] if middle else 0.0
        centers = [at for r in self.wanted.rounds if r.view == place.view for at in r.at]

        def starts(at):
            return math.dist(at, middle) < DRAWN if middle else abs(at[axis]) < DRAWN

        def ends(at):
            return abs(at[axis] - place.at) < DRAWN and (
                not place.hole or any(math.dist(at, center) < DRAWN for center in centers))

        pair = [self.drawn.corner(starts, near), self.drawn.corner(ends, near)]
        if None in pair:
            return None
        size = _new_size(self.page, f"Distance{place.way}", "Hole" if place.hole else
                         "Bend" if place.bend else "Step", pair)
        self.made.append(size)
        # the line out to its row, for keeping words off it
        x, y = self._paper(self.drawn.corners[int(pair[1][1][6:])])
        end = self.side * (self.size[1 - axis] * self.view.Scale / 2)  # past it: _put_in_rows
        corner_ = y if place.way == "X" else x
        many = max(1, int(abs(end - corner_) / 1.5))
        steps = [corner_ + (end - corner_) * n / many for n in range(many + 1)]
        self.lines += [(x, s) if place.way == "X" else (s, y) for s in steps]
        low, high = sorted((at - self.size[axis] / 2) * self.view.Scale for at in (start, place.at))
        return size, low, high

    def _round(self, round_):
        at = max(round_.at, key=lambda a: (-self.side * (a[0] + a[1]), a[0]))  # away from the rows of sizes
        found = self.drawn.circle(at, round_.radius, round_.whole)
        if found is None:
            return False
        many, number = hole_notes.times(len(round_.at), self.page.Inches), _number(self.page)
        if round_.hole is not None:
            size = _new_size(self.page, "Diameter", "Thread" if round_.thread else "Hole", [found])
            size.FormatSpec = hole_notes.said(round_, self.page.Inches, number)
            size.Arbitrary = number not in size.FormatSpec  # a thread's name only
            self.holes.append((size, round_, at))
        elif round_.thread:
            size = _new_size(self.page, "Diameter", "Thread", [found])
            size.Arbitrary, size.FormatSpec = True, many + round_.thread.name
        elif round_.whole:
            size = _new_size(self.page, "Diameter", "Diameter", [found], f"{many}⌀",
                             " EQUALLY SPACED" if round_.even else "")
        else:
            size = _new_size(self.page, "Radius", "Radius", [found], f"{many}R")
        said = size.FormatSpec.replace(_number(self.page), "00.000")
        self._word(size, self._paper(at), round_.radius * self.view.Scale, said)
        return True

    def _out(self, at):
        """How far a ring of holes is from the middle."""
        middle = self.wanted.middle[self.name]
        pair = [self.drawn.corner(lambda a, spot=spot: math.dist(a, spot) < DRAWN, (0, 1)) for spot in (middle, at)]
        if None in pair:
            return False
        size = _new_size(self.page, "Distance", "Hole", pair)
        (a, b), (c, d) = self._paper(middle), self._paper(at)
        self._word(size, ((a + c) / 2, (b + d) / 2), 0, "00.000")
        return True

    def _word(self, size, at, reach, said):
        x0, y0, x1, y1 = layout.SHEETS[self.page.SheetSize].area
        x, y = center(self.view)
        high, _, wide = LETTER
        lines = said.split("\n")
        box = wide * max(map(len, lines)), high + layout.LINE * (len(lines) - 1)
        up = self.size[1] * self.view.Scale / 2 + layout.GAP
        low, top = (y0 - y, up) if self.side < 0 else (-up, y1 - y)  # not into the next view
        size.X, size.Y = layout.clear_spot(at, reach, box, self.lines, self.words, (x0 - x, low, x1 - x, top))
        self.words.append((size.X.Value, size.Y.Value, *box))
        self.made.append(size)


def remove(page):
    """Takes a drawing and all that is on it out of the design."""
    doc = page.Document
    # every one by name first: removing one takes others along, or lets go of them
    there = [*sizes(page), *page.getAllViews(), *views(page).values(), page.InLine, page.Template, page,
             *getattr(page, "MadeWith", ()), *page.Marks, getattr(page.Notes, "Sign", None), page.Notes]
    for name in dict.fromkeys(obj.Name for obj in there if obj is not None):
        if doc.getObject(name) is not None:  # a group takes its views along
            doc.removeObject(name)


def _put_on(page, sheet):
    page.Template.Template = os.path.join(FOLDER, sheet.file)
    page.SheetSize = sheet.name


def _say(page, **words):
    said = dict(page.Template.EditableTexts)
    said.update(words)
    page.Template.EditableTexts = said


def lay_out(page, sheet=None):
    """The drawing's views fitted to its sheet, or to another one; thorough sizes are read from the part again."""
    before = not hasattr(page, "Marks")  # made before PLAN 7.5: no center lines, a smaller title block
    if before or sheet is not None and sheet != page.SheetSize:
        said = dict(page.Template.EditableTexts)
        if before:
            _and_its_marks(page)
            add_center_lines(page)
            said = {**usual(page.Inches), **said, "Units": usual(page.Inches)["Units"]}
        _put_on(page, layout.SHEETS[sheet or page.SheetSize])
        _say(page, **said)
    if page.Sizes == "Thorough":
        set_sizes(page, "Thorough")
        return
    shape = _shown(page)
    _fit(page, shape, _rooms(page, page.Sizes))
    _place_overall(page, shape, sizes(page))


def _fit(page, whole, rooms):
    """The views laid out with so much room for sizes."""
    if is_flat(page):
        from studio.services import flat_drawing

        placed = flat_drawing.fit(page, _size(whole)[:2], rooms)
        _say_scale(page, placed)
        return
    group, there = page.InLine, views(page)
    placed = layout.arrange(_size(whole), layout.SHEETS[page.SheetSize], right="Right" in there, sizes=rooms,
                            inches=page.Inches)
    page.ProjectionType = group.ProjectionType = "Third angle" if placed.third_angle else "First angle"
    page.Scale = group.Scale = placed.scale
    front = placed.views["Front"]
    group.X, group.Y = front.x, front.y
    for name, view in there.items():
        spot = placed.views[name]
        view.Scale = spot.scale
        if name == "Picture":
            view.X, view.Y = spot.x, spot.y
        else:
            view.ScaleType = "Custom"
            view.X, view.Y = spot.x - front.x, spot.y - front.y
    _say_scale(page, placed)


def _say_scale(page, placed):
    _say(page, Scale=layout.said(placed.scale))
