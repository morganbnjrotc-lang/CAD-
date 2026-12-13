# SPDX-License-Identifier: LGPL-2.1-or-later
"""A name the user types is theirs (POLISH #77), done as the user does it: F2 on the part in the Model tree, the
name typed, Enter. A library screw's feature called Head gives the name up (studio.services.names)."""

import unittest

import FreeCAD
import FreeCADGui
import StudioGui

from StudioTests.gui.sketch_input import settle
from StudioTests.test_names import _Design


class RenamedInTheTree(_Design, unittest.TestCase):
    def setUp(self):
        super().setUp()
        for _ in range(30):  # a new design's 3D view takes the focus once shown (as the user's long open one had)
            settle(100)
            if (StudioGui.focus_widget() or ("",))[0] == "Gui::View3DInventorViewer":
                break
        FreeCADGui.setActiveDocument(self.doc.Name)  # the design in view, as the user's is

    def rename_in_tree(self, obj, text):
        """A click on `obj` in the Model tree, F2, `text` typed, Enter."""
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(obj)
        for _ in range(30):  # FreeCAD's tree follows the pick a moment later (and a new design's view takes the focus)
            settle(100)
            if StudioGui.focus_tree() == obj.Label:
                break
        self.assertEqual(StudioGui.focus_tree(), obj.Label)
        StudioGui.type_keys("{F2}")
        settle(200)
        StudioGui.type_keys(text + "{Return}")
        settle(300)

    def test_f2_and_the_name_of_a_library_screws_feature(self):
        before = self.part.Label

        self.rename_in_tree(self.part, "Head")

        self.assertEqual(self.part.Label, "Head")
        self.assertNotEqual(self.head.Label, "Head")
        self.assertEqual(FreeCADGui.ActiveDocument.Document.Name, self.doc.Name)  # Ctrl+Z's design
        FreeCADGui.runCommand("Std_Undo")  # one step puts both back
        settle(200)
        self.assertEqual(self.part.Label, before)
        self.assertEqual(self.head.Label, "Head")

    def test_the_enter_ending_a_rename_starts_no_tool(self):
        """The Enter ending the name typed is the name box's. The box passes Enter on to the tree, and Studio's keys
        took it there: the tool used last started again (found when Ctrl+Z took back a Sketch started so, not the
        name, after other tests had used Sketch)."""
        from studio.shell import repeat

        last = repeat.last_tool()
        before = last.last(False)
        self.addCleanup(last._last.__setitem__, False, before)
        self.assertTrue(last.record(False, "Studio_NewPart"))  # the tool used last: New Part
        parts = [o for o in self.doc.Objects if o.TypeId == "PartDesign::Body"]

        self.rename_in_tree(self.part, "Crank")

        self.assertEqual(self.part.Label, "Crank")
        self.assertEqual([o for o in self.doc.Objects if o.TypeId == "PartDesign::Body"], parts)  # no New Part
        self.assertIsNone(FreeCAD.getActiveTransaction())

    def test_f2_and_the_name_of_another_part(self):
        self.part.Label = "Bracket"

        self.rename_in_tree(self.screw, "Bracket")

        self.assertEqual(self.part.Label, "Bracket")  # the user's part keeps its name
        self.assertRegex(self.screw.Label, r"^Bracket\d+$")  # renamed, numbered as before
