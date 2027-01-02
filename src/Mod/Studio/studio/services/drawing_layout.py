# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a drawing's views go on the sheet, and at what scale (PLAN 7.1, docs/adr/0045). Plain arithmetic: no FreeCAD.

Three views in line with each other and a picture of the part in the corner they leave free. The views take the largest
standard scale at which everything fits, with room for their sizes; what is left over is shared out between them. Third
angle (US sheets): the top view above the front, the right side to its right. First angle (A sheets) is the same turned
about: below, and to the left.

Sizes go between the views, as drafting classes teach ASME Y14.5: widths between the front and the top, heights between
the front and the right side; how deep it is, left of the top and under the right side. Notes go outside the part, on
leaders at 30 to 60 degrees that lead up to them where they can (`float_note`).
"""

import itertools
import math
from dataclasses import dataclass, field, replace

MARGIN = 8.0  # mm from the paper's edge to the border
TITLE = 30.0  # the title block's height, along the bottom
GAP = 8.0  # between views
ROOM = 14.0  # for a view's sizes: one row of them
ROW = 7.0  # each row more: TechDraw puts size lines in steps of 7
SIZE_OUT, LEVEL_OUT = 10.5, 12.0  # from a view to its first size: ASME Y14.5 wants 10 or more; where the number reads
# level in its line beside the view, off the center lines that run out of it
LEVEL_ROOM, LEVEL_ROW = 20.5, 10.5  # ROOM and ROW beside a view, where such a number's width counts
SHARE = 0.45  # of the sheet, at most, for rows of sizes
PICTURE = 45.0, 38.0  # the least the picture gets
HIGH, LINE = 6.0, 7.5  # a size's number with a little air, and each line more of a note
BESIDE = 1.5  # air at each end of a number: with less TechDraw takes it for too wide for its line, and turns the arrows
ARROW = 5.0  # an arrow in its line, and a little of the line
TAIL = 7.0  # an arrow's line past the end of a size too short to hold it: twice TechDraw's arrow
OVERHANG = 2.8  # the lines out to a size run on past it
OVER = 1.0  # a line under its number (millimeters) is this much longer at each end, or its arrows turn about
IN_THE_WAY = 1000  # what it costs a number to be on something: more than any place clear of all
LEAD = 10.0  # from a view to the notes beside it
UNDER, RUN = 3.8, 1.7  # millimeters (ISO): from the middle of words down to the line under them, and how far that runs past
JOINT = 3.0  # the level end of a leader, beside its words
CLEAR = 6.5  # from a view to a note's words: the leader bends outside it
NEAR = 3.5  # over or under it, where there is no more: the leader bends beside the words, outside anyway
OVERHEAD = 14.0  # over the top view, for a line of notes, if the sheet has it to spare
THUMB = 30.0  # the least the picture gets beside notes
EM = 6.64  # mm: TechDraw's letters 5 mm high, and how wide each is for that
WIDTHS = {"0": .468, "1": .342, "2": .466, "3": .48, "4": .513, "5": .497, "6": .495, "7": .478, "8": .516, "9": .503,
          ".": .201, "⌀": .668, "⌴": 1.068, "⌵": 1.024, "↧": .526, "°": .391, " ": .435, "-": .465, "/": .491,
          "×": .467, "[": .266, "]": .266, "m": .642, "n": .494, "i": .218, "I": .221, "E": .49, "L": .492, "C": .49, "F": .49}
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
    the top, between the front and the right side; and for notes: how wide beside the top, how high over the right side.
    On the far sides, for sizes that would cross others: over the top, beside it, and beyond the right side."""

    left: float = 0.0
    under: float = 0.0
    between: float = 0.0
    beside: float = 0.0
    notes: float = 0.0
    over: float = 0.0
    above: float = 0.0
    aside: float = 0.0
    end: float = 0.0


ONE_ROW = Rooms(ROOM, ROOM, ROOM, ROOM)
AIR = 4.0  # where a view has no sizes: its center lines run out


def gaps(way, level, texts):
    """How far it is from each row of sizes across ("X") or up ("Y") a view to the next, those that say `texts`, nearest
    first; `level`: every number is read from the bottom of the sheet, and one beside a view is clear of the line before
    its own, where the lines out to that end, and of the line after."""
    if level and way == "Y":
        return [max(LEVEL_ROW, wide(after) / 2 + OVERHANG + 0.5, wide(text) / 2 + BESIDE) for text, after in itertools.pairwise(texts)]
    return [ROW + (high(text) + high(after)) / 2 - HIGH for text, after in itertools.pairwise(texts)]


def depths(way, level, texts, firsts):
    """How much room the rows of sizes that say `texts` take, nearest first, the nearest `firsts` of them from the view:
    [for none of them, for any one, any two… all]."""
    def past(text):  # its line
        return max(LEVEL_ROOM - LEVEL_OUT, wide(text) / 2 + 1.0) if level and way == "Y" else ROOM - SIZE_OUT + (high(text) - HIGH) / 2

    apart = gaps(way, level, texts)
    widest = sorted(apart, reverse=True)
    some = [max(firsts) + sum(widest[:many]) + max(map(past, texts)) for many in range(len(texts) - 1)]
    return [0.0, *some, firsts[0] + sum(apart) + past(texts[-1])]


def wide(said):
    """How wide words are on paper, the longest line of them."""
    return EM * max(sum(WIDTHS.get(letter, .6) for letter in line) for line in said.split("\n"))


def high(said):
    return HIGH + LINE * said.count("\n")


def rooms(rows, level=False, notes=None, deeper=None):
    """Room for so many rows on each of SIDES ({side: how many}), on the far side ({(*side, True): how many}), and for
    `notes` ({view: [words]}); `deeper`, for large numbers: {side: its `depths`}."""
    def deep(view, way, *far):
        many, its = rows.get((view, way, *far), 0), (deeper or {}).get((view, way, *far))
        if its or not many:
            return its[many] if many else 0.0
        room, apart = (LEVEL_ROOM, LEVEL_ROW) if level and way == "Y" else (ROOM, ROW)
        return room + apart * (many - 1)

    def widest(*views):
        return max((wide(said) for view in views for said in (notes or {}).get(view, ())), default=0.0)

    left = max(deep("Top", "Y"), deep("Flat", "Y"), deep("Front", "Y", True))
    beside_front = widest("Front")
    over = min(25.0, max((high(said) + AIR for said in (notes or {}).get("Right", ())), default=0.0))
    return Rooms(left=max(left, min(beside_front + LEAD, 60.0) if beside_front else AIR),
                 under=max(deep("Right", "X"), deep("Flat", "X"), deep("Front", "X", True), AIR),
                 between=deep("Front", "X") + deep("Top", "X"), beside=deep("Front", "Y") + deep("Right", "Y"),
                 notes=widest("Top", "Flat"), over=over + deep("Right", "X", True),
                 above=deep("Top", "X", True) + deep("Flat", "X", True),
                 aside=deep("Top", "Y", True) + deep("Flat", "Y", True), end=deep("Right", "Y", True))


def trimmed(rows, sheet, level=False, deeper=None):
    """`rows`, the longest side's fewer until they take no more than SHARE of the sheet."""
    rows = dict(rows)
    x0, y0, x1, y1 = sheet.area
    while True:
        room = rooms(rows, level, deeper=deeper)
        if room.left + room.beside > SHARE * (x1 - x0):
            way = "Y"
        elif room.under + room.between > SHARE * (y1 - y0):
            way = "X"
        else:
            return rows
        longest = max((side for side in rows if side[1:] == (way,)), key=rows.get)
        if rows[longest] <= 1:
            return rows
        rows[longest] -= 1


@dataclass(frozen=True)
class Line:
    """A size's line beside a view: from `low` to `high` along it, `out` from the view's middle, its number `wide` and
    `tall`."""

    low: float
    high: float
    out: float
    wide: float
    tall: float = HIGH


def _along(line, way, level):
    """How much of its line a number takes."""
    return line.wide if way == "X" or not level else line.tall


def need(line, way, level):
    """The shortest line that holds its number: in it, between the arrows, or (not `level`) along over it."""
    return _along(line, way, level) + 2 * (ARROW if level else OVER)


def arrows_out(line, at, way, level):
    """Whether its number, `at` along it, is between its ends with no room left for the arrows: they point in from
    outside."""
    return line.low < at < line.high and min(at - line.low, line.high - at) < need(line, way, level) / 2 - 1e-9


def drawn_at(line, way, level):
    """How far out its line is: through its number, or (not `level`) under it, as the number reads."""
    under = UNDER + (line.tall - HIGH) / 2
    return line.out if level else line.out + (-under if way == "X" else under)


def number_box(line, at, way, level):
    """(x, y, width, height) of its number, `at` along it."""
    along = _along(line, way, level)
    across = line.wide + line.tall - along
    return (at, line.out, along, across) if way == "X" else (line.out, at, across, along)


def _overlap(one, other):
    return abs(one[0] - other[0]) < (one[2] + other[2]) / 2 and abs(one[1] - other[1]) < (one[3] + other[3]) / 2


def numbers(lines, way, level, *there):
    """Where the numbers go: see `place_numbers`."""
    return place_numbers(lines, way, level, *there)[1]


def place_numbers(lines, way, level, taken=(), ends=(-math.inf, math.inf), drawn=()):
    """Where along each of `lines`, nearest row first, its number goes: the middle, moved off the other numbers, off `taken`
    (boxes as number_box gives them) and off the lines that run out past it to the farther rows; the middle with its arrows
    outside (`arrows_out`) where only the number fits; past its arrows where that doesn't, on the sheet, which `ends` there
    along the lines, and off the lines `drawn` there before ((x, y), (x, y)), of sizes the other way. One that finds no
    clear place past those before it goes first, and they find theirs round it. (how bad it is, IN_THE_WAY or more if one
    is on something, [where])."""
    order, tried, best = list(range(len(lines))), set(), None
    while tuple(order) not in tried and len(tried) <= 3 * len(lines):
        tried.add(tuple(order))
        found = _numbers_in(order, lines, way, level, taken, ends, drawn)
        cost = sum(one[0] for one in found.values())
        if best is None or cost < best[0] - 1e-9:
            best = cost, [found[n][1] for n in range(len(lines))]
        missed = next((n for n in order if found[n][0] >= IN_THE_WAY), None)
        if missed is None:
            break
        order.remove(missed)
        order.insert(0, missed)
    return best


def _numbers_in(order, lines, way, level, taken, ends, drawn):
    """`numbers`, one after another in `order`: {which line: (how bad its place is, where along it)}."""
    spots, taken = {}, list(taken)
    for line in (lines[n] for n in order):
        half = _along(line, way, level) / 2
        side, deep = math.copysign(1, line.out), number_box(line, 0, way, level)[3 if way == "X" else 2]
        past = [end for other in lines if abs(other.out) > abs(line.out) or other.out != line.out  # or ends in its row
                and side * drawn_at(other, way, level) + OVERHANG > abs(line.out) - deep / 2 for end in (other.low, other.high)
                if min(abs(end - line.low), abs(end - line.high)) > 0.01]  # its own: between them there is room, or not
        free = (line.high - line.low - need(line, way, level)) / 2
        middle = (line.low + line.high) / 2
        fits = (line.high - line.low) / 2 - half - (0.5 if not level else BESIDE if way == "X" else 0.17)  # HIGH has its own air
        ways = [(abs(n) * 0.1 + (20 if abs(n) > free else 0), middle + n) for n in range(-int(fits), int(fits) + 1)] if fits >= 0 else []
        for n in range(80):  # past the start first across a view, past the end up it; past all the others if need be
            off = half + TAIL + 1.5 + n
            ways += [(50 + n + (way == "Y"), line.low - off), (50 + n + (way == "X"), line.high + off)]

        def cost(choice):
            box = number_box(line, choice[1], way, level)
            x, y, w, h = box
            out = min(line.low - TAIL, choice[1]), max(line.high + TAIL, choice[1])  # with its arrows outside
            where = drawn_at(line, way, level)
            own = tuple((end, where) if way == "X" else (where, end) for end in out)
            hits = 0 if choice[0] < 20 else sum(_in_box(own, (a - b / 2, c - d / 2, a + b / 2, c + d / 2)) for a, c, b, d in taken)
            through = sum(out[0] < end < line.low or line.high < end < out[1] for end in past)
            bad = (sum(_overlap(box, other) for other in taken) + hits + (not ends[0] + half <= choice[1] <= ends[1] - half)
                   + sum(_in_box(other, (x - w / 2, y - h / 2, x + w / 2, y + h / 2)) for other in drawn)
                   + sum(abs(end - choice[1]) < half + 0.5 for end in past))
            return choice[0] + 15 * through + IN_THE_WAY * bad

        worst, (_, at) = min(((cost(choice), choice) for choice in ways), key=lambda one: one[0])
        spots[order[len(spots)]] = worst, at
        taken.append(number_box(line, at, way, level))
    return spots


def _in_box(line, box):
    """Whether any of a line ((x, y), (x, y)) is inside a box (x0, y0, x1, y1)."""
    (x, y), (x1, y1) = line
    low, high = 0.0, 1.0
    for start, run, least, most in ((x, x1 - x, box[0], box[2]), (y, y1 - y, box[1], box[3])):
        if abs(run) < 1e-9:
            if not least < start < most:
                return False
            continue
        a, b = sorted(((least - start) / run, (most - start) / run))
        low, high = max(low, a), min(high, b)
    return low < high - 1e-9


def _crossing(one, other):
    """Whether two lines cross."""
    def turn(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    (a, b), (c, d) = one, other
    return turn(a, b, c) * turn(a, b, d) < -1e-9 and turn(c, d, a) * turn(c, d, b) < -1e-9


@dataclass
class Ground:
    """What is on the sheet already, in mm from its low left corner: boxes as (x0, y0, x1, y1), lines as pairs of points."""

    area: tuple
    views: list = field(default_factory=list)  # boxes: no note on them
    words: list = field(default_factory=list)  # boxes
    sizes: list = field(default_factory=list)  # size lines: no leader across them
    extensions: list = field(default_factory=list)  # a leader across them where it must
    leaders: list = field(default_factory=list)
    circles: list = field(default_factory=list)  # (x, y, radius): better not past another hole
    rows: list = field(default_factory=list)  # boxes: where a view's sizes are, better left to them


ANGLES = (45, 50, 40, 55, 35, 60, 30), (25, 65, 20, 70, 15, 75)  # of a leader, from level: as taught; where there is no other


def float_note(ats, said, ground, air=1.5, joint=JOINT, over=False):
    """Where a note goes outside the views, and its leader: (x, y of its middle, which of `ats`, (from, to)), or None
    where there is no room. `ats`: [(x, y, radius, quadrants)], the circles the leader may be at; `quadrants`: the ways
    it may leave it, ((1, 1), ...); `joint`: from the words to the leader's bend; `over`: the words are over the level end
    of the leader (ISO), not beside it. Leaders point at the circle's middle, at 30 to 60 degrees and up if they can; they
    cross no size's line and no other leader."""
    wide_, high_, lines = wide(said), high(said), said.count("\n")
    limit = ground.area[2] - ground.area[0]
    for angles in ANGLES:
        best = None
        for n, (x, y, radius, quadrants) in enumerate(ats):
            others = [c for c in ground.circles if math.dist(c[:2], (x, y)) > 1e-3]
            for (h, v), degrees in itertools.product(quadrants, angles):
                run, rise = h * math.cos(math.radians(degrees)), v * math.sin(math.radians(degrees))
                tip = x + radius * run, y + radius * rise
                far = radius + 6.0
                while far < limit:
                    bend = x + far * run, y + far * rise
                    middle = (bend[0] + h * (RUN + wide_ / 2), bend[1] + UNDER + LINE * lines / 2) if over else \
                        (bend[0] + h * (joint + wide_ / 2), bend[1] - h * LINE * lines / 2)
                    box = (middle[0] - wide_ / 2 - air, middle[1] - high_ / 2 - air,
                           middle[0] + wide_ / 2 + air, middle[1] + high_ / 2 + air)
                    if not (ground.area[0] - 1e-6 <= bend[0] <= ground.area[2] and ground.area[1] <= bend[1] <= ground.area[3]):
                        break
                    far += 2.0
                    if best is not None and far / 20 > best[0]:
                        break
                    if box[0] + air < ground.area[0] or box[2] - air > ground.area[2] or box[1] + air < ground.area[1] \
                            or box[3] - air > ground.area[3]:
                        continue
                    near = CLEAR - NEAR
                    closer = box[0], box[1] + near, box[2], box[3] - near
                    if any(_on(closer, b, CLEAR - air) for b in ground.views) or any(_on(box, b) for b in ground.words):
                        continue
                    leader, level = (tip, bend), (bend, (bend[0] + h * (wide_ + 2 * RUN if over else joint), bend[1]))
                    if any(_in_box(line, box) for line in itertools.chain(ground.sizes, ground.extensions, ground.leaders)):
                        continue
                    if any(_crossing(part, line) for part in (leader, level)
                           for line in itertools.chain(ground.sizes, ground.leaders)):
                        break  # farther out it still does
                    if any(_in_box(part, (b[0] - air, b[1] - air, b[2] + air, b[3] + air)) for part in (leader, level) for b in ground.words):
                        break
                    cost = (far / 20 + abs(degrees - 45) / 20 + (0 if v > 0 else 4)
                            + 2.0 * any(_on(box, b, CLEAR - air) for b in ground.views)
                            + 1.5 * sum(_crossing(leader, line) for line in ground.extensions)
                            + 3.0 * sum(_passes(leader, c) for c in others) + 4.0 * any(_on(box, b) for b in ground.rows))
                    if best is None or cost < best[0]:
                        best = cost, (middle[0], middle[1], n, leader)
                    break
        if best is not None:
            return best[1]
    return None


def float_notes(wanted, ground):
    """`float_note` for each of `wanted` [(ats, words, joint, over)], none on another: [what it gives], in their order. One
    that finds no room past those before it goes first, and they find theirs round it."""
    order, tried, best = list(range(len(wanted))), set(), None
    while tuple(order) not in tried and len(tried) < 4 * len(wanted):
        tried.add(tuple(order))
        there = replace(ground, words=list(ground.words), leaders=list(ground.leaders))
        spots = [None] * len(wanted)
        for n in order:
            ats, said, joint, over = wanted[n]
            spots[n] = spot = float_note(ats, said, there, joint=joint, over=over)
            if spot is not None:
                x, y, _, leader = spot
                there.words.append((x - wide(said) / 2, y - high(said) / 2, x + wide(said) / 2, y + high(said) / 2))
                there.leaders.append(leader)
        if best is None or spots.count(None) < best.count(None):
            best = spots
        if None not in spots:
            break
        missed = next(n for n in order if spots[n] is None)
        order.remove(missed)
        order.insert(0, missed)
    return best or []


def _on(one, other, air=0.0):
    """Whether two boxes (x0, y0, x1, y1) are on each other, or nearer than `air`."""
    return (one[0] < other[2] + air and other[0] < one[2] + air and one[1] < other[3] + air
            and other[1] < one[3] + air)


def _passes(line, circle):
    """Whether a line runs over a circle, or close by."""
    (x, y), (x1, y1) = line
    cx, cy, radius = circle
    along = ((cx - x) * (x1 - x) + (cy - y) * (y1 - y)) / max(1e-9, (x1 - x) ** 2 + (y1 - y) ** 2)
    along = min(1.0, max(0.0, along))
    return math.hypot(x + along * (x1 - x) - cx, y + along * (y1 - y) - cy) < radius + 2.0


def along(lines, step=1.5):
    """Points along lines."""
    found = []
    for (x, y), (x1, y1) in lines:
        many = max(1, int(math.dist((x, y), (x1, y1)) / step))
        found += [(x + (x1 - x) * n / many, y + (y1 - y) * n / many) for n in range(many + 1)]
    return found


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


def _notes(room, sheet):
    """How wide the notes beside the top may be: with a picture beside them, and something left of the part."""
    x0, _, x1, _ = sheet.area
    return max(0.0, min(room.notes, x1 - x0 - room.left - room.aside - LEAD - THUMB - 20.0))


def _beside_notes(left, view, room, sheet):
    """Where the picture starts: past the notes, if that leaves it room."""
    past = view.x + view.width / 2 + room.aside + (LEAD + _notes(room, sheet) + AIR if room.notes else 0.0)
    return past if left < past <= sheet.area[2] - THUMB else left


def _spare(size, sheet, scale, right, sizes):
    """(width, height) left over, the right column's width; less than 0 where it doesn't fit."""
    x0, y0, x1, y1 = sheet.area
    long, deep, high = (side * scale for side in size)
    room = _room(sizes)
    column = max(deep + room.end if right else 0.0, PICTURE[0])
    wide = (x1 - x0) - (room.left + long + GAP + max(room.beside, room.aside) + column)
    if room.notes:
        wide = min(wide, (x1 - x0) - (room.left + long + room.aside + LEAD + _notes(room, sheet) + THUMB))
    tall = (y1 - y0) - (room.under + high + GAP + room.between + deep + room.above)
    if right:  # the picture is over the right view
        tall = min(tall, (y1 - y0) - (room.under + high + room.over + GAP + PICTURE[1]))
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
    wide, over = wide / 3, tall / 3
    if third and room.notes:  # the top's float up, over it
        over = min(max(over, OVERHEAD), 2 * over)
    tall = (tall - over) / 2
    front = View(x0 + wide + room.left + long / 2, y0 + tall + room.under + high / 2, long, high, scale)
    views = {"Front": front,
             "Top": View(front.x, front.y + high / 2 + tall + GAP + room.between + deep / 2, long, deep, scale)}
    left, low = front.x + long / 2 + wide + GAP + max(room.beside, room.aside), y0
    if right:
        views["Right"] = View(left + (column - room.end) / 2, front.y, deep, high, scale)
        low = front.y + high / 2 + GAP + room.over
    left = _beside_notes(left, views["Top"], room, sheet)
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
        return ((x1 - x0) - (room.left + size[0] * scale + room.aside + max(GAP + PICTURE[0], LEAD + _notes(room, sheet) + THUMB)),
                (y1 - y0) - (room.under + size[1] * scale + max(NOTE, room.above)))

    scale = _largest(lambda s: min(spare(s)) >= 0, scales(inches))
    wide, tall = (left / 2 for left in spare(scale))
    long, high = size[0] * scale, size[1] * scale
    flat = View(x0 + wide + room.left + long / 2, y0 + tall + room.under + high / 2, long, high, scale)
    left = _beside_notes(flat.x + long / 2 + GAP, flat, room, sheet)
    across, up = picture_size(folded)
    own = _largest(lambda s: s <= scale and across * s <= x1 - left and up * s <= y1 - y0, scales(inches))
    views = {"Flat": flat, "Picture": View((left + x1) / 2, (y0 + y1) / 2, across * own, up * own, own)}
    if not sheet.third_angle:
        for view in views.values():
            view.x, view.y = x0 + x1 - view.x, y0 + y1 - view.y
    return Placed(scale, sheet.third_angle, views)
