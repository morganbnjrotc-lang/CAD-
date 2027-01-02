# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a drawing's views go on the sheet, and at what scale (PLAN 7.1, docs/adr/0045). Plain arithmetic: no FreeCAD.

Three views in line with each other and a picture of the part in the corner they leave free. The views take the largest
standard scale at which everything fits, with room left of each and under it for its sizes; what is left over is shared
out between them. Third angle (US sheets): the top view above the front, the right side to its right. First angle (A
sheets) is the same turned about: below, and to the left, with the sizes' room on the other sides.
"""

import math
from dataclasses import dataclass, field

MARGIN = 8.0  # mm from the paper's edge to the border
TITLE = 30.0  # the title block's height, along the bottom
GAP = 8.0  # between views
ROOM = 14.0  # for a view's sizes: one row of them
ROW = 7.0  # each row more: TechDraw puts size lines in steps of 7
LEVEL_ROOM, LEVEL_ROW = 19.0, 10.5  # the same beside a view, where numbers read level stand in their lines: a number's width
SHARE = 0.45  # of the sheet, at most, for rows of sizes
PICTURE = 45.0, 38.0  # the least the picture gets
HIGH, LINE = 6.0, 7.5  # a size's number with a little air, and each line more of a note
ARROW = 4.0  # an arrow in its line, and what its tail takes past the end of one too short for its number
NOTE = 9.0  # over a flat pattern, for what is said of it


@dataclass(frozen=True)
class Sheet:
    name: str
    said: str
    width: float
    height: float
    third_angle: bool
    size: str  # its letter in the title block

    @property
    def area(self):
        """(x0, y0, x1, y1) inside the border, over the title block, from the paper's bottom left."""
        inside = MARGIN + 2.0
        return inside, MARGIN + TITLE + 2.0, self.width - inside, self.height - inside

    @property
    def file(self):
        return f"{self.name}.svg"


SHEETS = {sheet.name: sheet for sheet in (
    Sheet("Letter", "Letter (11 × 8.5 in)", 279.4, 215.9, True, "A"),
    Sheet("Tabloid", "Tabloid (17 × 11 in)", 431.8, 279.4, True, "B"),
    Sheet("ANSI_C", "C (22 × 17 in)", 558.8, 431.8, True, "C"),
    Sheet("ANSI_D", "D (34 × 22 in)", 863.6, 558.8, True, "D"),
    Sheet("A4", "A4 (297 × 210 mm)", 297.0, 210.0, False, "A4"),
    Sheet("A3", "A3 (420 × 297 mm)", 420.0, 297.0, False, "A3"),
    Sheet("A2", "A2 (594 × 420 mm)", 594.0, 420.0, False, "A2"),
    Sheet("A1", "A1 (841 × 594 mm)", 841.0, 594.0, False, "A1"),
)}

_INCH = (1 / 192, 1 / 128, 1 / 96, 1 / 64, 1 / 48, 1 / 32, 1 / 24, 1 / 20, 1 / 16, 1 / 12, 1 / 10, 1 / 8, 1 / 6, 1 / 4,
         1 / 3, 1 / 2, 1.0, 2.0, 3.0, 4.0, 6.0, 8.0, 10.0, 20.0)
_METRIC = (1 / 1000, 1 / 500, 1 / 200, 1 / 100, 1 / 50, 1 / 20, 1 / 10, 1 / 5, 1 / 2, 1.0, 2.0, 5.0, 10.0, 20.0, 50.0)


def scales(inches=True):
    """The standard scales, smallest first (ASME Y14.1's and ISO 5455's)."""
    return _INCH if inches else _METRIC


def said(scale):
    """"1:2", "2:1"."""
    return f"{round(scale)}:1" if scale >= 1 else f"1:{round(1 / scale)}"


# where rows of sizes go: ("Front", "X") is under the front, ("Front", "Y") beside it
SIDES = tuple((view, way) for view in ("Front", "Top", "Right", "Flat") for way in ("X", "Y"))


@dataclass(frozen=True)
class Rooms:
    """Room for sizes, in mm: left of the front and the top, under the front and the right side, between the front and
    the top, left of the right side."""

    left: float = 0.0
    under: float = 0.0
    between: float = 0.0
    beside: float = 0.0


ONE_ROW = Rooms(ROOM, ROOM, ROOM, ROOM)


def row(way, level=False):
    """How far apart the rows of sizes across ("X") or up ("Y") a view are; `level`: every number is read from the
    bottom of the sheet."""
    return LEVEL_ROW if level and way == "Y" else ROW


def rooms(rows, level=False):
    """Room for so many rows on each of SIDES ({side: how many}), one row at least."""
    def deep(*sides):
        way = sides[0][1]
        first = LEVEL_ROOM if level and way == "Y" else ROOM
        return first + row(way, level) * (max(1, *(rows.get(side, 0) for side in sides)) - 1)
    return Rooms(deep(("Front", "Y"), ("Top", "Y"), ("Flat", "Y")), deep(("Front", "X"), ("Right", "X"), ("Flat", "X")),
                 deep(("Top", "X"),), deep(("Right", "Y"),))


def trimmed(rows, sheet, level=False):
    """`rows`, the longest side's fewer until they take no more than SHARE of the sheet."""
    rows = dict(rows)
    x0, y0, x1, y1 = sheet.area
    while True:
        room = rooms(rows, level)
        if room.left + room.beside > SHARE * (x1 - x0):
            way = "Y"
        elif room.under + room.between > SHARE * (y1 - y0):
            way = "X"
        else:
            return rows
        longest = max((side for side in rows if side[1] == way), key=rows.get)
        if rows[longest] <= 1:
            return rows
        rows[longest] -= 1


@dataclass(frozen=True)
class Line:
    """A size's line beside a view: from `low` to `high` along it, `out` from the view's middle, its number `wide`."""

    low: float
    high: float
    out: float
    wide: float


def _along(line, way, level):
    """How much of its line a number takes."""
    return line.wide if way == "X" or not level else HIGH


def need(line, way, level):
    """The shortest line that holds its number: in it, between the arrows, or (not `level`) along over it."""
    return _along(line, way, level) + (2 * ARROW if level else 0)


def number_box(line, at, way, level):
    """(x, y, width, height) of its number, `at` along it."""
    along = _along(line, way, level)
    across = line.wide + HIGH - along
    return (at, line.out, along, across) if way == "X" else (line.out, at, across, along)


def _overlap(one, other):
    return abs(one[0] - other[0]) < (one[2] + other[2]) / 2 and abs(one[1] - other[1]) < (one[3] + other[3]) / 2


def numbers(lines, way, level, taken=()):
    """Where along each of `lines`, nearest row first, its number goes: the middle, moved off the other numbers, off
    `taken` (boxes as number_box gives them) and off the lines that run out past it to the farther rows; past its arrows
    where there is no room in it."""
    spots, taken = [], list(taken)
    for line in lines:
        half = _along(line, way, level) / 2
        past = [end for other in lines if abs(other.out) > abs(line.out) for end in (other.low, other.high)]
        free = (line.high - line.low - need(line, way, level)) / 2
        middle = (line.low + line.high) / 2
        ways = [(abs(n) * 0.1, middle + n) for n in range(-int(free), int(free) + 1)] if free >= 0 else []
        for n in range(12):  # past the start first across a view, past the end up it
            off = half + ARROW + 1.5 + n
            ways += [(50 + n + (way == "Y"), line.low - off), (50 + n + (way == "X"), line.high + off)]

        def cost(choice):
            box = number_box(line, choice[1], way, level)
            return (choice[0] + 1000 * sum(_overlap(box, other) for other in taken)
                    + 1000 * sum(abs(end - choice[1]) < half + 0.5 for end in past))

        spots.append(min(ways, key=cost)[1])
        taken.append(number_box(line, spots[-1], way, level))
    return spots


def clear_spot(at, reach, size, points, boxes, area):
    """Where the middle of a label `size` (width, height) goes for a circle at `at` that reaches out `reach`: near it, up
    and to the right first, off the drawn lines (`points` along them) and the other labels (`boxes`: middle, width,
    height), inside `area`. The one least in the way where there is none."""
    wide, high = size
    best = None
    ways = ((1, 1), (-1, 1), (1, -1), (-1, -1), (1, 0), (-1, 0), (0, 1), (0, -1))
    for far in (5.0, 9.0, 14.0, 21.0, 30.0, 42.0, 56.0):
        for order, (h, v) in enumerate(ways):
            slant = math.sqrt(0.5) if h and v else 1.0
            x = at[0] + h * ((reach + far) * slant + wide / 2)
            y = at[1] + v * ((reach + far) * slant + high / 2)
            cost = far / 10 + order / 100 + (0 if h else 15)  # over or under it, the leader runs through the words
            if x - wide / 2 < area[0] or x + wide / 2 > area[2] or y - high / 2 < area[1] or y + high / 2 > area[3]:
                cost += 1000
            cost += 100 * sum(abs(x - a) < (wide + w) / 2 and abs(y - b) < (high + t) / 2 for a, b, w, t in boxes)
            cost += 2 * sum(abs(x - a) < wide / 2 + 0.5 and abs(y - b) < high / 2 + 0.5 for a, b in points)
            if best is None or cost < best[0]:
                best = cost, x, y
    return best[1:]


@dataclass
class View:
    """A view on the sheet: its middle, its size there, its scale."""

    x: float
    y: float
    width: float
    height: float
    scale: float


@dataclass
class Placed:
    scale: float
    third_angle: bool
    views: dict = field(default_factory=dict)  # "Front", "Top", "Right", "Picture"


def picture_size(size):
    """How wide and high the part is seen from its front top right corner, at full size: all of its box."""
    long, deep, high = size
    return (long + deep) / math.sqrt(2), high * math.sqrt(2 / 3) + (long + deep) / math.sqrt(6)


def _room(sizes):
    return sizes if isinstance(sizes, Rooms) else ONE_ROW if sizes else Rooms()


def _spare(size, sheet, scale, right, sizes):
    """(width, height) left over, the right column's width; less than 0 where it doesn't fit."""
    x0, y0, x1, y1 = sheet.area
    long, deep, high = (side * scale for side in size)
    room = _room(sizes)
    column = max(deep + room.beside if right else 0.0, PICTURE[0])
    wide = (x1 - x0) - (room.left + long + GAP + column)
    tall = (y1 - y0) - (room.under + high + GAP + room.between + deep)
    if right:  # the picture is over the right view
        tall = min(tall, (y1 - y0) - (room.under + high + GAP + PICTURE[1]))
    return wide, tall, column


def fits(size, sheet, scale, right=True, sizes=True):
    return min(_spare(size, sheet, scale, right, sizes)[:2]) >= 0


def _largest(fit, standard):
    """The largest standard scale that fits; past the smallest of them, 1 to a whole number."""
    for scale in reversed(standard):
        if fit(scale):
            return scale
    low = round(1 / standard[0])
    while not fit(1 / low):
        low = math.ceil(low * 1.25)
    return 1 / low


def arrange(size, sheet, right=True, sizes=True, inches=True, third_angle=None):
    """The views of a part `size` (long, deep, high) on `sheet`: Placed. `right`: with a right side view; `sizes`: with
    room for them, one row or as deep as Rooms says."""
    third = sheet.third_angle if third_angle is None else third_angle
    scale = _largest(lambda s: fits(size, sheet, s, right, sizes), scales(inches))
    x0, y0, x1, y1 = sheet.area
    long, deep, high = (side * scale for side in size)
    room = _room(sizes)
    wide, tall, column = _spare(size, sheet, scale, right, sizes)
    wide, tall = wide / 3, tall / 3
    front = View(x0 + wide + room.left + long / 2, y0 + tall + room.under + high / 2, long, high, scale)
    views = {"Front": front,
             "Top": View(front.x, front.y + high / 2 + tall + GAP + room.between + deep / 2, long, deep, scale)}
    left, low = front.x + long / 2 + wide + GAP, y0
    if right:
        views["Right"] = View(left + (column - deep - room.beside) / 2 + room.beside + deep / 2, front.y, deep, high, scale)
        low = front.y + high / 2 + GAP
    across, up = picture_size(size)
    own = _largest(lambda s: s <= scale and across * s <= x1 - left and up * s <= y1 - low, scales(inches))
    views["Picture"] = View((left + x1) / 2, (low + y1) / 2, across * own, up * own, own)
    if not third:
        for view in views.values():
            view.x, view.y = x0 + x1 - view.x, y0 + y1 - view.y
    return Placed(scale, third, views)


def arrange_flat(size, folded, sheet, sizes=True, inches=True):
    """A flat pattern `size` (long, wide) with its sizes and a line of words, and a picture of the part it folds into,
    `folded` (long, deep, high), in a column of its own: Placed, "Flat" and "Picture"."""
    x0, y0, x1, y1 = sheet.area
    room = _room(sizes)

    def spare(scale):
        return ((x1 - x0) - (room.left + size[0] * scale + GAP + PICTURE[0]),
                (y1 - y0) - (room.under + size[1] * scale + NOTE))

    scale = _largest(lambda s: min(spare(s)) >= 0, scales(inches))
    wide, tall = (left / 2 for left in spare(scale))
    long, high = size[0] * scale, size[1] * scale
    flat = View(x0 + wide + room.left + long / 2, y0 + tall + room.under + high / 2, long, high, scale)
    left = flat.x + long / 2 + GAP
    across, up = picture_size(folded)
    own = _largest(lambda s: s <= scale and across * s <= x1 - left and up * s <= y1 - y0, scales(inches))
    views = {"Flat": flat, "Picture": View((left + x1) / 2, (y0 + y1) / 2, across * own, up * own, own)}
    if not sheet.third_angle:
        for view in views.values():
            view.x, view.y = x0 + x1 - view.x, y0 + y1 - view.y
    return Placed(scale, sheet.third_angle, views)
