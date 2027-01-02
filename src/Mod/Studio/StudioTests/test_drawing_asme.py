# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawings in inches as ASME's standards have them (PLAN 7.5, docs/adr/0045): numbers, holes' notes, center lines,
title block."""

import itertools
import re
import struct
import tempfile
import unittest

import FreeCAD
import Part

from StudioTests.test_drawing import _Part
from studio.services import center_lines, drawing, drawing_layout, drawing_numbers

V = FreeCAD.Vector
INCH = 25.4


def _characters(font):
    """The characters a TrueType font has (its cmap table's format 4)."""
    def read(kind, at, many=1):
        return struct.unpack_from(f">{many}{kind}", font, at)

    tables = {font[at:at + 4]: read("I", at + 8)[0] for at in range(12, 12 + 16 * read("H", 4)[0], 16)}
    cmap, found = tables[b"cmap"], set()
    for n in range(read("H", cmap + 2)[0]):
        at = cmap + read("I", cmap + 8 + 8 * n)[0]
        if read("H", at)[0] == 4:
            many = read("H", at + 6)[0] // 2
            for first, last in zip(read("H", at + 16 + 2 * many, many), read("H", at + 14, many)):
                found.update(range(first, last + 1))
    return found


class _Block(_Part):
    """A 4 x 3 x 1 in block, nothing in it yet."""

    def setUp(self):
        super().setUp()
        for hole in self.body.Group[2:]:
            self.body.removeObject(hole)
            self.doc.removeObject(hole.Name)
        self.body.Tip = self.plate
        self.plate.Length, self.plate.Width, self.plate.Height = 4 * INCH, 3 * INCH, INCH
        self.doc.recompute()

    def bore(self, x, y, across, low=-1.0, high=2.0, top=None, turn=None):
        """A round cut at (x, y), `across` wide, from `low` to `high`; `top`: how wide it is there. All in inches."""
        kind = "SubtractiveCylinder" if top is None else "SubtractiveCone"
        cut = self.body.newObject(f"PartDesign::{kind}", "Cut")
        if top is None:
            cut.Radius = across * INCH / 2
        else:
            cut.Radius1, cut.Radius2 = across * INCH / 2, top * INCH / 2
        cut.Height = (high - low) * INCH
        cut.Placement = FreeCAD.Placement(V(x * INCH, y * INCH, low * INCH), turn or FreeCAD.Rotation())
        self.doc.recompute()
        self.assertTrue(cut.isValid(), cut.getStatusString())
        return cut

    def notes(self, page):
        """What the holes' notes say, in order, numbers and all."""
        self.doc.recompute()
        return sorted(d.getText(True) for d in drawing.sizes(page)
                      if d.Type in ("Diameter", "Radius"))

    def places(self, page, view):
        """{(way, inches)} of the sizes beside a view."""
        return {(d.Type[-1], round(d.getRawValue() / INCH, 3)) for d in drawing.sizes(page)
                if d.Type in ("DistanceX", "DistanceY") and d.References2D[0][0].Type == view}


class Numbers(_Block):
    """Shops round an exact half to the even digit: 1/16 is .062, 3/16 is .188. ASME Y14.5: no zero before an inch size under 1, as many decimals as its tolerance; a metric one has the zero,
    and no zeros at its end."""

    def said(self, page, value):
        size = drawing.sizes(page)[0]
        self.plate.Length = value
        self.doc.recompute()
        return size.getText(True)

    def test_inches(self):
        units, FreeCAD_units = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Units"), FreeCAD.Units
        before = units.GetInt("UserSchema", 0)
        self.addCleanup(FreeCAD_units.setSchema, before)
        FreeCAD_units.setSchema(3)  # inches, decimal
        page = self.make(sizes="Basic")
        for inches, said in ((0.5, ".500"), (0.0625, ".062"), (0.0625 + 1e-11, ".062"),
                             (0.1875 - 1e-11, ".188"), (1.25, "1.250"), (12, "12.000"), (0.9999, "1.000")):
            with self.subTest(inches=inches):
                self.assertEqual(self.said(page, inches * INCH), said)

    def test_the_sheet_keeps_its_units(self):
        """Its title block says inches: switching the app to millimeters doesn't change its numbers, nor the other way."""
        before = FreeCAD.Units.getSchema()
        self.addCleanup(FreeCAD.Units.setSchema, before)
        self.plate.Length = 2 * INCH
        self.doc.recompute()
        inch, metric = (self.make(sizes="Thorough", sheet=sheet, inches=sheet == "Letter") for sheet in ("Letter", "A4"))
        for schema in (0, 3):  # millimeters, decimal inches
            FreeCAD.Units.setSchema(schema)
            self.doc.recompute()
            with self.subTest(schema=schema):
                self.assertEqual([drawing.sizes(page)[0].getText(True) for page in (inch, metric)], ["2.000", "50.8"])

    def test_millimeters(self):
        page = self.make(sizes="Basic", sheet="A4", inches=False)
        for value, said in ((0.5, "0.5"), (12.0, "12"), (12.25, "12.25")):
            with self.subTest(value=value):
                self.assertEqual(self.said(page, value), said)

    def test_in_words(self):
        self.assertEqual([drawing_numbers.number(v * INCH, True) for v in (0.25, 1.5, 0.0625 + 1e-11, 0.1875 - 1e-11)],
                         [".250", "1.500", ".062", ".188"])
        self.assertEqual([drawing_numbers.number(v, False) for v in (0.25, 1.5, 10)], ["0.25", "1.5", "10"])


class HoleNotes(_Block):
    """Everything about a hole in one note: how many, how wide, how deep, what is cut round its mouth."""

    def setUp(self):
        super().setUp()
        before = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Units").GetInt("UserSchema", 0)
        self.addCleanup(FreeCAD.Units.setSchema, before)
        FreeCAD.Units.setSchema(3)

    def draw(self, **settings):
        return self.make(sizes="Thorough", **settings)

    def test_through(self):
        for x in (0.5, 1.5, 2.5):
            self.bore(x, 1, 0.25)
        self.assertEqual(self.notes(self.draw()), ["3X ⌀.250 THRU"])

    def test_a_blind_one_its_depth_said_there_only(self):
        self.bore(1, 1, 0.25, low=0.5)
        page = self.draw()
        self.assertEqual(self.notes(page), ["⌀.250 ↧.500"])
        self.assertEqual(self.places(page, "Front"), {("X", 4.0), ("Y", 1.0)}, "its bottom sized again")

    def test_a_drills_point_is_not_its_depth(self):
        self.bore(1, 1, 0.25, low=0.5)
        self.bore(1, 1, 0.0, low=0.425, high=0.5, top=0.25)
        self.assertEqual(self.notes(self.draw()), ["⌀.250 ↧.500"])

    def test_counterbored(self):
        for x in (1, 3):
            self.bore(x, 1, 0.266)
            self.bore(x, 1, 0.438, low=0.75)
        page = self.draw()
        self.assertEqual(self.notes(page), ["2X ⌀.266 THRU\n⌴⌀.438 ↧.250"])
        self.assertEqual(self.places(page, "Front"), {("X", 4.0), ("Y", 1.0)})

    def test_counterbored_and_blind(self):
        """Its depth is from the face of the part, not from the counterbore."""
        self.bore(1, 1, 0.266, low=0.25)
        self.bore(1, 1, 0.438, low=0.75)
        self.assertEqual(self.notes(self.draw()), ["⌀.266 ↧.750\n⌴⌀.438 ↧.250"])

    def test_countersunk(self):
        self.bore(1, 1, 0.25)
        self.bore(1, 1, 0.25, low=0.875, high=1.0, top=0.5)
        self.assertEqual(self.notes(self.draw()), ["⌀.250 THRU\n⌵⌀.500 X 90°"])

    def test_from_the_far_side(self):
        """Seen through the part: which side it goes in from is said."""
        self.bore(1, 1, 0.266)
        self.bore(1, 1, 0.438, high=0.25)
        self.bore(3, 1, 0.25, high=0.5)
        self.assertEqual(self.notes(self.draw()),
                         ["⌀.250 ↧.500 FAR SIDE", "⌀.266 THRU\n⌴⌀.438 ↧.250 FAR SIDE"])

    def test_holes_of_one_size_that_differ_are_said_apart(self):
        self.bore(1, 1, 0.25)
        self.bore(2, 1, 0.25, low=0.5)
        self.assertEqual(self.notes(self.draw()), ["⌀.250 THRU", "⌀.250 ↧.500"])

    def test_a_shape_no_note_has_words_for(self):
        """Stepped twice: each width and each floor, as before."""
        self.bore(1, 1, 0.25)
        self.bore(1, 1, 0.5, low=0.5)
        self.bore(1, 1, 0.75, low=0.75)
        page = self.draw()
        self.assertEqual(self.notes(page), ["⌀.250", "⌀.500", "⌀.750"])
        self.assertLessEqual({("Y", 0.5), ("Y", 0.75)}, self.places(page, "Front"))

    def test_in_a_step(self):
        """Its mouth is in a face inside the part: still one that goes through, one that has a bottom."""
        cut = self.body.newObject("PartDesign::SubtractiveBox", "Step")
        cut.Length, cut.Width, cut.Height = 2 * INCH, 4 * INCH, INCH
        cut.Placement.Base = V(2 * INCH, -5, 0.75 * INCH)
        self.bore(3, 1, 0.25)
        self.bore(3, 2, 0.25, low=0.5)
        self.assertEqual(self.notes(self.draw()), ["⌀.250 THRU", "⌀.250 ↧.250"])

    def test_a_wall_inside_is_still_sized(self):
        """A pocket beside a blind hole with the same floor. How deep it is, is said where its floor is seen (PLAN 7.6: no size
        goes to a line out of sight, as its floor is from the front)."""
        self.bore(1, 1, 0.25, low=0.5)
        cut = self.body.newObject("PartDesign::SubtractiveBox", "Pocket")
        cut.Length = cut.Width = cut.Height = INCH
        cut.Placement.Base = V(2.5 * INCH, INCH, 0.5 * INCH)
        self.doc.recompute()
        page = self.draw()
        self.assertEqual([note.Text for note in drawing.remarks(page)], ["↧.500"])
        self.assertEqual(self.places(page, "Front"), {("X", 4.0), ("Y", 1.0)})

    def test_a_ring_of_them(self):
        disc = self.doc.addObject("PartDesign::Body", "Disc")
        round_ = disc.newObject("PartDesign::AdditiveCylinder", "Round")
        round_.Radius, round_.Height = 2 * INCH, 0.5 * INCH
        self.body = disc
        for n in range(6):
            at = FreeCAD.Rotation(V(0, 0, 1), 60 * n).multVec(V(1.5, 0, 0))
            self.bore(at.x, at.y, 0.25)
        self.assertEqual(self.notes(self.make([disc], sizes="Thorough")), ["6X ⌀.250 THRU\nEQUALLY SPACED ON ⌀3.000 B.C."])

    def test_notes_off_the_sizes(self):
        """A note is beside its hole, not on a size's number or line."""
        self.plate.Length, self.plate.Width, self.plate.Height = 6 * INCH, 4 * INCH, 0.75 * INCH
        for x, y in ((1, 1), (1, 3), (4, 2.5)):
            self.bore(x, y, 0.25)
        self.bore(2.5, 1, 0.266)
        self.bore(2.5, 1, 0.44, low=0.25)
        page = self.draw()
        top = drawing.views(page)["Top"]
        boxes = {}
        for size in (d for d in drawing.sizes(page) if d.References2D[0][0] == top):
            lines = size.getText(True).split("\n")
            boxes[f"{size.Name} {lines[-1]}"] = (size.X.Value, size.Y.Value, drawing_layout.wide(size.getText(True)),
                                                 5 + 7.5 * (len(lines) - 1))
        self.assertEqual(len(boxes), 9, boxes)
        for (one, (a, b, w, h)), (two, (c, d, u, v)) in itertools.combinations(boxes.items(), 2):
            self.assertTrue(abs(a - c) >= (w + u) / 2 - 1e-6 or abs(b - d) >= (h + v) / 2 - 1e-6, (one, two, boxes))
        out = [(d.getRawValue() * top.Scale - 3 * INCH * top.Scale, d.Y.Value) for d in drawing.sizes(page)
               if d.Type == "DistanceX" and d.References2D[0][0] == top]  # where each hole's line goes down to its row
        for hole in (d for d in drawing.sizes(page) if d.Type == "Diameter" and d.References2D[0][0] == top):
            x = top.getEdgeByIndex(int(hole.References2D[0][1][0][4:])).Curve.Center.x * top.Scale
            wide = drawing_layout.wide(hole.getText(True))
            self.assertGreater(abs(hole.X.Value - x), wide / 2, "its leader would run through its own words")
            _, y, w, h = next(box for name, box in boxes.items() if name.startswith(f"{hole.Name} "))
            for across, low in out:
                self.assertFalse(abs(hole.X.Value - across) < w / 2 and low < y + h / 2 and y - h / 2 < -2 * INCH * top.Scale,
                                 (hole.getText(True), across, low))

    def threaded(self, standard, name, thread_class="", deep=None, thread_deep=None):
        sketch = self.body.newObject("Sketcher::SketchObject", "Where")
        sketch.AttachmentSupport, sketch.MapMode = (self.body.Origin.OriginFeatures[3], [""]), "FlatFace"
        sketch.AttachmentOffset.Base = V(0, 0, INCH)
        sketch.addGeometry(Part.Circle(V(INCH, INCH, 0), V(0, 0, 1), 3))
        hole = self.body.newObject("PartDesign::Hole", "Threaded")
        hole.Profile = sketch
        hole.ThreadType, hole.Threaded = standard, True
        hole.ThreadSize = name
        if thread_class:
            hole.ThreadClass = thread_class
        hole.DepthType = "ThroughAll" if deep is None else "Dimension"
        if deep is not None:
            hole.Depth, hole.DrillPoint = deep * INCH, "Flat"
        if thread_deep is not None:
            hole.ThreadDepthType, hole.ThreadDepth = "Dimension", thread_deep * INCH
        self.doc.recompute()
        self.assertTrue(hole.isValid(), hole.getStatusString())
        return hole

    def test_threaded_through(self):
        self.threaded("UNC", "1/4", "2B")
        self.assertEqual(self.notes(self.draw()), ["1/4-20 UNC-2B THRU"])

    def test_threaded_and_blind(self):
        """The tap's drill, then the thread: each as deep as it goes."""
        hole = self.threaded("UNF", "#10", "2B", deep=0.75, thread_deep=0.5)
        drill = drawing_numbers.number(hole.Diameter.Value, True)
        self.assertEqual(self.notes(self.draw()), [f"⌀{drill} ↧.750\n#10-32 UNF-2B ↧.500"])

    def test_a_thread_class_nobody_picked_is_not_said(self):
        """FreeCAD's first in the list, 1B or 4G, is what a hole has until someone picks one."""
        self.threaded("UNC", "1/4")
        self.assertEqual(self.notes(self.draw()), ["1/4-20 UNC THRU"])

    def test_a_metric_thread(self):
        self.threaded("ISOMetricProfile", "M6x1.0", "6H")
        self.assertEqual(self.notes(self.draw()), ["M6X1-6H THRU"])

    def test_they_follow_the_part(self):
        """A stale depth would be made wrong: the note reads the hole again, whichever number its face has now."""
        hole = self.bore(1, 1, 0.25, low=0.5)
        other = self.bore(3, 2, 0.5)
        page = self.draw()
        self.assertEqual(self.notes(page), ["⌀.250 ↧.500", "⌀.500 THRU"])
        hole.Placement.Base.z = 0.625 * INCH
        hole.Placement.Base.x = 1.5 * INCH
        self.assertEqual(self.notes(page), ["⌀.250 ↧.375", "⌀.500 THRU"])
        self.bore(2, 2.5, 0.125)  # one more before or after them in the part's faces
        other.Height = 1.5 * INCH  # up to the middle of the block
        self.assertEqual(self.notes(page), ["⌀.250 ↧.375", "⌀.500 ↧.500 FAR SIDE"])

    def test_how_many_follows_too(self):
        self.bore(1, 1, 0.25)
        page = self.draw()
        self.bore(2, 1, 0.25)
        self.assertEqual(self.notes(page), ["2X ⌀.250 THRU"])

    def test_in_millimeters(self):
        FreeCAD.Units.setSchema(0)
        for x in (1, 2):
            self.bore(x, 1, 10 / INCH, low=0.5)
        self.assertEqual(self.notes(self.draw(sheet="A4", inches=False)), ["2× ⌀10 ↧12.7"])

    def test_every_symbol_is_in_the_font(self):
        """FreeCAD's drawing font has them; one it lacked would print as an empty box."""
        with open(FreeCAD.getResourceDir() + "Mod/TechDraw/Resources/fonts/osifont-lgpl3fe.ttf", "rb") as file:
            there = _characters(file.read())
        self.assertNotIn(ord("\u6f22"), there)
        self.assertLessEqual({ord(symbol) for symbol in "⌀⌴⌵↧×°±"}, there)


class PartChanged(_Block):
    """A part changed after it was drawn: each note is right for the hole its arrow is on, and a drawing that no longer says
    all of the part has it in red above its frame, until it is laid out again. One of three holes drilled wider was shown
    as the size it had been."""

    def setUp(self):
        super().setUp()
        before = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Units").GetInt("UserSchema", 0)
        self.addCleanup(FreeCAD.Units.setSchema, before)
        FreeCAD.Units.setSchema(3)
        self.holes = [self.bore(x, y, 0.25) for x, y in ((0.5, 1), (1.5, 2), (2.5, 1))]

    def warned(self, page):
        """Whether the sheet says so, and that all who ask are told the same."""
        self.doc.recompute()
        there = [o for o in self.doc.Objects if o.TypeId == "TechDraw::DrawViewSymbol"]
        self.assertEqual(len(there), 1)
        self.assertIn(there[0], page.Views)
        said = "CLICK UPDATE DRAWING" in there[0].Symbol.upper()
        self.assertEqual(drawing.out_of_date(page), said)
        return said

    def check_arrows(self, page):
        for size in drawing.sizes(page):
            if size.Type == "Diameter":
                self.assertIn(f"⌀{drawing_numbers.number(size.getRawValue(), True)} ", size.getText(True))

    def test_one_of_three_wider(self):
        for n in range(3):
            with self.subTest(hole=n):
                page = self.make(sizes="Thorough")
                self.assertFalse(self.warned(page))
                self.holes[n].Radius = 0.25 * INCH
                self.assertTrue(self.warned(page))
                self.check_arrows(page)
                drawing.lay_out(page)
                self.assertFalse(self.warned(page))
                self.assertEqual(self.notes(page), ["2X ⌀.250 THRU", "⌀.500 THRU"])
                self.check_arrows(page)
                drawing.remove(page)
                self.holes[n].Radius = 0.125 * INCH
                self.doc.recompute()

    def test_what_the_drawing_keeps_up_with(self):
        page = self.make(sizes="Thorough")
        for hole in self.holes:
            hole.Radius = 0.15 * INCH
        self.holes[1].Placement.Base.x = 1.25 * INCH
        self.plate.Length = 5 * INCH
        self.assertFalse(self.warned(page))
        self.assertEqual(self.notes(page), ["3X ⌀.300 THRU"])

    def test_two_in_a_row_no_longer(self):
        """One size said how far up both were."""
        page = self.make(sizes="Thorough")
        self.holes[2].Placement.Base.y = 1.25 * INCH
        self.assertTrue(self.warned(page))
        self.holes[2].Placement.Base.y = INCH
        self.assertFalse(self.warned(page), "back as it was")

    def test_a_new_hole(self):
        page = self.make(sizes="Thorough")
        self.bore(3.5, 2.5, 0.375)
        self.assertTrue(self.warned(page))

    def test_a_hole_gone(self):
        page = self.make(sizes="Thorough")
        last = self.holes[2]
        self.body.removeObject(last)
        self.doc.removeObject(last.Name)
        self.assertTrue(self.warned(page))

    def test_a_first_hole_or_step(self):
        """A part with no holes yet is watched too."""
        for hole in self.holes:
            self.body.removeObject(hole)
            self.doc.removeObject(hole.Name)
        self.body.Tip = self.plate
        self.doc.recompute()
        page = self.make(sizes="Thorough")
        self.assertFalse(self.warned(page))
        cut = self.body.newObject("PartDesign::SubtractiveBox", "Step")
        cut.Length, cut.Width, cut.Height = 2 * INCH, 4 * INCH, INCH
        cut.Placement.Base = V(3 * INCH, -5, 0.5 * INCH)
        self.assertTrue(self.warned(page))
        drawing.lay_out(page)
        self.assertFalse(self.warned(page))

    def test_rounded_corners(self):
        """How many there are of a radius was true when it was drawn."""
        fillet = self.body.newObject("PartDesign::Fillet", "Fillet")
        names = [f"Edge{n}" for n, e in enumerate(self.holes[2].Shape.Edges, 1)
                 if e.Curve.TypeId == "Part::GeomLine" and abs(e.tangentAt(e.FirstParameter).z) > .99
                 and any(abs(e.CenterOfMass.x - x) < 1e-6 for x in (0, 4 * INCH))]
        fillet.Base, fillet.Radius = (self.holes[2], names), 6
        self.doc.recompute()
        self.assertTrue(fillet.isValid() and len(names) == 4, (names, fillet.getStatusString()))
        page = self.make(sizes="Thorough")
        self.assertFalse(self.warned(page))
        fillet.Base = (self.holes[2], names[:2])
        self.assertTrue(self.warned(page))

    def test_saved_and_read_back(self):
        page = self.make(sizes="Thorough")
        with tempfile.TemporaryDirectory() as folder:
            self.doc.saveAs(f"{folder}/bracket.FCStd")
            FreeCAD.closeDocument(self.doc.Name)
            self.doc = FreeCAD.openDocument(f"{folder}/bracket.FCStd")
            name = self.doc.Name
            self.addCleanup(lambda: name in FreeCAD.listDocuments() and FreeCAD.closeDocument(name))
            page = next(o for o in self.doc.Objects if drawing.is_drawing(o))
            for obj in self.doc.Objects:
                obj.touch()
            self.assertFalse(self.warned(page))
            self.doc.getObject("Cut").Radius = 0.25 * INCH
            self.assertTrue(self.warned(page))

    def test_in_the_sheets_margin(self):
        """Never on the drawing: above its frame, all of it on the paper."""
        for sheet in ("Letter", "A4", "ANSI_D"):
            with self.subTest(sheet=sheet):
                page = self.make(sizes="Thorough", sheet=sheet)
                self.holes[0].Radius = 0.25 * INCH
                self.assertTrue(self.warned(page))
                notice = next(o for o in page.Views if o.TypeId == "TechDraw::DrawViewSymbol")
                wide, high = map(float, re.search(r'viewBox="0 0 (\S+) (\S+)"', notice.Symbol).groups())
                x0, _, x1, _ = drawing_layout.SHEETS[sheet].area
                self.assertGreaterEqual(notice.Y.Value - high / 2, page.PageHeight - drawing_layout.MARGIN)
                self.assertLessEqual(notice.Y.Value + high / 2, page.PageHeight)
                self.assertGreaterEqual(notice.X.Value - wide / 2, x0)
                self.assertLessEqual(notice.X.Value + wide / 2, x1)
                drawing.remove(page)
                self.holes[0].Radius = 0.125 * INCH
                self.doc.recompute()


class CenterLines(_Block):
    """ASME Y14.2: a round hole's middle is marked where it is seen round, its axis drawn where it is seen from the side.
    Drawn by what reads the part, as TechDraw's own stay on a numbered line of the view: after a hole was added, one was
    drawn across another hole."""

    def marks(self, page, name):
        """{(across, up) of each line's middle on paper from the view's, its length across and up}, chains joined."""
        mark = next(m for m in page.Marks if m.Of == drawing.views(page)[name])
        box = [float(n) for n in re.search(r'viewBox="0 0 (\S+) (\S+)"', mark.Symbol).groups()]
        found = []
        for line in re.findall(r'<path d="([^"]*)"', mark.Symbol):
            at = [float(n) for n in re.findall(r"-?[\d.]+", line)]
            xs, ys = [x - box[0] / 2 for x in at[::2]], [box[1] / 2 - y for y in at[1::2]]
            found.append(tuple(round(n, 2) for n in ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2,
                                                     max(xs) - min(xs), max(ys) - min(ys))))
        return set(found)

    def expected(self, page, name, x, y, across, up):
        """A line with its middle at (x, y) in inches from the view's low corner, `across` and `up` long without its ends."""
        view = drawing.views(page)[name]
        high = {"Front": 1, "Top": 3, "Right": 1}[name]
        wide = {"Front": 4, "Top": 4, "Right": 3}[name]
        k, more = INCH * view.Scale, 2 * center_lines.PAST
        return tuple(round(n, 2) for n in ((x - wide / 2) * k, (y - high / 2) * k,
                                           across * k + more if across else 0, up * k + more if up else 0))

    def test_where_it_is_round_and_from_the_side(self):
        self.bore(1, 1, 0.5)
        page = self.make(sizes="None")
        self.assertEqual(self.marks(page, "Top"), {self.expected(page, "Top", 1, 1, 0.5, 0),
                                                   self.expected(page, "Top", 1, 1, 0, 0.5)})
        self.assertEqual(self.marks(page, "Front"), {self.expected(page, "Front", 1, 0.5, 0, 1)})
        self.assertEqual(self.marks(page, "Right"), {self.expected(page, "Right", 1, 0.5, 0, 1)})

    def test_they_follow_the_part(self):
        hole = self.bore(1, 1, 0.5)
        page = self.make(sizes="None")
        hole.Placement.Base.x = 1.5 * INCH
        self.bore(3, 2, 0.25)
        self.assertEqual(self.marks(page, "Front"), {self.expected(page, "Front", 1.5, 0.5, 0, 1),
                                                     self.expected(page, "Front", 3, 0.5, 0, 1)})

    def test_two_behind_each_other_get_one_line(self):
        self.bore(1, 1, 0.5)
        self.bore(1, 2, 0.5, low=0.5)
        self.assertEqual(len(self.marks(self.make(sizes="None"), "Front")), 1)

    def test_a_rounded_corner_gets_none(self):
        fillet = self.body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (self.plate, [f"Edge{n}" for n, e in enumerate(self.plate.Shape.Edges, 1)
                                    if abs(e.tangentAt(e.FirstParameter).z) > .99])
        fillet.Radius = 6
        self.doc.recompute()
        page = self.make(sizes="None")
        self.assertEqual([self.marks(page, name) for name in ("Front", "Top")], [set(), set()])

    def test_laid_out_again(self):
        self.bore(1, 1, 0.5)
        page = self.make(sizes="None")
        drawing.lay_out(page, sheet="Tabloid")
        self.doc.recompute()
        self.assertEqual(self.marks(page, "Front"), {self.expected(page, "Front", 1, 0.5, 0, 1)})

    def test_taken_out_with_it(self):
        self.bore(1, 1, 0.5, low=0.5)
        before = {o.Name for o in self.doc.Objects}
        drawing.remove(self.make(sizes="Thorough"))
        self.doc.recompute()
        self.assertEqual({o.Name for o in self.doc.Objects}, before)


class TitleBlock(_Part):
    """ASME Y14.1: what a shop has to know of every size on the sheet, its number and revision, which angle."""

    def test_in_inches(self):
        said = dict(self.make().Template.EditableTexts)
        self.assertEqual(said["Units"], "DIMENSIONS ARE IN INCHES")
        self.assertEqual(said["Tolerances"], "TOLERANCES: .XX ±.01  .XXX ±.005")
        self.assertEqual(said["Angles"], "ANGLES ±1°")
        self.assertEqual(said["Standard"], "INTERPRET PER ASME Y14.5-2018")
        self.assertEqual((said["DrawingNo"], said["Rev"], said["Checked"]), ("", "-", ""))

    def test_in_millimeters(self):
        said = dict(self.make(sheet="A4", inches=False).Template.EditableTexts)
        self.assertEqual(said["Units"], "DIMENSIONS ARE IN MILLIMETERS")
        self.assertEqual(said["Tolerances"], "TOLERANCES: ISO 2768-m")
        self.assertEqual((said["Angles"], said["Standard"]), ("", ""))

    def test_the_users_own_words(self):
        """What they changed on the last one, asked for once."""
        page = self.make(words={"DrawnBy": "Sam", "Tolerances": "TOLERANCES: .XXX ±.010"})
        said = dict(page.Template.EditableTexts)
        self.assertEqual((said["DrawnBy"], said["Tolerances"]), ("Sam", "TOLERANCES: .XXX ±.010"))
        self.assertEqual(said["Title"], "Bracket")

    def test_which_angle(self):
        """The symbol and the words, drawn on each sheet."""
        for sheet in drawing_layout.SHEETS.values():
            with self.subTest(sheet=sheet.name):
                with open(f"{drawing.FOLDER}/{sheet.file}", encoding="utf8") as file:
                    text = file.read()
                self.assertIn("THIRD ANGLE" if sheet.third_angle else "FIRST ANGLE", text)
                self.assertIn(f">{sheet.size}</text>", text)

    def test_a_drawing_from_before(self):
        """Made before there was all this: Update Drawing brings it up to date, its words kept."""
        page = self.make(sizes="Thorough")
        for mark in page.Marks:
            self.doc.removeObject(mark.Name)
        page.removeProperty("Marks")
        page.removeProperty("Notes")
        drawing._say(page, DrawnBy="Sam")
        drawing.lay_out(page)
        self.doc.recompute()
        self.assertTrue(page.Marks)
        self.assertEqual(dict(page.Template.EditableTexts)["DrawnBy"], "Sam")


class Rows(_Block):
    """ASME Y14.5: the first line of a size 10 mm or more from the part, the next 6 mm or more from it; every number is
    read from the bottom of the sheet, so beside a view the rows are as far apart as a number is wide."""

    def test_how_far_out(self):
        for x, y in ((0.5, 0.5), (1.5, 1.25), (2.5, 2), (3.5, 2.5)):
            self.bore(x, y, 0.125)
        page = self.make(sizes="Thorough", sheet="Tabloid")
        for way, least in (("X", 6), ("Y", 10)):
            outs = sorted(abs(getattr(d, "Y" if way == "X" else "X").Value) for d in drawing.sizes(page)
                          if d.Type == f"Distance{way}" and d.References2D[0][0].Type == "Top")
            view = drawing.views(page)["Top"]
            half = (3 if way == "X" else 4) * INCH * view.Scale / 2
            self.assertGreaterEqual(outs[0] - half, 10, way)
            for a, b in zip(outs, outs[1:]):
                self.assertGreaterEqual(b - a, least, way)


if __name__ == "__main__":
    unittest.main()
