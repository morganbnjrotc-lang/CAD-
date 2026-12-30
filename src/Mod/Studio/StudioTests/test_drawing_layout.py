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
        """Left of the front and under it, inside the sheet."""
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
        self.assertGreaterEqual(front[1] - layout.SHEETS["ANSI_C"].area[1], layout.ROOM + 2 * layout.ROW - 1e-6)
        self.assertGreaterEqual(top[1] - front[3], layout.ROOM + layout.ROW - 1e-6)

    def test_rows_the_sheet_has_no_room_for(self):
        """The longest side gives first; a larger sheet holds more."""
        rows = {("Front", "X"): 4, ("Top", "X"): 30, ("Top", "Y"): 3}
        small, large = layout.trimmed(rows, LETTER), layout.trimmed(rows, layout.SHEETS["ANSI_D"])
        self.assertEqual((small["Front", "X"], small["Top", "Y"]), (4, 3))
        self.assertTrue(1 <= small["Top", "X"] < large["Top", "X"] <= 30, (small, large))
        self.assertEqual(layout.trimmed({("Front", "X"): 2}, LETTER), {("Front", "X"): 2})

    def test_a_label_finds_a_clear_spot(self):
        """Up and to the right of its circle, or the next way round that is free."""
        free = layout.clear_spot((0, 0), 5, (20, 5), [], [], (-100, -100, 100, 100))
        self.assertGreater(free[0], 5)
        self.assertGreater(free[1], 5)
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
