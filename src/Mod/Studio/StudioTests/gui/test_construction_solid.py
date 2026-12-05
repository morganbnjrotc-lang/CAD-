# SPDX-License-Identifier: LGPL-2.1-or-later
"""Construction solids in the app (PLAN 5.7, docs/adr/0025; studio.shell.construction).

Construction Solid (Assemble) marks the picked parts as construction solids, or makes them real again: shown
see-through, one undo step. Combine leaves one out and says why; File > Export leaves it out of the file; the
mass tool measures the real parts only.
"""

import os
import tempfile
import unittest

import FreeCAD
import FreeCADGui
from PySide import QtWidgets  # FreeCAD's PySide shim

from StudioTests.gui.sketch_input import settle
from StudioTests.test_construction import _Design
from studio.services import assembly, construction
from studio.shell import construction as shell

COMMAND = "Studio_ConstructionSolid"


class ConstructionSolid(_Design, unittest.TestCase):
    def setUp(self):
        super().setUp()
        FreeCADGui.setActiveDocument(self.doc.Name)
        FreeCADGui.Selection.clearSelection()
        settle(100)

    def close(self):
        for box in shell.messages():
            box.close()
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
            settle(100)
        FreeCADGui.Selection.clearSelection()
        super().close()
        settle(50)

    def pick(self, *parts):
        FreeCADGui.Selection.clearSelection()
        for part in parts:
            FreeCADGui.Selection.addSelection(part)
        settle()

    def test_in_assemble_for_a_picked_part(self):
        from studio.viewmodels.tool_groups import MODEL

        self.assertIn(COMMAND, [tool.command for tool in dict(MODEL)["Assemble"]])
        self.assertFalse(FreeCADGui.Command.get(COMMAND).isActive(), "nothing picked")
        self.pick(self.motor)
        self.assertTrue(FreeCADGui.Command.get(COMMAND).isActive())

    def test_marked_see_through_and_back_one_undo_step_each(self):
        steps = self.doc.UndoCount
        self.pick(self.motor)
        FreeCADGui.runCommand(COMMAND, 0)
        settle()
        self.assertTrue(construction.is_construction(self.motor))
        self.assertGreaterEqual(self.motor.ViewObject.Transparency, shell.SEE_THROUGH)
        self.assertEqual(self.plate.ViewObject.Transparency, 0, "the other parts as they were")
        self.assertEqual(self.doc.UndoCount, steps + 1)
        self.pick(self.motor)
        FreeCADGui.runCommand(COMMAND, 0)
        settle()
        self.assertFalse(construction.is_construction(self.motor))
        self.assertEqual(self.motor.ViewObject.Transparency, 0)
        self.doc.undo()
        settle()
        self.assertTrue(construction.is_construction(self.motor), "undone: construction again")

    def test_marking_leaves_nothing_to_recompute(self):
        """The user, 2026-12-04: the motor envelope kept FreeCAD's recompute mark on its icon (a "!")."""
        self.pick(self.motor)
        FreeCADGui.runCommand(COMMAND, 0)
        settle()
        self.assertNotIn("Touched", self.motor.State)
        self.pick(self.motor)
        FreeCADGui.runCommand(COMMAND, 0)
        settle()
        self.assertNotIn("Touched", self.motor.State, "real again")

    def test_a_combined_part_isnt_marked_and_says_why(self):
        self.combine(self.plate, [self.bracket])
        self.pick(self.bracket)
        FreeCADGui.runCommand(COMMAND, 0)
        settle()
        self.assertFalse(construction.is_construction(self.bracket))
        said = [box.text() for box in shell.messages()]
        self.assertTrue(any("Combine" in text for text in said), said)

    def test_combine_leaves_it_out_and_says_why(self):
        construction.set_construction(self.motor, True)
        boolean = self.combine(self.plate, [self.motor, self.bracket])
        settle()
        self.assertEqual([p.Name for p in boolean.Group], [self.bracket.Name])
        said = [box.text() for box in shell.messages()]
        self.assertTrue(any(self.motor.Label in text and "never combined" in text for text in said), said)

    def test_export_leaves_it_out(self):
        import ImportGui  # File > Export's STEP writer (wrapped by Studio when first imported)
        import Part

        construction.set_construction(self.motor, True)
        path = os.path.join(tempfile.mkdtemp(), "exported.step")
        ImportGui.export([self.made], path)
        solids = Part.read(path).Solids
        self.assertEqual(sorted(round(s.Volume) for s in solids),
                         sorted(round(p.Shape.Volume) for p in (self.plate, self.bracket)))

    def test_mass_measures_the_real_parts(self):
        from studio.shell import app

        construction.set_construction(self.motor, True)
        self.pick(self.made)
        app.command_service().run("Std_MassProperties")
        settle(200)
        picked = sorted(o.Name for o in FreeCADGui.Selection.getSelection())
        self.assertEqual(picked, sorted(p.Name for p in (self.plate, self.bracket)))


if __name__ == "__main__":
    unittest.main()
