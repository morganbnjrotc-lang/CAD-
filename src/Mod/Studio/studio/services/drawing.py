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
import itertools
import math
import os
from dataclasses import dataclass, replace

import FreeCAD
import Part

from studio.services import drawing_layout as layout
from studio.services import center_lines, drawing_sizes, drawing_ways, hole_notes, metals
from studio.services.drawing_numbers import BEST, KINDS, USUAL, Numbers

V = FreeCAD.Vector
GROUP = "Drawing"
FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "Resources", "sheets")
VIEWS = ("Front", "Top", "Right")
PICTURE_FROM = V(1, -1, 1)  # the front, the right and the top seen at once
SIZES = ("None", "Basic", "Thorough")  # "Basic": how long, deep and high it is; "Thorough": what a shop needs, too
OVERALL = (("Front", "X", "Long"), ("Front", "Y", "High"), ("Top", "Y", "Deep"))
FLAT_OVERALL = (("Flat", "X", "Long"), ("Flat", "Y", "Wide"))  # a flat pattern's (studio.services.flat_drawing)
SAME = 1e-4
DRAWN = 0.01  # mm: how near a drawn line's end is to the shape's own
INCH_WORDS = {"Units": "DIMENSIONS ARE IN INCHES", "Tolerances": "TOLERANCES: .XX ±.01  .XXX ±.005",
              "Angles": "ANGLES ±1°", "Standard": "INTERPRET PER ASME Y14.5-2018"}
MM_WORDS = {"Units": "DIMENSIONS ARE IN MILLIMETERS", "Tolerances": "TOLERANCES: ISO 2768-m", "Angles": "", "Standard": ""}
PLACES, WIDTHS, NOTES = "Places", "Widths", "Notes"  # sizes: where things are, how wide they are, what is said of holes
PLAIN = (), (PLACES,), (PLACES, WIDTHS), (PLACES, WIDTHS, NOTES)  # which go without brackets where the sheet is too small
BRACKETS = {True: ", [ ] FOR REFERENCE", False: ", [ ] IN INCHES"}  # said of the units where sizes have a second one
KINK = 2.0  # mm: the level end of a chamfer's or a pocket's leader; it starts as far from the words
GAP = 1.5  # mm on paper from the part to the line out to a size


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


def _overalls(page, wanted):
    """The sizes that say how large it is: [(view, way, label, what is before the number)]. What is round is sized once,
    with a ⌀, in a view that shows it as a rectangle (`wanted`: a drawing_sizes.Wanted)."""
    if is_flat(page):
        return [(*one, "") for one in FLAT_OVERALL]
    if "Top" in wanted.middle:
        return [("Front", "X", "Long", "⌀"), ("Front", "Y", "High", "")]
    if "Front" in wanted.middle:
        return [("Top", "X", "Long", "⌀"), ("Top", "Y", "Deep", "")]
    if "Right" in wanted.middle:
        return [("Front", "X", "Long", ""), ("Front", "Y", "High", "⌀")]
    return [(*one, "") for one in OVERALL]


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


def blank(doc, sources, sheet, label, inches, numbers=USUAL):
    """A page on `sheet`, nothing on it yet, that remembers what it draws."""
    page = doc.addObject("TechDraw::DrawPage", "Drawing")
    page.Label = label
    page.addProperty("App::PropertyLinkListGlobal", "DrawingOf", GROUP, "The parts it shows")
    page.addProperty("App::PropertyString", "SheetSize", GROUP, "The sheet it is on")
    page.addProperty("App::PropertyBool", "Inches", GROUP, "Its scales are those used with inches")
    page.addProperty("App::PropertyString", "Numbers", GROUP, f"How its numbers are written: {', '.join(KINDS)}")
    page.addProperty("App::PropertyLinkHidden", "InLine", GROUP, "Its front, top and right side views")
    page.addProperty("App::PropertyLinkHidden", "Picture", GROUP, "Its picture of the part")
    page.addProperty("App::PropertyString", "Sizes", GROUP, "How many sizes were put on it: None, Basic or Thorough")
    page.addProperty("App::PropertyInteger", "SizesLeftOut", GROUP, "Sizes the sheet had no room for")
    page.addProperty("App::PropertyLinkListHidden", "SizesMade", GROUP, "The sizes put on it by themselves")
    page.addProperty("App::PropertyStringList", "Plain", GROUP, "The sizes it has no room for the brackets of")
    _and_its_marks(page)
    page.DrawingOf, page.SheetSize, page.Inches, page.Sizes = sources, sheet, inches, "None"
    page.Numbers = _one_of(KINDS, numbers)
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


def usual(inches, numbers=USUAL):
    """The title block's words that are the same on every drawing, until someone changes them."""
    said = {"DrawnBy": "", "Checked": "", "DrawingNo": "", "Rev": "-", **(INCH_WORDS if inches else MM_WORDS)}
    return {**said, "Units": said["Units"] + BRACKETS[inches]} if numbers == BEST else said


def fill_in(page, title, sources, words=None):
    """The title block; `words`: {field: text} in place of the usual."""
    _say(page, **{**usual(page.Inches, page.Numbers), **(words or {})}, Title=title, Material=_material(sources),
         Date=datetime.date.today().isoformat(), Sheet="1 of 1")


def make(sources, sheet="Letter", title="", inches=True, sizes="None", words=None, numbers=USUAL):
    """A drawing of `sources` (parts, assemblies) on `sheet`: its TechDraw page. `sizes`: see SIZES; `words`: of the
    title block, in place of the usual; `numbers`: how they are written (studio.services.drawing_numbers)."""
    shape = whole(sources)  # says there is nothing before anything is made
    doc = sources[0].Document
    title = title or (sources[0].Label if len(sources) == 1 else doc.Label)
    page = blank(doc, sources, sheet, f"{title} drawing", inches, numbers)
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


def remarks(page):
    """The notes put on it by themselves that are no sizes: of chamfers, how deep a pocket is (TechDraw balloons)."""
    return [note for note in getattr(page, "Remarks", ()) if note is not None]


def set_numbers(page, kind):
    """How the numbers that were put on the drawing by themselves are written, one of drawing_numbers.KINDS; wider or
    narrower ones are laid out again."""
    _one_of(KINDS, kind)
    before = Numbers.of(page).kind
    for obj in (page, getattr(page, "Labels", None)):  # a flat pattern's has words of its bends
        if obj is not None:
            if not hasattr(obj, "Numbers"):  # made before PLAN 7.7
                obj.addProperty("App::PropertyString", "Numbers", GROUP, "How its numbers are written")
            obj.Numbers = kind
    lay_out(page)
    if dict(page.Template.EditableTexts).get("Units") == usual(page.Inches, before)["Units"]:  # not their own words
        _say(page, Units=usual(page.Inches, kind)["Units"])


def numbers_of(page, what):
    """How those of its numbers are written that are `what`, one of PLACES, WIDTHS and NOTES."""
    numbers = Numbers.of(page)
    return replace(numbers, kind=USUAL) if numbers.kind == BEST and what in getattr(page, "Plain", ()) else numbers


def _one_of(kinds, kind):
    if kind not in kinds:
        raise ValueError(f"It is one of {', '.join(kinds)}.")
    return kind


def _take_off(page):
    """Takes the sizes and notes that were put on by themselves off the drawing."""
    old = sizes(page) + remarks(page)
    page.SizesMade = page.Remarks = []
    for size in old:
        page.removeView(size)
        page.Document.removeObject(size.Name)
    hole_notes.untie(page)


def set_sizes(page, level):
    """Puts sizes on the drawing, one of SIZES, in place of those put on before; the user's own stay.

    What a size is close to, in brackets after it, costs no size its place, and makes no drawing smaller that isn't larger
    than the part: where the sheet has no room for all of them, the sizes that say where things are go without, then
    those that say how wide things are, then the notes (PLAIN)."""
    if level not in SIZES:
        raise ValueError(f"Sizes are one of {', '.join(SIZES)}.")
    for kind, name, what in (("LinkListHidden", "Remarks", "The notes of chamfers and pockets"),  # new in PLAN 7.6, 7.7
                             ("StringList", "Plain", "The sizes it has no room for the brackets of")):
        if not hasattr(page, name):
            page.addProperty(f"App::Property{kind}", name, GROUP, what)
    _take_off(page)
    page.Sizes, page.SizesLeftOut, page.Plain = level, 0, []
    shape = _shown(page)
    if level == "None":
        _fit(page, _arranged(page, shape, layout.Rooms()))
        return
    sheet = layout.SHEETS[page.SheetSize]
    names = tuple(name for name in views(page) if name != "Picture")
    bends = list(zip(page.Bends.Starts, page.Bends.Ends)) if is_flat(page) else ()
    wanted = drawing_sizes.wanted(shape, threads(page.DrawingOf), names, bends)
    overalls = _overalls(page, wanted)
    box, on_it = _size(shape), None

    def extent(view, way):
        return box[drawing_sizes.AXES[view]["XY".index(way)]]

    def rooms_for(plan, plain):
        """(how many rows of sizes on each side, Placed), brackets after all but `plain`."""
        page.Plain = plain
        there = {}  # {a view's side: [(how long a size there is, what it reads)]}
        for place in plan.places:
            middle = wanted.middle.get(place.view)
            long = abs(place.at - (middle["XY".index(place.way)] if middle else 0.0))
            there.setdefault((place.view, place.way), []).append((long, _read(page, long, PLACES, place.way)))
        for one in plan.spans:
            long = one.way.high - one.way.low
            there.setdefault(drawing_ways.side(one), []).append(
                (long, _before(page, one.span) + _read(page, long, WIDTHS, one.way.way)))
        for its in there.values():
            its.sort(key=lambda size: size[0])
        for view, way, _, before in overalls:  # the farthest out
            there.setdefault((view, way), []).append((extent(view, way), before + _read(page, extent(view, way), WIDTHS, way)))
        deeper = {side: _depths(page, side[1], [text for _, text in its]) for side, its in there.items()}
        rows = layout.trimmed({side: len(its) for side, its in there.items()}, sheet, page.Inches, deeper)
        notes = {}
        for round_ in plan.rounds:
            notes.setdefault(round_.view, []).append(_note(page, round_)[1])
        for what in plan.remarks:
            notes.setdefault(what.view, []).append(hole_notes.remark(what, numbers_of(page, NOTES)))
        room = layout.rooms(rows, page.Inches, notes, deeper)
        placed = _arranged(page, shape, room)
        if not page.Inches and (wider := _room_past(placed, sheet, there, room)) != room:
            placed = _arranged(page, shape, wider)
        return rows, placed

    def choices(plan):
        """(which go without brackets, the rows, Placed) of each of PLAIN that has as many rows as the drawing without any,
        and is as large, or full size still and half as large at least."""
        if Numbers.of(page).kind != BEST:
            return [((), *rooms_for(plan, ()))]
        every = [(plain, *rooms_for(plan, plain)) for plain in PLAIN]
        _, rows, least = every[-1]
        smallest = min(least.scale, max(1.0, least.scale / 2))
        return [one for one in every if one[2].scale >= smallest and all(one[1][side] >= rows[side] for side in rows)]

    def put(placed):
        nonlocal on_it
        if on_it is None or on_it[0] != placed:
            _fit(page, placed)
            on_it = placed, _look(page)
        return on_it[1]

    def choose(seen):
        return drawing_ways.choose(wanted, names, extent, seen)

    plan = drawing_ways.Plan()
    if level == "Thorough":
        plan = choose(lambda *_: 0.0)  # as if all of it were seen: what is, only the views know
        drawn = put(choices(plan)[0][2])
        plan = choose(lambda view, way, at, far, near: drawn[view].inside(
            "XY".index(way), at, _side(page, view, way) * (-1 if far else 1), near))

    def size_it(plain, rows, placed):
        """The sizes put on: how many found no good place, those there was no row for aside."""
        _take_off(page)
        page.Plain = plain
        drawn = put(placed)
        overall = _overall(page, overalls)
        if level == "Basic":
            page.SizesMade = overall
            return _place_overall(page, shape, overall)
        thorough = _Thorough(page, shape, wanted, plan, rows, overall, placed, drawn)
        page.SizesMade = overall + thorough.made
        page.Remarks = [note for note, _ in thorough.remarked]
        page.Notes = hole_notes.tie(page, shape, wanted, thorough.holes, thorough.remarked)
        if getattr(page.Notes, "ViewObject", None) is not None:
            page.Notes.ViewObject.ShowInTree = False  # it comes and goes with the drawing
        return thorough.crowded - (sum(plan.rows().values()) + len(overalls) - sum(rows.values()))

    tried = []
    for choice in choices(plan):
        tried.append((size_it(*choice), choice))
        if not tried[-1][0]:
            return
    best = min(tried, key=lambda one: one[0])
    if best is not tried[-1]:
        size_it(*best[1])


def out_of_date(page):
    """Whether the part has changed so that the sizes on the drawing no longer say all of it, until it is laid out again."""
    return getattr(getattr(page, "Notes", None), "OutOfDate", False)


def threads(sources):
    from studio.services import blocks

    return [thread for source in sources if hasattr(source, "Group") for thread in blocks.threads_on(source)]


def _new_size(page, kind, label, references, words):
    """`words`: what it says, as TechDraw has it, a number in it or not."""
    size = page.Document.addObject("TechDraw::DrawViewDimension", "Dimension")
    page.addView(size)
    size.Type = kind
    size.References2D = references
    size.Label = label
    size.Arbitrary = "%" not in words  # first: TechDraw looks for the number in them
    size.FormatSpec = words
    _style(size, page, kind in ("Diameter", "Radius"))
    return size


def _style(size, page, leader=False):
    """Inches: every number level, in its line; a leader's words level in millimeters too, however it runs."""
    if getattr(size, "ViewObject", None) is not None and (page.Inches or leader):
        if leader:
            size.ViewObject.RenderingExtent = "Confined"  # a leader to the circle, not a line across it
        size.ViewObject.StandardAndStyle = ("ASME " if page.Inches else "ISO ") + (
            "Referencing" if leader else "Inlined")
    if not leader:
        _leave_gap(size)


def _leave_gap(size, inside=0.0):
    """Its two lines start off the part; `inside`: how far in from the outline their corners are, on paper."""
    shown = getattr(size, "ViewObject", None)
    if shown is not None:
        shown.GapFactorASME = shown.GapFactorISO = (GAP + inside) / max(0.05, shown.LineWidth.Value)


def _number(page, what, way=None):
    """What stands for the number in the FormatSpec of a size that is `what` (PLACES, WIDTHS, NOTES); `way`: of one in a
    row, across ("X") or up ("Y") its view. Up it what a size is close to is under its number, half as wide as after it:
    there are more in the same room."""
    return numbers_of(page, what).spec(under=way == "Y")


def _read(page, value, what, way=None):
    """The number as it is read."""
    return numbers_of(page, what).said(value, under=way == "Y")


def _as_read(page, words, value, way):
    """A size's FormatSpec as it is read."""
    both = Numbers.of(page), Numbers(page.Inches)  # the one with brackets starts as the other
    numbers = next((one for one in both if one.spec(way == "Y") in words), both[1])
    return words.replace(numbers.spec(way == "Y"), numbers.said(value, way == "Y"))


def _before(page, span):
    """What stands before a width's number: how many there are, and ⌀ for a boss."""
    return hole_notes.times(span.many, page.Inches) + ("" if span.slot else "⌀")


def _first(page, way, text):
    """How far from a view its first row of sizes is, which says `text`: a large number stands clear of it too."""
    if not (page.Inches and way == "Y"):
        return layout.SIZE_OUT + (layout.high(text) - layout.HIGH) / 2
    return max(layout.LEVEL_OUT, layout.wide(text) / 2 + center_lines.PAST + GAP)


def _depths(page, way, texts):
    return layout.depths(way, page.Inches, texts, [_first(page, way, text) for text in texts])


def _room_past(placed, sheet, there, room):
    """Millimeters: a height too short for its number has it along its line, past the end. `room`, with as much as that under
    the lowest view, where the lines out to the others are over it; and over the highest for one of two lines, which finds
    no other place."""
    views = {name: spot for name, spot in placed.views.items() if name != "Picture"}
    low = min(views, key=lambda name: views[name].y - views[name].height / 2)
    high = max(views, key=lambda name: views[name].y + views[name].height / 2)
    under, over = ("under", "above") if placed.third_angle else ("above", "under")  # first angle: the other way up
    for name, side, free, least in ((low, under, views[low].y - views[low].height / 2 - sheet.area[1], 1),
                                    (high, over, sheet.area[3] - views[high].y - views[high].height / 2, 2)):
        short = [layout.wide(text) for where, its in there.items() if where[:2] == (name, "Y") for long, text in its
                 if len(text.split("\n")) >= least and long * placed.scale < layout.wide(text) + 2 * layout.OVER]
        need = max(short, default=0.0) + layout.TAIL + 2.0
        if short and free < need:
            room = replace(room, **{side: max(getattr(room, side), need)})
    return room


def _note(page, round_):
    """What the words of a Round are: (as TechDraw has them, as they are read)."""
    numbers = numbers_of(page, NOTES)
    number, read = numbers.spec(), numbers.said((2 if round_.whole else 1) * round_.radius)
    many = hole_notes.times(len(round_.at), page.Inches)
    if round_.hole is not None and (round_.hole.bore or round_.hole.sink):
        said = hole_notes.said(round_, numbers)  # in words: its arrow is at a wider circle
    elif round_.hole is not None:
        said = hole_notes.said(round_, numbers, number)
    elif round_.thread:
        said = many + round_.thread.name
    elif round_.whole:
        said = f"{many}⌀{number}{' EQUALLY SPACED' if round_.even else ''}"
    else:
        said = f"{many}R{'' if round_.bare else number}"
    return said, said.replace(number, read)


def _side(page, name, way):
    """Which side of a view its sizes across ("X") or up ("Y") go: 1 over it or to its right, -1 under it or to its left.
    Between the views: the front's toward the top and the right side, theirs toward it."""
    side = -1 if layout.SHEETS[page.SheetSize].third_angle else 1
    return -side if name == "Front" else side


def _overall(page, overalls):
    """How long, deep and high it is; `overalls`: as _overalls has them."""
    import TechDraw

    there = views(page)
    page.Document.recompute([o for o in (page.InLine, *there.values()) if o is not None])  # a size is taken from what is drawn
    made = []
    for name, way, label, before in overalls:
        size = TechDraw.makeExtentDim(there[name], [], "XY".index(way))
        size.Label = label
        size.FormatSpec = before + _number(page, WIDTHS, way)
        _style(size, page)
        made.append(size)
    return made


def _inside(whole, name, way, side):
    """How far in from the outline on `side` of a view (1 high, -1 low) are the part's corners farthest out along `way`:
    0, or what rounding them took off."""
    axis, across = drawing_sizes.AXES[name]["XY".index(way)], drawing_sizes.AXES[name]["YX".index(way)]
    box = whole.BoundBox
    low, high = ([getattr(box, f"{letter}{end}") for letter in "XYZ"] for end in ("Min", "Max"))
    edge = (high if side > 0 else low)[across]
    found = [[abs(edge - v.Point[across]) for v in whole.Vertexes if abs(v.Point[axis] - end[axis]) < SAME] for end in (low, high)]
    return min(min(one) for one in found) if all(found) else 0.0


def _place_overall(page, whole, made):
    """Each beside its view, on the side `drawing_layout` left room: how many are on something."""
    taken, bad = {}, 0
    for size in made:
        view = size.References2D[0][0]
        way = "X" if size.Type == "DistanceX" else "Y"
        half = _extent(page, whole, view, way) * view.Scale / 2
        boxes, *_, cost = _put_in_rows(page, view, way, [(size, -half, half)], taken.get(view.Name, []))
        name = _name(page, view)
        _leave_gap(size, _inside(whole, name, way, _side(page, name, way)) * view.Scale)
        taken.setdefault(view.Name, []).extend(boxes)
        bad += cost // layout.IN_THE_WAY
    return bad


def _extent(page, whole, view, way):
    return _size(whole)[drawing_sizes.AXES[_name(page, view)]["XY".index(way)]]


def _put_in_rows(page, view, way, sized, taken, far=False, there=()):
    """`sized` ([(a size, from, to)], or with where its two lines out start, on paper from the view's middle) in rows beside
    it, the first the nearest, on the `far` side or the usual one, their numbers off each other, off `taken` and off the
    lines `there`: (the numbers' boxes, the sizes' lines, the lines out to them, how bad it is: IN_THE_WAY or more if a
    number is on something)."""
    side = _side(page, _name(page, view), way) * (-1 if far else 1)
    other = _extent(page, _shown(page), view, "Y" if way == "X" else "X") * view.Scale
    texts = [_as_read(page, size.FormatSpec, (high - low) / view.Scale, way) for size, low, high, *_ in sized]
    rows = itertools.accumulate([_first(page, way, texts[0]), *layout.gaps(way, page.Inches, texts)]) if texts else ()
    lines = [layout.Line(low, high, side * (other / 2 + row), layout.wide(text), layout.high(text))
             for (_, low, high, *_), row, text in zip(sized, rows, texts)]
    boxes, drawn, out = [], [], []
    axis, area = "XY".index(way), layout.SHEETS[page.SheetSize].area
    ends = tuple(area[axis + n] - center(view)[axis] for n in (0, 2))
    bad, spots = layout.place_numbers(lines, way, page.Inches, taken, ends, there)
    for (size, _, _, *starts), line, at in zip(sized, lines, spots):
        arrows_out = layout.arrows_out(line, at, way, page.Inches)
        shown = getattr(size, "ViewObject", None)
        if shown is not None:  # FreeCAD pulls a number near the middle of its line onto it, on others again
            shown.AllowSnap = abs(at - (line.low + line.high) / 2) < 1e-6
            shown.FlipArrowheads = arrows_out and page.Inches  # in millimeters TechDraw turns them itself
        size.X, size.Y = (at, line.out) if way == "X" else (line.out, at)
        box = layout.number_box(line, at, way, page.Inches)
        boxes.append(box)
        half, past = box[2 if way == "X" else 3] / 2, 0 if line.low < at < line.high and not arrows_out else layout.TAIL
        ends = min(line.low - past, at - half if at < line.low else at), max(line.high + past, at + half if at > line.high else at)
        where = layout.drawn_at(line, way, page.Inches)
        drawn.append(tuple((end, where) if way == "X" else (where, end) for end in ends))
        for end, start in zip((line.low, line.high), starts or (side * other / 2,) * 2):
            past = where + math.copysign(layout.OVERHANG, where)
            out.append(((end, start), (end, past)) if way == "X" else ((start, end), (past, end)))
    return boxes, drawn, out, bad


def _look(page):
    """What TechDraw has drawn of each view: {name: _Drawn}."""
    there = {name: view for name, view in views(page).items() if name != "Picture"}
    page.Document.recompute([o for o in (page.InLine, *there.values()) if o is not None])
    for view in there.values():
        if hasattr(view, "waitForHlr"):
            view.waitForHlr()  # in the app its lines are found in the background
    return {name: _Drawn(view) for name, view in there.items()}


class _Drawn:
    """What TechDraw drew of a view: its corners and circles, in mm from the shape's low corner, across and up."""

    def __init__(self, view):
        self.view = view
        self.edges = self._all(view.getEdgeByIndex)
        box = Part.makeCompound(self.edges).BoundBox
        self.low = box.XMin, box.YMin
        self.corners = [self._from_low(v.Point) for v in self._all(view.getVertexByIndex)]
        self.in_sight = len(view.getVisibleEdges())  # the first so many of the edges
        ends = {}
        for edge in self.edges[:self.in_sight]:
            for v in edge.Vertexes:
                at = self._from_low(v.Point)
                ends.setdefault((round(at[0] / DRAWN), round(at[1] / DRAWN)), []).append(at)
        self.seen = {n for n, (x, y) in enumerate(self.corners) if any(
            math.dist((x, y), end) < DRAWN for a, b in itertools.product((-1, 0, 1), repeat=2)
            for end in ends.get((round(x / DRAWN) + a, round(y / DRAWN) + b), ()))}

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
        found = [(n not in self.seen, end * -at[axis], n) for n, at in enumerate(self.corners) if fits(at)]
        return (self.view, f"Vertex{min(found)[2]}") if found else None

    def inside(self, axis, at, side, near):
        """How far in from that `side` (-1 low, 1 high) the nearest corner in sight `at` a place along `axis` is, of those
        between `near` the other way; None: there is none."""
        other = 1 - axis
        found = [corner[other] for n, corner in enumerate(self.corners) if n in self.seen and abs(corner[axis] - at) < DRAWN
                 and (near is None or near[0] - DRAWN <= corner[other] <= near[1] + DRAWN)]
        size = max(corner[other] for corner in self.corners)
        return min(size - max(found) if side > 0 else min(found), size) if found else None

    def circle(self, at, radius, whole, in_sight=False):
        for n, edge in enumerate(self.edges[:self.in_sight] if in_sight else self.edges):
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


QUADRANTS = (1, 1), (-1, 1), (1, -1), (-1, -1)


@dataclass
class _Note:
    """A Round or a Remark to be said on the sheet."""

    round: object  # or a Remark
    view: object
    sheet: tuple  # its view's middle
    spots: list  # [(x, y, radius, the ways a leader may leave it, which of the Round's middles, what TechDraw calls it)]
    near: list  # those its leader may go to
    inside: float  # how far in from the view's side the nearest is


class _Thorough:
    """The sizes of `wanted` made and put in their places."""

    def __init__(self, page, whole, wanted, plan, rows, overall, placed, drawn):
        self.page, self.whole, self.wanted, self.made = page, whole, wanted, []
        self.ground = layout.Ground(layout.SHEETS[page.SheetSize].area, [
            (v.x - v.width / 2, v.y - v.height / 2, v.x + v.width / 2, v.y + v.height / 2) for v in placed.views.values()])
        self.holes = []  # [(a size, the Round its note is of, the middle its arrow is at)]
        self.remarked = []  # [(a note, its Remark)]
        self.crowded = 0  # how many are on something, found no room outside the part, or are left out
        left_out, notes = 0, []
        for name, view in views(page).items():
            if name == "Picture":
                continue
            self.name, self.view, self.drawn = name, view, drawn[name]
            self.size = _extent(page, whole, view, "X"), _extent(page, whole, view, "Y")
            self.words, self.sheet, sides = [], center(view), []
            if name == "Flat":
                from studio.services import flat_drawing

                self.words = [spot.box for spot in flat_drawing.spots(page)]
                self._taken([flat_drawing.note_box(page)], [], [])
            for way, far in itertools.product("XY", (False, True)):
                spans = [one for one in plan.spans if drawing_ways.side(one) == (name, way, True)[:2 + far]]
                sized = [entry for one in spans if (entry := self._span(one))]
                left_out += len(spans) - len(sized)
                if not far:
                    all_of_it = [s for s in overall if s.References2D[0][0] == view and s.Type == f"Distance{way}"]
                    room = rows.get((name, way), 0) - len(all_of_it) - len(spans)
                    places = [p for p in plan.places if (p.view, p.way) == (name, way)]
                    kept = sorted(places, key=lambda p: not p.hole and not p.bend)[:max(0, room)]
                    placed_ = [entry for p in places if p in kept and (entry := self._place(p))]
                    left_out += len(places) - len(placed_)
                    sized = sorted(sized + placed_, key=lambda entry: entry[2] - entry[1])
                    half = self.size["XY".index(way)] * view.Scale / 2
                    for size in all_of_it:  # the farthest out
                        _leave_gap(size, _inside(whole, name, way, _side(page, name, way)) * view.Scale)
                        sized.append((size, -half, half))
                else:
                    sized.sort(key=lambda entry: entry[2] - entry[1])
                sides.append((way, far, sized))
            self._put_beside(sides)
            for where, at in wanted.out:
                if where == name and not self._out(at):
                    left_out += 1
            for round_ in plan.rounds:
                if round_.view == name:
                    notes.append(self._round(round_))
            for what in plan.remarks:
                if what.view == name:
                    notes.append(self._remark(what))
        left_out += notes.count(None)
        notes = [note for note in notes if note is not None]
        self.ground.circles = [spot[:3] for note in notes for spot in note.spots if spot[2]]
        notes.sort(key=lambda note: note.inside)  # the one with the shortest way out first
        said = [self._said(note) for note in notes]
        remark = [isinstance(note.round, drawing_sizes.Remark) for note in notes]
        spots = layout.float_notes([([s[:4] for s in note.near], read, 2 * KINK if is_one else layout.JOINT,
                                     not (is_one or page.Inches)) for note, (_, read), is_one in zip(notes, said, remark)],
                                   self.ground)
        self.ground.leaders += [spot[3] for spot in spots if spot]
        for note, words, spot in sorted(zip(notes, said, spots), key=lambda put: put[2] is None):
            self._put(note, *words, spot)
        page.SizesLeftOut = left_out
        self.crowded += left_out + spots.count(None)

    def _put_beside(self, sides):
        """The sizes of a view, [(way, far, sized)], in their rows, off those of the views before it: those across first, then
        those up, which go round them; or the other way about, if that leaves one on something."""
        x, y = self.sheet
        others = [((a + c) / 2 - x, (b + d) / 2 - y, c - a, d - b) for a, b, c, d in self.ground.words]
        drawn = [tuple((a - x, b - y) for a, b in line) for line in self.ground.sizes + self.ground.extensions]

        def put(order):
            words, lines, found, bad = self.words + others, list(drawn), [], 0
            for way, far, sized in sorted(sides, key=lambda side: order.index(side[0])):
                *there, cost = _put_in_rows(self.page, self.view, way, sized, words, far, lines)
                words, lines, bad = words + there[0], lines + there[1] + there[2], bad + cost
                found.append(there)
            return bad, words, found

        best = put("XY")
        if best[0] >= layout.IN_THE_WAY:
            other = put("YX")
            best = other if other[0] < best[0] else put("XY")  # where they are on the sheet is as it was put last
        self.words = best[1]
        self.crowded += best[0] // layout.IN_THE_WAY
        for there in best[2]:
            self._taken(*there)

    def _taken(self, boxes, sizes, out):
        """What is on the sheet now; given from the view's middle."""
        x, y = self.sheet
        self.ground.words += [(x + a - w / 2, y + b - h / 2, x + a + w / 2, y + b + h / 2) for a, b, w, h in boxes]
        ends = [(x + a, y + b) for line in sizes for a, b in line]
        if ends:
            (a, c), (b, d) = ((min(along), max(along)) for along in zip(*ends))
            self.ground.rows.append((a - 7, b, c + 7, d) if c - a < d - b else (a, b - 3, c, d + 3))
        for lines, into in ((sizes, self.ground.sizes), (out, self.ground.extensions)):
            into += [((x + a, y + b), (x + c, y + d)) for (a, b), (c, d) in lines]

    def _paper(self, at):
        """A spot of the shape, on paper from the view's middle."""
        return tuple((a - s / 2) * self.view.Scale for a, s in zip(at, self.size))

    def _place(self, place):
        """Its size, and where that is from and to on paper; None: TechDraw drew no such corner."""
        axis = "XY".index(place.way)
        near = 1 - axis, _side(self.page, self.name, place.way)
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
                         "Bend" if place.bend else "Step", pair, _number(self.page, PLACES, place.way))
        self.made.append(size)
        starts = [self._paper(self.drawn.corners[int(name[6:])])[1 - axis] for _, name in pair]  # its two lines out
        ends = [(at - self.size[axis] / 2) * self.view.Scale for at in (start, place.at)]
        if not middle:  # from a rounded corner, off it; from a hole's center mark, not past the end of that
            deep = [self.size[1 - axis] * self.view.Scale / 2 - near[1] * at for at in starts]
            marks = [r.radius for r in self.wanted.rounds if r.view == place.view and place.hole
                     for at in r.at if abs(at[axis] - place.at) < DRAWN]
            if marks:
                mark = min(marks) * self.view.Scale + center_lines.PAST - GAP
                deep[1] = deep[0] if deep[0] < mark + 6 else mark  # a little past it still reads as one line
            _leave_gap(size, max(0.0, min(deep)))
        if ends[0] > ends[1]:
            starts, ends = starts[::-1], ends[::-1]
        return size, *ends, *starts

    def _span(self, chosen):
        """A width's size, as _place has it: between two corners, on the side it was chosen for."""
        span, way = chosen.span, chosen.way
        axis = "XY".index(way.way)
        end = _side(self.page, self.name, way.way) * (-1 if chosen.far else 1)
        pair = [self.drawn.corner(lambda at, spot=spot: abs(at[axis] - spot) < DRAWN
                                  and way.near[0] - DRAWN <= at[1 - axis] <= way.near[1] + DRAWN, (1 - axis, end))
                for spot in (way.low, way.high)]
        if None in pair:
            return None
        size = _new_size(self.page, f"Distance{way.way}", "Slot" if span.slot else "Diameter", pair,
                         _before(self.page, span) + _number(self.page, WIDTHS, way.way))
        self.made.append(size)
        starts = [self._paper(self.drawn.corners[int(name[6:])])[1 - axis] for _, name in pair]
        return size, *((at - self.size[axis] / 2) * self.view.Scale for at in (way.low, way.high)), *starts

    def _round(self, round_):
        """Where its leader may be (None: TechDraw drew no such circle): at a counterbore's or countersink's outer circle,
        if that is seen."""
        x, y = self.sheet
        half = [side * self.view.Scale / 2 for side in self.size]
        spots, ways = [], {}
        mouth = round_.hole and (round_.hole.bore or round_.hole.sink)
        for at in round_.at:
            radius = mouth[0] / 2 if mouth else round_.radius
            found = mouth and self.drawn.circle(at, radius, True, in_sight=True)
            if not found:
                radius = round_.radius
                found = self.drawn.circle(at, radius, round_.whole)
            if found is not None:
                a, b = self._paper(at)
                spots.append((x + a, y + b, radius * self.view.Scale, self._ways(found), at, found))
                ways[at] = min(half[0] - abs(a), half[1] - abs(b))
        if not spots:
            return None
        near = []  # the nearest to each way out, a few of many
        for h, v in QUADRANTS:
            near += sorted(spots, key=lambda s: -(h * (s[0] - x) + v * (s[1] - y)))[:2]
        return _Note(round_, self.view, self.sheet, spots, list(dict.fromkeys(near)), min(ways.values()))

    def _remark(self, what):
        """Where a chamfer's or a pocket's leader may be."""
        x, y = self.sheet
        half = [side * self.view.Scale / 2 for side in self.size]
        spots, inside = [], []
        for at, (h, v) in zip(what.at, what.ways):
            a, b = self._paper(at)
            ways = tuple((p, q) for p, q in QUADRANTS if p * h >= 0 and q * v >= 0)
            spots.append((x + a, y + b, 0.0, ways, at, None))
            inside.append(min(half[0] - abs(a), half[1] - abs(b)))
        return _Note(what, self.view, self.sheet, spots, spots, min(inside))

    def _ways(self, found):
        """The ways a leader may leave a circle; an arc, from outside or from its middle, over what is drawn of it."""
        edge = self.drawn.edges[int(found[1][4:])]
        if edge.isClosed():
            return QUADRANTS
        middle = edge.valueAt(sum(edge.ParameterRange) / 2) - edge.Curve.Center
        fits = tuple((h, v) for h, v in QUADRANTS if h * middle.x > -0.2 * edge.Curve.Radius and v * middle.y > -0.2 * edge.Curve.Radius)
        return fits or QUADRANTS

    def _said(self, note):
        """(its FormatSpec or Text, what it reads)."""
        if isinstance(note.round, drawing_sizes.Remark):
            return (hole_notes.remark(note.round, numbers_of(self.page, NOTES)),) * 2
        return _note(self.page, note.round)

    def _put(self, note, said, read, spot):
        """Its words outside the views, or where there is no room there (no `spot`), near it."""
        round_, page = note.round, self.page
        remark = isinstance(round_, drawing_sizes.Remark)
        x, y = note.sheet
        if spot is not None:
            *_, at, found = note.near[spot[2]]
        else:
            a, b, reach, _, at, found = note.near[0]
            x0, y0, x1, y1 = self.ground.area
            lines = self.ground.sizes + self.ground.extensions + self.ground.leaders
            spot = layout.clear_spot((a, b), reach, (layout.wide(read), layout.high(read)), layout.along(lines), [
                ((c + e) / 2, (d + f) / 2, e - c, f - d) for c, d, e, f in self.ground.words], (x0, y0, x1, y1))
        if remark:
            self._balloon(note, said, at, spot)
            return
        kind = ("Thread" if round_.thread else "Hole" if round_.hole else "Diameter") if round_.whole else "Radius"
        size = _new_size(page, "Diameter" if round_.whole else "Radius", kind, [found], said)
        if round_.hole is not None:
            self.holes.append((size, round_, at))
        size.X, size.Y = spot[0] - x, spot[1] - y
        self.sheet = 0.0, 0.0
        self._taken([(*spot[:2], layout.wide(read), layout.high(read))], [], [])
        self.made.append(size)

    def _balloon(self, note, said, at, spot):
        """A chamfer's or a pocket's words, an arrow to the one and a dot on the other's floor."""
        page, scale = self.page, note.view.Scale
        made = page.Document.addObject("TechDraw::DrawViewBalloon", "Note")
        made.SourceView = note.view
        page.addView(made)
        chamfer = note.round.kind == drawing_sizes.CHAMFER
        made.Label = "Chamfer" if chamfer else "Depth"
        made.Text, made.BubbleShape, made.EndType, made.KinkLength = said, "None", "Filled arrow" if chamfer else "Dot", KINK
        made.OriginX, made.OriginY = hole_notes._from_middle(self.whole, note.round.view, at)
        made.X, made.Y = ((a - b) / scale for a, b in zip(spot, note.sheet))  # TechDraw has it at the view's scale
        x, y = note.sheet
        self.sheet = 0.0, 0.0
        self._taken([(x + made.X.Value * scale, y + made.Y.Value * scale, layout.wide(said), layout.high(said))], [], [])
        self.remarked.append((made, note.round))

    def _out(self, at):
        """How far a ring of holes is from the middle."""
        middle = self.wanted.middle[self.name]
        pair = [self.drawn.corner(lambda a, spot=spot: math.dist(a, spot) < DRAWN, (0, 1)) for spot in (middle, at)]
        if None in pair:
            return False
        size = _new_size(self.page, "Distance", "Hole", pair, _number(self.page, PLACES))
        (a, b), (c, d) = self._paper(middle), self._paper(at)
        box = layout.wide(_read(self.page, math.dist(middle, at), PLACES)), layout.HIGH
        half = [side * self.view.Scale / 2 for side in self.size]
        size.X, size.Y = layout.clear_spot(((a + c) / 2, (b + d) / 2), 0, box, self.drawn.points(), self.words,
                                           (-half[0], -half[1], *half))
        self._taken([(size.X.Value, size.Y.Value, *box)], [], [])
        self.made.append(size)
        return True


def remove(page):
    """Takes a drawing and all that is on it out of the design."""
    doc = page.Document
    # every one by name first: removing one takes others along, or lets go of them
    there = [*sizes(page), *remarks(page), *page.getAllViews(), *views(page).values(), page.InLine, page.Template, page,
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
    set_sizes(page, page.Sizes)


def _arranged(page, whole, rooms):
    """Where its views go with so much room for sizes: Placed."""
    sheet = layout.SHEETS[page.SheetSize]
    if is_flat(page):
        from studio.services import flat_drawing

        return layout.arrange_flat(_size(whole)[:2], flat_drawing.folded(page), sheet, rooms, page.Inches)
    return layout.arrange(_size(whole), sheet, right="Right" in views(page), sizes=rooms, inches=page.Inches)


def _fit(page, placed):
    """The views put there."""
    if is_flat(page):
        from studio.services import flat_drawing

        flat_drawing.put(page, placed)
        _say_scale(page, placed)
        return
    group = page.InLine
    page.ProjectionType = group.ProjectionType = "Third angle" if placed.third_angle else "First angle"
    page.Scale = group.Scale = placed.scale
    front = placed.views["Front"]
    group.X, group.Y = front.x, front.y
    for name, view in views(page).items():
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
