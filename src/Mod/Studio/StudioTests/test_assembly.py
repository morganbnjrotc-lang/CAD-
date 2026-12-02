# SPDX-License-Identifier: LGPL-2.1-or-later
"""One design, many parts (PLAN 5.1, docs/adr/0019): studio.services.assembly.

A part is a Part Design body. New Part in an empty design makes the first body; the next one makes the design
an assembly (FreeCAD's, with its Joints group) holding the design's parts, the first grounded, the parts where
they were; later parts join it. Ground fixes or frees a part. Part Design works in the parts as ever.
"""

import os
import tempfile
import unittest
import uuid

import FreeCAD

from studio.services import assembly

V = FreeCAD.Vector


class _Design:
    def setUp(self):
        self.doc = FreeCAD.newDocument(f"Design_{uuid.uuid4().hex[:8]}")
        self.addCleanup(lambda: FreeCAD.closeDocument(self.doc.Name))

    def body_with_a_box(self, name="Body", at=V()):
        body = self.doc.addObject("PartDesign::Body", name)
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 10, 10, 10
        body.Placement.Base = at
        self.doc.recompute()
        return body


class NewPart(_Design, unittest.TestCase):
    def test_in_an_empty_design_it_is_just_the_first_part(self):
        part = assembly.new_part(self.doc)
        self.assertEqual(part.TypeId, "PartDesign::Body")
        self.assertIsNone(part.getParentGeoFeatureGroup())
        self.assertIsNone(assembly.assembly_of(self.doc))
        self.assertEqual(assembly.parts(self.doc), [part])

    def test_the_second_part_makes_the_design_an_assembly(self):
        first = self.body_with_a_box("Flower", V(5, 0, 0))
        part = assembly.new_part(self.doc)
        self.doc.recompute()
        made = assembly.assembly_of(self.doc)
        self.assertIsNotNone(made)
        self.assertEqual(made.TypeId, "Assembly::AssemblyObject")
        self.assertEqual(made.Label, "Assembly")
        self.assertEqual(assembly.parts(self.doc), [first, part])
        self.assertEqual(first.getParentGeoFeatureGroup(), made)
        self.assertEqual(part.getParentGeoFeatureGroup(), made)
        self.assertEqual(part.Label, "Part 2")
        self.assertEqual(first.Placement.Base, V(5, 0, 0), "it stays where it was")
        self.assertLess(first.Shape.BoundBox.XMin - 5, 1e-9)
        self.assertTrue(assembly.is_grounded(first), "the first part stays put")
        self.assertFalse(assembly.is_grounded(part))
        self.assertIsNotNone(assembly.joint_group(made))

    def test_the_assembly_is_marked_as_freecads_new_assembly_marks_it(self):
        """FreeCAD's joint code treats it as an assembly only if its Type says so; unmarked, a joint moved the
        part picked second even when grounded (the user's try, 2026-12-01)."""
        self.body_with_a_box()
        assembly.new_part(self.doc)
        self.assertEqual(assembly.assembly_of(self.doc).Type, "Assembly")

    def test_later_parts_join_the_same_assembly(self):
        self.body_with_a_box()
        second = assembly.new_part(self.doc)
        third = assembly.new_part(self.doc)
        assemblies = [o for o in self.doc.Objects if o.TypeId == "Assembly::AssemblyObject"]
        self.assertEqual(len(assemblies), 1)
        self.assertEqual(assembly.parts(self.doc)[1:], [second, third])
        self.assertEqual(third.Label, "Part 3")

    def test_every_part_goes_in_and_nothing_else(self):
        first = self.body_with_a_box("Flower")
        stem = self.body_with_a_box("Stem", V(20, 0, 0))
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Sizes")
        loose = self.doc.addObject("Part::Box", "Loose")  # a Part workbench solid: not a part
        self.doc.recompute()
        part = assembly.new_part(self.doc)
        self.assertEqual(assembly.parts(self.doc), [first, stem, part])
        self.assertIsNone(sheet.getParentGeoFeatureGroup())
        self.assertIsNone(loose.getParentGeoFeatureGroup())
        self.assertTrue(assembly.is_grounded(first))
        self.assertFalse(assembly.is_grounded(stem))

    def test_part_design_works_in_a_new_part(self):
        self.body_with_a_box()
        part = assembly.new_part(self.doc)
        cylinder = part.newObject("PartDesign::AdditiveCylinder", "Peg")
        self.doc.recompute()
        self.assertTrue(cylinder.isValid(), cylinder.getStatusString())
        self.assertEqual(part.Tip, cylinder)
        self.assertGreater(part.Shape.Volume, 0)


class Ground(_Design, unittest.TestCase):
    def test_ground_fixes_and_frees_a_part(self):
        self.body_with_a_box()
        part = assembly.new_part(self.doc)
        self.assertTrue(assembly.set_grounded(part, True))
        self.assertTrue(assembly.is_grounded(part))
        assembly.set_grounded(part, True)
        grounds = [j for j in assembly.joint_group(assembly.assembly_of(self.doc)).Group
                   if getattr(j, "ObjectToGround", None) == part]
        self.assertEqual(len(grounds), 1, "grounded once")
        self.assertTrue(assembly.set_grounded(part, False))
        self.assertFalse(assembly.is_grounded(part))

    def test_only_parts_of_an_assembly_are_grounded(self):
        part = assembly.new_part(self.doc)
        with self.assertRaisesRegex(ValueError, "assembly"):
            assembly.set_grounded(part, True)

    def test_the_part_of_a_feature(self):
        first = self.body_with_a_box()
        assembly.new_part(self.doc)
        self.assertEqual(assembly.part_of(first.Group[-1]), first)
        self.assertEqual(assembly.part_of(first), first)
        self.assertIsNone(assembly.part_of(self.doc.addObject("Spreadsheet::Sheet", "S")))


class ActivePart(unittest.TestCase):
    def test_modeling_tools_want_the_picked_part_active(self):
        for command in ("PartDesign_Pad", "PartDesign_NewSketch", "PartDesign_Fillet", "PartDesign_Hole",
                        "Studio_Emboss", "Studio_Pipe", "Studio_Thread", "Studio_HoleChamfer", "Studio_Spline3D",
                        "Sketcher_NewSketch"):
            self.assertTrue(assembly.wants_active_part(command), command)
        for command in ("Std_ViewFitSelection", "Std_Measure", "Studio_Section", "Std_Delete", "Studio_Ground",
                        "Studio_NewPart", "PartDesign_Body", "Studio_CommandPalette", "Studio_ActivatePart"):
            self.assertFalse(assembly.wants_active_part(command), command)


class Kept(_Design, unittest.TestCase):
    def test_saved_and_reopened(self):
        first = self.body_with_a_box("Flower")
        part = assembly.new_part(self.doc)
        names = first.Name, part.Name
        path = os.path.join(tempfile.mkdtemp(), "Design.FCStd")
        self.doc.saveAs(path)
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(path)
        first, part = (self.doc.getObject(n) for n in names)
        self.assertEqual(assembly.parts(self.doc), [first, part])
        self.assertTrue(assembly.is_grounded(first))
        self.assertEqual(assembly.new_part(self.doc).Label, "Part 3")


if __name__ == "__main__":
    unittest.main()
