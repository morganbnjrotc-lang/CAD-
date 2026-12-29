# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sheet folded along a sketched line (PLAN 6.4, docs/adr/0044; studio.services.fold)."""

import math
import os
import tempfile
import unittest
import uuid

import FreeCAD
import Part

from studio.services import flange, fold, unfold

V = FreeCAD.Vector
T, R = 2.0, 2.0
NEUTRAL = R + unfold.K_FACTOR * T
BEND = math.pi / 2 * NEUTRAL  # how much of the sheet a right angle takes


class _Sheet(unittest.TestCase):
    """A part with a 60 x 40 x 2 plate, its corner at the origin, and a sketch on its top."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("Fold" + uuid.uuid4().hex[:8])
        name = self.doc.Name
        self.addCleanup(lambda: name in FreeCAD.listDocuments() and FreeCAD.closeDocument(name))
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        self.plate = self.body.newObject("PartDesign::AdditiveBox", "Plate")
        self.plate.Length, self.plate.Width, self.plate.Height = 60, 40, T
        self.doc.recompute()

    def sketch(self, *lines, z=T):
        made = self.body.newObject("Sketcher::SketchObject", "Lines")
        made.Placement.Base = V(0, 0, z)
        for a, b in lines:
            made.addGeometry(Part.LineSegment(V(*a, 0), V(*b, 0)))
        self.doc.recompute()
        return made

    def fold(self, *lines, z=T, **settings):
        settings.setdefault("radius", R)
        feature = self.body.Tip
        made = fold.make(self.body, feature, self.sketch(*lines, z=z), [], **settings)
        self.doc.recompute()
        self.good(made)
        return made

    def good(self, made):
        self.assertTrue(made.isValid(), made.getStatusString())
        self.assertTrue(made.Shape.isValid())
        self.assertEqual(len(made.Shape.Solids), 1)

    def box(self, shape):
        box = shape.BoundBox
        return tuple(round(v, 4) + 0.0 for v in (box.XMin, box.XMax, box.YMin, box.YMax, box.ZMin, box.ZMax))

    def same_flat(self, folded, sheet_area, bends=1):
        flat = unfold.Sheet(folded).flat()
        self.assertEqual(len(flat.bends), bends)
        self.assertFalse(flat.overlaps)
        self.assertAlmostEqual(flat.face.Area, sheet_area, delta=1e-4 * sheet_area)
        return flat


ACROSS = ((40, 0), (40, 40))


class AlongALine(_Sheet):
    def test_the_smaller_side_folds_up(self):
        made = self.fold(ACROSS)
        reach = 40 - BEND / 2 + R + T
        high = 20 - BEND / 2 + R + T
        self.assertEqual(self.box(made.Shape), (0, round(reach, 4), 0, 40, 0, round(high, 4)))

    def test_the_flat_pattern_is_the_sheet_it_was(self):
        """PLAN 6.4, with the line where it was drawn."""
        flat = self.same_flat(self.fold(ACROSS).Shape, 60 * 40)
        box = flat.face.BoundBox
        self.assertAlmostEqual(box.XLength, 60, 4)
        self.assertAlmostEqual(box.YLength, 40, 4)
        x = flat.bends[0].start.x
        self.assertAlmostEqual(min(x, 60 - x), 20, 4)

    def test_the_line_moved_moves_the_fold(self):
        made = self.fold(ACROSS)
        sketch = made.Line[0]
        for x in (50, 12):  # past the middle too: the side that stayed still stays
            sketch.moveGeometry(0, 1, V(x, 0, 0))
            sketch.moveGeometry(0, 2, V(x, 40, 0))
            self.doc.recompute()
            self.good(made)
            self.assertAlmostEqual(made.Shape.BoundBox.XMax, x - BEND / 2 + R + T, 4)
            self.same_flat(made.Shape, 60 * 40)

    def test_down(self):
        made = self.fold(ACROSS, down=True)
        self.assertAlmostEqual(made.Shape.BoundBox.ZMax, T, 4)
        self.assertAlmostEqual(made.Shape.BoundBox.ZMin, T - (20 - BEND / 2 + R + T), 4)
        self.same_flat(made.Shape, 60 * 40)

    def test_a_sketch_under_the_sheet_folds_it_up_too(self):
        """A plate extruded from the ground plane, the line drawn on that plane."""
        self.assertEqual(self.box(self.fold(ACROSS, z=0).Shape), self.box(self.fold_again().Shape))

    def fold_again(self):
        self.setUp()
        return self.fold(ACROSS)

    def test_other_angles(self):
        for angle in (30, 135, 180):
            with self.subTest(angle=angle):
                self.setUp()
                made = self.fold(ACROSS, angle=angle)
                self.assertAlmostEqual(unfold.Sheet(made.Shape).bends[0].angle, angle, 3)
                self.same_flat(made.Shape, 60 * 40)

    def test_a_short_line_folds_right_across(self):
        self.assertEqual(self.box(self.fold(((40, 15), (40, 25))).Shape), self.box(self.fold_again().Shape))

    def test_a_slanted_line(self):
        made = self.fold(((35, 0), (45, 40)))
        self.same_flat(made.Shape, 60 * 40)
        self.assertAlmostEqual(made.Shape.Volume, 60 * 40 * T, delta=0.02 * 60 * 40 * T)

    def test_the_other_piece_stays(self):
        made = self.fold(ACROSS)
        fold.hold_next(made)
        self.doc.recompute()
        self.good(made)
        self.assertAlmostEqual(made.Shape.BoundBox.XMax, 60, 4)
        self.assertAlmostEqual(made.Shape.BoundBox.XMin, 40 + BEND / 2 - R - T, 4)
        self.same_flat(made.Shape, 60 * 40)
        fold.hold_next(made)
        self.doc.recompute()
        self.assertAlmostEqual(made.Shape.BoundBox.XMin, 0, 4)

    def test_two_lines_make_a_channel(self):
        made = self.fold(((15, 0), (15, 40)), ((45, 0), (45, 40)))
        self.assertAlmostEqual(made.Shape.BoundBox.XLength, 30 - BEND + 2 * (R + T), 4)
        self.assertAlmostEqual(made.Shape.BoundBox.ZMax, 15 - BEND / 2 + R + T, 4)
        self.same_flat(made.Shape, 60 * 40, bends=2)

    def test_lines_one_after_the_other_go_round(self):
        """The far piece moves with both folds."""
        self.plate.Length = 100
        self.doc.recompute()
        made = self.fold(((60, 0), (60, 40)), ((80, 0), (80, 40)))
        self.same_flat(made.Shape, 100 * 40, bends=2)
        self.assertAlmostEqual(made.Shape.BoundBox.XMax, 60 - BEND / 2 + R + T, 4)
        self.assertLess(made.Shape.BoundBox.ZMax, 40)

    def test_a_hole_in_the_bend(self):
        """The metal round a hole is bent with the rest."""
        for tool, area, bends in ((Part.makeCylinder(2, T, V(40, 20, 0)), math.pi * 4, 1),
                           (Part.makeBox(3, 6, T, V(39, 10, 0)), 18, 1),
                           (Part.makeCylinder(6, T, V(42, 20, 0)), math.pi * 36, 2),  # it parts the bend
                           (Part.makeCylinder(5, T, V(40, 0, 0)), math.pi * 12.5, 1)):
            with self.subTest(area=area):
                shape = self.plate.Shape.cut(tool)
                made = fold.folded(shape, [(V(40, 0, T), V(40, 40, T))], V(0, 0, 1), radius=R)
                self.assertTrue(made.isValid())
                self.assertEqual(len(made.Solids), 1)
                self.same_flat(made, 60 * 40 - area, bends)

    def test_only_the_tab_the_line_is_on(self):
        """A sheet with two tabs beside each other: the line on one folds that one."""
        shape = self.plate.Shape.cut(Part.makeBox(30, 4, T, V(30, 18, 0)))
        made = fold.folded(shape, [(V(45, 2, T), V(45, 16, T))], V(0, 0, 1), radius=R)
        self.assertAlmostEqual(made.BoundBox.XMax, 60, 4)
        self.assertGreater(made.BoundBox.ZMax, 10)
        self.same_flat(made, 60 * 40 - 30 * 4)

    def test_a_wall_already_there_goes_along(self):
        end = next(f"Edge{n}" for n, e in enumerate(self.plate.Shape.Edges, 1)
                   if (e.CenterOfMass - V(60, 20, T)).Length < 1e-6)
        flange.make(self.body, self.plate, [end], length=10, radius=R)
        self.doc.recompute()
        made = self.fold(((30, 0), (30, 40)))
        self.assertEqual(len(unfold.Sheet(made.Shape).bends), 2)

    def test_it_follows_the_plate(self):
        made = self.fold(ACROSS)
        self.plate.Length = 80
        self.doc.recompute()
        self.good(made)
        self.assertAlmostEqual(made.Shape.BoundBox.ZMax, 40 - BEND / 2 + R + T, 4)

    def test_saved_and_read_back(self):
        made = self.fold(ACROSS, angle=60, down=True)
        box = self.box(made.Shape)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "fold.FCStd")
            self.doc.saveAs(path)
            FreeCAD.closeDocument(self.doc.Name)
            self.doc = FreeCAD.openDocument(path)
            again = self.doc.getObject("Fold")
            again.touch()
            self.doc.recompute()
            self.assertTrue(again.isValid(), again.getStatusString())
            self.assertEqual(self.box(again.Shape), box)
            FreeCAD.closeDocument(self.doc.Name)


class Ready(_Sheet):
    """The line just drawn is found without a pick."""

    def test_the_last_sketch_nothing_is_made_from(self):
        self.assertIsNone(fold.ready_sketch(self.body))
        self.sketch(((20, 0), (20, 40)))
        last = self.sketch(ACROSS)
        self.assertEqual(fold.ready_sketch(self.body), last)
        fold.make(self.body, self.plate, last, [], radius=R)
        self.doc.recompute()
        self.assertNotEqual(fold.ready_sketch(self.body), last)

    def test_not_one_that_cannot_fold_it(self):
        self.sketch(((80, 0), (80, 40)))
        self.assertIsNone(fold.ready_sketch(self.body))

    def test_the_thickness_there(self):
        self.assertAlmostEqual(fold.thickness(self.plate.Shape, self.sketch(ACROSS)), T, 6)


class Refused(_Sheet):
    def refused(self, words, *lines, shape=None, **settings):
        lines = [(V(*a, T), V(*b, T)) for a, b in lines]
        with self.assertRaisesRegex(ValueError, words):
            fold.folded(shape or self.plate.Shape, lines, V(0, 0, 1), **{"radius": R, **settings})

    def test_in_words(self):
        self.refused("line")
        self.refused("isn't on the sheet", ((80, 0), (80, 40)))
        self.refused("too near", ((59, 0), (59, 40)))
        self.refused("cross|too near each other", ((40, 0), (40, 40)), ((30, 0), (50, 40)))
        self.refused("too near each other", ((40, 0), (40, 40)), ((42, 0), (42, 40)))
        self.refused("angle", ACROSS, angle=0)
        self.refused("angle", ACROSS, angle=190)
        self.refused("radius", ACROSS, radius=0)

    def test_the_sheet_going_on_round_the_fold(self):
        """A window in the sheet: a line on the bar beside it can't fold on its own."""
        shape = self.plate.Shape.cut(Part.makeBox(20, 20, T, V(20, 10, 0)))
        self.refused("round", ((30, 2), (30, 8)), shape=shape)

    def test_a_wall_across_the_line(self):
        side = next(f"Edge{n}" for n, e in enumerate(self.plate.Shape.Edges, 1)
                    if (e.CenterOfMass - V(30, 40, T)).Length < 1e-6)
        adds, _ = flange.tool(self.plate.Shape, [side], 15, 90, R)
        self.refused("wall", ACROSS, shape=self.plate.Shape.fuse(adds).removeSplitter())

    def test_a_block(self):
        self.refused("thick", ((20, 0), (20, 40)), shape=Part.makeBox(60, 40, 40, V(0, 0, T - 40)))

    def test_a_curve_in_the_sketch(self):
        sketch = self.sketch()
        sketch.addGeometry(Part.Circle(V(30, 20, 0), V(0, 0, 1), 5))
        self.doc.recompute()
        with self.assertRaisesRegex(ValueError, "straight line"):
            fold.make(self.body, self.plate, sketch, [], radius=R)
