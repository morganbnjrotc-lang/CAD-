# SPDX-License-Identifier: LGPL-2.1-or-later
"""A drawing of a part in one click (PLAN 7.2, docs/adr/0045; studio.services.drawing)."""

import os
import tempfile
import unittest
import uuid

import FreeCAD
import Part

from studio.services import drawing, drawing_layout, metals

V = FreeCAD.Vector


class _Part(unittest.TestCase):
    """A 152.4 x 101.6 x 12.7 plate with two holes."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("Drawing" + uuid.uuid4().hex[:8])
        name = self.doc.Name
        self.addCleanup(lambda: name in FreeCAD.listDocuments() and FreeCAD.closeDocument(name))
        self.doc.UndoMode = 1
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        self.body.Label = "Bracket"
        self.plate = self.body.newObject("PartDesign::AdditiveBox", "Plate")
        self.plate.Length, self.plate.Width, self.plate.Height = 152.4, 101.6, 12.7
        for x, y in ((30, 30), (100, 60)):
            hole = self.body.newObject("PartDesign::SubtractiveCylinder", "Hole")
            hole.Radius, hole.Height = 5, 30
            hole.Placement.Base = V(x, y, -5)
        self.doc.recompute()

    def make(self, sources=None, **settings):
        settings.setdefault("sheet", "Letter")
        page = drawing.make(sources or [self.body], **settings)
        self.doc.recompute()
        self.assertTrue(page.isValid(), page.getStatusString())
        for view in page.getAllViews():
            self.assertTrue(view.isValid(), f"{view.Label}: {view.getStatusString()}")
        return page

    def on_sheet(self, page):
        """{view: its box on the sheet}, from what was drawn."""
        found = {}
        for name, view in drawing.views(page).items():
            box = Part.makeCompound(view.getVisibleEdges(True)).BoundBox
            x, y = drawing.center(view)
            found[name] = x + box.XMin, y + box.YMin, x + box.XMax, y + box.YMax
        return found


class OneClick(_Part):
    def test_a_sheet_with_its_views(self):
        page = self.make()
        self.assertEqual(page.Label, "Bracket drawing")
        self.assertEqual((page.PageWidth, page.PageHeight), (279.4, 215.9))
        self.assertLessEqual({"Front", "Top", "Picture"}, set(drawing.views(page)))
        for view in drawing.views(page).values():
            self.assertTrue(view.getVisibleEdges(), view.Label)

    def test_what_is_drawn_is_on_the_sheet_and_apart(self):
        found = self.on_sheet(self.make())
        x0, y0, x1, y1 = drawing_layout.SHEETS["Letter"].area
        boxes = list(found.items())
        for n, (name, (a, b, c, d)) in enumerate(boxes):
            self.assertTrue(a >= x0 and b >= y0 and c <= x1 and d <= y1, f"{name} is off the sheet: {(a, b, c, d)}")
            for other, (e, f, g, h) in boxes[n + 1:]:
                self.assertTrue(c <= e or g <= a or d <= f or h <= b, f"{name} over {other}")
        self.assertAlmostEqual(found["Top"][0], found["Front"][0], 4, "the top isn't in line with the front")

    def test_a_side_that_shows_nothing_new_is_left_out(self):
        """A flat bar's end is a plain rectangle; the holes, hidden in it, are something."""
        bar = self.doc.addObject("PartDesign::Body", "Bar")
        box = bar.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 100, 20, 5
        self.doc.recompute()
        self.assertNotIn("Right", drawing.views(self.make([bar])))
        self.assertIn("Right", drawing.views(self.make()))

    def test_the_title_block(self):
        metals.pick(self.body, metals.Size("Mild steel", "1/2 plate", 12.7, 12.7, 0.43))
        page = self.make()
        said = dict(page.Template.EditableTexts)
        self.assertEqual(said["Title"], "Bracket")
        self.assertEqual(said["Material"], "Mild steel, 1/2 plate")
        self.assertEqual(said["Scale"], drawing_layout.said(drawing.views(page)["Front"].Scale))
        self.assertRegex(said["Date"], r"\d{4}-\d\d-\d\d")
        self.assertEqual(said["DrawnBy"], "")

    def test_it_follows_the_part(self):
        page = self.make()
        self.plate.Height = 25.4
        self.doc.recompute()
        self.assertAlmostEqual(self.on_sheet(page)["Front"][3] - self.on_sheet(page)["Front"][1],
                               25.4 * drawing.views(page)["Front"].Scale, 3)

    def test_laid_out_again(self):
        """The part grew past the sheet: one press fits it again."""
        page = self.make()
        self.plate.Length = 900
        self.doc.recompute()
        drawing.lay_out(page)
        self.doc.recompute()
        x0, y0, x1, y1 = drawing_layout.SHEETS["Letter"].area
        for a, b, c, d in self.on_sheet(page).values():
            self.assertTrue(a >= x0 and b >= y0 and c <= x1 and d <= y1)
        self.assertEqual(dict(page.Template.EditableTexts)["Scale"],
                         drawing_layout.said(drawing.views(page)["Front"].Scale))

    def test_another_sheet(self):
        page = self.make()
        small = drawing.views(page)["Front"].Scale
        drawing.lay_out(page, sheet="Tabloid")
        self.doc.recompute()
        self.assertAlmostEqual(page.PageWidth, 431.8)
        self.assertGreater(drawing.views(page)["Front"].Scale, small)
        self.assertEqual(dict(page.Template.EditableTexts)["Title"], "Bracket", "what the title block says stays")

    def test_every_sheet_is_there(self):
        for name, sheet in drawing_layout.SHEETS.items():
            with self.subTest(sheet=name):
                page = self.make(sheet=name)
                self.assertAlmostEqual(page.PageWidth, sheet.width, 3)
                self.assertAlmostEqual(page.PageHeight, sheet.height, 3)
                self.assertLessEqual({"Title", "Material", "Scale", "Date", "DrawnBy", "Units"},
                                     set(page.Template.EditableTexts))

    def test_a_turned_part_in_an_assembly(self):
        group = self.doc.addObject("App::Part", "Assembly")
        group.addObject(self.body)
        group.Placement = FreeCAD.Placement(V(500, 0, 0), FreeCAD.Rotation(V(1, 0, 0), 90))
        self.doc.recompute()
        self.test_what_is_drawn_is_on_the_sheet_and_apart()

    def test_several_parts(self):
        other = self.doc.addObject("PartDesign::Body", "Other")
        box = other.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 20, 20, 60
        box.Placement.Base = V(200, 0, 0)
        self.doc.recompute()
        page = self.make([self.body, other], title="Set")
        self.assertEqual(page.Label, "Set drawing")
        front = self.on_sheet(page)["Front"]
        self.assertAlmostEqual(front[2] - front[0], 220 * drawing.views(page)["Front"].Scale, 3)

    def test_nothing_to_draw_in_words(self):
        with self.assertRaisesRegex(ValueError, "nothing to draw"):
            drawing.make([self.doc.addObject("PartDesign::Body", "Empty")])

    def test_one_step_to_undo(self):
        before = len(self.doc.Objects)
        self.doc.openTransaction("Drawing")
        self.make()
        self.doc.commitTransaction()
        self.doc.undo()
        self.assertEqual(len(self.doc.Objects), before)

    def test_taken_out(self):
        before = {o.Name for o in self.doc.Objects}
        drawing.remove(self.make(sizes="Basic"))
        self.doc.recompute()
        self.assertEqual({o.Name for o in self.doc.Objects}, before)

    def test_saved_and_read_back(self):
        self.make()
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "drawing.FCStd")
            self.doc.saveAs(path)
            FreeCAD.closeDocument(self.doc.Name)
            doc = FreeCAD.openDocument(path)
            try:
                page = next(o for o in doc.Objects if drawing.is_drawing(o))
                self.assertIn("Front", drawing.views(page))
                drawing.lay_out(page, sheet="Tabloid")
                doc.recompute()
                self.assertTrue(page.isValid())
            finally:
                FreeCAD.closeDocument(doc.Name)


class Sizes(_Part):
    """PLAN 7.3: the sizes put on by themselves."""

    def values(self, page):
        return sorted(round(d.getRawValue(), 4) for d in drawing.sizes(page))

    def test_basic_says_how_big_it_is(self):
        """PLAN 7: they fully define a reference part's overall size, each said once."""
        self.assertEqual(self.values(self.make(sizes="Basic")), [12.7, 101.6, 152.4])

    def test_none(self):
        self.assertEqual(self.values(self.make(sizes="None")), [])

    def test_they_follow_the_part(self):
        page = self.make(sizes="Basic")
        self.plate.Length = 170
        self.doc.recompute()
        self.assertEqual(self.values(page), [12.7, 101.6, 170])

    def test_beside_their_views_and_on_the_sheet(self):
        for sheet in ("Letter", "A4"):
            with self.subTest(sheet=sheet):
                page = self.make(sizes="Basic", sheet=sheet)
                x0, y0, x1, y1 = drawing_layout.SHEETS[sheet].area
                boxes = self.on_sheet(page)
                for size in drawing.sizes(page):
                    view = size.References2D[0][0]
                    x, y = drawing.center(view)
                    x, y = x + size.X.Value, y + size.Y.Value
                    self.assertTrue(x0 < x < x1 and y0 < y < y1, f"{size.Label} is off the sheet")
                    for name, (a, b, c, d) in boxes.items():
                        self.assertFalse(a < x < c and b < y < d, f"{size.Label} is on the {name} view")

    def test_a_small_size_is_beside_its_arrows(self):
        """There is no room for the number between them. Where there is for the number alone, it is between them and its
        arrows are outside, as drafting classes teach (PLAN 7.6): half an inch at half size."""
        page = self.make(sizes="Basic")
        long, high, deep = drawing.sizes(page)  # as made
        self.assertEqual((long.X.Value, deep.Y.Value), (0, 0), "in the middle of a long one")
        drawn = 12.7 * drawing.views(page)["Front"].Scale
        self.assertLess(drawn, drawing_layout.need(drawing_layout.Line(0, drawn, 0, 14.5), "Y", True))
        self.assertEqual(high.Y.Value, 0)
        self.plate.Height = 6
        self.doc.recompute()
        _, high, _ = drawing.sizes(self.make(sizes="Basic"))
        self.assertGreater(abs(high.Y.Value), 6 * drawing.views(page)["Front"].Scale / 2 + 3)

    def test_changed_later(self):
        page = self.make(sizes="Basic")
        drawing.set_sizes(page, "None")
        self.doc.recompute()
        self.assertEqual(self.values(page), [])
        self.assertFalse([o for o in self.doc.Objects if "Dim" in o.Name], "left behind")
        drawing.set_sizes(page, "Basic")
        self.doc.recompute()
        self.assertEqual(len(drawing.sizes(page)), 3)

    def test_to_a_thousandth_in_inches(self):
        """A sixteenth is 0.063, not 0.06; millimeters to a hundredth."""
        page = self.make(sizes="Basic")
        said = [d.FormatSpec for d in drawing.sizes(page)]
        self.assertEqual(set(said), {"%.3n"})
        self.assertEqual({d.FormatSpec for d in drawing.sizes(self.make(sizes="Basic", sheet="A4", inches=False))},
                         {"%.2m"})


class ThoroughSizes(_Part):
    """PLAN 7.3: what a shop needs to make it: holes, where they are, steps."""

    def said(self, page):
        """{view: {(label, value, words before the number)}} of the sizes put on."""
        found = {}
        for size in drawing.sizes(page):
            self.assertTrue(size.isValid(), f"{size.Label}: {size.getStatusString()}")
            view = size.References2D[0][0].Type
            found.setdefault(view, set()).add((size.Type, round(size.getRawValue(), 3), size.FormatSpec.split("%")[0]))
        return found

    def test_holes_and_where_they_are(self):
        """From the same corner, each place once; holes of one size said together."""
        page = self.make(sizes="Thorough")
        self.assertEqual(self.said(page), {
            "Front": {("DistanceX", 152.4, ""), ("DistanceY", 12.7, "")},
            "Top": {("DistanceY", 101.6, ""), ("Diameter", 10, "2X ⌀.394 THRU"), ("DistanceX", 30, ""), ("DistanceX", 100, ""),
                    ("DistanceY", 30, ""), ("DistanceY", 60, "")}})
        self.assertEqual(page.SizesLeftOut, 0)

    def test_a_step_and_a_pocket(self):
        """A shoulder's height and place, a blind pocket's bottom."""
        cut = self.body.newObject("PartDesign::SubtractiveBox", "Shoulder")
        cut.Length, cut.Width, cut.Height = 40, 200, 20
        cut.Placement.Base = V(120, -10, 8)
        self.doc.recompute()
        said = self.said(self.make(sizes="Thorough"))
        self.assertIn(("DistanceX", 120, ""), said["Front"])
        self.assertIn(("DistanceY", 8, ""), said["Front"])

    def test_a_hole_from_the_front_and_one_from_the_side(self):
        for name, turn, at in (("Across", FreeCAD.Rotation(V(1, 0, 0), 90), V(75, 20, 6)),
                               ("Along", FreeCAD.Rotation(V(0, 1, 0), 90), V(-5, 50, 6))):
            hole = self.body.newObject("PartDesign::SubtractiveCylinder", name)
            hole.Radius, hole.Height, hole.Placement = 2, 30, FreeCAD.Placement(at, turn)
        self.doc.recompute()
        said = self.said(self.make(sizes="Thorough"))
        self.assertLessEqual({("Diameter", 4, "⌀.157 ↧.787"), ("DistanceX", 75, ""), ("DistanceY", 6, "")}, said["Front"])
        self.assertLessEqual({("Diameter", 4, "⌀.157 ↧.984 FAR SIDE"), ("DistanceX", 50, ""), ("DistanceY", 6, "")},
                             said["Right"])

    def test_a_round_part_is_measured_from_its_middle(self):
        """A flange: its bore needs no place, its bolt holes are said by their circle. How wide it is, is said once, where
        it looks like a rectangle (the class rules, PLAN 7.6)."""
        flange = self.doc.addObject("PartDesign::Body", "Flange")
        disc = flange.newObject("PartDesign::AdditiveCylinder", "Disc")
        disc.Radius, disc.Height = 50, 10
        bore = flange.newObject("PartDesign::SubtractiveCylinder", "Bore")
        bore.Radius, bore.Height = 15, 10
        for n in range(6):
            hole = flange.newObject("PartDesign::SubtractiveCylinder", "Bolt")
            hole.Radius, hole.Height = 4, 10
            hole.Placement.Base = FreeCAD.Rotation(V(0, 0, 1), 60 * n).multVec(V(38, 0, 0))
        self.doc.recompute()
        page = self.make([flange], sizes="Thorough")
        self.assertEqual(self.said(page)["Top"], {
            ("Diameter", 30, "⌀1.181 THRU"),
            ("Diameter", 8, "6X ⌀.315 THRU\nEQUALLY SPACED ON ⌀2.992 B.C.")})
        self.assertIn(("DistanceX", 100, "⌀"), self.said(page)["Front"])
        label = next(d for d in drawing.sizes(page) if round(d.getRawValue(), 3) == 8)
        self.assertIn("EQUALLY SPACED", label.FormatSpec)

    def test_a_rounded_corner_and_a_slot(self):
        """Corners of one radius said together; a slot by its ends."""
        plate = self.doc.addObject("PartDesign::Body", "Rounded")
        box = plate.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 100, 60, 5
        self.doc.recompute()
        fillet = plate.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (box, [f"Edge{n}" for n, e in enumerate(box.Shape.Edges, 1)
                             if abs(e.tangentAt(e.FirstParameter).z) > .99])
        fillet.Radius = 6
        sketch = plate.newObject("Sketcher::SketchObject", "Slot")
        sketch.AttachmentSupport, sketch.MapMode = (plate.Origin.OriginFeatures[3], [""]), "FlatFace"
        arcs = [Part.ArcOfCircle(Part.Circle(V(x, 30, 0), V(0, 0, 1), 4), a, a + 3.141592653589793)
                for x, a in ((30, 1.5707963267948966), (60, -1.5707963267948966))]
        lines = [Part.LineSegment(V(30, y, 0), V(60, y, 0)) for y in (26, 34)]
        sketch.addGeometry(arcs + lines)
        pocket = plate.newObject("PartDesign::Pocket", "Pocket")
        pocket.Profile, pocket.Type, pocket.Midplane = sketch, "ThroughAll", True
        self.doc.recompute()
        self.assertTrue(pocket.isValid(), pocket.getStatusString())
        self.assertEqual(self.said(self.make([plate], sizes="Thorough"))["Top"], {
            ("DistanceY", 60, ""), ("Radius", 6, "4X R"), ("Radius", 4, "2X R"), ("DistanceX", 30, ""),
            ("DistanceX", 60, ""), ("DistanceY", 30, ""), ("DistanceY", 8, "")})  # how wide the slot is: PLAN 7.6

    def test_a_threaded_hole_by_its_thread(self):
        sketch = self.body.newObject("Sketcher::SketchObject", "Where")
        sketch.AttachmentSupport, sketch.MapMode = (self.body.Origin.OriginFeatures[3], [""]), "FlatFace"
        sketch.addGeometry(Part.Circle(V(60, 80, 0), V(0, 0, 1), 3))
        hole = self.body.newObject("PartDesign::Hole", "Threaded")
        hole.Profile = sketch
        hole.ThreadType, hole.Threaded = "ISOMetricProfile", True
        hole.ThreadSize = "M6x1.0"
        hole.DepthType, hole.Reversed = "ThroughAll", True
        self.doc.recompute()
        self.assertTrue(hole.isValid(), hole.getStatusString())
        page = self.make(sizes="Thorough")
        self.assertIn("M6X1 THRU", [d.FormatSpec for d in drawing.sizes(page) if d.Arbitrary])

    def test_laid_out_again_they_are_made_again(self):
        page = self.make(sizes="Thorough")
        self.body.removeObject(self.body.Group[-1])
        self.body.Tip = self.body.Group[-1]
        self.doc.recompute()
        drawing.lay_out(page, sheet="Tabloid")
        self.doc.recompute()
        self.assertEqual(self.said(page)["Top"], {
            ("DistanceY", 101.6, ""), ("Diameter", 10, "⌀.394 THRU"), ("DistanceX", 30, ""), ("DistanceY", 30, "")})

    def test_they_follow_the_part(self):
        page = self.make(sizes="Thorough")
        hole = self.body.Group[2]
        hole.Radius, hole.Placement.Base = 6, V(95, 60, -5)
        self.doc.recompute()
        self.assertIn(("DistanceX", 95, ""), self.said(page)["Top"])

    def test_more_than_the_sheet_holds(self):
        """The sizes that don't fit are counted, to say so; what is there is on the sheet."""
        for n in range(24):
            hole = self.body.newObject("PartDesign::SubtractiveCylinder", "Hole")
            hole.Radius, hole.Height, hole.Placement.Base = 1, 30, V(8 + 5.7 * n, 90 - 3 * n, -5)
        self.doc.recompute()
        page = self.make(sizes="Thorough")
        self.assertGreater(page.SizesLeftOut, 5)
        x0, y0, x1, y1 = drawing_layout.SHEETS["Letter"].area
        for size in drawing.sizes(page):
            x, y = drawing.center(size.References2D[0][0])
            self.assertTrue(x0 < x + size.X.Value < x1 and y0 < y + size.Y.Value < y1, size.Label)
        drawing.lay_out(page, sheet="ANSI_D")
        self.assertEqual(page.SizesLeftOut, 0)

    def test_rows_apart_the_shortest_nearest(self):
        page = self.make(sizes="Thorough")
        rows = sorted((round(size.getRawValue(), 3), -size.Y.Value) for size in drawing.sizes(page)
                      if size.Type == "DistanceX" and size.References2D[0][0].Type == "Top")
        self.assertEqual([r[0] for r in rows], [30, 100])
        self.assertAlmostEqual(rows[1][1] - rows[0][1], drawing_layout.ROW)

    def test_an_assembly_turned_and_moved(self):
        group = self.doc.addObject("App::Part", "Assembly")
        group.addObject(self.body)
        group.Placement = FreeCAD.Placement(V(500, 40, 7), FreeCAD.Rotation(V(1, 0, 0), 90))
        self.doc.recompute()
        self.assertLessEqual({("DistanceX", 30, ""), ("DistanceX", 100, ""), ("Diameter", 10, "2X ⌀.394 THRU")},
                             self.said(self.make(sizes="Thorough"))["Front"])
