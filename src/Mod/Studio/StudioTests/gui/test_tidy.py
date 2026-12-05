# SPDX-License-Identifier: LGPL-2.1-or-later
"""Ctrl+Z and redo in the app leave the design up to date (studio.services.tidy; docs/adr/0031).

The user, 2026-12-04: after Ctrl+Z the parts kept FreeCAD's recompute mark on their icons, and "FreeCAD has a habit
of remembering mistakes". Right after each Ctrl+Z and redo, what they marked is recomputed.
"""

import unittest

import FreeCADGui

from StudioTests.gui.sketch_input import settle
from StudioTests.test_tidy import _Design
from studio.services import assembly


class AfterCtrlZ(_Design, unittest.TestCase):
    def setUp(self):
        super().setUp()
        FreeCADGui.setActiveDocument(self.doc.Name)
        FreeCADGui.Selection.clearSelection()
        settle(50)

    def close(self):
        FreeCADGui.Selection.clearSelection()
        super().close()
        settle(50)

    def marked(self):
        return [o.Label for o in self.doc.Objects if "Touched" in o.State]

    def test_ctrl_z_and_redo_leave_nothing_marked(self):
        self.step("Library", self.screws_with_clearance_holes)
        self.doc.recompute()
        self.assertEqual(self.marked(), [])
        FreeCADGui.runCommand("Std_Undo", 0)
        settle(300)
        self.assertEqual(len(assembly.parts(self.doc)), 1)
        self.assertEqual(self.marked(), [], "Ctrl+Z")
        self.assertEqual(self.doc.RedoCount, 1)
        FreeCADGui.runCommand("Std_Redo", 0)
        settle(300)
        self.assertEqual(len(assembly.parts(self.doc)), 4)
        self.assertEqual(self.marked(), [], "redo")


if __name__ == "__main__":
    unittest.main()
