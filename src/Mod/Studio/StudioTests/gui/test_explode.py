# SPDX-License-Identifier: LGPL-2.1-or-later
"""Explode in the app (PLAN 5.6, docs/adr/0024; studio.shell.explode).

Explode (Assemble) spreads the design's parts along their joints at once and opens its panel: How far (0% the
parts together, 200% twice as far), each part's distance, Explode Again. The parts are spread only while the
panel is open, and together in a save made meanwhile; OK keeps the exploded view (one undo step) as FreeCAD's
exploded view, which FreeCAD's own code applies the same way; Cancel leaves the design as it was.
"""

import os
import shutil
import tempfile
import unittest

import FreeCAD
import FreeCADGui

from StudioTests.gui.sketch_input import settle
from StudioTests.test_explode import _Design
from studio.services import explode as service
from studio.shell import explode


class ExplodeTool(_Design, unittest.TestCase):
    def setUp(self):
        super().setUp()
        FreeCADGui.setActiveDocument(self.doc.Name)
        FreeCADGui.Selection.clearSelection()
        settle(100)

    def close(self):
        panel = explode.current_panel()
        if panel is not None:
            panel.reject()
        elif FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
        settle(50)
        super().close()
        settle(50)

    def open_tool(self):
        FreeCADGui.runCommand("Studio_Explode", 0)
        settle(100)
        panel = explode.current_panel()
        self.assertIsNotNone(panel, "the panel opened")
        return panel

    def assertTogether(self):
        for part in self.parts():
            self.assertTrue(part.Placement.isSame(self.together[part.Name], 1e-9), f"{part.Label}: {part.Placement}")

    def rise(self, part):
        return part.Placement.Base.z - self.together[part.Name].Base.z

    # -- tests ---------------------------------------------------------------------------------------------------

    def test_in_assemble_for_a_design_of_parts(self):
        from studio.viewmodels.tool_groups import MODEL

        assemble = dict(MODEL)["Assemble"]
        self.assertIn("Studio_Explode", [tool.command for tool in assemble])
        self.assertTrue(FreeCADGui.Command.get("Studio_Explode").isActive())
        explode.Panel  # noqa: B018 (the shell's panel, for the next check)
        one = FreeCAD.newDocument("ExplodeOnePart")
        self.addCleanup(FreeCAD.closeDocument, one.Name)
        from studio.services import assembly

        assembly.new_part(one).newObject("PartDesign::AdditiveBox", "Shape")
        one.recompute()
        FreeCADGui.setActiveDocument(one.Name)
        settle(50)
        self.assertFalse(FreeCADGui.Command.get("Studio_Explode").isActive(), "one part: nothing to spread")
        FreeCADGui.setActiveDocument(self.doc.Name)
        settle(50)

    def test_one_click_spreads_the_parts(self):
        self.open_tool()
        self.assertGreater(self.rise(self.pin), 1, "the pin went up off the base")
        self.assertGreater(self.rise(self.wheel), self.rise(self.pin) + 1, "the wheel went with it, and further")
        self.assertGreater(self.block.Placement.Base.x, self.together[self.block.Name].Base.x + 1)
        self.assertTrue(self.base.Placement.isSame(self.together[self.base.Name], 1e-9), "the grounded base stays")

    def test_how_far_at_zero_is_together_and_200_is_twice_as_far(self):
        panel = self.open_tool()
        once = self.rise(self.pin)
        panel.slider.setValue(0)
        settle()
        self.assertTogether()
        panel.slider.setValue(200)
        settle()
        self.assertAlmostEqual(self.rise(self.pin), 2 * once, places=6)
        self.assertEqual(panel.percent.text(), "200%")

    def test_a_parts_distance(self):
        panel = self.open_tool()
        own = service.distance(panel.view, self.wheel)
        panel.fields[self.pin.Name].setProperty("rawValue", 12.0)
        settle()
        self.assertAlmostEqual(self.rise(self.pin), 12, places=6)
        self.assertAlmostEqual(self.rise(self.wheel), 12 + own, places=6)

    def test_ok_keeps_it_and_puts_the_parts_back_in_one_undo_step(self):
        steps = self.doc.UndoCount
        panel = self.open_tool()
        panel.slider.setValue(150)
        settle()
        self.assertTrue(panel.accept())
        settle(100)
        self.assertTogether()
        view = service.view_of(self.doc)
        self.assertIsNotNone(view, "the exploded view kept")
        self.assertAlmostEqual(service.spread(view), 1.5, places=6)
        self.assertEqual(self.doc.UndoCount, steps + 1)
        self.assertEqual(self.doc.UndoNames[0], explode.STEP_NAME)
        self.doc.undo()
        settle(100)
        self.assertIsNone(service.view_of(self.doc), "undone: no exploded view")
        self.assertTogether()

    def test_cancel_leaves_the_design_as_it_was(self):
        steps = self.doc.UndoCount
        panel = self.open_tool()
        self.assertTrue(panel.reject())
        settle(100)
        self.assertTogether()
        self.assertIsNone(service.view_of(self.doc))
        self.assertEqual(self.doc.UndoCount, steps)

    def test_explode_again_works_it_out_afresh(self):
        panel = self.open_tool()
        panel.fields[self.pin.Name].setProperty("rawValue", 3.0)
        settle()
        panel.again()
        settle()
        self.assertNotAlmostEqual(service.distance(panel.view, self.pin), 3.0)
        self.assertGreater(self.rise(self.pin), 3.5)
        self.assertEqual(sorted(panel.fields), sorted(p.Name for p in (self.pin, self.wheel, self.block, self.free)))

    def test_a_save_with_the_panel_open_keeps_the_parts_together(self):
        self.open_tool()
        path = os.path.join(tempfile.mkdtemp(), "explode-saved.FCStd")
        self.doc.saveAs(path)
        settle()
        self.assertGreater(self.rise(self.pin), 1, "still spread in the view after the save")
        copy = os.path.join(os.path.dirname(path), "explode-copy.FCStd")
        shutil.copy(path, copy)  # the same path would give back the design itself
        saved = FreeCAD.openDocument(copy, True)  # hidden
        try:
            for part in self.parts():
                self.assertTrue(saved.getObject(part.Name).Placement.isSame(self.together[part.Name], 1e-9),
                                f"{part.Label} saved spread")
        finally:
            FreeCAD.closeDocument(saved.Name)

    def test_freecads_own_exploded_view_agrees(self):
        """FreeCAD's exploded view object, its steps applied as FreeCAD applies them (its drawings, its panel)."""
        import UtilsAssembly  # FreeCAD's Assembly

        panel = self.open_tool()
        panel.slider.setValue(150)
        settle()
        expected = {name: FreeCAD.Placement(p) for name, p in service.placements(panel.view).items()}
        panel.accept()
        settle(100)
        view = service.view_of(self.doc)
        self.assertEqual(type(view.Proxy).__name__, "ExplodedView")
        before = UtilsAssembly.saveAssemblyPartsPlacements(self.made)
        view.Proxy.applyMoves(view)
        try:
            for part in self.parts():
                self.assertTrue(part.Placement.isSame(expected[part.Name], 1e-6), part.Label)
        finally:
            UtilsAssembly.restoreAssemblyPartsPlacements(self.made, before)


if __name__ == "__main__":
    unittest.main()
