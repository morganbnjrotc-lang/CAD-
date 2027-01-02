# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sheet metal part's flat pattern on a drawing (PLAN 7.4, docs/adr/0045; studio.services.flat_drawing)."""

import re
import unittest

import FreeCAD
import Part

from StudioTests.test_flat_pattern import Kept
from studio.services import drawing, drawing_layout, flange, flat_drawing, flat_pattern, metals

V = FreeCAD.Vector


class OnADrawing(Kept):
    """A 60 x 40 x 2 plate with a 20 mm wall bent up at its end (radius 2), turned in the design."""

    test_it_is_the_sheet_laid_flat_beside_the_part = None  # Kept's own
    test_it_follows_the_part_and_stays_where_it_is_put = None
    test_saved_and_read_back = None

    def draw(self, **settings):
        settings.setdefault("sheet", "Letter")
        settings.setdefault("sizes", "Thorough")
        page = flat_drawing.make(self.body, **settings)
        self.doc.recompute()
        for obj in (page, *page.getAllViews()):
            self.assertTrue(obj.isValid(), f"{obj.Label}: {obj.getStatusString()}")
        return page

    def sizes(self, page):
        return sorted((d.Type, round(d.getRawValue(), 2)) for d in drawing.sizes(page))

    def labels(self, page):
        return re.findall(r"<text[^>]*>([^<]*)</text>", page.Labels.Symbol)

    def test_the_flat_with_its_bend_line_dashed(self):
        page = self.draw(sizes="None")
        self.assertEqual(page.Label, "Bracket flat pattern")
        view = drawing.views(page)["Flat"]
        box = Part.makeCompound(view.getVisibleEdges(True)).BoundBox
        self.assertAlmostEqual(box.XLength / view.Scale, self.long(), 2)
        self.assertAlmostEqual(box.YLength / view.Scale, 40, 2)
        inside = [e for e in view.getHiddenEdges(True)
                  if e.BoundBox.XLength < 1e-3 and min(abs(e.BoundBox.XMin - x) for x in (box.XMin, box.XMax)) > 1]
        self.assertEqual(len(inside), 1, "its bend line")

    def test_which_way_how_far_and_how_round_each_bends(self):
        page = self.draw(inches=False)
        self.assertIn("UP 90° R2", self.labels(page))
        self.assertIn("2 THICK, RADII ARE INSIDE", self.labels(page))
        self.assertIn("UP 90° R.079", self.labels(self.draw(inches=True)))

    def test_sized_with_the_bend_from_an_end(self):
        flat = self.long()
        bend = min(b.start.x for b in flat_pattern.sheet(self.body).flat().bends)
        self.assertEqual(self.sizes(self.draw(sizes="Basic")), [("DistanceX", round(flat, 2)), ("DistanceY", 40)])
        self.assertEqual(self.sizes(self.draw()),
                         sorted([("DistanceX", round(flat, 2)), ("DistanceX", round(bend, 2)), ("DistanceY", 40)]))

    def test_it_follows_the_part(self):
        page = self.draw(inches=False)
        self.wall.Length, self.wall.Angle = 30, 60
        self.doc.recompute()
        self.assertIn("UP 60° R2", self.labels(page))
        self.assertFalse(drawing.out_of_date(page))
        long = max(value for kind, value in self.sizes(page) if kind == "DistanceX")
        self.assertAlmostEqual(long, flat_pattern.sheet(self.body).flat().face.BoundBox.XLength, 2)

    def bend_again(self):
        """A second wall, on the first one's top."""
        self.wall.Length = 9
        self.doc.recompute()
        solid = self.body.Shape
        edge = max(range(1, len(self.wall.Shape.Edges) + 1),
                   key=lambda n: (self.wall.Shape.Edges[n - 1].CenterOfMass.z, self.wall.Shape.Edges[n - 1].Length))
        flange.make(self.body, self.wall, [f"Edge{edge}"], length=9, radius=2)
        self.doc.recompute()
        self.assertGreater(self.body.Shape.Volume, solid.Volume)

    def test_one_more_bend(self):
        """No size is for where it is yet: the sheet says so."""
        page = self.draw()
        self.bend_again()
        self.assertTrue(drawing.out_of_date(page))
        drawing.lay_out(page)
        self.doc.recompute()
        self.assertFalse(drawing.out_of_date(page))

    def test_two_bends_said_apart(self):
        """Close together, their labels are not on each other, nor off the sheet."""
        self.bend_again()
        page = self.draw()
        spots = flat_drawing.spots(page)
        self.assertEqual(len(spots), 2)
        (a, b, w, h), (c, d, u, v) = (spot.box for spot in spots)
        self.assertTrue(abs(a - c) >= (w + u) / 2 - 1e-6 or abs(b - d) >= (h + v) / 2 - 1e-6, spots)

    def test_a_holes_size_line_misses_the_bends_number(self):
        """The line from a hole out to its size runs across the bend; its radius was read through it."""
        for y in (16.5, 23.5):  # both, as the flat may lie the other way up
            hole = self.body.newObject("PartDesign::SubtractiveCylinder", "Hole")
            hole.Radius, hole.Height, hole.Placement.Base = 1.5, 10, V(15, y, -5)
        self.doc.recompute()
        page = self.draw(inches=False)
        (spot,), scale = flat_drawing.spots(page), page.FlatView.Scale
        width = flat_drawing.WIDE * len(spot.said)
        number = [spot.y + width * (part - 0.5) for part in (spot.said.index("R") / len(spot.said), 1)]
        for circle in {round(e.Curve.Center.y, 3) for e in page.DrawingOf[0].Shape.Edges
                       if e.Curve.TypeId == "Part::GeomCircle"}:
            line = (circle - page.DrawingOf[0].Placement.Base.y - 20) * scale
            self.assertFalse(number[0] < line < number[1], f"through the number: {line} in {number}")

    def test_its_holes_and_bends_changed(self):
        """A hole's note follows it; a hole or a bend that no size is for yet, and the sheet says so."""
        def hole(x, y, radius):
            cut = self.body.newObject("PartDesign::SubtractiveCylinder", "Hole")
            cut.Radius, cut.Height, cut.Placement.Base = radius, 10, V(x, y, -5)
            self.doc.recompute()
            return cut

        first = hole(15, 10, 1.5)
        flat = flat_pattern.make(self.body)
        flat.Placement = FreeCAD.Placement(V(200, 0, 0), FreeCAD.Rotation(V(1, 0, 0), 90))  # stood up in the design
        self.doc.recompute()
        page = self.draw(inches=False)

        def notes():
            return [size.getText(True) for size in drawing.sizes(page) if size.Type == "Diameter"]

        self.assertEqual((notes(), drawing.out_of_date(page)), (["⌀3 THRU"], False))
        first.Radius = 2
        self.doc.recompute()
        self.assertEqual((notes(), drawing.out_of_date(page)), (["⌀4 THRU"], False))
        hole(30, 25, 3)
        self.assertTrue(drawing.out_of_date(page))
        drawing.lay_out(page)
        self.doc.recompute()
        self.assertEqual((sorted(notes()), drawing.out_of_date(page)), (["⌀4 THRU", "⌀6 THRU"], False))

    def test_the_flat_kept_in_the_design_is_used(self):
        flat = flat_pattern.make(self.body, k=0.5)
        page = self.draw()
        self.assertEqual(page.DrawingOf[0], flat)
        self.assertEqual(len([o for o in self.doc.Objects if flat_pattern.is_flat_pattern(o)]), 1)
        self.assertAlmostEqual(max(v for _, v in self.sizes(page)), self.long(k=0.5), 2)
        drawing.remove(page)
        self.assertIsNotNone(self.doc.getObject(flat.Name), "the user's own went with the drawing")

    def test_a_flat_turned_in_the_design(self):
        flat = flat_pattern.make(self.body)
        flat.Placement = FreeCAD.Placement(V(300, 0, 5), FreeCAD.Rotation(V(1, 2, 3), 70))
        self.test_the_flat_with_its_bend_line_dashed()

    def test_taken_out_whole(self):
        before = {o.Name for o in self.doc.Objects}
        drawing.remove(self.draw())
        self.doc.recompute()
        self.assertEqual({o.Name for o in self.doc.Objects}, before)

    def test_laid_out_on_every_sheet(self):
        for name, sheet in drawing_layout.SHEETS.items():
            with self.subTest(sheet=name):
                page = self.draw(sheet=name)
                x0, y0, x1, y1 = sheet.area
                boxes = []
                for view in drawing.views(page).values():
                    box = Part.makeCompound(view.getVisibleEdges(True)).BoundBox
                    x, y = drawing.center(view)
                    boxes.append((x + box.XMin, y + box.YMin, x + box.XMax, y + box.YMax))
                for a, b, c, d in boxes:
                    self.assertTrue(a >= x0 and b >= y0 and c <= x1 and d <= y1, (a, b, c, d))
                (a, b, c, d), (e, f, g, h) = boxes
                self.assertTrue(c <= e or g <= a or d <= f or h <= b, "the picture is over the flat")
        drawing.lay_out(page, sheet="Letter")
        self.doc.recompute()
        self.assertTrue(page.isValid())

    def test_the_title_block(self):
        metals.pick(self.body, metals.Size("Mild steel", "14 ga", 2.0, 2.0, 0.44))
        said = dict(self.draw().Template.EditableTexts)
        self.assertEqual((said["Title"], said["Material"]), ("Bracket, flat pattern", "Mild steel, 14 ga"))

    def test_a_part_that_is_no_sheet_in_words(self):
        solid = self.doc.addObject("PartDesign::Body", "Solid")
        ball = solid.newObject("PartDesign::AdditiveSphere", "Ball")
        ball.Radius = 5
        self.doc.recompute()
        self.assertFalse(flat_drawing.can(solid))
        self.assertTrue(flat_drawing.can(self.body))
        before = len(self.doc.Objects)
        with self.assertRaises(ValueError):
            flat_drawing.make(solid)
        self.assertEqual(len(self.doc.Objects), before)


if __name__ == "__main__":
    unittest.main()
