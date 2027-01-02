# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sheet metal part's flat pattern on a drawing of its own (PLAN 7.4, docs/adr/0045).

What a shop cuts and bends from: the flat with its sizes, a dashed line where each bend goes, how far that is from the
corner, which way it bends, how far and how round, and a picture of the part folded. All of it follows the part:

- the bend lines are edges (`BendLines`) just inside the metal, so TechDraw draws them dashed, as lines out of sight,
  and sizes can be taken to their ends;
- the words are a TechDraw symbol (`BendLabels`) that writes itself again whenever the part changes.

The page is one of studio.services.drawing's: its sizes, sheets and Lay Out Again are the same.
"""

import math
from dataclasses import dataclass

import FreeCAD
import Part

from studio.services import drawing, flat_pattern, hole_notes, metals
from studio.services import drawing_layout as layout
from studio.services.drawing_numbers import USUAL, Numbers

V = FreeCAD.Vector
GROUP = "Drawing"
HIGH, WIDE = 3.5, 1.8  # mm on paper: the words' height, and how wide a letter is
OFF = 1.0  # from a bend's line to its words
PAD = 14.0  # the symbol is so much larger than the flat, all round


class BendLines:
    """The proxy of a flat pattern's bend lines (Part::FeaturePython), and what is said of each."""

    def __init__(self, obj, flat):
        obj.Proxy = self
        obj.addProperty("App::PropertyLink", "Flat", GROUP, "The flat pattern")
        for kind, name, doc in (("VectorList", "Starts", "Where each line starts on the flat"),
                                ("VectorList", "Ends", "Where it ends"),
                                ("FloatList", "Angles", "How far each bends, in degrees"),
                                ("FloatList", "Radii", "Each one's inside radius"),
                                ("IntegerList", "Ups", "1: it bends up, toward you"),
                                ("Length", "Thickness", "The metal's")):
            obj.addProperty(f"App::Property{kind}", name, GROUP, doc)
            obj.setEditorMode(name, 1)
        obj.Flat = flat

    def execute(self, obj):
        flat = flat_pattern.sheet(obj.Flat.Source, obj.Flat.KFactor).flat()
        inside = V(0, 0, -flat.thickness / 2)
        obj.Starts, obj.Ends = [b.start for b in flat.bends], [b.end for b in flat.bends]
        obj.Angles, obj.Radii = [b.angle for b in flat.bends], [b.radius for b in flat.bends]
        obj.Ups, obj.Thickness = [int(b.up) for b in flat.bends], flat.thickness
        obj.Shape = Part.makeCompound([Part.makeLine(b.start + inside, b.end + inside) for b in flat.bends])
        obj.Placement = obj.Flat.Placement

    def dumps(self):
        return None

    def loads(self, state):
        return None


class BendLabels:
    """The proxy of the words on a flat pattern's drawing (TechDraw::DrawViewSymbolPython)."""

    def __init__(self, obj, page):
        obj.Proxy = self
        obj.addProperty("App::PropertyLink", "Bends", GROUP, "The bend lines they are on")
        obj.addProperty("App::PropertyLink", "Of", GROUP, "The view they are on")
        obj.addProperty("App::PropertyBool", "Inches", GROUP, "Radii in inches")
        obj.addProperty("App::PropertyString", "Numbers", GROUP, "How they are written")
        obj.addProperty("App::PropertyBool", "NoteBelow", GROUP, "What is said of the sheet is under the view")
        obj.Bends, obj.Of, obj.Inches, obj.Numbers = page.Bends, page.FlatView, page.Inches, page.Numbers
        obj.ScaleType, obj.Scale = "Custom", 1.0

    def execute(self, obj):
        obj.Symbol = _svg(obj)

    def dumps(self):
        return None

    def loads(self, state):
        return None


@dataclass
class Spot:
    """Words on paper: their middle from the view's middle, how they are turned (degrees), and the box they fill."""

    said: str
    x: float
    y: float
    turn: float
    box: tuple  # (x, y, width, height)


def spots(page):
    """Where each bend's words are, on paper from the view's middle."""
    return _spots(page.Labels)


def _spots(labels):
    """Along each bend's line, beside its middle; moved along it or to its other side off other words, and so the lines
    from the holes out to their sizes, which run across it, miss its number."""
    bends, scale = labels.Bends, labels.Of.Scale
    size = _flat_size(bends)
    holes = [V((at.x - size[0] / 2) * scale, (at.y - size[1] / 2) * scale, 0) for at in _holes(bends)]
    found = []
    for start, end, angle, radius, up in zip(bends.Starts, bends.Ends, bends.Angles, bends.Radii, bends.Ups):
        said = f"{'UP' if up else 'DOWN'} {angle:.4g}° R{Numbers.of(labels).said(radius)}"
        a, b = (V((p.x - size[0] / 2) * scale, (p.y - size[1] / 2) * scale, 0) for p in (start, end))
        along = (b - a).normalize()
        if along.x < -1e-6 or abs(along.x) <= 1e-6 and along.y < 0:
            along = along * -1  # read from below, or from the right
        across = V(-along.y, along.x, 0)
        wide = WIDE * len(said)
        box = abs(along.x) * wide + abs(along.y) * HIGH, abs(along.y) * wide + abs(along.x) * HIGH
        free = max(0.0, (b - a).Length - wide) / 2
        best = None
        number = wide * (said.index("R") / len(said) - 0.5)  # where it starts, from the words' middle
        crossed = [(hole - (a + b) * 0.5).dot(along) for hole in holes] if min(abs(along.x), abs(along.y)) < 1e-6 else []
        steps = max(1, int(free))
        for part in sorted((n / steps for n in range(-steps, steps + 1)), key=abs):
            through = sum(number - 0.3 < line - free * part < wide / 2 + 0.3 for line in crossed)
            for side in (1, -1):
                at = (a + b) * 0.5 + along * (free * part) + across * (side * (HIGH / 2 + OFF))
                spot = Spot(said, at.x, at.y, math.degrees(math.atan2(along.y, along.x)), (at.x, at.y, *box))
                over = sum(_over(spot.box, other.box) for other in found) + through * 0.1
                if best is None or over < best[0]:
                    best = over, spot
        found.append(best[1])
    return found


def note_box(page):
    """The box of what is said of the sheet, (x, y, width, height) from the view's middle."""
    labels = page.Labels
    _, wide = (side * labels.Of.Scale for side in _flat_size(labels.Bends))
    return 0.0, (wide / 2 + layout.NOTE / 2) * (-1 if labels.NoteBelow else 1), 62.0, HIGH + 1


def _over(one, other):
    """How much of two boxes is the same."""
    return math.prod(max(0.0, (one[n + 2] + other[n + 2]) / 2 - abs(one[n] - other[n])) for n in (0, 1))


def _flat_size(bends):
    return drawing.box_of(drawing.as_it_lies(bends.Flat))[:2]


def _holes(bends):
    return [e.Curve.Center for e in drawing.as_it_lies(bends.Flat).Edges if e.isClosed() and e.Curve.TypeId == "Part::GeomCircle"]


def _svg(labels):
    scale = labels.Of.Scale
    long, wide = (side * scale for side in _flat_size(labels.Bends))
    w, h = long + 2 * PAD, wide + 2 * PAD
    note = f"{Numbers.of(labels).said(labels.Bends.Thickness.Value)} THICK, RADII ARE INSIDE"
    words = [(s.said, s.x, s.y, s.turn) for s in _spots(labels)]
    words.append((note, 0.0, (wide / 2 + layout.NOTE / 2) * (-1 if labels.NoteBelow else 1), 0.0))
    drawn = "".join(
        f'<text transform="translate({w / 2 + x:.3f} {h / 2 - y:.3f}) rotate({-turn:.3f}) '
        f'translate(0 {HIGH * 0.36:.3f})"'
        f' text-anchor="middle" font-family="osifont" font-size="{HIGH * 1.35:.3f}" fill="#000000">{said}</text>'
        for said, x, y, turn in words)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" version="1.1" width="{w:.3f}mm" height="{h:.3f}mm" '
            f'viewBox="0 0 {w:.3f} {h:.3f}">{drawn}</svg>')


# -- the page --------------------------------------------------------------------------------------------------


def _part(source):
    """(the folded part, its flat pattern if it is kept in the design) of either."""
    if flat_pattern.is_flat_pattern(source):
        return source.Source, source
    kept = [o for o in source.Document.Objects if flat_pattern.is_flat_pattern(o) and o.Source == source]
    return source, kept[0] if kept else None


def can(source):
    """Whether `source` is sheet metal with a bend in it, or a flat pattern."""
    part, _ = _part(source)
    try:
        return part is not None and bool(flat_pattern.sheet(part).flat().bends)
    except (ValueError, AttributeError, Part.OCCError):
        return False


def make(source, sheet="Letter", inches=True, sizes="Thorough", words=None, numbers=USUAL):
    """A drawing of `source`'s flat pattern (a part, or its flat pattern) on `sheet`: its TechDraw page."""
    part, flat = _part(source)
    flat_pattern.sheet(part, metals.k_for(part)).flat()  # says what is wrong before anything is made
    doc = part.Document
    made = []
    if flat is None:
        flat = flat_pattern.make(part, metals.k_for(part))
        flat.Visibility = False
        made.append(flat)
    bends = doc.addObject("Part::FeaturePython", "BendLines")
    BendLines(bends, flat)
    bends.Label, bends.Visibility = f"{part.Label}, bend lines", False
    doc.recompute([flat, bends])
    page = drawing.blank(doc, [flat], sheet, f"{part.Label} flat pattern", inches, numbers)
    page.addProperty("App::PropertyLinkHidden", "FlatView", GROUP, "Its view of the flat pattern")
    page.addProperty("App::PropertyLinkHidden", "Bends", GROUP, "Its bend lines")
    page.addProperty("App::PropertyLinkHidden", "Labels", GROUP, "What it says of each bend")
    page.addProperty("App::PropertyLinkListHidden", "MadeWith", GROUP, "What was made for it, and goes with it")
    view = doc.addObject("TechDraw::DrawViewPart", "Flat")
    page.addView(view)
    view.Source = [flat, bends]
    view.ScaleType = "Custom"
    view.HardHidden, view.SmoothVisible = True, False
    page.FlatView, page.Bends = view, bends
    labels = doc.addObject("TechDraw::DrawViewSymbolPython", "BendLabels")
    BendLabels(labels, page)
    page.addView(labels)
    labels.Owner = view  # moved with it
    page.Labels = labels
    page.MadeWith = [labels, bends, *made]
    drawing.add_picture(page, [part])
    drawing.add_center_lines(page)
    shown = getattr(labels, "ViewObject", None)
    if shown is not None:
        shown.ClickThrough = True  # the view under them can be picked and sized
    drawing.fill_in(page, f"{part.Label}, flat pattern", [part], words)
    drawing.set_sizes(page, sizes)
    return page


def fit(page, size, rooms):
    """Its views laid out with so much room for sizes: the layout."""
    flat, view, picture, labels = page.DrawingOf[0], page.FlatView, page.Picture, page.Labels
    folded = drawing.box_of(drawing.shape_of(flat.Source))
    placed = layout.arrange_flat(size, folded, layout.SHEETS[page.SheetSize], rooms, page.Inches)
    turn = flat.Placement.Rotation  # seen from its own top, however it is turned in the design
    view.Direction, view.XDirection = turn.multVec(V(0, 0, 1)), turn.multVec(V(1, 0, 0))
    page.Scale = placed.scale
    for name, there in (("Flat", view), ("Picture", picture)):
        spot = placed.views[name]
        there.Scale, there.X, there.Y = spot.scale, spot.x, spot.y
    labels.X, labels.Y = 0, 0  # from its owner's middle
    labels.NoteBelow = not placed.third_angle
    page.Document.recompute([labels])
    return placed
