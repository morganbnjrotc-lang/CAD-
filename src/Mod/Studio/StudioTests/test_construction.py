# SPDX-License-Identifier: LGPL-2.1-or-later
"""Construction solids (PLAN 5.7, docs/adr/0025): studio.services.construction.

A part marked as a construction solid is there for reference only (a motor's envelope, a stand-in for a bought
part): never combined with real solids (Combine takes it out, whichever side it is on, and a combined part isn't
marked), and left out of exports, drawings, the parts list and mass (`real`, `real_parts`). It stays a part:
it can be joined, moved and modeled on. Its features are construction too.
"""

import os
import tempfile
import unittest
import uuid

import FreeCAD

from studio.services import assembly, construction

V = FreeCAD.Vector


class _Design:
    def setUp(self):
        self.addCleanup(self.close)
        self.doc = FreeCAD.newDocument(f"Construction_{uuid.uuid4().hex[:8]}")
        self.plate = self.part(V(0, 0, 0), 60, 40, 5)
        self.motor = self.part(V(10, 10, 5), 20, 20, 30)  # the motor's envelope, on the plate
        self.bracket = self.part(V(40, 10, 5), 10, 20, 15)
        self.made = assembly.assembly_of(self.doc)

    def part(self, where, length, width, height):
        body = assembly.new_part(self.doc)
        box = body.newObject("PartDesign::AdditiveBox", "Shape")
        box.Length, box.Width, box.Height = length, width, height
        self.doc.recompute()
        body.Placement.Base = where
        self.doc.recompute()
        return body

    def close(self):
        if self.doc.Name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(self.doc.Name)

    def combine(self, body, tools):
        """Part Design's Combine (a Boolean feature in `body`, fusing `tools` into it)."""
        boolean = body.newObject("PartDesign::Boolean", "Combine")
        boolean.addObjects(tools)
        self.doc.recompute()
        return boolean


class Marking(_Design, unittest.TestCase):
    def test_a_part_marked_and_back(self):
        self.assertFalse(construction.is_construction(self.motor))
        construction.set_construction(self.motor, True)
        self.assertTrue(construction.is_construction(self.motor))
        self.assertTrue(construction.is_construction(self.motor.Tip), "its features too")
        self.assertFalse(construction.is_construction(self.plate))
        construction.set_construction(self.motor, False)
        self.assertFalse(construction.is_construction(self.motor))

    def test_a_feature_marks_its_part(self):
        construction.set_construction(self.motor.Tip, True)
        self.assertTrue(construction.is_construction(self.motor))

    def test_kept_in_the_file(self):
        construction.set_construction(self.motor, True)
        name = self.motor.Name
        path = os.path.join(tempfile.mkdtemp(), "construction.FCStd")
        self.doc.saveAs(path)
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(path)
        self.assertTrue(construction.is_construction(self.doc.getObject(name)))

    def test_marking_leaves_nothing_to_recompute(self):
        """The user, 2026-12-04: after Construction Solid the motor envelope kept FreeCAD's recompute mark on its
        icon (they read it as a "!"), and Ctrl+Z didn't clear it. Nothing about its shape changes."""
        construction.set_construction(self.motor, True)
        self.assertNotIn("Touched", self.motor.State)
        construction.set_construction(self.motor, False)
        self.assertNotIn("Touched", self.motor.State)

    def test_marking_a_part_from_an_older_file_leaves_nothing_to_recompute(self):
        """A part marked before this was fixed has the mark without what keeps it quiet."""
        self.motor.addProperty("App::PropertyBool", construction.MARK, "Studio", "As 5.7 first made it")
        self.doc.recompute()
        construction.set_construction(self.motor, True)
        self.assertNotIn("Touched", self.motor.State)

    def test_kept_quiet_in_the_file(self):
        construction.set_construction(self.motor, True)
        name = self.motor.Name
        path = os.path.join(tempfile.mkdtemp(), "construction.FCStd")
        self.doc.saveAs(path)
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(path)
        motor = self.doc.getObject(name)
        construction.set_construction(motor, False)
        self.assertNotIn("Touched", motor.State)

    def test_a_combined_part_isnt_marked(self):
        self.combine(self.plate, [self.bracket])
        with self.assertRaisesRegex(ValueError, "Combine"):
            construction.set_construction(self.bracket, True)
        self.assertFalse(construction.is_construction(self.bracket))


class NeverCombined(_Design, unittest.TestCase):
    def test_taken_out_of_a_combine(self):
        construction.set_construction(self.motor, True)
        alone = self.plate.Shape.Volume
        boolean = self.combine(self.plate, [self.motor, self.bracket])
        taken = construction.keep_out(boolean)
        self.assertEqual([p.Name for p in taken], [self.motor.Name])
        self.assertEqual([p.Name for p in boolean.Group], [self.bracket.Name])
        self.doc.recompute()
        self.assertAlmostEqual(self.plate.Shape.Volume, alone + self.bracket.Shape.Volume, places=3)

    def test_nothing_combined_into_one(self):
        construction.set_construction(self.motor, True)
        boolean = self.combine(self.motor, [self.bracket])
        self.assertEqual([p.Name for p in construction.keep_out(boolean)], [self.bracket.Name])
        self.assertEqual(boolean.Group, [])

    def test_a_watch_keeps_them_out_as_they_are_added(self):
        construction.set_construction(self.motor, True)
        told = []
        watch = construction.Watch(told.append)
        FreeCAD.addDocumentObserver(watch)
        self.addCleanup(FreeCAD.removeDocumentObserver, watch)
        boolean = self.combine(self.plate, [self.motor])
        self.assertEqual(boolean.Group, [])
        self.assertEqual(len(told), 1)
        self.assertIn(self.motor.Label, told[0])
        self.assertIn("construction", told[0])


class LeftOut(_Design, unittest.TestCase):
    def test_real_parts(self):
        construction.set_construction(self.motor, True)
        self.assertEqual([p.Name for p in construction.real_parts(self.doc)], [self.plate.Name, self.bracket.Name])

    def test_what_is_exported(self):
        construction.set_construction(self.motor, True)
        self.assertEqual([o.Name for o in construction.real([self.motor])], [])
        self.assertEqual([o.Name for o in construction.real([self.plate, self.motor])], [self.plate.Name])
        self.assertEqual([o.Name for o in construction.real([self.made])], [self.plate.Name, self.bracket.Name],
                         "the design: its real parts")
        construction.set_construction(self.motor, False)
        self.assertEqual([o.Name for o in construction.real([self.made])], [self.made.Name], "nothing to leave out")

    def test_a_step_file_holds_only_real_parts(self):
        import Import
        import Part

        construction.set_construction(self.motor, True)
        path = os.path.join(tempfile.mkdtemp(), "real.step")
        Import.export(construction.real([self.made]), path)
        solids = Part.read(path).Solids
        self.assertEqual(len(solids), 2)
        volumes = sorted(round(s.Volume) for s in solids)
        self.assertEqual(volumes, sorted(round(p.Shape.Volume) for p in (self.plate, self.bracket)))


if __name__ == "__main__":
    unittest.main()
