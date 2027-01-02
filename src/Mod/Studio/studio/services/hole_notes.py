# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a drawing says of a hole, all in one note (PLAN 7.5, docs/adr/0045): how many, how wide, how deep or THRU, its
thread, its counterbore or countersink, with ASME Y14.5's symbols.

    2X ⌀.266 THRU
    ⌴⌀.438 ↧.250

A depth that stayed as it was when the part changed would be made wrong, so the words are read from the part again each
time it changes, by an object of the design (`HoleNotes`) the drawing's sizes take them from. It knows each hole by its
face, which FreeCAD follows through changes of the part.
"""

import math

import FreeCAD

from studio.services import drawing_sizes

GROUP = "Drawing"
INCH = 25.4
ACROSS, DEEP, BORE, SINK, DEGREES = "⌀", "↧", "⌴", "⌵", "°"
NEAR = 0.01  # mm: a face's middle is this near to the hole it is of


def number(value, inches):
    """A size in words. Inches: no zero before the point, three decimals, as many as its tolerance has (ASME Y14.5); an
    exact half goes to the even digit, as TechDraw's %n has it: .062, .188. Millimeters: the zero, and none at the end."""
    if inches:
        text = f"{round(value / INCH, 7):.3f}"
        return text[1:] if text.startswith("0.") else text
    return f"{value:.2f}".rstrip("0").rstrip(".")


def times(many, inches):
    """"3X " before what there are three of."""
    return f"{many}{'X' if inches else '×'} " if many > 1 else ""


def said(round_, inches, across=None):
    """The note of a drawing_sizes.Round that is a hole; `across`: what stands for its diameter's number."""
    hole, thread = round_.hole, round_.thread
    wide = f"{ACROSS}{across or number(2 * round_.radius, inches)}"
    deep = "THRU" if hole.depth is None else f"{DEEP}{number(hole.depth, inches)}"
    name = thread and (thread.name if inches else thread.name.replace("X", "×"))
    if thread is None:
        lines = [f"{wide} {deep}"]
    elif thread.depth is None or hole.depth is not None and thread.depth >= hole.depth - 1e-3:
        lines = [f"{name} {deep}"]
    else:
        lines = [f"{wide} {deep}", f"{name} {DEEP}{number(thread.depth, inches)}"]
    lines[0] = times(len(round_.at), inches) + lines[0]
    if hole.bore:
        lines.append(f"{BORE}{ACROSS}{number(hole.bore[0], inches)} {DEEP}{number(hole.bore[1], inches)}")
    if hole.sink:
        lines.append(f"{SINK}{ACROSS}{number(hole.sink[0], inches)} {'X' if inches else '×'} "
                     f"{hole.sink[1]:.4g}{DEGREES}")
    lines[-1] += " FAR SIDE" if hole.far else ""
    if round_.even:
        lines.append(f"EQUALLY SPACED ON {ACROSS}{number(round_.ring, inches)} B.C.")  # their bolt circle
    return "\n".join(lines)


class HoleNotes:
    """The proxy of the words of a drawing's holes (App::FeaturePython): Note1, Note2… each of the hole Hole1, Hole2…"""

    def __init__(self, obj, page, views):
        obj.Proxy = self
        obj.addProperty("App::PropertyLinkGlobal", "Of", GROUP, "The part")
        obj.addProperty("App::PropertyStringList", "Views", GROUP, "The drawing's views")
        obj.addProperty("App::PropertyBool", "Inches", GROUP, "Sizes in inches")
        obj.Of, obj.Views, obj.Inches = page.DrawingOf[0], views, page.Inches

    def execute(self, obj):
        from studio.services import drawing

        shape = drawing.shape_of(obj.Of)
        rounds = [r for r in drawing_sizes.wanted(shape, drawing.threads([obj.Of]), obj.Views).rounds if r.hole]
        n = 1
        while hasattr(obj, f"Note{n}"):
            _, (name,) = getattr(obj, f"Hole{n}")
            round_ = _round_of(shape, name, rounds)
            if round_ is not None:  # gone: so is its size's circle, and FreeCAD marks that one
                setattr(obj, f"Note{n}", said(round_, obj.Inches))
            n += 1

    def dumps(self):
        return None

    def loads(self, state):
        return None


def _round_of(shape, name, rounds):
    try:
        face = shape.getElement(name)
    except Exception:  # noqa: BLE001 (no such face any more)
        return None
    if face.Surface.TypeId != "Part::GeomCylinder":
        return None
    for round_ in rounds:
        if any(face.isSame(other) for other in round_.faces):
            return round_
    low, center = shape.BoundBox, face.Surface.Center
    for round_ in rounds:
        across, up, _ = drawing_sizes.AXES[round_.view]
        at = center[across] - (low.XMin, low.YMin, low.ZMin)[across], center[up] - (low.XMin, low.YMin, low.ZMin)[up]
        if abs(face.Surface.Radius - round_.radius) < NEAR and any(math.dist(at, a) < NEAR for a in round_.at):
            return round_
    return None


def can_follow(page):
    """Whether its part's faces are followed through changes: one part of the design, its faces named by FreeCAD."""
    there = page.DrawingOf
    return len(there) == 1 and there[0].isDerivedFrom("Part::Feature") and there[0].Shape.ElementMapSize > 0


def tie(page, whole, sized):
    """The words of `sized` ([(a size on the page, the Round it says)]) put on them, from now on read from the part:
    the object that reads them, or None."""
    if not sized or not can_follow(page):
        return None
    from studio.services import drawing

    obj = page.Document.addObject("App::FeaturePython", "HoleNotes")
    HoleNotes(obj, page, [name for name in drawing.views(page) if name != "Picture"])
    obj.Label = f"{page.Label}, holes"
    for n, (size, round_) in enumerate(sized, 1):
        obj.addProperty("App::PropertyLinkSubGlobal", f"Hole{n}", GROUP, "One of the holes")
        obj.addProperty("App::PropertyString", f"Note{n}", GROUP, "What the drawing says of it")
        face = next(i for i, f in enumerate(whole.Faces, 1) if f.isSame(round_.faces[0]))
        setattr(obj, f"Hole{n}", (page.DrawingOf[0], [f"Face{face}"]))
        setattr(obj, f"Note{n}", said(round_, page.Inches))
        size.Arbitrary, size.FormatSpec = True, said(round_, page.Inches)
        size.setExpression("FormatSpec", f"{obj.Name}.Note{n}")
    return obj
