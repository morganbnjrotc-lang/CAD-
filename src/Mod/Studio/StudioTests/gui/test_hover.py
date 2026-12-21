# SPDX-License-Identifier: LGPL-2.1-or-later
"""Over a part, the view says what a drag does (PLAN 5R, polish #15; studio.shell.hover, StudioGui.on_hover).

The user, 2026-12-04: "it needs to be way more obvious how to move the object", and chose: "when the pointer is
over a part that can move, it lights up, the pointer changes, and a small label says what it does ('Drag to turn',
'Drag to slide', 'Fixed in place')".
"""

import unittest

import FreeCAD
import FreeCADGui

import StudioGui
from StudioTests.gui.sketch_input import camera_still, settle
from StudioTests.test_interactions import _Design
from studio.services import assembly

V = FreeCAD.Vector
OPEN_HAND, ARROW = 17, 0  # Qt's pointer shapes


class HoverCue(_Design, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.wheel, _ = self.disc(V(0, 0, 0), 10)
        self.held(self.wheel, "Revolute")
        self.loose = self.box(V(60, 20, 0), 10, 10, 10)
        self.made = assembly.assembly_of(self.doc)
        FreeCADGui.setActiveDocument(self.doc.Name)
        FreeCADGui.Selection.clearSelection()
        view = FreeCADGui.ActiveDocument.ActiveView
        view.setCameraType("Orthographic")
        view.viewTop()
        camera_still(view)
        camera = view.getCameraNode()
        camera.height.setValue(260)
        camera.position.setValue(40, 0, 300)
        camera_still(view)
        settle(100)

    def close(self):
        FreeCADGui.Selection.clearPreselection()
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
        FreeCADGui.Selection.clearSelection()
        settle(50)
        try:
            super().close()
        except ReferenceError:  # the test closed it
            pass
        settle(50)

    def over(self, part):
        FreeCADGui.Selection.clearPreselection()
        FreeCADGui.Selection.setPreselection(self.made, f"{part.Name}.{part.Tip.Name}.Face1")
        settle()
        return StudioGui.hover_cue()

    def test_a_part_that_turns(self):
        words, lit, cursor = self.over(self.wheel)
        self.assertEqual(words, "Drag to turn")
        self.assertTrue(lit, "the whole part lights up")
        self.assertEqual(cursor, OPEN_HAND)

    def test_a_loose_part(self):
        words, lit, cursor = self.over(self.loose)
        self.assertEqual(words, "Drag to move")
        self.assertTrue(lit)

    def test_another_of_a_part_that_turns_is_loose_till_joined(self):
        """Clone's copy (engine batch 9: the exhaust tappet) is a link to the part: over it, the pointer is on the
        part's own feature, but the cue is the copy's."""
        copy = assembly.another(self.wheel)
        copy.Placement.Base = V(60, -40, 0)
        self.doc.recompute()
        FreeCADGui.Selection.clearPreselection()
        FreeCADGui.Selection.setPreselection(self.made, f"{copy.Name}.{self.wheel.Tip.Name}.Face1")
        settle()
        words, lit, _ = StudioGui.hover_cue()
        self.assertEqual(words, "Drag to move")

    def test_a_grounded_part(self):
        words, lit, cursor = self.over(self.base)
        self.assertEqual(words, "Fixed in place")
        self.assertFalse(lit, "nothing to drag: it isn't lit")
        self.assertEqual(cursor, ARROW)

    def test_off_the_parts_nothing(self):
        self.over(self.wheel)
        FreeCADGui.Selection.clearPreselection()
        settle()
        words, lit, _ = StudioGui.hover_cue()
        self.assertEqual(words, "")
        self.assertFalse(lit)

    def test_from_one_part_to_another(self):
        self.over(self.wheel)
        words, lit, cursor = self.over(self.base)
        self.assertEqual((words, lit, cursor), ("Fixed in place", False, ARROW))

    def test_not_while_a_tool_is_open(self):
        FreeCADGui.runCommand("Studio_Explode", 0)
        settle()
        self.assertTrue(FreeCADGui.Control.activeDialog())
        words, lit, _ = self.over(self.wheel)
        self.assertEqual(words, "")
        self.assertFalse(lit)

    def test_a_design_closed_under_the_cue(self):
        """The cue held FreeCAD's view by address; closing the design deleted it, and the next move crashed the app
        (found running the tests, 2026-12-05). It now lets go of a closed design's view."""
        words, lit, _ = self.over(self.wheel)
        self.assertTrue(lit)
        FreeCAD.closeDocument(self.doc.Name)
        settle(200)
        FreeCADGui.Selection.clearPreselection()
        settle()
        self.assertEqual(StudioGui.hover_cue(), ("", False, -1))

    def mouse(self, x, y):
        StudioGui.view_mouse("move", x, y)
        settle(200)
        return StudioGui.hover_cue()

    def test_just_beside_a_part_that_moves(self):
        """The user, 2026-12-05: "the selectable area to actuate the move needs to increase". A few pixels past a
        part that moves, the cue is that part's, even over the grounded base (a press there takes it: test_drag)."""
        x, y = StudioGui.view_point(70, 25, 10)  # the loose box's right side, on its top
        self.mouse(x - 4, y)
        self.assertEqual(self.mouse(x + 6, y), ("Drag to move", True, OPEN_HAND))

    def test_farther_off_it_the_base(self):
        x, y = StudioGui.view_point(70, 25, 10)
        self.mouse(x - 4, y)
        self.assertEqual(self.mouse(x + 40, y), ("Fixed in place", False, ARROW))

    def test_with_the_mouse(self):
        x, y = StudioGui.view_point(0, 6, 5)  # over the wheel, beside its bore
        StudioGui.view_mouse("move", x - 3, y)
        settle()
        StudioGui.view_mouse("move", x, y)
        settle(200)
        self.assertEqual(StudioGui.hover_cue()[0], "Drag to turn")
        x, y = StudioGui.view_point(100, 50, 0)  # the grounded base
        StudioGui.view_mouse("move", x, y)
        settle(200)
        self.assertEqual(StudioGui.hover_cue()[0], "Fixed in place")


if __name__ == "__main__":
    unittest.main()
