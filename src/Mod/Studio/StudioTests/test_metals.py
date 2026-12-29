# SPDX-License-Identifier: LGPL-2.1-or-later
"""The metal a sheet metal part is made of (PLAN 6.5, docs/adr/0044; studio.services.metals)."""

import os
import tempfile
import unittest
import uuid

import FreeCAD
import Part

from studio.services import flange, flat_pattern, fold, metals
from studio.services.settings import Settings

V = FreeCAD.Vector
INCH = 25.4
TEST_PARENT = "User parameter:BaseApp/Preferences/Mod/Studio/Tests"


def own_settings(test):
    name = "Metals" + uuid.uuid4().hex[:8]
    test.addCleanup(lambda: FreeCAD.ParamGet(TEST_PARENT).RemGroup(name))
    return Settings(f"{TEST_PARENT}/{name}")


class TheList(unittest.TestCase):
    def setUp(self):
        self.settings = own_settings(self)

    def size(self, metal, name, inches=True):
        return next(s for s in metals.sizes(metal, inches, self.settings) if s.name == name)

    def test_gauges_as_the_charts_print_them(self):
        """A gauge is another thickness in each metal."""
        for metal, thick in (("Mild steel", 0.0598), ("Galvanized steel", 0.0635), ("Stainless steel", 0.0625)):
            self.assertAlmostEqual(self.size(metal, "16 gauge").thickness, thick * INCH, 6)
        self.assertAlmostEqual(self.size("Mild steel", "11 gauge").thickness, 0.1196 * INCH, 6)

    def test_every_metal_has_numbers_that_make_sense(self):
        for inches in (True, False):
            for metal in metals.METALS:
                sizes = metals.sizes(metal, inches, self.settings)
                self.assertGreater(len(sizes), 5, metal)
                thick = [s.thickness for s in sizes]
                self.assertEqual(thick, sorted(thick))
                self.assertEqual(len({s.name for s in sizes}), len(sizes))
                for s in sizes:
                    self.assertGreaterEqual(s.radius, s.thickness * 0.99)
                    self.assertTrue(0.3 <= s.k <= 0.5)
                    self.assertFalse(s.own)

    def test_hard_aluminum_needs_a_bigger_radius(self):
        soft, hard = (self.size(f"Aluminum {a}", "0.063 in") for a in ("5052", "6061-T6"))
        self.assertGreater(hard.radius, 2 * soft.radius)

    def test_millimeters(self):
        self.assertAlmostEqual(self.size("Mild steel", "1.5 mm", inches=False).thickness, 1.5, 6)

    def test_the_nearest_to_a_thickness(self):
        self.assertEqual(metals.nearest("Mild steel", INCH / 8, True, self.settings).name, "11 gauge")

    def test_a_shops_own_numbers_are_kept(self):
        usual = self.size("Mild steel", "16 gauge")
        metals.remember(metals.Size("Mild steel", "16 gauge", usual.thickness, 0.8, 0.41), self.settings)
        kept = self.size("Mild steel", "16 gauge")
        self.assertEqual((round(kept.radius, 6), round(kept.k, 6), kept.own), (0.8, 0.41, True))
        self.assertEqual(self.size("Stainless steel", "16 gauge").own, False)
        metals.forget(kept, self.settings)
        self.assertEqual(self.size("Mild steel", "16 gauge"), usual)

    def test_a_thickness_of_its_own(self):
        metals.remember(metals.Size("Copper", "0.07 in", 0.07 * INCH, 2, 0.4), self.settings)
        sizes = metals.sizes("Copper", True, self.settings)
        self.assertEqual([s.thickness for s in sizes], sorted(s.thickness for s in sizes))
        self.assertIn("0.07 in", [s.name for s in sizes])

    def test_a_spoiled_setting_is_passed_over(self):
        self.settings.set(metals.OWN, "{not json")
        self.assertEqual(len(metals.sizes("Copper", True, self.settings)), len(metals.sizes("Copper", True, None)))
        self.settings.set(metals.OWN, '{"Copper": [["x", "y", 1, 2], 5]}')
        self.assertEqual(len(metals.sizes("Copper", True, self.settings)), len(metals.sizes("Copper", True, None)))


class ForAPart(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("Metal" + uuid.uuid4().hex[:8])
        name = self.doc.Name
        self.addCleanup(lambda: name in FreeCAD.listDocuments() and FreeCAD.closeDocument(name))
        self.doc.UndoMode = 1
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        sketch = self.body.newObject("Sketcher::SketchObject", "Sketch")
        ring = [V(0, 0, 0), V(80, 0, 0), V(80, 50, 0), V(0, 50, 0)]
        for a, b in zip(ring, ring[1:] + ring[:1]):
            sketch.addGeometry(Part.LineSegment(a, b))
        self.plate = self.body.newObject("PartDesign::Pad", "Plate")
        self.plate.Profile = sketch
        self.plate.Length = INCH / 8
        self.doc.recompute()
        self.steel = metals.nearest("Mild steel", 1.5, True, None)  # 16 gauge

    def wall(self, radius=3.0):
        top = self.plate.Shape.BoundBox.ZMax
        edge = next(f"Edge{n}" for n, e in enumerate(self.plate.Shape.Edges, 1)
                    if (e.CenterOfMass - V(80, 25, top)).Length < 1e-6)
        made = flange.make(self.body, self.plate, [edge], length=20, radius=radius)
        self.doc.recompute()
        return made

    def bent(self):
        sketch = self.body.newObject("Sketcher::SketchObject", "Line")
        sketch.Placement.Base = V(0, 0, self.plate.Length.Value)
        sketch.addGeometry(Part.LineSegment(V(25, 0, 0), V(25, 50, 0)))
        self.doc.recompute()
        made = fold.make(self.body, self.body.Tip, sketch, radius=3.0)
        self.doc.recompute()
        return made

    def pick(self, size):
        picked = metals.pick(self.body, size)
        self.doc.recompute()
        for obj in self.body.Group:
            self.assertTrue(obj.isValid(), f"{obj.Label}: {obj.getStatusString()}")
        return picked

    def test_none_to_begin_with(self):
        self.assertIsNone(metals.of(self.body))
        self.assertAlmostEqual(metals.k_for(self.body), 0.44)
        self.assertAlmostEqual(metals.thickness_of(self.body), INCH / 8, 6)

    def test_the_part_takes_its_thickness(self):
        picked = self.pick(self.steel)
        self.assertTrue(picked.thickness_set)
        self.assertAlmostEqual(self.plate.Length.Value, self.steel.thickness, 6)
        self.assertAlmostEqual(self.body.Shape.BoundBox.ZLength, self.steel.thickness, 6)
        now = metals.of(self.body)
        self.assertEqual((now.metal, now.name), ("Mild steel", "16 gauge"))
        self.assertAlmostEqual(metals.k_for(self.body), self.steel.k)

    def test_its_bends_take_the_radius_and_its_folds_the_k(self):
        wall, bent = self.wall(), self.bent()
        flat = flat_pattern.make(self.body)
        picked = self.pick(self.steel)
        self.assertEqual((picked.bends, picked.kept), (2, 0))
        self.assertAlmostEqual(wall.Radius.Value, self.steel.radius, 6)
        self.assertAlmostEqual(bent.Radius.Value, self.steel.radius, 6)
        self.assertAlmostEqual(bent.KFactor, self.steel.k)
        self.assertAlmostEqual(flat.KFactor, self.steel.k)
        self.assertTrue(flat.isValid(), flat.getStatusString())
        self.assertAlmostEqual(flat.Shape.BoundBox.ZLength, self.steel.thickness, 6)

    def test_a_radius_typed_for_one_bend_stays(self):
        wall = self.wall(radius=5)
        wall.OwnRadius = True
        picked = self.pick(self.steel)
        self.assertEqual((picked.bends, picked.kept), (0, 1))
        self.assertAlmostEqual(wall.Radius.Value, 5)

    def test_another_metal_later(self):
        wall = self.wall()
        self.pick(self.steel)
        hard = metals.nearest("Aluminum 6061-T6", 1.6, True, None)
        self.pick(hard)
        self.assertAlmostEqual(self.plate.Length.Value, hard.thickness, 6)
        self.assertAlmostEqual(wall.Radius.Value, hard.radius, 6)
        self.assertEqual(metals.of(self.body).metal, "Aluminum 6061-T6")

    def test_a_box_with_its_thin_side_any_way(self):
        body = self.doc.addObject("PartDesign::Body", "Upright")
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 3, 60, 40
        self.doc.recompute()
        self.assertTrue(metals.pick(body, self.steel).thickness_set)
        self.assertAlmostEqual(box.Length.Value, self.steel.thickness, 6)
        self.assertAlmostEqual(box.Height.Value, 40)

    def test_a_thickness_it_cannot_set_is_left(self):
        """One that follows a formula, or a shape from a file."""
        self.plate.setExpression("Length", "1 mm + 2 mm")
        self.doc.recompute()
        self.assertFalse(self.pick(self.steel).thickness_set)
        self.assertAlmostEqual(self.plate.Length.Value, 3)
        self.assertAlmostEqual(metals.of(self.body).radius, self.steel.radius, 6)

    def test_not_a_sheet_in_words(self):
        self.plate.Length = 60
        self.doc.recompute()
        with self.assertRaisesRegex(ValueError, "thick"):
            metals.pick(self.body, self.steel)
        self.assertIsNone(metals.of(self.body))

    def test_one_step_to_undo(self):
        self.doc.openTransaction("Metal")
        self.pick(self.steel)
        self.doc.commitTransaction()
        self.doc.undo()
        self.doc.recompute()
        self.assertIsNone(metals.of(self.body))
        self.assertAlmostEqual(self.plate.Length.Value, INCH / 8, 6)

    def test_saved_and_read_back(self):
        self.pick(self.steel)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "metal.FCStd")
            self.doc.saveAs(path)
            FreeCAD.closeDocument(self.doc.Name)
            doc = FreeCAD.openDocument(path)
            try:
                now = metals.of(doc.getObject("Body"))
                self.assertEqual((now.metal, now.name), ("Mild steel", "16 gauge"))
                self.assertAlmostEqual(now.radius, self.steel.radius, 6)
            finally:
                FreeCAD.closeDocument(doc.Name)
