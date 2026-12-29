# SPDX-License-Identifier: LGPL-2.1-or-later
"""A flat pattern as a DXF for a laser, plasma or waterjet shop (PLAN 6, docs/adr/0044).

The oldest DXF everything reads (R12): lines, arcs and circles stay what they are, other curves become polylines within
0.01 mm. What is cut is on the layer CUT; the lines to bend on are on BEND_UP and BEND_DOWN, so the shop can turn them
off or etch them. R12 has no place for its unit, so a file is in inches or millimeters as asked, and says which in a
comment.
"""

import math

import FreeCAD

V = FreeCAD.Vector
INCH = 25.4
FINE = 0.01  # mm
LAYERS = {"CUT": 7, "BEND_UP": 5, "BEND_DOWN": 1}  # DXF colors: white, blue, red


def _pairs(*items):
    return "".join(f"{code}\n{value:.6f}\n" if isinstance(value, float) else f"{code}\n{value}\n"
                   for code, value in items)


def _line(layer, a, b):
    return _pairs((0, "LINE"), (8, layer), (10, a.x), (20, a.y), (30, 0.0), (11, b.x), (21, b.y), (31, 0.0))


def _round(layer, edge, scale):
    center, radius = edge.Curve.Center * scale, edge.Curve.Radius * scale
    where = ((8, layer), (10, center.x), (20, center.y), (30, 0.0), (40, radius))
    if edge.isClosed():
        return _pairs((0, "CIRCLE"), *where)
    first, last = edge.ParameterRange
    a, middle, b = (edge.valueAt(p) * scale for p in (first, (first + last) / 2, last))
    if (middle - a).cross(b - middle).z < 0:  # a DXF arc goes counterclockwise
        a, b = b, a
    turns = [math.degrees(math.atan2(p.y - center.y, p.x - center.x)) % 360 for p in (a, b)]
    return _pairs((0, "ARC"), *where, (50, turns[0]), (51, turns[1]))


def _curve(layer, edge, scale):
    points = [p * scale for p in edge.discretize(Deflection=FINE)]
    closed = (points[0] - points[-1]).Length < 1e-6
    text = _pairs((0, "POLYLINE"), (8, layer), (66, 1), (10, 0.0), (20, 0.0), (30, 0.0), (70, int(closed)))
    for p in points[:-1] if closed else points:
        text += _pairs((0, "VERTEX"), (8, layer), (10, p.x), (20, p.y), (30, 0.0))
    return text + _pairs((0, "SEQEND"), (8, layer))


def text(flat, inches=False):
    """The DXF of `flat` (studio.services.unfold.Flat)."""
    if flat.overlaps:
        raise ValueError("Laid flat it overlaps itself, so it can't be cut from one sheet.")
    scale = 1 / INCH if inches else 1.0
    drawn = _pairs((999, f"Flat pattern, {'inches' if inches else 'millimeters'}"), (0, "SECTION"), (2, "HEADER"),
                   (9, "$ACADVER"), (1, "AC1009"), (0, "ENDSEC"), (0, "SECTION"), (2, "TABLES"), (0, "TABLE"),
                   (2, "LAYER"), (70, len(LAYERS)))
    for name, color in LAYERS.items():
        drawn += _pairs((0, "LAYER"), (2, name), (70, 0), (62, color), (6, "CONTINUOUS"))
    drawn += _pairs((0, "ENDTAB"), (0, "ENDSEC"), (0, "SECTION"), (2, "ENTITIES"))
    for edge in flat.face.Edges:
        kind = edge.Curve.TypeId
        if kind == "Part::GeomLine":
            a, b = (edge.valueAt(p) * scale for p in edge.ParameterRange)
            drawn += _line("CUT", a, b)
        elif kind == "Part::GeomCircle":
            drawn += _round("CUT", edge, scale)
        else:
            drawn += _curve("CUT", edge, scale)
    for bend in flat.bends:
        drawn += _line("BEND_UP" if bend.up else "BEND_DOWN", bend.start * scale, bend.end * scale)
    return drawn + _pairs((0, "ENDSEC"), (0, "EOF"))


def save(flat, path, inches=False):
    """Writes `flat` to `path`."""
    drawn = text(flat, inches)
    with open(path, "w", encoding="ascii", newline="\r\n") as file:
        file.write(drawn)
