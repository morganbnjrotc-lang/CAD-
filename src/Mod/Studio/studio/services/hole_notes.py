# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a drawing says of a hole, all in one note (PLAN 7.5, docs/adr/0045): how many, how wide, how deep or THRU, its
thread, its counterbore or countersink, with ASME Y14.5's symbols.

    2X ⌀.266 THRU
    ⌴⌀.438 ↧.250

A depth that stayed as it was when the part changed would be made wrong, so the words are read from the part again each
time it changes, by an object of the design (`HoleNotes`) the drawing's sizes take them from. It knows each hole by its
face, which FreeCAD follows through changes of the part.

What a change leaves unsaid (a new hole's size, where one of two in a row is now) it can't put on the sheet: sizes are made
by `drawing.lay_out`. It sees that there is such a thing (`_needs`), and the sheet says so in red above its frame.
"""

import math

import FreeCAD

from studio.services import drawing_layout as layout
from studio.services import drawing_sizes
from studio.services.drawing_numbers import Numbers

GROUP = "Drawing"
ACROSS, DEEP, BORE, SINK, DEGREES = "⌀", "↧", "⌴", "⌵", "°"
NEAR = 0.01  # mm: a face's middle is this near to the hole it is of
CHANGED = "THE PART HAS CHANGED: SOME SIZES MAY BE MISSING OR WRONG. CLICK UPDATE DRAWING."
SIGN = 210.0, 5.0  # mm on paper: how wide and high the room for those words is


def _as_notes_have_them(page):
    from studio.services import drawing

    return drawing.numbers_of(page, drawing.NOTES)


def times(many, inches):
    """"3X " before what there are three of."""
    return f"{many}{'X' if inches else '×'} " if many > 1 else ""


def said(round_, numbers, across=None):
    """The note of a drawing_sizes.Round that is a hole, its `numbers` (a drawing_numbers.Numbers) as the sheet has them;
    `across`: what stands for its diameter's. A depth is on a line of its own where brackets make the two wide."""
    hole, thread, inches, number = round_.hole, round_.thread, numbers.inches, numbers.said

    def deep(what, its, depth):
        if depth is None:
            return f"{what} THRU"
        words = number(depth)
        return f"{what}{chr(10) if '[' in its + words else ' '}{DEEP}{words}"

    its = number(2 * round_.radius)
    wide = f"{ACROSS}{across or its}"
    name = thread and (thread.name if inches else thread.name.replace("X", "×"))
    if thread is None:
        lines = [deep(wide, its, hole.depth)]
    elif thread.depth is None or hole.depth is not None and thread.depth >= hole.depth - 1e-3:
        lines = [deep(name, "", hole.depth)]
    else:
        lines = [deep(wide, its, hole.depth), deep(name, "", thread.depth)]
    lines[0] = times(len(round_.at), inches) + lines[0]
    if hole.bore:
        its = number(hole.bore[0])
        lines.append(deep(f"{BORE}{ACROSS}{its}", its, hole.bore[1]))
    if hole.sink:
        lines.append(f"{SINK}{ACROSS}{number(hole.sink[0])} {'X' if inches else '×'} "
                     f"{hole.sink[1]:.4g}{DEGREES}")
    lines[-1] += " FAR SIDE" if hole.far else ""
    if round_.even:
        lines.append(f"EQUALLY SPACED ON {ACROSS}{number(round_.ring)} B.C.")  # their bolt circle
    return "\n".join(lines)


def remark(what, numbers):
    """A drawing_sizes.Remark in words: 4X .125 X 45°, ↧.250."""
    size, inches = numbers.said(what.size), numbers.inches
    many = times(len(what.faces), inches)
    return f"{many}{size} {'X' if inches else '×'} 45{DEGREES}" if what.kind == drawing_sizes.CHAMFER else f"{many}{DEEP}{size}"


class HoleNotes:
    """The proxy of the words of a drawing's holes (App::FeaturePython): Note1, Note2… each of the hole Hole1, Hole2…"""

    def __init__(self, obj, page, views):
        obj.Proxy = self
        obj.addProperty("App::PropertyLinkGlobal", "Of", GROUP, "The part")
        obj.addProperty("App::PropertyStringList", "Views", GROUP, "The drawing's views")
        obj.addProperty("App::PropertyBool", "Inches", GROUP, "Sizes in inches")
        obj.addProperty("App::PropertyString", "Numbers", GROUP, "How they are written")
        obj.addProperty("App::PropertyLink", "Bends", GROUP, "A flat pattern's bend lines")
        obj.addProperty("App::PropertyLinkSubGlobal", "Every", GROUP, "Each hole of the part")
        obj.addProperty("App::PropertyStringList", "Needs", GROUP, "Which sizes the part needed when it was drawn")
        obj.addProperty("App::PropertyBool", "OutOfDate", GROUP, "The part needs others now")
        obj.addProperty("App::PropertyString", "Notice", GROUP, "What the sheet says then")
        obj.addProperty("App::PropertyLinkHidden", "Sign", GROUP, "Where it says so")
        obj.Of, obj.Views = page.DrawingOf[0], views
        numbers = _as_notes_have_them(page)
        obj.Inches, obj.Numbers = numbers.inches, numbers.kind
        obj.Bends = getattr(page, "Bends", None)
        obj.Notice = _notice(False)

    def execute(self, obj):
        from studio.services import drawing

        bends = getattr(obj, "Bends", None)
        shape = drawing.as_it_lies(obj.Of) if "Flat" in obj.Views else drawing.shape_of(obj.Of)
        found = drawing_sizes.wanted(shape, drawing.threads([obj.Of]), obj.Views,
                                     list(zip(bends.Starts, bends.Ends)) if bends is not None else ())
        rounds = [r for r in found.rounds if r.hole]
        n = 1
        while hasattr(obj, f"Note{n}"):
            _, (name,) = getattr(obj, f"Hole{n}")
            round_, _ = _round_of(shape, name, rounds)
            if round_ is not None:  # gone: so is its size's circle, and FreeCAD marks that one
                setattr(obj, f"Note{n}", said(round_, Numbers.of(obj)))
            n += 1
        self._remarks(obj, shape, found)
        if hasattr(obj, "Needs"):  # not on a drawing from before it
            holes = [_round_of(shape, name, rounds) for name in obj.Every[1]] if obj.Every else []
            obj.OutOfDate = _needs(found, holes) != obj.Needs
            obj.Notice = _notice(obj.OutOfDate)

    @staticmethod
    def _remarks(obj, shape, found):
        """What is said of chamfers and pockets, and where the arrows are, from the middles of their views."""
        there = found.remarks + [place.floor for place in found.places if place.floor]
        n = 1
        while hasattr(obj, f"Remark{n}"):
            try:
                face = shape.getElement(getattr(obj, f"Face{n}")[1][0])
            except Exception:  # noqa: BLE001 (no such face any more)
                face = None
            what = next((w for w in there if face is not None and any(face.isSame(f) for f in w.faces)), None)
            if what is not None:
                setattr(obj, f"Remark{n}", remark(what, Numbers.of(obj)))
                was = getattr(obj, f"AtX{n}"), getattr(obj, f"AtY{n}")
                spots = [_from_middle(shape, what.view, at) for at in what.at]
                if spots:
                    at = min(spots, key=lambda spot: math.dist(spot, was))
                    setattr(obj, f"AtX{n}", at[0])
                    setattr(obj, f"AtY{n}", at[1])
            n += 1

    def dumps(self):
        return None

    def loads(self, state):
        return None


def _from_middle(shape, view, at):
    """A spot of the shape from the middle of a view of it, mm of the part."""
    box = shape.BoundBox
    size = box.XLength, box.YLength, box.ZLength
    across, up, _ = drawing_sizes.AXES[view]
    return at[0] - size[across] / 2, at[1] - size[up] / 2


def _needs(found, holes):
    """Which sizes a part needs, in words to compare: how many places and radii of each kind there are (`found`, a
    drawing_sizes.Wanted), and which of its `holes` ([(Round, its middle)]) share a note, or a size across or up."""
    def alike(values, same):
        """Each value as the number of the first one it is the same as."""
        return " ".join(str(next(n for n, other in enumerate(values) if same(value, other))) for value in values)

    lines = [f"{view} {way}: {many}" for (view, way), many in found.rows().items()]
    lines += [f"{r.view} {'holes' if r.hole else f'{len(r.at)} {r.whole} {r.thread and r.thread.name}'}" for r in found.rounds]
    lines += [f"{view} from its middle" for view in found.middle]
    lines += [f"{view} out" for view, _ in found.out]
    there = [(n if round_ is None else round_.view, round_, at) for n, (round_, at) in enumerate(holes)]
    lines.append("notes " + alike(there, lambda a, b: a is b or a[1] is not None and a[1] is b[1]))
    for axis, way in enumerate("XY"):
        lines.append(f"{way} " + alike(there, lambda a, b, axis=axis: a is b or a[0] == b[0] and None not in (a[2], b[2])
                                       and abs(a[2][axis] - b[2][axis]) < drawing_sizes.SAME))
    lines += [f"{w.view} {len(w.faces)} {w.kind}" for w in found.remarks]
    gone = sum(round_ is None for round_, _ in holes)
    return sorted(lines) + ([f"{gone} gone"] if gone else [])


def _notice(changed):
    wide, high = SIGN
    words = (f'<text x="{wide / 2:g}" y="{high * 0.8:g}" text-anchor="middle" font-family="osifont" font-size="4.5" '
             f'fill="#c00000">{CHANGED}</text>') if changed else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" version="1.1" width="{wide:g}mm" height="{high:g}mm" '
            f'viewBox="0 0 {wide:g} {high:g}">{words}</svg>')


def _round_of(shape, name, rounds):
    """(the Round a face is of, where its own middle is), or (None, None)."""
    try:
        face = shape.getElement(name)
    except Exception:  # noqa: BLE001 (no such face any more)
        return None, None
    if face.Surface.TypeId != "Part::GeomCylinder":
        return None, None
    for round_ in rounds:
        for at, other in zip(round_.at, round_.faces):
            if face.isSame(other):
                return round_, at
    low, center = shape.BoundBox, face.Surface.Center
    for round_ in rounds:
        across, up, _ = drawing_sizes.AXES[round_.view]
        at = center[across] - (low.XMin, low.YMin, low.ZMin)[across], center[up] - (low.XMin, low.YMin, low.ZMin)[up]
        if abs(face.Surface.Radius - round_.radius) < NEAR:
            for its in round_.at:
                if math.dist(at, its) < NEAR:
                    return round_, its
    return None, None


def can_follow(page):
    """Whether its part's faces are followed through changes: one part of the design, its faces named by FreeCAD."""
    there = page.DrawingOf
    return len(there) == 1 and there[0].isDerivedFrom("Part::Feature") and there[0].Shape.ElementMapSize > 0


def tie(page, whole, wanted, sized, remarked=()):
    """The words of `sized` ([(a size on the page, the Round it says, which of its middles its arrow is at)]) put on them,
    from now on read from the part, those of `remarked` ([(a note on the page, its Remark)]) with where their arrows are,
    and that there are others than `wanted` said on the sheet: the object that does, or None."""
    if not can_follow(page):
        return None
    from studio.services import drawing

    obj = page.Document.addObject("App::FeaturePython", "HoleNotes")
    HoleNotes(obj, page, [name for name in drawing.views(page) if name != "Picture"])
    obj.Label = f"{page.Label}, holes"
    numbers = {}
    for n, face in enumerate(whole.Faces, 1):
        numbers.setdefault(face.hashCode(), []).append((face, n))

    def called(face):
        return next(f"Face{n}" for other, n in numbers[face.hashCode()] if other.isSame(face))

    holes = [(round_, at, called(face)) for round_ in wanted.rounds if round_.hole
             for at, face in zip(round_.at, round_.faces)]
    if holes:
        obj.Every = page.DrawingOf[0], [name for _, _, name in holes]
    obj.Needs = _needs(wanted, [(round_, at) for round_, at, _ in holes])
    for n, (size, round_, at) in enumerate(sized, 1):
        obj.addProperty("App::PropertyLinkSubGlobal", f"Hole{n}", GROUP, "One of the holes")
        obj.addProperty("App::PropertyString", f"Note{n}", GROUP, "What the drawing says of it")
        setattr(obj, f"Hole{n}", (page.DrawingOf[0], [called(round_.faces[round_.at.index(at)])]))
        words = said(round_, Numbers.of(obj))
        setattr(obj, f"Note{n}", words)
        size.Arbitrary, size.FormatSpec = True, words
        size.setExpression("FormatSpec", f"{obj.Name}.Note{n}")
    for n, (note, what) in enumerate(remarked, 1):
        obj.addProperty("App::PropertyLinkSubGlobal", f"Face{n}", GROUP, "A chamfer, or a pocket's floor")
        obj.addProperty("App::PropertyString", f"Remark{n}", GROUP, "What the drawing says of it")
        setattr(obj, f"Face{n}", (page.DrawingOf[0], [called(what.faces[0])]))
        setattr(obj, f"Remark{n}", note.Text)
        for letter in "XY":
            obj.addProperty("App::PropertyFloat", f"At{letter}{n}", GROUP, "Where its arrow is, from the view's middle")
            setattr(obj, f"At{letter}{n}", getattr(note, f"Origin{letter}").Value)
            note.setExpression(f"Origin{letter}", f"{obj.Name}.At{letter}{n} * 1mm")
        note.setExpression("Text", f"{obj.Name}.Remark{n}")
    _add_sign(page, obj)
    return obj


def _add_sign(page, notes):
    """The place above the sheet's frame where it says the part has changed: in its margin, off all that is drawn."""
    sheet = layout.SHEETS[page.SheetSize]
    sign = notes.Sign = page.Document.addObject("TechDraw::DrawViewSymbol", "Changed")
    sign.Label = f"{page.Label}, out of date"
    page.addView(sign)
    sign.ScaleType, sign.Scale = "Custom", 1.0
    sign.X, sign.Y = sheet.width / 2, sheet.height - layout.MARGIN / 2
    sign.Symbol = notes.Notice
    sign.setExpression("Symbol", f"{notes.Name}.Notice")
    shown = getattr(sign, "ViewObject", None)
    if shown is not None:
        shown.ClickThrough, shown.ShowInTree = True, False


def untie(page):
    """Takes what `tie` made out of the design."""
    notes, doc = page.Notes, page.Document
    if notes is None:
        return
    sign = getattr(notes, "Sign", None)
    if sign is not None:
        page.removeView(sign)
        doc.removeObject(sign.Name)
    doc.removeObject(notes.Name)
