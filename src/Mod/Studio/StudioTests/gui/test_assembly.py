# SPDX-License-Identifier: LGPL-2.1-or-later
"""One design, many parts in the app (PLAN 5.1, docs/adr/0019; studio.shell.assembly): New Part on the toolbar
for nothing picked and in the Assemble group; in a design with one part it makes an assembly holding both, as
one undo step, the new part the active body; Ground fixes or frees the picked part."""

import unittest
import uuid

import FreeCAD
import FreeCADGui

from StudioTests.gui.sketch_input import settle
from studio.services import assembly


class Parts(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("Parts" + uuid.uuid4().hex[:8])
        self.addCleanup(self.close)
        self.first = self.doc.addObject("PartDesign::Body", "Body")
        box = self.first.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 10, 10, 10
        self.doc.recompute()
        FreeCADGui.Selection.clearSelection()
        settle(100)

    def close(self):
        FreeCAD.closeDocument(self.doc.Name)
        settle(50)

    def run_command(self, name):
        self.assertTrue(FreeCADGui.Command.get(name).isActive(), f"{name} isn't active")
        FreeCADGui.runCommand(name, 0)
        settle(300)

    def active_body(self):
        return FreeCADGui.ActiveDocument.ActiveView.getActiveObject("pdbody")

    def test_the_toolbar_offers_new_part_with_nothing_picked(self):
        from studio.shell import window

        window.current().show_tools_for([], None)
        settle(100)
        self.assertIn("New Part", [a.text() for a in window.current().tools.actions()])

    def test_new_part_makes_an_assembly_as_one_undo_step(self):
        self.run_command("Studio_NewPart")
        made = assembly.assembly_of(self.doc)
        self.assertIsNotNone(made)
        first, second = assembly.parts(self.doc)
        self.assertEqual(first, self.first)
        self.assertEqual(second.Label, "Part 2")
        self.assertEqual(self.active_body(), second, "new sketches go into the new part")
        self.assertTrue(assembly.is_grounded(self.first))
        self.assertEqual(self.doc.UndoNames[:1], ["New Part"])
        self.doc.undo()
        self.doc.recompute()
        settle(100)
        self.assertIsNone(assembly.assembly_of(self.doc))
        self.assertEqual(assembly.parts(self.doc), [self.first])
        self.assertIsNone(self.first.getParentGeoFeatureGroup())

    def test_ground_fixes_and_frees_the_picked_part(self):
        self.run_command("Studio_NewPart")
        _, second = assembly.parts(self.doc)
        FreeCADGui.Selection.addSelection(self.doc.Name, second.Name)
        settle(100)
        self.run_command("Studio_Ground")
        self.assertTrue(assembly.is_grounded(second))
        self.assertEqual(self.doc.UndoNames[:1], ["Ground"])
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.doc.Name, second.Name)
        settle(100)
        self.run_command("Studio_Ground")
        self.assertFalse(assembly.is_grounded(second))

    def test_ground_waits_for_a_part_of_an_assembly(self):
        self.assertFalse(FreeCADGui.Command.get("Studio_Ground").isActive(), "nothing picked")
        FreeCADGui.Selection.addSelection(self.doc.Name, self.first.Name)
        settle(100)
        self.assertFalse(FreeCADGui.Command.get("Studio_Ground").isActive(), "no assembly yet")


if __name__ == "__main__":
    unittest.main()
