# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a drawing's views go and at what scale (PLAN 7.1, docs/adr/0045; studio.services.drawing_layout)."""

import itertools
import random
import unittest

from studio.services import drawing_layout as layout

LETTER = layout.SHEETS["Letter"]


def boxes(placed):
    """{view: (x0, y0, x1, y1)} on the sheet."""
    return {n: (v.x - v.width / 2, v.y - v.height / 2, v.x + v.width / 2, v.y + v.height / 2)
            for n, v in placed.views.items()}


class Laid(unittest.TestCase):
    def check(self, placed, sheet):
        x0, y0, x1, y1 = sheet.area
        found = boxes(placed)
        for name, (a, b, c, d) in found.items():
            self.assertTrue(a >= x0 - 1e-6 and b >= y0 - 1e-6 and c <= x1 + 1e-6 and d <= y1 + 1e-6, f"{name} is off")
        for (n, p), (m, q) in itertools.combinations(found.items(), 2):
            apart = p[2] <= q[0] or q[2] <= p[0] or p[3] <= q[1] or q[3] <= p[1]
            self.assertTrue(apart, f"{n} over {m}")

    def test_never_over_each_other_or_off_the_sheet(self):
        """PLAN 7, for parts of any size and shape."""
        random.seed(7)
        for n in range(3000):
            size = tuple(10 ** random.uniform(-0.5, 4) for _ in range(3))
            sheet = random.choice(list(layout.SHEETS.values()))
            placed = layout.arrange(size, sheet, right=random.random() < .7, sizes=random.random() < .7,
                                    inches=random.random() < .5)
            with self.subTest(n=n, size=size, sheet=sheet.name):
                self.check(placed, sheet)

    def test_the_largest_standard_scale_that_fits(self):
        for inches, size in itertools.product((True, False), ((152.4, 101.6, 12.7), (20, 10, 5), (900, 400, 300))):
            with self.subTest(inches=inches, size=size):
                placed = layout.arrange(size, LETTER, inches=inches)
                scales = layout.scales(inches)
                self.assertIn(placed.scale, scales)
                larger = [s for s in scales if s > placed.scale]
                if larger:
                    self.assertFalse(layout.fits(size, LETTER, min(larger)))

    def test_views_line_up(self):
        """Third angle: the top above the front, the right side beside it."""
        placed = layout.arrange((60, 40, 20), LETTER).views
        self.assertAlmostEqual(placed["Top"].x, placed["Front"].x)
        self.assertAlmostEqual(placed["Right"].y, placed["Front"].y)
        self.assertGreater(placed["Top"].y, placed["Front"].y)
        self.assertGreater(placed["Right"].x, placed["Front"].x)

    def test_first_angle(self):
        placed = layout.arrange((60, 40, 20), LETTER, third_angle=False).views
        self.assertLess(placed["Top"].y, placed["Front"].y)
        self.assertLess(placed["Right"].x, placed["Front"].x)
        self.check(layout.arrange((60, 40, 20), LETTER, third_angle=False), LETTER)

    def test_room_for_sizes(self):
        """Between the views, left of the top and under the right side, inside the sheet."""
        placed = layout.arrange((152.4, 101.6, 12.7), LETTER, sizes=True)
        front = boxes(placed)["Front"]
        self.assertGreaterEqual(front[0] - LETTER.area[0], layout.ROOM - 1e-6)
        self.assertGreaterEqual(front[1] - LETTER.area[1], layout.ROOM - 1e-6)
        top = boxes(placed)["Top"]
        self.assertGreaterEqual(top[1] - front[3], layout.ROOM - 1e-6)

    def test_more_rows_of_sizes_get_more_room(self):
        """PLAN 7.3: each side as deep as the rows it holds, over parts of any size; nothing over another."""
        random.seed(8)
        for n in range(500):
            size = tuple(10 ** random.uniform(0, 3.5) for _ in range(3))
            sheet = random.choice(list(layout.SHEETS.values()))
            rows = {key: random.randint(0, 9) for key in layout.SIDES}
            rooms = layout.rooms(layout.trimmed(rows, sheet))
            placed = layout.arrange(size, sheet, right=random.random() < .7, sizes=rooms)
            with self.subTest(n=n, size=size, sheet=sheet.name, rows=rows):
                self.check(placed, sheet)
        rooms = layout.rooms({("Front", "X"): 3, ("Top", "X"): 2})
        placed = layout.arrange((152.4, 101.6, 12.7), layout.SHEETS["ANSI_C"], sizes=rooms)
        front, top = boxes(placed)["Front"], boxes(placed)["Top"]
        self.assertGreaterEqual(top[1] - front[3], 2 * layout.ROOM + 3 * layout.ROW - 1e-6, "the front's are over it")

    def test_rows_the_sheet_has_no_room_for(self):
        """The longest side gives first; a larger sheet holds more."""
        rows = {("Front", "X"): 4, ("Top", "X"): 30, ("Top", "Y"): 3}
        small, large = layout.trimmed(rows, LETTER), layout.trimmed(rows, layout.SHEETS["ANSI_D"])
        self.assertEqual((small["Front", "X"], small["Top", "Y"]), (4, 3))
        self.assertTrue(1 <= small["Top", "X"] < large["Top", "X"] <= 30, (small, large))
        self.assertEqual(layout.trimmed({("Front", "X"): 2}, LETTER), {("Front", "X"): 2})

    def test_numbers_clear_of_each_other(self):
        """Sizes from one corner, rows beside a view: no number on another, nor on a line out to a farther row; each in
        its own line (ASME Y14.5 staggers them), its arrows outside where only the number fits, or past them where not
        even that does."""
        random.seed(9)
        for n in range(400):
            way, level = random.choice("XY"), random.random() < .7
            pitch = layout.LEVEL_ROW if level and way == "Y" else layout.ROW
            ends = sorted(random.uniform(3, 150) for _ in range(random.randint(1, 6)))
            lines = [layout.Line(0, end, -(10.5 + pitch * row), 14.5) for row, end in enumerate(ends)]
            spots = layout.numbers(lines, way, level)
            with self.subTest(n=n, way=way, level=level, ends=ends):
                boxes = [layout.number_box(line, at, way, level) for line, at in zip(lines, spots)]
                for (a, b, w, h), (c, d, u, v) in itertools.combinations(boxes, 2):
                    self.assertTrue(abs(a - c) >= (w + u) / 2 or abs(b - d) >= (h + v) / 2, (boxes, spots))
                half = 14.5 / 2 if way == "X" or not level else layout.HIGH / 2
                for line, at, end in zip(lines, spots, ends):
                    if end < 2 * half:
                        self.assertFalse(0 < at < end, "no room there")
                    elif 0 < at < end and end < layout.need(line, way, level):
                        self.assertAlmostEqual(at, end / 2, msg="between its arrows")
                        self.assertTrue(layout.arrows_out(line, at, way, level))
                    for farther in lines:
                        if farther.out < line.out:
                            self.assertGreaterEqual(min(abs(at - farther.low), abs(at - farther.high)), half)

    def test_a_number_alone_is_in_the_middle(self):
        self.assertEqual(layout.numbers([layout.Line(-30, 30, -10.5, 14.5)], "X", True), [0])
        self.assertLess(layout.numbers([layout.Line(-5, 5, -10.5, 14.5)], "X", True)[0], -12)

    def test_a_number_with_air_beside_it_is_between_arrows_from_outside(self):
        """Half an inch at full size, .500: TechDraw takes it for too wide, with its air, and turns the arrows itself."""
        self.assertGreater(abs(layout.numbers([layout.Line(-6.35, 6.35, -10.5, 10.85)], "X", True)[0]), 12)
        self.assertEqual(layout.numbers([layout.Line(-7.5, 7.5, -10.5, 10.85)], "X", True), [0])
        self.assertEqual(layout.numbers([layout.Line(-3.175, 3.175, -10.5, 10.85)], "Y", True), [0], "one above its line")

    def test_a_number_off_the_next_one_stays_between_its_ends_if_it_can(self):
        """Two heights side by side, both with their number low: the longer one's goes up, its arrows outside."""
        lines = [layout.Line(0, 12.2, -20, 10.9), layout.Line(0, 17.9, -30.4, 10.9)]
        near, far = layout.numbers(lines, "Y", True)
        self.assertAlmostEqual(near, 6.1)
        self.assertGreaterEqual(far, near + layout.HIGH)
        self.assertLessEqual(far, 17.9 - layout.HIGH / 2)
        self.assertTrue(layout.arrows_out(lines[1], far, "Y", True), "no room over it for an arrow")
        self.assertFalse(layout.arrows_out(lines[1], 8.95, "Y", True), "in its middle there is")

    def test_numbers_off_what_is_there(self):
        """One across, one up, both too short for their numbers, at the same corner."""
        line = layout.Line(0, 8, -10.5, 14.5)
        across = layout.numbers([line], "X", True)[0]
        taken = [layout.number_box(line, across, "X", True)]
        up = layout.numbers([line], "Y", True, taken)[0]
        (a, b, w, h), (c, d, u, v) = taken[0], layout.number_box(line, up, "Y", True)
        self.assertTrue(abs(a - c) >= (w + u) / 2 or abs(b - d) >= (h + v) / 2)

    def test_a_number_makes_way_for_the_next_with_no_other(self):
        """Beside a 3 in plate: both on two lines, .875's with nowhere to go but between its ends."""
        said = {0.75: ".750\n[3/4]", 0.875: ".875\n[7/8]", 1.75: "1.750\n[1 3/4]", 2.0: "2.000", 2.5: "2.500\n[2 1/2]", 3.0: "3.000"}
        out = [0, *itertools.accumulate(layout.gaps("Y", True, list(said.values())))]
        lines = [layout.Line(0, at * 25.4, -12 - far, layout.wide(text), layout.high(text)) for far, (at, text) in zip(out, said.items())]
        taken = [(-26, -11, 30, 6)]  # a size's under the view, out past its start
        boxes = [layout.number_box(line, at, "Y", True) for line, at in zip(lines, layout.numbers(lines, "Y", True, taken))]
        for one, other in itertools.combinations(boxes + taken, 2):
            self.assertFalse(abs(one[0] - other[0]) < (one[2] + other[2]) / 2 and abs(one[1] - other[1]) < (one[3] + other[3]) / 2,
                             (one, other))

    def test_notes_make_way_for_the_one_with_no_other(self):
        """A view with its sizes to the left and no room over it. The low hole's leader, drawn first, runs up across the
        only way the high one's has."""
        ways = tuple(itertools.product((1, -1), repeat=2))
        ground = layout.Ground((0, 0, 260, 200), views=[(60, 60, 140, 197)], sizes=[((50, 60), (50, 197))])
        low, high = ([(75, y, 2, ways)] for y in (85, 182))
        notes = [(low, "⌀.375 THRU", layout.JOINT, False), (high, "⌀.250 THRU", layout.JOINT, False)]
        first = layout.float_note(*notes[0][:2], ground)
        self.assertGreater(first[1], 120, "up")
        found = layout.float_notes(notes, ground)
        self.assertNotIn(None, found)
        (one, two) = (spot[3] for spot in found)
        self.assertFalse(layout._crossing(one, two))
        self.assertEqual([one[0][1] < 100, two[0][1] > 170], [True, True], "in the order they were given")
        self.assertEqual((ground.words, ground.leaders), ([], []), "nothing is put down yet")

    def test_a_note_is_off_the_end_of_anothers_leader(self):
        """.250 [1/4] started a millimeter past where the leader of ⌀.500 turned down to its hole: it read as one line."""
        random.seed(3)
        for n in range(150):
            view = (90, 70, 190, 130)
            ground = layout.Ground((10, 40, 270, 205), views=[view])
            ways = tuple(itertools.product((1, -1), repeat=2))
            said = [random.choice(("⌀.500 [1/2] THRU", "↧.250 [1/4]", "⌀.315 [8 mm]\n↧.250 [1/4]")) for _ in range(4)]
            notes = [([(random.uniform(95, 185), random.uniform(75, 125), 3, ways)], one, layout.JOINT, False) for one in said]
            found = layout.float_notes(notes, ground)
            boxes = [spot and (spot[0] - layout.wide(one) / 2 - 1.4, spot[1] - layout.high(one) / 2 - 1.4,
                               spot[0] + layout.wide(one) / 2 + 1.4, spot[1] + layout.high(one) / 2 + 1.4) for spot, one in zip(found, said)]
            for a, b in itertools.permutations(range(4), 2):
                if found[a] and found[b]:
                    with self.subTest(n=n, said=(said[a], said[b])):
                        self.assertFalse(layout._in_box(found[a][3], boxes[b]))

    def test_notes_with_no_room_for_all(self):
        ground = layout.Ground((0, 0, 100, 60), views=[(20, 10, 90, 50)])
        ways = tuple(itertools.product((1, -1), repeat=2))
        self.assertEqual(layout.float_notes([([(50, 30, 2, ways)], "⌀.375 THRU", 3, False)] * 2, ground), [None, None])
        self.assertEqual(layout.float_notes([], ground), [])

    def test_a_label_finds_a_clear_spot(self):
        """Up and to the right of its circle, or the next way round that is free."""
        free = layout.clear_spot((0, 0), 5, (20, 5), [], [], (-100, -100, 100, 100))
        self.assertGreater(free[0], 5)
        self.assertGreater(free[1], 5)
        across = [(n / 2 - 40, y) for n in range(160) for y in (4, 9, 16, 25, 36)]  # lines all over but far above
        crowded = layout.clear_spot((0, 0), 5, (20, 5), across, [], (-100, -100, 100, 100))
        self.assertGreater(abs(crowded[0]), 10, "over or under its circle: the leader would run through the words")
        outline = [(30, n * 1.5 - 60) for n in range(80)]
        beside = layout.clear_spot((0, 0), 5, (40, 5), outline, [], (-25, -100, 200, 100))
        self.assertGreater(beside[0], 50, "over the part's outline, with room beside it")
        wall = [(free[0], free[1])]
        other = layout.clear_spot((0, 0), 5, (20, 5), wall, [], (-100, -100, 100, 100))
        self.assertFalse(abs(other[0] - free[0]) < 10 and abs(other[1] - free[1]) < 2.5, "over the line there")
        third = layout.clear_spot((0, 0), 5, (20, 5), [], [(free[0], free[1], 20, 5)], (-100, -100, 100, 100))
        self.assertFalse(abs(third[0] - free[0]) < 20 and abs(third[1] - free[1]) < 5, "over the label there")

    def test_the_picture_is_not_larger_than_the_views(self):
        placed = layout.arrange((60, 40, 20), LETTER)
        self.assertLessEqual(placed.views["Picture"].scale, placed.scale)
        self.assertGreater(placed.views["Picture"].width, 20, "large enough to see")

    def test_a_scale_in_words(self):
        self.assertEqual([layout.said(s) for s in (1.0, 0.5, 2.0, 1 / 24)], ["1:1", "1:2", "2:1", "1:24"])
