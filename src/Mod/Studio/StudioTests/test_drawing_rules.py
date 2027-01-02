# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a drawing's sizes and notes go: the rules drafting classes teach for ASME Y14.5 (PLAN 7.6, docs/adr/0045), read
off finished sheets of parts of several kinds."""

import itertools
import math

import FreeCAD
import Part

from StudioTests.test_drawing_asme import INCH, _Block
from studio.services import drawing
from studio.services import drawing_layout as layout

V = FreeCAD.Vector


def _over(one, other, air=0.0):
    """Whether two boxes (x0, y0, x1, y1) are on each other, or nearer than `air`."""
    return one[0] < other[2] + air and other[0] < one[2] + air and one[1] < other[3] + air and other[1] < one[3] + air


def _cross(one, other):
    """Whether two lines ((x, y), (x, y)) cross, not only touch."""
    def side(a, b, c):
        turn = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return 0 if abs(turn) < 1e-6 else math.copysign(1, turn)
    (a, b), (c, d) = one, other
    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def _through(line, box):
    """Whether a line runs through a box."""
    (x0, y0), (x1, y1) = line
    for n in range(201):
        x, y = x0 + (x1 - x0) * n / 200, y0 + (y1 - y0) * n / 200
        if box[0] < x < box[2] and box[1] < y < box[3]:
            return True
    return False


class Sheet:
    """What is on a drawing, in mm from the sheet's low left corner."""

    def __init__(self, page):
        self.page, self.views, self.size_lines, self.extension_lines, self.leaders = page, {}, [], [], []
        self.tails = []
        self.words = {}  # {size: its words' box}
        self.arrows_out = {size for size in drawing.sizes(page) if self._short(size)}
        for name, view in drawing.views(page).items():
            box = Part.makeCompound(view.getVisibleEdges(True)).BoundBox
            x, y = drawing.center(view)
            self.views[name] = x + box.XMin, y + box.YMin, x + box.XMax, y + box.YMax
        for size in drawing.sizes(page):
            self._add(size)

    def _add(self, size):
        view = size.References2D[0][0]
        cx, cy = drawing.center(view)
        x, y = cx + size.X.Value, cy + size.Y.Value
        page_level = self.page.Inches
        lines = size.getText(True).split("\n")
        wide, high = layout.wide(size.getText(True)), 5.0 + layout.LINE * (len(lines) - 1)
        if not page_level and size.Type == "DistanceY":
            wide, high = high, wide  # ISO: read from the right
        self.words[size] = box = x - wide / 2, y - high / 2, x + wide / 2, y + high / 2
        if size.Type in ("Diameter", "Radius"):
            edge = view.getEdgeByIndex(int(size.References2D[0][1][0][4:]))
            k, c = view.Scale, edge.Curve.Center
            at = cx + c.x * k, cy + c.y * k
            right = x > at[0]
            first = y + (1 if right else -1) * layout.LINE * (len(lines) - 1) / 2
            joint = (box[0] - 3 if right else box[2] + 3), first
            far = math.dist(at, joint)
            tip = tuple(a + (j - a) * edge.Curve.Radius * k / far for a, j in zip(at, joint))
            self.leaders.append((size, tip, joint))
            return
        points = self._ends(size, view)
        if not page_level:  # ISO: the number is over its line
            x, y = (x, y - 3.5) if size.Type == "DistanceX" else (x + 3.5, y)
        for p in points:
            past = [layout.OVERHANG * math.copysign(1, a) for a in (size.X.Value, size.Y.Value)]  # a little past the size's line
            end = (p[0], y + past[1]) if size.Type == "DistanceX" else (x + past[0], p[1])
            self.extension_lines.append((size, p, end))
        (a, b), (c, d) = points
        (a, c), (b, d) = (sorted(pair) for pair in ((a, c), (b, d)))
        if size in self.arrows_out:  # the lines of its arrows, from outside
            for end, way in (((a, b), -layout.TAIL), ((c, d), layout.TAIL)):
                out = (end[0] + way, y) if size.Type == "DistanceX" else (x, end[1] + way)
                self.tails.append((size, (end[0], y) if size.Type == "DistanceX" else (x, end[1]), out))
        self.size_lines.append((size, *(((a, y), (c, y)) if size.Type == "DistanceX" else ((x, b), (x, d)))))

    def _short(self, size):
        """Whether its arrows are outside its two lines: TechDraw puts them there, or is told to (ViewProvider only)."""
        if size.Type not in ("DistanceX", "DistanceY"):
            return False
        long = size.getRawValue() * size.References2D[0][0].Scale
        along = 5.0 if self.page.Inches and size.Type == "DistanceY" else layout.wide(size.getText(True))
        return long < along + (2 * layout.ARROW if self.page.Inches else 2 * layout.OVER)

    def _ends(self, size, view):
        cx, cy = drawing.center(view)
        k, names = view.Scale, size.References2D[0][1]
        if names and names[0].startswith("Vertex"):
            return [(cx + p.x * k, cy + p.y * k) for p in (view.getVertexBySelection(n).Point for n in names)]
        name = next(n for n, v in drawing.views(self.page).items() if v == view)
        a, b, c, d = self.views[name]
        x, y = size.X.Value, size.Y.Value
        return [(a, d if y > 0 else b), (c, d if y > 0 else b)] if size.Type == "DistanceX" else \
            [(c if x > 0 else a, b), (c if x > 0 else a, d)]


class ClassRules(_Block):
    """The same checks on each kind of part."""

    def setUp(self):
        super().setUp()
        before = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Units").GetInt("UserSchema", 0)
        self.addCleanup(FreeCAD.Units.setSchema, before)
        FreeCAD.Units.setSchema(3)

    def box(self, name, size, at):
        cut = self.body.newObject("PartDesign::SubtractiveBox", name)
        cut.Length, cut.Width, cut.Height = (side * INCH for side in size)
        cut.Placement.Base = V(*(n * INCH for n in at))
        self.doc.recompute()
        return cut

    def check(self, page, angles=(30, 60), left_out=0):
        self.doc.recompute()
        self.assertEqual(page.SizesLeftOut, left_out)
        there = Sheet(page)
        x0, y0, x1, y1 = layout.SHEETS[page.SheetSize].area
        said = {size: size.getText(True).replace("\n", " | ") for size in there.words}
        for size, box in there.words.items():
            with self.subTest(size=said[size]):
                self.assertTrue(box[0] >= x0 - 1 and box[1] >= y0 - 1 and box[2] <= x1 + 1 and box[3] <= y1 + 1, "off the sheet")
                for name, view in there.views.items():
                    self.assertFalse(_over(box, view, 3 if size.Type in ("Diameter", "Radius") else 0),
                                     f"on the {name} view: {box}, {view}")
                for other, its in there.words.items():
                    self.assertFalse(other != size and _over(box, its), f"touches {said[other]}")
                for other, a, b in there.extension_lines + there.size_lines + there.leaders + there.tails:
                    self.assertFalse(other != size and _through((a, b), box), f"{said[other]}'s line runs through it")
        for (one, *a), (two, *b) in itertools.combinations(there.leaders, 2):
            self.assertFalse(_cross(a, b), f"leaders cross: {said[one]}, {said[two]}")
        for size, *leader in there.leaders:
            with self.subTest(size=said[size]):
                (a, b), (c, d) = leader
                angle = math.degrees(math.atan2(abs(d - b), abs(c - a)))
                self.assertTrue(angles[0] - 1 <= angle <= angles[1] + 1, f"its leader is at {angle:.0f} degrees")
                for other, *line in there.size_lines + there.tails:
                    self.assertFalse(_cross(leader, line), f"its leader crosses {said[other]}'s line")
        for one, *line in there.size_lines:
            for two, *extension in there.extension_lines:
                self.assertFalse(one != two and _cross(line, extension), f"{said[one]} crosses {said[two]}'s extension line")
        return there

    def bracket(self):
        self.plate.Length, self.plate.Width, self.plate.Height = 6 * INCH, 4 * INCH, 0.75 * INCH
        for x, y in ((1, 1), (1, 3), (4, 2.5)):
            self.bore(x, y, 0.25)
        self.bore(2.5, 1, 0.266)
        self.bore(2.5, 1, 0.44, low=0.25)
        self.bore(5.4, 3.2, 0.38, low=0.125)
        self.box("Step", (2, 9, 1), (4.75, -1, 0.375))

    def test_a_bracket(self):
        self.bracket()
        for sheet in ("Letter", "Tabloid"):
            with self.subTest(sheet=sheet):
                page = self.make(sizes="Thorough", sheet=sheet)
                there = self.check(page)
                self.assertTrue(all(joint[1] > tip[1] for _, tip, joint in there.leaders), "they lead up to the words")
                drawing.remove(page)

    def test_widths_and_heights_are_between_the_views(self):
        self.bracket()
        page = self.make(sizes="Thorough")
        for size in drawing.sizes(page):
            where = size.References2D[0][0].Type, size.Type
            x, y = size.X.Value, size.Y.Value
            if where == ("Front", "DistanceX"):
                self.assertGreater(y, 0, "a width of the front goes over it, under the top")
            elif where == ("Front", "DistanceY"):
                self.assertGreater(x, 0, "a height goes beside the front, toward the right side")
            elif where == ("Top", "DistanceX"):
                self.assertLess(y, 0)

    def test_first_angle(self):
        """Millimeters, ISO: the views are the other way about, and so are the sizes."""
        FreeCAD.Units.setSchema(0)
        self.bracket()
        self.check(self.make(sizes="Thorough", sheet="A4", inches=False))

    def test_holes_in_each_side(self):
        self.plate.Height = 2 * INCH
        self.bore(1, 1, 0.5, high=3)
        for name, turn, at in (("Across", FreeCAD.Rotation(V(1, 0, 0), 90), (3, 1, 1.25)),
                               ("Along", FreeCAD.Rotation(V(0, 1, 0), 90), (3.5, 2, 0.75))):
            hole = self.body.newObject("PartDesign::SubtractiveCylinder", name)
            hole.Radius, hole.Height = 0.125 * INCH, 2 * INCH
            hole.Placement = FreeCAD.Placement(V(*(n * INCH for n in at)), turn)
        self.doc.recompute()
        there = self.check(self.make(sizes="Thorough"))
        self.assertEqual(len(there.leaders), 3)

    def test_many_notes(self):
        """Eight holes, each its own size."""
        self.plate.Length, self.plate.Width = 6 * INCH, 4 * INCH
        for n in range(8):
            self.bore(0.6 + 0.68 * n, 0.6 + (n * 1.37) % 2.8, 0.125 + n * 0.0625)
        self.check(self.make(sizes="Thorough", sheet="Tabloid"), angles=(14, 76))

    def test_a_small_part(self):
        self.plate.Length, self.plate.Width, self.plate.Height = 0.75 * INCH, 0.5 * INCH, 0.25 * INCH
        self.bore(0.375, 0.25, 0.125)
        self.check(self.make(sizes="Thorough"))

    def flange(self, turn=None):
        disc = self.doc.addObject("PartDesign::Body", "Disc")
        round_ = disc.newObject("PartDesign::AdditiveCylinder", "Round")
        round_.Radius, round_.Height = 2 * INCH, 0.5 * INCH
        self.body = disc
        self.bore(0, 0, 1)
        for n in range(6):
            at = FreeCAD.Rotation(V(0, 0, 1), 60 * n).multVec(V(1.5, 0, 0))
            self.bore(at.x, at.y, 0.3)
        disc.Placement.Rotation = turn or FreeCAD.Rotation()
        self.doc.recompute()
        return disc

    def sized(self, page):
        self.doc.recompute()
        return sorted((d.References2D[0][0].Type, d.Type, d.getText(True)) for d in drawing.sizes(page)
                      if d.Type not in ("Diameter", "Radius"))

    def test_a_round_part_is_sized_once_from_its_side(self):
        """Its diameter where it looks like a rectangle, with a ⌀; not across its circle as well."""
        disc = self.flange()
        for level in ("Basic", "Thorough"):
            with self.subTest(level=level):
                page = self.make([disc], sizes=level)
                self.assertEqual(self.sized(page), [("Front", "DistanceX", "⌀4.000"), ("Front", "DistanceY", ".500")])
                self.check(page)
                drawing.remove(page)

    def test_a_round_part_facing_the_front_or_the_side(self):
        for axis, said in ((V(1, 0, 0), [("Top", "DistanceX", "⌀4.000"), ("Top", "DistanceY", ".500")]),
                           (V(0, 1, 0), [("Front", "DistanceX", ".500"), ("Front", "DistanceY", "⌀4.000")])):
            with self.subTest(axis=axis):
                page = self.make([self.flange(FreeCAD.Rotation(axis, 90))], sizes="Basic")
                self.assertEqual(self.sized(page), said)

    def test_a_square_one_as_wide_as_its_boss_is_not_round(self):
        boss = self.body.newObject("PartDesign::AdditiveCylinder", "Boss")
        self.plate.Length = self.plate.Width = 3 * INCH
        boss.Radius, boss.Height = 1.5 * INCH, 2 * INCH
        boss.Placement.Base = V(1.5 * INCH, 1.5 * INCH, 0)
        self.doc.recompute()
        self.assertEqual(self.sized(self.make(sizes="Basic")), [
            ("Front", "DistanceX", "3.000"), ("Front", "DistanceY", "2.000"), ("Top", "DistanceY", "3.000")])

    def test_rounded_corners(self):
        """Each leader meets its corner from outside."""
        fillet = self.body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (self.plate, [f"Edge{n}" for n, e in enumerate(self.plate.Shape.Edges, 1)
                                    if abs(e.tangentAt(e.FirstParameter).z) > .99])
        fillet.Radius = 0.5 * INCH
        self.bore(2, 1.5, 0.5)
        self.check(self.make(sizes="Thorough"))


if __name__ == "__main__":
    import unittest

    unittest.main()
