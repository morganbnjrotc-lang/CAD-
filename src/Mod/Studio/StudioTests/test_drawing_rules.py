# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a drawing's sizes and notes go: the rules drafting classes teach for ASME Y14.5 (PLAN 7.6, docs/adr/0045), read
off finished sheets of parts of several kinds."""

import itertools
import math
import random
import re

import FreeCAD
import Part

from StudioTests.test_drawing_asme import INCH, _Block
from studio.services import center_lines, drawing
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
        for name, view in drawing.views(page).items():
            box = Part.makeCompound(view.getVisibleEdges(True)).BoundBox
            x, y = drawing.center(view)
            self.views[name] = x + box.XMin, y + box.YMin, x + box.XMax, y + box.YMax
        self.arrows_out = {size for size in drawing.sizes(page) if self._short(size)}
        for size in drawing.sizes(page):
            self._add(size)
        for note in drawing.remarks(page):
            self._add_remark(note)

    def _add_remark(self, note):
        """A chamfer's or a pocket's: its words, and its leader to the part."""
        (cx, cy), k = drawing.center(note.SourceView), note.SourceView.Scale
        x, y = cx + note.X.Value * k, cy + note.Y.Value * k
        tip = cx + note.OriginX.Value * k, cy + note.OriginY.Value * k
        wide = layout.wide(note.Text)
        self.words[note] = x - wide / 2, y - 2.5, x + wide / 2, y + 2.5
        side = 1 if tip[0] > x else -1
        self.leaders.append((note, tip, (x + side * (wide / 2 + 2 + note.KinkLength.Value), y)))

    @staticmethod
    def says(size):
        return size.Text if hasattr(size, "Text") else size.getText(True)

    @staticmethod
    def kind(size):
        return "Remark" if hasattr(size, "Text") else size.Type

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
            if not page_level:  # ISO: the words are over a line, the leader at its near end
                joint = (box[0] - 1.7 if right else box[2] + 1.7), box[1] - 1.3
            far = math.dist(at, joint)
            tip = tuple(a + (j - a) * edge.Curve.Radius * k / far for a, j in zip(at, joint))
            self.leaders.append((size, tip, joint))
            return
        points = self._ends(size, view)
        if not page_level:  # ISO: the number is over its line
            under = 3.5 + layout.LINE * (len(lines) - 1) / 2
            x, y = (x, y - under) if size.Type == "DistanceX" else (x + under, y)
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
        level, way = self.page.Inches, size.Type[-1]
        ends, (x, y) = self._ends(size, size.References2D[0][0]), drawing.center(size.References2D[0][0])
        low, high = sorted(end["XY".index(way)] for end in ends)
        at = x + size.X.Value if way == "X" else y + size.Y.Value
        along = 5.0 + layout.LINE * size.getText(True).count("\n") if level and way == "Y" else layout.wide(size.getText(True))
        room = high - low if not low < at < high else 2 * min(at - low, high - at)  # beside the number, on its shorter side
        return room < along + 2 * (layout.ARROW if level else layout.OVER)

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


class _Rules(_Block):
    """The checks every sheet passes."""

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
        said = {size: there.says(size).replace("\n", " | ") for size in there.words}
        for size, box in there.words.items():
            with self.subTest(size=said[size]):
                self.assertTrue(box[0] >= x0 - 1 and box[1] >= y0 - 1 and box[2] <= x1 + 1 and box[3] <= y1 + 1, "off the sheet")
                for name, view in there.views.items():
                    self.assertFalse(_over(box, view, 3 if there.kind(size) in ("Diameter", "Radius", "Remark") else 0),
                                     f"on the {name} view: {box}, {view}")
                    if there.kind(size) == "DistanceY" and page.Inches and view[1] < box[3] and box[1] < view[3]:
                        self.assertGreaterEqual(max(view[0] - box[2], box[0] - view[2]), center_lines.PAST + 1,
                                                f"on a center line that runs out of the {name} view")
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

    def bracket(self, third=0.25):
        self.plate.Length, self.plate.Width, self.plate.Height = 6 * INCH, 4 * INCH, 0.75 * INCH
        for x, y, across in ((1, 1, 0.25), (1, 3, 0.25), (4, 2.5, third)):
            self.bore(x, y, across)
        self.bore(2.5, 1, 0.266)
        self.bore(2.5, 1, 0.44, low=0.25)
        self.bore(5.4, 3.2, 0.38, low=0.125)
        self.box("Step", (2, 9, 1), (4.75, -1, 0.375))

    def sized(self, page):
        self.doc.recompute()
        return sorted((d.References2D[0][0].Type, d.Type, d.getText(True)) for d in drawing.sizes(page)
                      if d.Type not in ("Diameter", "Radius"))

    def noted(self, page):
        return sorted([d.getText(True) for d in drawing.sizes(page) if d.Type in ("Diameter", "Radius")]
                      + [note.Text for note in drawing.remarks(page)])


class ClassRules(_Rules):
    """Where everything goes, on each kind of part."""

    def test_a_bracket(self):
        self.bracket()
        for sheet in ("Letter", "Tabloid"):
            with self.subTest(sheet=sheet):
                page = self.make(sizes="Thorough", sheet=sheet)
                there = self.check(page)
                self.assertTrue(all(joint[1] > tip[1] for _, tip, joint in there.leaders), "they lead up to the words")
                drawing.remove(page)

    def test_a_note_finds_the_last_of_the_room_over_the_part(self):
        """Four notes, two beside it: with one line's height left over the view, the last was put on the part."""
        self.bracket(third=0.5)
        there = self.check(self.make(sizes="Thorough"))
        self.assertEqual(len(there.leaders), 4)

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

    def metric(self, size, holes):
        FreeCAD.Units.setSchema(0)
        self.plate.Length, self.plate.Width, self.plate.Height = (side * INCH for side in size)
        for x, y, across in holes:
            self.bore(x, y, across)
        return self.check(self.make(sizes="Thorough", sheet="A4", inches=False), angles=(14, 76))

    def test_in_millimeters_a_short_sizes_number_has_room_under_the_lowest_view(self):
        """Written along its line, it fits neither between its arrows nor over them, between the lines out to the others."""
        there = self.metric((5.625, 4.375, 0.875), ((0.375, 2.375, 0.25), (2.375, 3.5, 0.375), (4.75, 2.375, 0.5),
                                                    (3.5, 0.875, 0.25)))
        self.assertGreater(there.views["Top"][1], layout.SHEETS["A4"].area[1] + 20)

    def test_in_millimeters_a_leader_is_at_the_end_of_the_line_under_its_words(self):
        self.metric((2.875, 1.5, 1.25), ((1.625, 1, 0.5), (2.125, 0.375, 0.375)))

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


class FeatureSizes(_Rules):
    """Which view says how large each thing is."""

    def boss(self, x, y, size, low, high, name="Boss"):
        boss = self.body.newObject("PartDesign::AdditiveCylinder", name)
        boss.Radius, boss.Height = size / 2 * INCH, (high - low) * INCH
        boss.Placement.Base = V(x * INCH, y * INCH, low * INCH)
        self.doc.recompute()
        return boss

    def block(self, *size):
        self.plate.Length, self.plate.Width, self.plate.Height = (side * INCH for side in size)
        self.doc.recompute()

    def one(self, page, text):
        found = [d for d in drawing.sizes(page) if d.getText(True) == text]
        self.assertEqual(len(found), 1, f"{text} in {[d.getText(True) for d in drawing.sizes(page)]}")
        return found[0]

    def test_a_round_boss(self):
        """Across it where it looks like a rectangle, with a ⌀; where it is, where it is round."""
        self.block(4, 3, 0.5)
        self.boss(1.5, 1.25, 1, 0, 1.5)
        page = self.make(sizes="Thorough")
        self.check(page)
        self.assertEqual(self.sized(page), [
            ("Front", "DistanceX", "4.000"), ("Front", "DistanceX", "⌀1.000"), ("Front", "DistanceY", ".500"),
            ("Front", "DistanceY", "1.500"), ("Top", "DistanceX", "1.500"), ("Top", "DistanceY", "1.250"),
            ("Top", "DistanceY", "3.000")])
        self.assertEqual(self.noted(page), [])
        self.assertGreater(self.one(page, "⌀1.000").Y.Value, 0, "over the front, by the boss")

    def test_bosses_of_one_size_are_said_once(self):
        self.block(4, 3, 0.5)
        self.boss(1, 1.25, 0.75, 0, 1)
        self.boss(3, 1.25, 0.75, 0, 1, "Other")
        page = self.make(sizes="Thorough")
        self.check(page)
        self.assertEqual(self.one(page, "2X ⌀.750").References2D[0][0].Type, "Front")
        self.assertEqual(self.noted(page), [])

    def test_a_boss_underneath(self):
        """Its lines don't run up through the part: the size is under it."""
        self.block(4, 3, 0.5)
        self.boss(1.5, 1.25, 1, -1, 0)
        page = self.make(sizes="Thorough")
        self.check(page)
        self.assertLess(self.one(page, "⌀1.000").Y.Value, 0)

    def test_a_stepped_shaft(self):
        """Every diameter where it is a rectangle, at the end it is at; no circle is sized."""
        shaft = self.doc.addObject("PartDesign::Body", "Shaft")
        at = 0
        for size, long in ((0.5, 1), (1.5, 2), (1, 1.5)):
            part = shaft.newObject("PartDesign::AdditiveCylinder", "Part")
            part.Radius, part.Height = size / 2 * INCH, long * INCH
            part.Placement = FreeCAD.Placement(V(at * INCH, 0, 0), FreeCAD.Rotation(V(0, 1, 0), 90))
            at += long
        self.doc.recompute()
        page = self.make([shaft], sizes="Thorough")
        self.check(page)
        self.assertEqual(self.sized(page), [
            ("Front", "DistanceX", "1.000"), ("Front", "DistanceX", "3.000"), ("Front", "DistanceX", "4.500"),
            ("Front", "DistanceY", "⌀.500"), ("Front", "DistanceY", "⌀1.000"), ("Front", "DistanceY", "⌀1.500")])
        self.assertEqual(self.noted(page), [])
        self.assertLess(self.one(page, "⌀.500").X.Value, 0, "by the small end, not across the whole shaft")
        self.assertGreater(self.one(page, "⌀1.000").X.Value, 0)

    def test_a_boss_whose_size_would_cross_another(self):
        """A shoulder halfway along it, in the front: another view says it, or a note at its circle."""
        self.block(4, 3, 1)
        self.box("Step", (3, 9, 1), (2, -1, 0.5))
        self.boss(2, 1.25, 1, 0, 1.5)
        self.check(self.make(sizes="Thorough"))

    def test_a_square_one_as_wide_as_its_boss(self):
        """3.000 across the front is the square's: the boss's is said at its circle."""
        self.block(3, 3, 1)
        self.boss(1.5, 1.5, 3, 0, 2)
        page = self.make(sizes="Thorough")
        self.assertEqual(self.noted(page), ["⌀3.000"])

    def slot(self, x, y, long, wide):
        """Through the plate, its middles `long` apart along x."""
        sketch = self.body.newObject("Sketcher::SketchObject", "Slot")
        sketch.AttachmentSupport, sketch.MapMode = (self.body.Origin.OriginFeatures[3], [""]), "FlatFace"
        r = wide / 2
        for start, end in (((x, y - r), (x + long, y - r)), ((x + long, y + r), (x, y + r))):
            sketch.addGeometry(Part.LineSegment(*(V(a * INCH, b * INCH, 0) for a, b in (start, end))))
        for at, low in ((x + long, -90), (x, 90)):
            circle = Part.Circle(V(at * INCH, y * INCH, 0), V(0, 0, 1), r * INCH)
            sketch.addGeometry(Part.ArcOfCircle(circle, math.radians(low), math.radians(low + 180)))
        cut = self.body.newObject("PartDesign::Pocket", "Cut")
        cut.Profile, cut.Type, cut.Midplane = sketch, "ThroughAll", True
        self.doc.recompute()
        self.assertTrue(cut.isValid(), cut.getStatusString())

    def test_a_plate_with_a_slot_through_it_is_still_sized(self):
        """Its top touches the slot's round ends, as the slot's sides do, whose place the ends say."""
        self.block(5, 3, 0.5)
        self.slot(2.75, 1, 1.5, 0.5)
        self.boss(1.25, 1.5, 1, 0.5, 1.25)
        page = self.make(sizes="Thorough")
        self.check(page)
        self.assertIn(("Front", "DistanceY", ".500"), self.sized(page), "how thick the plate is")

    def test_a_slot(self):
        """Its width, and that both its ends are round; where its ends are."""
        self.block(4, 3, 0.5)
        self.slot(1, 1, 1.5, 0.5)
        page = self.make(sizes="Thorough")
        self.check(page)
        self.assertEqual(self.noted(page), ["2X R"])
        marks = page.Marks[1].Symbol  # the top's: a cross at each end's middle
        self.assertEqual(marks.count("<path"), 4, marks)
        self.assertEqual([s for s in self.sized(page) if s[0] == "Top"], [
            ("Top", "DistanceX", "1.000"), ("Top", "DistanceX", "2.500"), ("Top", "DistanceY", ".500"),
            ("Top", "DistanceY", "1.000"), ("Top", "DistanceY", "3.000")])

    def test_slots_of_one_size_and_corners_as_round(self):
        self.block(4, 3, 0.5)
        self.slot(1, 1, 1.5, 0.5)
        self.slot(1, 2, 1.5, 0.5)
        solid = self.body.Tip
        fillet = self.body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (solid, [f"Edge{n}" for n, e in enumerate(solid.Shape.Edges, 1)
                               if e.Curve.TypeId == "Part::GeomLine" and abs(e.tangentAt(e.FirstParameter).z) > .99
                               and min(e.CenterOfMass.x, 4 * INCH - e.CenterOfMass.x) < 1e-6])
        fillet.Radius = 0.25 * INCH
        self.doc.recompute()
        self.assertTrue(fillet.isValid(), fillet.getStatusString())
        page = self.make(sizes="Thorough")
        self.check(page)
        self.assertEqual(self.noted(page), ["4X R", "4X R.250"])
        self.one(page, "2X .500")

    def chamfer(self, size, *ends):
        """The straight edges of the part whose middles are at `ends`, cut off at 45 degrees."""
        solid = self.body.Tip
        cut = self.body.newObject("PartDesign::Chamfer", "Chamfer")
        names = [f"Edge{n}" for n, e in enumerate(solid.Shape.Edges, 1)
                 if any((e.CenterOfMass - V(*at) * INCH).Length < 0.01 for at in ends)]
        self.assertEqual(len(names), len(ends))
        cut.Base, cut.Size = (solid, names), size * INCH
        self.doc.recompute()
        self.assertTrue(cut.isValid(), cut.getStatusString())
        return cut

    def test_a_chamfer(self):
        """In one note, from outside, where its slope is seen; no sizes to its two ends."""
        self.block(4, 3, 0.5)
        cut = self.chamfer(0.125, (4, 1.5, 0.5))
        page = self.make(sizes="Thorough")
        there = self.check(page)
        self.assertEqual(self.noted(page), [".125 X 45°"])
        self.assertEqual(len(self.sized(page)), 3)
        note, = drawing.remarks(page)
        self.assertEqual(note.SourceView.Type, "Front")
        (_, tip, joint), = there.leaders
        self.assertTrue(joint[0] > tip[0] and joint[1] > tip[1], "up and out, off the corner")
        self.assertFalse(drawing.out_of_date(page))
        before = note.OriginX.Value
        cut.Size = 0.25 * INCH
        self.doc.recompute()
        self.assertEqual(self.noted(page), [".250 X 45°"])
        self.assertAlmostEqual(before - note.OriginX.Value, INCH / 16, 3, "its arrow stays on it")
        self.assertFalse(drawing.out_of_date(page))

    def test_chamfered_corners_are_said_once(self):
        self.block(4, 3, 0.5)
        self.chamfer(0.25, (0, 0, 0.25), (4, 0, 0.25), (0, 3, 0.25), (4, 3, 0.25))
        page = self.make(sizes="Thorough")
        self.check(page)
        self.assertEqual(self.noted(page), ["4X .250 X 45°"])
        self.assertEqual(drawing.remarks(page)[0].SourceView.Type, "Top")

    def test_a_chamfered_shaft(self):
        shaft = self.doc.addObject("PartDesign::Body", "Shaft")
        rod = shaft.newObject("PartDesign::AdditiveCylinder", "Rod")
        rod.Radius, rod.Height = 0.5 * INCH, 3 * INCH
        rod.Placement.Rotation = FreeCAD.Rotation(V(0, 1, 0), 90)
        self.doc.recompute()
        cut = shaft.newObject("PartDesign::Chamfer", "Chamfer")
        cut.Base = rod, [f"Edge{n}" for n, e in enumerate(rod.Shape.Edges, 1) if e.Curve.TypeId == "Part::GeomCircle"]
        cut.Size = 0.0625 * INCH
        self.doc.recompute()
        page = self.make([shaft], sizes="Thorough")
        self.check(page)
        self.assertEqual((self.noted(page), self.sized(page)), (["2X .062 X 45°"], [
            ("Front", "DistanceX", "3.000"), ("Front", "DistanceY", "⌀1.000")]))

    def test_a_slope(self):
        """Too large for a chamfer, or not at 45 degrees: where it starts and ends."""
        self.block(4, 3, 2)
        sketch = self.body.newObject("Sketcher::SketchObject", "Slope")
        sketch.AttachmentSupport, sketch.MapMode = (self.body.Origin.OriginFeatures[4], [""]), "FlatFace"  # XZ
        spots = [(1, 2), (4, 2), (4, 0.5)]
        for a, b in zip(spots, spots[1:] + spots[:1]):
            sketch.addGeometry(Part.LineSegment(V(a[0] * INCH, a[1] * INCH, 0), V(b[0] * INCH, b[1] * INCH, 0)))
        cut = self.body.newObject("PartDesign::Pocket", "Cut")
        cut.Profile, cut.Type, cut.Midplane = sketch, "ThroughAll", True
        self.doc.recompute()
        self.assertTrue(cut.isValid(), cut.getStatusString())
        page = self.make(sizes="Thorough")
        self.check(page)
        self.assertEqual([s for s in self.sized(page) if s[0] == "Front"], [
            ("Front", "DistanceX", "1.000"), ("Front", "DistanceX", "4.000"), ("Front", "DistanceY", ".500"),
            ("Front", "DistanceY", "2.000")])

    def test_a_taper(self):
        """A cone: how wide at each end."""
        pin = self.doc.addObject("PartDesign::Body", "Pin")
        cone = pin.newObject("PartDesign::AdditiveCone", "Cone")
        cone.Radius1, cone.Radius2, cone.Height = 0.75 * INCH, 0.25 * INCH, 2 * INCH
        self.doc.recompute()
        page = self.make([pin], sizes="Thorough")
        self.check(page)
        self.assertEqual([s[2] for s in self.sized(page)], ["⌀.500", "⌀1.500", "2.000"])

    def test_a_pockets_depth(self):
        """Its floor is out of sight from every side: said where it is seen, from above, and never to a dashed line."""
        self.block(4, 3, 0.75)
        pocket = self.box("Pocket", (1.5, 1, 1), (0.5, 0.5, 0.5))
        page = self.make(sizes="Thorough")
        self.check(page)
        self.assertEqual(self.noted(page), ["↧.250"])
        self.assertEqual([s for s in self.sized(page) if s[0] == "Front"], [
            ("Front", "DistanceX", "4.000"), ("Front", "DistanceY", ".750")])
        self.assertEqual(drawing.remarks(page)[0].SourceView.Type, "Top")
        pocket.Placement.Base.z = 0.25 * INCH
        self.doc.recompute()
        self.assertEqual((self.noted(page), drawing.out_of_date(page)), (["↧.500"], False))

    def test_pockets_as_deep_are_said_once(self):
        self.block(4, 3, 0.75)
        self.box("Pocket", (1, 1, 1), (0.5, 0.5, 0.5))
        self.box("Other", (1, 1, 1), (2.5, 0.5, 0.5))
        self.box("Deeper", (1, 0.5, 1), (1.5, 2, 0.25))
        page = self.make(sizes="Thorough")
        self.check(page)
        self.assertEqual(self.noted(page), ["2X ↧.250", "↧.500"])

    def test_a_place_is_given_in_one_view(self):
        """Two shoulders in line, one seen best from above and one from the front: one size says both."""
        self.block(4, 3, 1)
        self.box("Front", (2, 1, 1), (2, -0.5, 0.5))
        self.box("Top", (1, 1, 1), (2, 1.5, 0.5))
        page = self.make(sizes="Thorough")
        self.check(page)
        self.assertEqual([s[2] for s in self.sized(page) if s[1] == "DistanceX"].count("2.000"), 1, self.sized(page))

    def test_nothing_is_sized_to_a_line_out_of_sight(self):
        """Every size's two ends are on a line that is drawn in full."""
        self.bracket()
        self.box("Pocket", (1, 0.5, 1), (1.5, 2, 0.5))
        self.box("Notch", (1, 0.5, 1), (1.5, 3.75, 0.5))
        page = self.make(sizes="Thorough")
        self.check(page)
        for size in drawing.sizes(page):
            view, names = size.References2D[0]
            if size.Label.startswith("Hole") or not names[0].startswith("Vertex"):
                continue
            ends = [v.Point for e in view.getVisibleEdges(True) for v in e.Vertexes]
            for name in names:
                at = view.getVertexBySelection(name).Point * view.Scale
                with self.subTest(size=size.getText(True), view=view.Type):
                    self.assertTrue(any((at - end).Length < 0.01 for end in ends), "out of sight")

    def test_a_counterbores_arrow_is_at_its_outer_circle(self):
        self.bracket()
        page = self.make(sizes="Thorough")
        note = self.one(page, "⌀.266 THRU\n⌴⌀.440 ↧.500")
        edge = note.References2D[0][0].getEdgeByIndex(int(note.References2D[0][1][0][4:]))
        self.assertAlmostEqual(edge.Curve.Radius, 0.22 * INCH, 4)

    def test_two_things_in_line_share_a_size(self):
        """A slot's end over a pocket's side: the pocket's, hidden in the front, moves to the top, where the slot's is."""
        self.block(6, 4, 0.75)
        self.boss(1.5, 2.5, 1.25, 0.75, 1.5)
        self.slot(3, 0.875, 1.5, 0.5)
        self.box("Pocket", (1.25, 0.75, 1), (3.25, 2.5, 0.5))
        page = self.make(sizes="Thorough")
        self.check(page)
        self.assertEqual(self.sized(page).count(("Top", "DistanceX", "4.500")), 1, self.sized(page))

    def test_notes_go_up_where_there_is_room_to_make(self):
        """The sheet's spare height goes over the top's notes first."""
        self.block(6, 4, 0.75)
        self.boss(1.5, 2.5, 1.25, 0.75, 1.5)
        self.bore(1.5, 2.5, 0.5)
        self.slot(3, 0.875, 1.5, 0.5)
        self.box("Pocket", (1.25, 0.75, 1), (3.25, 2.5, 0.5))
        there = self.check(self.make(sizes="Thorough"))
        self.assertEqual(len(there.leaders), 3)
        self.assertTrue(all(joint[1] > tip[1] for _, tip, joint in there.leaders), there.leaders)

    def a_part(self, n):
        """Random: what was put in it, [(what, inches)]."""
        pick = random.Random(n)

        def eighths(low, high):
            return round(pick.uniform(low, high) * 8) / 8

        long, deep, high = eighths(3, 7), eighths(2.5, 4.5), eighths(0.375, 1.5)
        self.block(long, deep, high)
        put, taken = [("long", long), ("deep", deep), ("high", high)], []

        def spot(reach):
            for _ in range(40):
                x, y = eighths(reach + 0.15, long - reach - 0.15), eighths(reach + 0.15, deep - reach - 0.15)
                if all(math.dist((x, y), at) > reach + other + 0.15 for at, other in taken):
                    taken.append(((x, y), reach))
                    return x, y
            return None

        for _ in range(pick.randint(1, 3)):
            across, blind = pick.choice((0.25, 0.266, 0.3125, 0.5)), pick.random() < 0.3
            if at := spot(across / 2):
                self.bore(*at, across, low=high / 2 if blind else -1)
                put += [("hole", across), ("hole x", at[0]), ("hole y", at[1])] + [("hole deep", high / 2)] * blind
        if pick.random() < 0.6 and (at := spot(0.5)):
            up = high + eighths(0.25, 1)
            self.boss(*at, 1, 0, up)
            put += [("boss", 1), ("boss x", at[0]), ("boss y", at[1]), ("boss high", up)]
        if pick.random() < 0.6 and (at := spot(0.5)):
            self.box("Pocket", (0.75, 0.5, high), (at[0] - 0.375, at[1] - 0.25, high * 0.6))
            put += [("pocket x", at[0] - 0.375), ("pocket x", at[0] + 0.375), ("pocket y", at[1] - 0.25),
                    ("pocket y", at[1] + 0.25), ("pocket deep", high * 0.4)]
        if pick.random() < 0.6 and (at := spot(0.75)):
            self.slot(at[0] - 0.5, at[1], 1, 0.375)
            put += [("slot x", at[0] - 0.5), ("slot x", at[0] + 0.5), ("slot y", at[1]), ("slot", 0.375)]
        return put

    def test_all_that_was_put_in_a_part_is_on_its_sheet(self):
        for n in range(12):
            if n:
                self.setUp()
            with self.subTest(part=n):
                put = self.a_part(n)
                page = self.make(sizes="Thorough", sheet="Tabloid")
                self.check(page, angles=(14, 76))
                said = " ".join([size.getText(True) for size in drawing.sizes(page)] + self.noted(page))
                given = [float(number) for number in re.findall(r"\d*\.\d+", said)]
                missing = [one for one in put if not any(abs(one[1] - number) < 0.0011 for number in given)]
                self.assertEqual(missing, [], f"{put}: {said}")


if __name__ == "__main__":
    import unittest

    unittest.main()
