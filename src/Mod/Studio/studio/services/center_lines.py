# SPDX-License-Identifier: LGPL-2.1-or-later
"""A drawing's center lines (PLAN 7.5, docs/adr/0045): a cross on the middle of what is round, the axis of it in the views
that see it from the side, the circle evenly spaced holes are on. Thin chain lines, a little past what they are of, as
ASME Y14.2 has them.

Each view has its own (TechDraw::DrawViewSymbolPython, `CenterLines`), drawn from the part again when it changes. TechDraw's
center lines hang on the numbers of a view's lines: after one more hole, they were across another.
"""

from studio.services import drawing_sizes

GROUP = "Drawing"
PAST = 3.0  # mm on paper: how far past what it is of a center line goes
WIDTH = 0.25  # its own
SHORT, GAP, LONG = 3.0, 1.0, 14.0  # a chain's dashes
OVER = 50  # how far up its view they are painted: over its faces, which are white, under its edges (TechDraw's ZVALUE.h)
PAD = 8.0  # the symbol is so much larger than its view, all round


class CenterLines:
    def __init__(self, obj, page, name, view):
        obj.Proxy = self
        obj.addProperty("App::PropertyLinkListGlobal", "Sources", GROUP, "The parts they are of")
        obj.addProperty("App::PropertyLink", "Of", GROUP, "The view they are on")
        obj.addProperty("App::PropertyString", "Seen", GROUP, "Which view that is")
        obj.Sources, obj.Of, obj.Seen = page.DrawingOf, view, name
        obj.ScaleType, obj.Scale = "Custom", 1.0

    def execute(self, obj):
        obj.Symbol = _svg(obj)

    def onDocumentRestored(self, obj):
        _lift(obj)  # saved before PLAN 7.6: under the faces once it was opened again

    def dumps(self):
        return None

    def loads(self, state):
        return None


def chain(half):
    """The dashes from a line's middle out to `half`: [(from, to)], the first one across the middle. A short one is
    whole."""
    if half <= 2 * PAST:
        return [(-half, half)]
    left = half - SHORT / 2 - GAP
    step = SHORT + 2 * GAP
    many = max(1, round((left + step) / (LONG + step)))
    long = (left - step * (many - 1)) / many
    out, dashes = SHORT / 2 + GAP, [(-SHORT / 2, SHORT / 2)]
    for n in range(many):
        dashes.append((out, out + long))
        if n < many - 1:
            dashes.append((out + long + GAP, out + long + GAP + SHORT))
        out += long + step
    return dashes + [(-b, -a) for a, b in dashes[1:]]


def _svg(obj):
    from studio.services import drawing

    flat, scale = obj.Seen == "Flat", obj.Of.Scale
    shape = drawing.as_it_lies(obj.Sources[0]) if flat else drawing.whole(obj.Sources)
    found = drawing_sizes.wanted(shape, views=("Flat",) if flat else drawing.VIEWS)
    across, up, _ = drawing_sizes.AXES[obj.Seen]
    size = [drawing.box_of(shape)[n] for n in (across, up)]
    w, h = (side * scale + 2 * PAD for side in size)

    def paper(at):
        return w / 2 + (at[0] - size[0] / 2) * scale, h / 2 - (at[1] - size[1] / 2) * scale

    lines = []
    for at, radius in found.marks.get(obj.Seen, {}).items():
        lines += [(paper(at), way, radius * scale + PAST) for way in "XY"]
    for (way, at), (low, high) in found.axes.get(obj.Seen, {}).items():
        middle = (low + high) / 2
        lines.append((paper((middle, at) if way == "X" else (at, middle)), way, (high - low) / 2 * scale + PAST))
    drawn = []
    for (x, y), way, half in lines:
        dashes = " ".join(f"M {x + a:.3f} {y:.3f} L {x + b:.3f} {y:.3f}" if way == "X" else
                          f"M {x:.3f} {y + a:.3f} L {x:.3f} {y + b:.3f}" for a, b in chain(half))
        drawn.append(f'<path d="{dashes}"/>')
    for round_ in found.rounds:
        if round_.even and round_.view == obj.Seen:
            x, y = paper(found.middle[obj.Seen])
            drawn.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{round_.ring / 2 * scale:.3f}" '
                         f'stroke-dasharray="{LONG:g} {GAP:g} {SHORT:g} {GAP:g}"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" version="1.1" width="{w:.3f}mm" height="{h:.3f}mm" '
            f'viewBox="0 0 {w:.3f} {h:.3f}"><g fill="none" stroke="#000000" stroke-width="{WIDTH:g}">'
            f'{"".join(drawn)}</g></svg>')


def _lift(obj):
    shown = getattr(obj, "ViewObject", None)
    if shown is not None and shown.StackOrder != OVER:
        shown.StackOrder = OVER


def add(page, views):
    """Each of `views` ({name: view}) its center lines: the objects that draw them."""
    made = []
    for name, view in views.items():
        obj = page.Document.addObject("TechDraw::DrawViewSymbolPython", "CenterLines")
        CenterLines(obj, page, name, view)
        obj.Label = f"{page.Label}, center lines"
        page.addView(obj)
        obj.Owner = view  # moved with it
        obj.X, obj.Y = 0, 0
        shown = getattr(obj, "ViewObject", None)
        if shown is not None:
            shown.ClickThrough, shown.ShowInTree = True, False
        _lift(obj)
        made.append(obj)
    return made
