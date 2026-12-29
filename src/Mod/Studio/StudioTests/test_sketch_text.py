# SPDX-License-Identifier: LGPL-2.1-or-later
"""Text in sketches, laid out by Studio (PLAN 4.1, docs/adr/0015): studio.services.sketch_text.

A text box: lines as typed, the capitals the given height whatever the word, aligned in the box; the letters'
outlines are sketch geometry held by a sketch Group to a construction line along the box's bottom edge (the
frame), which carries the text's settings, so the text moves with it and is edited again later.
A text's font file is kept in its sketch (PLAN 4.2), so the text can be edited on a computer without the font.
Font: Noto Sans Regular (StudioTests/fonts), cap height 714 of 1000 units; Arial where it is (Windows).
"""

import math
import os
import shutil
import tempfile
import unittest
import uuid
import zipfile

import FreeCAD
import Part
import Sketcher

from StudioTests.test_fonts import with_fs_type
from studio.services import fonts, sketch_text
from studio.services.sketch_text import TextBox

V = FreeCAD.Vector
NOTO = os.path.join(os.path.dirname(__file__), "fonts", "NotoSans-Regular.ttf")
ARIAL = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts", "arial.ttf")


def box(text, **kw):
    settings = dict(text=text, family="Noto Sans", style="Regular", height=10.0, width=100.0, depth=40.0,
                    align="left", valign="bottom")
    settings.update(kw)
    return TextBox(**settings)


class InASketch(unittest.TestCase):
    """A sketch in a body, and texts added to it in Noto Sans."""

    def setUp(self):
        self.font = fonts.read(NOTO)
        self.doc = FreeCAD.newDocument("Text" + uuid.uuid4().hex[:8])
        self.doc.UndoMode = 1
        self.addCleanup(lambda: FreeCAD.closeDocument(self.doc.Name))
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        self.sketch = self.body.newObject("Sketcher::SketchObject", "Sketch")
        self.sketch.AttachmentSupport = [(self.body.Origin.OriginFeatures[3], "")]
        self.sketch.MapMode = "FlatFace"
        self.doc.recompute()

    def add(self, settings, corner=(0.0, 0.0), angle=0.0):
        frame = sketch_text.add(self.sketch, settings, self.font, corner, angle)
        self.doc.recompute()
        return frame

    def letters(self, frame=None):
        """The text's letters (not its construction lines) as one shape."""
        frames = [frame] if frame is not None else sketch_text.frames(self.sketch)
        ids = [i for f in frames for i in sketch_text.members(self.sketch, f) if not self.sketch.getConstruction(i)]
        return Part.Compound([self.sketch.Geometry[i].toShape() for i in ids])

    def save(self):
        """Saves the document in a folder of its own; its path."""
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "text.FCStd")
        self.doc.saveAs(path)
        return path

    def reopen(self, path):
        """Closes the document and opens `path` (opening a file already open gives back the same document)."""
        name = self.sketch.Name
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(path)
        self.sketch = self.doc.getObject(name)


class SketchText(InASketch):
    # sizes

    def test_the_capitals_are_the_height(self):
        self.add(box("H"))
        self.assertAlmostEqual(self.letters().BoundBox.YLength, 10.0, delta=0.02)

    def test_the_same_size_whatever_the_word(self):
        # FreeCAD's Text stretches each word to its line: "xz" would be as tall as "HEL" (letters with flat tops
        # and bottoms: round ones overshoot the lines a little)
        caps = self.letters(self.add(box("HEL"))).BoundBox.YLength
        small = self.letters(self.add(box("xz"), corner=(0, 50))).BoundBox.YLength
        self.assertAlmostEqual(caps, 10.0, delta=0.02)
        self.assertAlmostEqual(small / caps, self.font.x_height / self.font.cap_height, delta=0.02)

    def test_lines_as_typed(self):
        self.add(box("H\nH"))
        pitch = 10.0 * self.font.line_spacing / self.font.cap_height
        self.assertAlmostEqual(self.letters().BoundBox.YLength, 10.0 + pitch, delta=0.03)

    def test_line_spacing(self):
        self.add(box("H\nH", spacing=1.5))
        pitch = 1.5 * 10.0 * self.font.line_spacing / self.font.cap_height
        self.assertAlmostEqual(self.letters().BoundBox.YLength, 10.0 + pitch, delta=0.03)

    def test_a_blank_line_keeps_its_space(self):
        self.add(box("H\n\nH"))
        pitch = 10.0 * self.font.line_spacing / self.font.cap_height
        self.assertAlmostEqual(self.letters().BoundBox.YLength, 10.0 + 2 * pitch, delta=0.03)

    # in the box

    def test_left_center_and_right(self):
        for align, x in (("left", 0.0), ("center", 50.0), ("right", 100.0)):
            with self.subTest(align):
                frame = self.add(box("H", align=align))
                b = self.letters(frame).BoundBox
                edge = {"left": b.XMin, "center": (b.XMin + b.XMax) / 2, "right": b.XMax}[align]
                self.assertAlmostEqual(edge, x, delta=0.01)
                sketch_text.remove(self.sketch, frame)

    def test_top_middle_and_bottom(self):
        # top: the capitals' tops at the box's top; bottom: the last line on the box's bottom; middle: between
        for valign, y in (("top", 40.0), ("middle", 20.0), ("bottom", 0.0)):
            with self.subTest(valign):
                frame = self.add(box("H", valign=valign))
                b = self.letters(frame).BoundBox
                at = {"top": b.YMax, "middle": (b.YMin + b.YMax) / 2, "bottom": b.YMin}[valign]
                self.assertAlmostEqual(at, y, delta=0.02)
                sketch_text.remove(self.sketch, frame)

    def test_the_box_is_construction_around_it(self):
        frame = self.add(box("Hi"))
        lines = [i for i in [frame] + sketch_text.members(self.sketch, frame) if self.sketch.getConstruction(i)]
        self.assertEqual(len(lines), 4)
        outline = Part.Compound([self.sketch.Geometry[i].toShape() for i in lines]).BoundBox
        self.assertEqual((round(outline.XLength, 6), round(outline.YLength, 6)), (100.0, 40.0))
        self.assertTrue(all(not self.sketch.getConstruction(i) for i in sketch_text.members(self.sketch, frame)
                            if i not in lines))

    def test_placed_and_turned(self):
        frame = self.add(box("H", align="center", valign="middle"), corner=(5.0, 7.0), angle=90.0)
        b = self.letters(frame).BoundBox
        # turned a quarter: the box runs up from (5, 7), 100 long, 40 across to the left
        self.assertAlmostEqual((b.XMin + b.XMax) / 2, 5.0 - 20.0, delta=0.02)
        self.assertAlmostEqual((b.YMin + b.YMax) / 2, 7.0 + 50.0, delta=0.02)
        self.assertAlmostEqual(b.XLength, 10.0, delta=0.02)  # the capitals' height, now across

    # the frame holds it

    def test_it_moves_with_its_line(self):
        # the line held to its length and angle, so that moving one end moves it whole
        frame = self.add(box("Hi"))
        self.sketch.addConstraint(Sketcher.Constraint("Horizontal", frame))
        self.sketch.addConstraint(Sketcher.Constraint("Distance", frame, 100.0))
        self.doc.recompute()
        before = self.letters().BoundBox
        self.sketch.addConstraint(Sketcher.Constraint("DistanceX", frame, 1, 30.0))
        self.sketch.addConstraint(Sketcher.Constraint("DistanceY", frame, 1, 20.0))
        self.doc.recompute()
        after = self.letters().BoundBox
        self.assertAlmostEqual(after.XMin - before.XMin, 30.0, places=6)
        self.assertAlmostEqual(after.YMin - before.YMin, 20.0, places=6)

    def test_fully_defined_once_its_line_is(self):
        frame = self.add(box("Hi"))
        for c in (Sketcher.Constraint("DistanceX", frame, 1, 0.0), Sketcher.Constraint("DistanceY", frame, 1, 0.0),
                  Sketcher.Constraint("Horizontal", frame), Sketcher.Constraint("Distance", frame, 100.0)):
            self.sketch.addConstraint(c)
        self.doc.recompute()
        self.assertTrue(self.sketch.FullyConstrained)

    def test_it_extrudes(self):
        self.add(box("Hi"))
        pad = self.body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = self.sketch
        pad.Length = 2
        self.doc.recompute()
        self.assertTrue(pad.isValid(), pad.getStatusString())
        self.assertEqual(len(pad.Shape.Solids), 3)  # H, the i's stem and its dot

    # read back and edited

    def test_read_back(self):
        settings = box("Lesleigh's \"sun\" flower\nséance & <more>", align="center", valign="middle", spacing=1.2)
        frame = self.add(settings)
        self.assertEqual(sketch_text.read(self.sketch, frame), settings)

    def test_it_survives_save_and_reopen(self):
        # quotes, ampersands and angle brackets too: FreeCAD writes a geometry's text unescaped into the file
        settings = box("Lesleigh's \"sun\" flower\nséance & <more>")
        self.add(settings)
        letters = len(self.sketch.Geometry)
        self.reopen(self.save())
        self.assertEqual(len(self.sketch.Geometry), letters)
        [frame] = sketch_text.frames(self.sketch)
        self.assertEqual(sketch_text.read(self.sketch, frame), settings)

    def test_found_after_other_geometry_goes(self):
        self.sketch.addGeometry(Part.LineSegment(V(-50, -50, 0), V(-40, -40, 0)))
        frame = self.add(box("Hi"))
        self.sketch.delGeometry(0)
        self.doc.recompute()
        self.assertEqual(sketch_text.frames(self.sketch), [frame - 1])
        self.assertEqual(sketch_text.read(self.sketch, frame - 1).text, "Hi")

    def test_a_longer_line_makes_it_bigger(self):
        frame = self.add(box("H"))
        self.sketch.addConstraint(Sketcher.Constraint("Distance", frame, 150.0))
        self.doc.recompute()
        read = sketch_text.read(self.sketch, frame)
        self.assertAlmostEqual(read.width, 150.0, places=6)
        self.assertAlmostEqual(read.height, 15.0, places=6)
        self.assertAlmostEqual(read.depth, 60.0, places=6)
        self.assertAlmostEqual(self.letters().BoundBox.YLength / read.height, 1.0, delta=0.01)

    def test_edited(self):
        frame = self.add(box("Hi"))
        self.sketch.addConstraint(Sketcher.Constraint("DistanceX", frame, 1, 30.0))
        self.doc.recompute()
        changed = box("Hello\nthere", height=5.0, align="right")
        frame = sketch_text.edit(self.sketch, frame, changed, self.font)
        self.doc.recompute()
        self.assertEqual(sketch_text.read(self.sketch, frame), changed)
        self.assertEqual(sketch_text.frames(self.sketch), [frame])
        self.assertEqual([c.Type for c in self.sketch.Constraints].count("Group"), 1)
        self.assertIn("DistanceX", [c.Type for c in self.sketch.Constraints], "the user's constraint on the line")
        self.assertAlmostEqual(self.letters().BoundBox.XMax, 130.0, delta=0.01)  # right-aligned, the box moved 30

    def test_a_wider_box_lengthens_the_line(self):
        frame = self.add(box("H"))
        frame = sketch_text.edit(self.sketch, frame, box("H", width=120.0), self.font)
        self.doc.recompute()
        line = self.sketch.Geometry[frame]
        self.assertAlmostEqual(line.length(), 120.0, places=6)
        self.assertAlmostEqual(self.letters().BoundBox.YLength, 10.0, delta=0.02)

    def test_one_undo_step_each(self):
        frame = self.add(box("Hi"))
        sketch_text.edit(self.sketch, frame, box("Hello"), self.font)
        self.doc.recompute()
        self.doc.undo()
        self.doc.recompute()
        self.assertEqual(sketch_text.read(self.sketch, sketch_text.frames(self.sketch)[0]).text, "Hi")
        self.doc.undo()
        self.doc.recompute()
        self.assertEqual(sketch_text.frames(self.sketch), [])
        self.assertEqual(len(self.sketch.Geometry), 0)

    def test_inside_a_panels_step_it_adds_none(self):
        # the tool's preview: the panel opens the step (FreeCAD counts it as open only once something
        # changed, so the panel says so) and the text joins it; Cancel takes it all back
        self.doc.openTransaction("Text panel")
        frame = sketch_text.add(self.sketch, box("Hi"), self.font, step=False)
        sketch_text.edit(self.sketch, frame, box("Hello"), self.font, step=False)
        self.assertTrue(self.doc.HasPendingTransaction)
        self.doc.abortTransaction()
        self.doc.recompute()
        self.assertEqual(len(self.sketch.Geometry), 0)

    def test_removed(self):
        self.sketch.addGeometry(Part.LineSegment(V(-50, -50, 0), V(-40, -40, 0)))
        frame = self.add(box("Hi"))
        sketch_text.remove(self.sketch, frame)
        self.doc.recompute()
        self.assertEqual(len(self.sketch.Geometry), 1)
        self.assertEqual(len(self.sketch.Constraints), 0)

    # a box fitted to its text (a new text's, as it is typed)

    def test_a_fitted_box_wraps_the_text(self):
        frame = self.add(box("H\nHH", fit=True, width=1.0, depth=1.0))
        settings = sketch_text.read(self.sketch, frame)
        ink = self.letters(frame).BoundBox
        pitch = 10.0 * self.font.line_spacing / self.font.cap_height
        self.assertAlmostEqual(settings.depth, 10.0 + pitch, places=6)  # the capitals' top to the last baseline
        self.assertAlmostEqual(settings.width, ink.XLength, delta=1e-6)  # the widest line
        self.assertAlmostEqual(ink.XMin, 0.0, delta=1e-6)
        self.assertAlmostEqual(ink.YMax, settings.depth, delta=0.02)
        self.assertAlmostEqual(self.sketch.Geometry[frame].length(), settings.width, places=6)

    def test_a_fitted_box_follows_an_edit(self):
        frame = self.add(box("H", fit=True))
        narrow = sketch_text.read(self.sketch, frame).width
        frame = sketch_text.edit(self.sketch, frame, box("HHH", fit=True), self.font)
        self.doc.recompute()
        self.assertGreater(sketch_text.read(self.sketch, frame).width, 2.5 * narrow)

    def test_an_empty_fitted_box_stays_a_square(self):
        frame = self.add(box("", fit=True))
        settings = sketch_text.read(self.sketch, frame)
        self.assertEqual((settings.width, settings.depth), (10.0, 10.0))
        self.assertEqual([i for i in sketch_text.members(self.sketch, frame) if not self.sketch.getConstruction(i)], [])

    def test_only_studios_texts(self):
        # a plain line, and FreeCAD's own Text, aren't Studio texts
        self.sketch.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 0, 0)), True)
        self.add(box("Hi"))
        self.assertEqual(len(sketch_text.frames(self.sketch)), 1)
        self.assertIsNone(sketch_text.read(self.sketch, 0))


class Centered(InASketch):
    """A text's middle put, and kept, in the middle of a shape (engine batch 11, the user: "I had a hard time placing
    the text centered")."""

    def outline(self, x, y, width, height):
        corners = [V(x, y, 0), V(x + width, y, 0), V(x + width, y + height, 0), V(x, y + height, 0)]
        for i in range(4):
            self.sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]), False)
        self.doc.recompute()

    def assertMiddle(self, frame, x, y):
        at = sketch_text.middle(self.sketch, frame)
        self.assertAlmostEqual(at[0], x, places=6)
        self.assertAlmostEqual(at[1], y, places=6)
        ink = self.letters(frame).BoundBox
        self.assertAlmostEqual((ink.XMin + ink.XMax) / 2, x, places=4, msg="the letters' own middle")

    def test_the_smallest_closed_shape_round_a_spot(self):
        self.outline(0, 0, 200, 100)
        self.outline(20, 10, 60, 30)
        self.sketch.addGeometry(Part.Circle(V(150, 50, 0), V(0, 0, 1), 20), False)
        self.sketch.addGeometry(Part.LineSegment(V(0, 200, 0), V(50, 200, 0)), False)  # closes nothing
        self.doc.recompute()
        self.assertEqual([round(c, 6) for c in sketch_text.room_round(self.sketch, (30, 20))], [50, 25])
        self.assertEqual([round(c, 6) for c in sketch_text.room_round(self.sketch, (140, 50))], [150, 50])
        self.assertEqual([round(c, 6) for c in sketch_text.room_round(self.sketch, (10, 90))], [100, 50])
        self.assertIsNone(sketch_text.room_round(self.sketch, (20, 201)))

    def test_letters_and_construction_are_no_room(self):
        self.add(box("O", height=50, fit=True))
        frame = self.sketch.addGeometry(Part.Circle(V(25, 25, 0), V(0, 0, 1), 100), True)
        self.doc.recompute()
        self.assertTrue(self.sketch.getConstruction(frame))
        self.assertIsNone(sketch_text.room_round(self.sketch, (20, 25)), "inside the O")

    def test_an_edit_about_its_middle(self):
        frame = self.add(box("Text", fit=True), corner=(7, 9))
        x, y = sketch_text.middle(self.sketch, frame)
        for text in ("A&B", "A much longer name"):
            frame = sketch_text.edit(self.sketch, frame, box(text, fit=True), self.font, middle=(x, y))
            self.doc.recompute()
            self.assertMiddle(frame, x, y)

    def test_a_turned_text_about_its_middle(self):
        frame = self.add(box("Text", fit=True), corner=(7, 9), angle=30)
        frame = sketch_text.edit(self.sketch, frame, box("Longer", fit=True), self.font, middle=(40, 50))
        self.doc.recompute()
        at = sketch_text.middle(self.sketch, frame)
        self.assertAlmostEqual(at[0], 40, places=6)
        self.assertAlmostEqual(at[1], 50, places=6)
        way = self.sketch.Geometry[frame]
        self.assertAlmostEqual((way.EndPoint - way.StartPoint).getAngle(V(1, 0, 0)), math.radians(30), places=6)

    def test_centered_in_the_shape_round_it(self):
        self.outline(0, 0, 200, 100)
        frame = self.add(box("A&B", fit=True), corner=(20, 20))
        frame = sketch_text.center(self.sketch, frame, self.font)
        self.doc.recompute()
        self.assertMiddle(frame, 100, 50)

    def test_a_text_held_elsewhere_is_let_go_first(self):
        self.outline(0, 0, 200, 100)
        frame = self.add(box("A&B", fit=True), corner=(20, 20))
        self.sketch.addConstraint([Sketcher.Constraint("DistanceX", -1, 1, frame, 1, 20.0),
                                   Sketcher.Constraint("DistanceY", -1, 1, frame, 1, 20.0),
                                   Sketcher.Constraint("Horizontal", frame)])
        self.doc.recompute()
        frame = sketch_text.center(self.sketch, frame, self.font)
        self.doc.recompute()
        self.assertMiddle(frame, 100, 50)
        kinds = [c.Type for c in self.sketch.Constraints]
        self.assertEqual((kinds.count("DistanceX"), kinds.count("DistanceY"), kinds.count("Horizontal")), (0, 0, 1))

    def test_no_shape_round_it(self):
        frame = self.add(box("A&B", fit=True), corner=(20, 20))
        self.assertIsNone(sketch_text.center(self.sketch, frame, self.font))
        self.assertAlmostEqual(self.sketch.Geometry[frame].StartPoint.x, 20, places=6)


class Validated(InASketch):
    """Validate Sketch leaves a text's letters out: their ends are held by the text's group, not by Coincident, and it
    counted 75 of them missing (engine batch 11, the user: "it should a whole bunch of issues with the letters"). Fix
    added 75 constraints. (core, POLISH #186)"""

    def setUp(self):
        super().setUp()
        self.add(box("FUEL"))
        self.count = len(self.sketch.Constraints)

    def test_no_coincidence_missing_between_letters_ends(self):
        self.assertEqual(self.sketch.detectMissingPointOnPointConstraints(1e-4), 0)
        self.sketch.makeMissingPointOnPointCoincident()
        self.assertEqual(len(self.sketch.Constraints), self.count)

    def test_no_equal_level_or_plumb_missing_in_letters(self):
        self.assertEqual(self.sketch.detectMissingEqualityConstraints(1e-4), 0)
        self.assertLessEqual(self.sketch.detectMissingVerticalHorizontalConstraints(1e-4), 1,
                             "only the line the text stands on, free to turn")

    def test_the_users_own_lines_still_are(self):
        corner = V(100, 100, 0)
        self.sketch.addGeometry(Part.LineSegment(corner, V(130, 107, 0)), False)
        self.sketch.addGeometry(Part.LineSegment(corner, V(109, 150, 0)), False)
        self.assertEqual(self.sketch.detectMissingPointOnPointConstraints(1e-4), 1)


class KeptFonts(InASketch):
    """A text's font file kept in its sketch (PLAN 4.2): saved in the file, offered for editing where the font
    isn't installed; never for a font whose license forbids it (its OS/2 fsType)."""

    def folder(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        return folder

    def test_a_texts_font_is_kept(self):
        self.add(box("Hi"))
        [kept] = sketch_text.kept_fonts(self.sketch)
        self.assertEqual((kept.family, kept.style), ("Noto Sans", "Regular"))
        self.assertNotEqual(os.path.normcase(kept.path), os.path.normcase(NOTO))
        self.assertEqual(open(kept.path, "rb").read(), open(NOTO, "rb").read())
        self.assertEqual(sketch_text.unkept(self.sketch), [])

    def test_once_for_two_texts(self):
        self.add(box("Hi"))
        self.add(box("there"), corner=(0, 50))
        self.assertEqual(len(sketch_text.kept_fonts(self.sketch)), 1)

    def test_in_the_file(self):
        self.add(box("Hi"))
        path = self.save()
        noto = open(NOTO, "rb").read()
        with zipfile.ZipFile(path) as archive:
            self.assertTrue(any(archive.read(n) == noto for n in archive.namelist() if n.lower().endswith(".ttf")))

    def test_edited_on_a_computer_without_the_font(self):
        installed = os.path.join(self.folder(), "GoneSoon.ttf")
        shutil.copy(NOTO, installed)
        frame = sketch_text.add(self.sketch, box("Hi"), fonts.read(installed))
        self.doc.recompute()
        path = self.save()
        self.reopen(path)
        os.remove(installed)  # the font isn't on this computer any more
        [kept] = sketch_text.kept_fonts(self.sketch)
        self.assertTrue(os.path.exists(kept.path))
        frame = sketch_text.edit(self.sketch, frame, box("HEL"), kept)  # capitals: their height is the text's
        self.doc.recompute()
        self.assertEqual(sketch_text.read(self.sketch, frame).text, "HEL")
        self.assertAlmostEqual(self.letters().BoundBox.YLength, 10.0, delta=0.05)

    def test_a_font_whose_license_forbids_it_is_left_out(self):
        restricted = fonts.read(with_fs_type(NOTO, self.folder(), 2))
        sketch_text.add(self.sketch, box("Hi"), restricted)
        self.doc.recompute()
        self.assertEqual(sketch_text.kept_fonts(self.sketch), [])
        self.assertEqual(sketch_text.unkept(self.sketch), ["Noto Sans Regular"])

    @unittest.skipUnless(os.path.exists(ARIAL), "Windows' Arial")
    def test_a_font_no_longer_used_goes(self):
        frame = self.add(box("Hi"))
        arial = fonts.read(ARIAL)
        frame = sketch_text.edit(self.sketch, frame, box("Hi", family="Arial"), arial)
        self.doc.recompute()
        self.assertEqual([f.family for f in sketch_text.kept_fonts(self.sketch)], ["Arial"])
        sketch_text.remove(self.sketch, frame)
        self.doc.recompute()
        self.assertEqual(sketch_text.kept_fonts(self.sketch), [])

    def test_undone_with_its_text(self):
        self.add(box("Hi"))
        self.doc.undo()
        self.doc.recompute()
        self.assertEqual(sketch_text.kept_fonts(self.sketch), [])
