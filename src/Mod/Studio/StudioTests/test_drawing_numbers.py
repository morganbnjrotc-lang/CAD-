# SPDX-License-Identifier: LGPL-2.1-or-later
"""How a drawing writes its numbers (PLAN 7.7, docs/adr/0045; studio.services.drawing_numbers): three decimals in inches
as ever, two as classes teach, or the best fit: with the fraction or the metric size a size is close to."""

import os
import tempfile

import FreeCAD

from StudioTests.test_drawing_asme import INCH, _Block
from StudioTests.test_drawing_rules import _Rules
from StudioTests.test_flat_pattern import Kept
from studio.services import drawing, drawing_layout, drawing_numbers, flat_drawing
from studio.services.drawing_numbers import BEST, TWO, USUAL, Numbers


class CloseTo(_Block):
    """What the second measure is, and that FreeCAD's sizes and Studio's notes say the same."""

    def test_on_a_sheet_in_inches(self):
        for inches, said in ((0.125, "1/8"), (1.5, "1 1/2"), (17 / 64, "17/64"), (0.3135, "5/16"), (0.37, ""), (2, ""), (0.4, ""),
                             (8 / INCH, "8 mm"), (2.5 / INCH, "2.5 mm"), (1.3, ""), (0.65, ""), (0.0005, ""), (0.844, "27/32"),
                             (5.5 / INCH, "5.5 mm"), (20.51 / INCH, ""), (20.5 / INCH, "20.5 mm"), (0.8285, "")):
            with self.subTest(inches=inches):
                self.assertEqual(drawing_numbers.close_to(inches * INCH, True), said)

    def test_on_one_in_millimeters(self):
        for value, said in ((12.7, "1/2"), (50.8, "2"), (3.175, "1/8"), (50, ""), (8, ""), (12.25, ""), (0.01, "")):
            with self.subTest(value=value):
                self.assertEqual(drawing_numbers.close_to(value, False), said)

    def test_a_round_number_of_inches_has_none(self):
        """1.3 in is a hair from 33 mm by chance."""
        said = {n: drawing_numbers.close_to(n * INCH / 20, True) for n in range(1, 401)}
        self.assertEqual({n / 20: said[n] for n in said if said[n] and n % 5}, {}, "no quarter of an inch")
        self.assertEqual([said[n] for n in (5, 10, 15, 20, 25)], ["1/4", "1/2", "3/4", "", "1 1/4"])

    def test_in_words(self):
        for numbers, value, said in ((Numbers(True), 3.175, ".125"), (Numbers(True, TWO), 6.35, ".25"), (Numbers(True, TWO), 3.175, ".12"),
                                     (Numbers(True, BEST), 3.175, ".125 [1/8]"), (Numbers(True, BEST), 10.16, ".400"),
                                     (Numbers(False), 12.7, "12.7"), (Numbers(False, BEST), 12.7, "12.7 [1/2]")):
            with self.subTest(numbers=numbers, value=value):
                self.assertEqual(numbers.said(value), said)
        self.assertEqual(Numbers(True, BEST).said(3.175, under=True), ".125\n[1/8]")

    def test_sizes_and_notes_say_the_same(self):
        """FreeCAD writes a size's number, Studio a hole's."""
        pages = {numbers: self.make(sizes="Basic", sheet="Tabloid" if numbers.inches else "A3", inches=numbers.inches, numbers=numbers.kind)
                 for numbers in (Numbers(True, TWO), Numbers(True, BEST), Numbers(False, BEST))}
        for value in (3.175, 3.2, 8, 8.02, 8.03, 10.16, 17 / 64 * INCH, 33.02, 40.5, 50, 50.8, 51, 63.5, 74.6, 127):
            self.plate.Length = value
            self.doc.recompute()
            for numbers, page in pages.items():
                with self.subTest(value=value, numbers=numbers):
                    self.assertEqual(drawing.sizes(page)[0].getText(True), numbers.said(value))


class OnASheet(_Rules):
    """A bracket's drawing each way."""

    def draw(self, **settings):
        page = self.make(sizes="Thorough", **settings)
        self.doc.recompute()
        return page

    def said(self, page):
        self.doc.recompute()
        return {size.getText(True) for size in drawing.sizes(page)} | {note.Text for note in drawing.remarks(page)}

    def test_three_decimals_until_someone_says_otherwise(self):
        self.bore(1, 1, 0.25)
        page = self.draw()
        self.assertEqual(page.Numbers, USUAL)
        self.assertEqual(self.said(page), {"4.000", "3.000", "1.000", "⌀.250 THRU"})

    def test_two_decimals(self):
        self.bore(1, 1.125, 0.25, low=0.5)
        page = self.draw(numbers=TWO)
        self.assertEqual(self.said(page), {"4.00", "3.00", "1.00", "1.12", "⌀.25 ↧.50"})
        self.plate.Length = 5.5 * INCH
        self.assertIn("5.50", self.said(page), "they follow the part")

    def test_the_best_fit(self):
        self.bore(1, 1.125, 0.25, low=0.5)
        self.bore(3, 1.125, 8 / INCH)
        page = self.draw(numbers=BEST)
        self.assertEqual(self.said(page), {"4.000", "3.000", "1.000", "1.125\n[1 1/8]", "⌀.250 [1/4]\n↧.500 [1/2]", "⌀.315 [8 mm] THRU"})
        self.plate.Length, self.plate.Height = 5.5 * INCH, 1.3 * INCH
        said = self.said(page)
        self.assertIn("5.500 [5 1/2]", said, "it follows the part")
        self.assertIn("1.300", said, "and goes when there is none")

    def test_changed_later(self):
        self.bore(1, 1, 0.25)
        page = self.draw()
        for kind, hole in ((BEST, "⌀.250 [1/4] THRU"), (TWO, "⌀.25 THRU"), (USUAL, "⌀.250 THRU")):
            with self.subTest(kind=kind):
                drawing.set_numbers(page, kind)
                self.assertIn(hole, self.said(page))
                self.assertEqual(page.Numbers, kind)
        with self.assertRaises(ValueError):
            drawing.set_numbers(page, "Roman")

    def test_a_drawing_from_before(self):
        """It has no such choice yet."""
        self.bore(1, 1, 0.25)
        page = self.draw()
        page.removeProperty("Numbers")
        page.Notes.removeProperty("Numbers")
        self.plate.Length = 5 * INCH
        self.assertEqual(self.said(page), {"5.000", "3.000", "1.000", "⌀.250 THRU"})
        drawing.set_numbers(page, TWO)
        self.assertEqual(self.said(page), {"5.00", "3.00", "1.00", "⌀.25 THRU"})

    def test_what_the_brackets_are_is_in_the_title_block(self):
        page = self.draw()
        units = lambda: dict(page.Template.EditableTexts)["Units"]  # noqa: E731
        self.assertEqual(units(), "DIMENSIONS ARE IN INCHES")
        drawing.set_numbers(page, BEST)
        self.assertEqual(units(), "DIMENSIONS ARE IN INCHES, [ ] FOR REFERENCE")
        drawing.set_numbers(page, TWO)
        self.assertEqual(units(), "DIMENSIONS ARE IN INCHES")
        page.Template.EditableTexts = {**page.Template.EditableTexts, "Units": "INCHES"}
        drawing.set_numbers(page, BEST)
        self.assertEqual(units(), "INCHES", "their own words stay")
        self.assertEqual(dict(self.make(sheet="A4", inches=False, numbers=BEST).Template.EditableTexts)["Units"],
                         "DIMENSIONS ARE IN MILLIMETERS, [ ] IN INCHES")

    def their_plate(self):
        """The user's try (2027-01-02): a plate with a boss, a slot, a pocket and a chamfer, then one more hole beside it all."""
        self.plate.Length, self.plate.Width, self.plate.Height = 6 * INCH, 4 * INCH, 0.75 * INCH
        boss = self.body.newObject("PartDesign::AdditiveCylinder", "Boss")
        boss.Radius, boss.Height = 0.625 * INCH, 1.5 * INCH
        boss.Placement.Base = FreeCAD.Vector(1.5 * INCH, 2.5 * INCH, 0)
        self.bore(1.5, 2.5, 0.5)
        self.box("Slot", (1.5, 0.5, 2), (3, 0.625, -0.5))
        self.box("Pocket", (1.25, 0.75, 1), (3.25, 2.5, 0.5))
        return lambda: self.bore(1.5, 20.52 / INCH, 8 / INCH, low=0.5)

    def test_one_more_hole_on_a_letter_sheet(self):
        """It went from 1:2 to 1:4, one size left out and one number on another, when what three decimals say had room."""
        one_more = self.their_plate()
        page = self.draw(numbers=BEST)
        self.check(page, angles=(14, 76))
        one_more()
        drawing.lay_out(page)
        self.check(page, angles=(14, 76))
        said, scale = self.said(page), page.Scale
        for words in ("⌀.315 [8 mm]\n↧.250 [1/4]", "⌀.500 [1/2] THRU", "⌀1.250 [1 1/4]", ".808"):
            self.assertIn(words, said)
        drawing.set_numbers(page, USUAL)
        self.check(page, angles=(14, 76))
        self.assertAlmostEqual(scale, page.Scale)

    def test_brackets_make_way(self):
        """A full Letter sheet: no smaller, and nothing left out, for the sake of them; where things are goes without
        first. On a larger sheet all have theirs."""
        self.plate.Length, self.plate.Width, self.plate.Height = 4.625 * INCH, 3.875 * INCH, 0.625 * INCH
        for x, y, across in ((1, 2, .5), (.75, .75, .5), (.625, 3, .5), (1.875, 3.125, .5), (2.25, 3.5, .25)):
            self.bore(x, y, across)
        page = self.draw()
        scale = page.Scale
        self.assertEqual(list(page.Plain), [])
        drawing.set_numbers(page, BEST)
        self.check(page, angles=(14, 76))
        self.assertAlmostEqual(page.Scale, scale)
        self.assertEqual(list(page.Plain), [drawing.PLACES])
        said = self.said(page)
        for words in ("4X ⌀.500 [1/2] THRU", "⌀.250 [1/4] THRU", "4.625 [4 5/8]", "3.125"):
            self.assertIn(words, said)
        drawing.lay_out(page, sheet="Tabloid")
        self.assertEqual(list(page.Plain), [])
        self.assertIn("3.125\n[3 1/8]", self.said(page))

    def test_by_the_class_rules(self):
        """Wider numbers, those beside a view on two lines: still none on anything."""
        self.bracket()
        for kind in (TWO, BEST):
            for sheet, inches in (("Tabloid", True), ("A3", False)):
                if inches or kind == BEST:
                    with self.subTest(kind=kind, sheet=sheet):
                        self.check(self.make(sizes="Thorough", sheet=sheet, inches=inches, numbers=kind), angles=(14, 76))

    def test_in_millimeters_a_short_heights_number_has_room_over_the_front(self):
        """It is the highest view there, its number along its line past the end."""
        self.plate.Length, self.plate.Width, self.plate.Height = 3.875 * INCH, 3.125 * INCH, 1.25 * INCH
        self.box("Step", (1.875, 5.125, 1.25), (3, -1, 0.625))
        self.bore(1.25, 1.375, 0.25)
        self.bore(0.75, 0.625, 0.3125)
        self.check(self.make(sizes="Thorough", sheet="A4", inches=False, numbers=BEST), angles=(14, 76))

    def test_a_note_is_off_the_end_of_a_line_out(self):
        """The line out to a size runs on a little past it, into the words of a hole's note that were there."""
        self.plate.Length, self.plate.Width, self.plate.Height = 2.25 * INCH, 1.625 * INCH, 1.25 * INCH
        self.box("Step", (1.625, 3.625, 1.25), (1.625, -1, 0.625))
        self.bore(0.625, 1, 0.5, low=0.625)
        self.check(self.draw(sheet="Tabloid", numbers=BEST), angles=(14, 76))

    def test_overall_sizes_only(self):
        """Theirs are two lines, too."""
        self.plate.Length, self.plate.Width, self.plate.Height = 10.25 * INCH, 7.25 * INCH, 0.375 * INCH
        self.doc.recompute()
        for sheet, inches in (("Letter", True), ("A4", False)):
            with self.subTest(sheet=sheet):
                self.check(self.make(sizes="Basic", sheet=sheet, inches=inches, numbers=BEST))

    def test_a_row_of_wide_ones_beside_a_view(self):
        """The next row's line is clear of them."""
        for n in range(4):
            self.bore(0.5 + n * 0.9, 0.3 + n * 41 / 64, 0.25)
        page = self.draw(numbers=BEST, sheet="Tabloid")
        beside = [size for size in drawing.sizes(page) if size.Type == "DistanceY" and size.References2D[0][0].Type == "Top"]
        self.assertGreater(len(beside), 3)
        out = sorted(abs(size.X.Value) for size in beside)
        wide = max(drawing_layout.wide(size.getText(True)) for size in beside)
        self.assertGreater(min(b - a for a, b in zip(out, out[1:])), wide / 2 + 1)
        self.check(page, angles=(14, 76))

    def test_saved_and_read_back(self):
        self.bore(1, 1, 0.25)
        self.draw(numbers=BEST)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "Saved.FCStd")
            self.doc.saveAs(path)
            FreeCAD.closeDocument(self.doc.Name)
            self.doc = FreeCAD.openDocument(path)
            page = next(o for o in self.doc.Objects if drawing.is_drawing(o))
            self.doc.getObject("Plate").Length, self.doc.getObject("Cut").Radius = 4.5 * INCH, 0.3125 * INCH / 2
            self.assertEqual(self.said(page), {"4.500 [4 1/2]", "3.000", "1.000", "⌀.312 [5/16] THRU"})
            FreeCAD.closeDocument(self.doc.Name)


class OnAFlatPattern(Kept):
    """What is said of its bends is written the same way."""

    test_it_is_the_sheet_laid_flat_beside_the_part = None  # Kept's own
    test_it_follows_the_part_and_stays_where_it_is_put = None
    test_saved_and_read_back = None

    def test_its_bends_and_how_thick_it_is(self):
        page = flat_drawing.make(self.body, sheet="Letter", numbers=TWO)
        self.doc.recompute()
        for kind, radius, thick in ((TWO, "R.08<", ">.08 THICK"), (BEST, "R.079 [2 mm]<", ">.079 [2 mm] THICK"), (USUAL, "R.079<", ">.079 THICK")):
            with self.subTest(kind=kind):
                if kind != TWO:
                    drawing.set_numbers(page, kind)
                    self.doc.recompute()
                self.assertIn(radius, page.Labels.Symbol)
                self.assertIn(thick, page.Labels.Symbol)
                self.assertEqual(page.SizesLeftOut, 0)
