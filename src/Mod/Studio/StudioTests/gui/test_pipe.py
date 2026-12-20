# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Pipe tool in the app (PLAN 4.6, docs/adr/0018; studio.shell.pipe), on a 20 mm box with a 3D spline running
past it and onto its top: the toolbar offers Pipe for the spline; a pipe along it shows at once, 1/4 in round
(the tests' profile is in inches); the section, size, hollow and cut change it; OK keeps it (one undo step) and
hides the spline; Cancel takes it away; with nothing picked the panel waits for a path; a model's edge is a
path too; double-click edits it; and editing the spline (shown again while its panel is open) moves the pipe."""

import unittest
import uuid

import FreeCAD
import FreeCADGui

import StudioGui
from StudioTests.gui.sketch_input import settle
from studio.services import pipe as pipe_service
from studio.services import spline3d as spline_service
from studio.shell import pipe, spline3d

V = FreeCAD.Vector
INCH = 25.4
POINTS = [V(-40, 10, 5), V(-25, 20, 15), V(-10, 5, 12), V(10, 10, 10)]


class PipeTool(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("PipeTool" + uuid.uuid4().hex[:8])
        self.addCleanup(self.close)
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        self.box = self.body.newObject("PartDesign::AdditiveBox", "Box")
        self.box.Length, self.box.Width, self.box.Height = 20, 20, 10
        self.spline = spline_service.make(self.body, POINTS)
        self.doc.recompute()
        spline3d.SplineView(self.spline.ViewObject)
        FreeCADGui.ActiveDocument.ActiveView.setActiveObject("pdbody", self.body)
        FreeCADGui.SendMsgToActiveView("ViewFit")
        settle(200)

    def close(self):
        for current in (pipe.current_panel(), spline3d.current_panel()):
            if current is not None:
                current.reject()
                settle(200)
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
            settle(200)
        FreeCAD.closeDocument(self.doc.Name)
        settle(50)

    def pick(self, obj, sub=""):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.doc.Name, obj.Name, sub)
        settle(300)

    def tool(self):
        FreeCADGui.runCommand("Studio_Pipe", 0)
        settle(500)
        panel = pipe.current_panel()
        self.assertIsNotNone(panel, "no Pipe panel")
        return panel

    def pipes(self):
        return [o for o in self.doc.Objects if isinstance(getattr(o, "Proxy", None), pipe_service.PipeFeature)]

    def test_the_toolbar_offers_it_for_a_3d_spline(self):
        from studio.shell import window

        self.pick(self.spline)
        actions = {a.text(): a for a in window.current().tools.actions()}
        self.assertIn("Pipe", actions)
        self.assertTrue(actions["Pipe"].isEnabled())

    def test_a_picked_spline_gets_a_pipe_at_once(self):
        self.pick(self.spline)
        panel = self.tool()
        (made,) = self.pipes()
        self.assertTrue(made.isValid(), made.getStatusString())
        self.assertEqual(made.Path, (self.spline, []))
        self.assertAlmostEqual(made.Size.Value, INCH / 4, places=9)
        self.assertEqual(panel.path_label.text(), "3D Spline")
        self.assertEqual(panel.size_label.text(), "Diameter")
        self.assertEqual(made.getParentGeoFeatureGroup(), self.body)

    def test_section_size_hollow_and_cut_change_it(self):
        self.pick(self.spline)
        panel = self.tool()
        self.assertTrue(StudioGui.set_field("pipeSize", 4.0), "no size box")
        settle(200)
        (made,) = self.pipes()
        self.assertAlmostEqual(made.Size.Value, 4.0, places=9)
        panel.section.setCurrentText("Square")
        settle(200)
        self.assertEqual(made.Section, "Square")
        self.assertEqual(panel.size_label.text(), "Side")
        panel.hollow.setChecked(True)
        settle(200)
        self.assertTrue(made.Hollow)
        self.assertTrue(made.isValid(), made.getStatusString())
        panel.cut.setChecked(True)
        settle(300)
        (cut,) = self.pipes()
        self.assertEqual(cut.TypeId, pipe_service.CUT)
        self.assertEqual((cut.Section, cut.Size.Value, cut.Hollow), ("Square", 4.0, True))
        self.assertTrue(cut.isValid(), cut.getStatusString())  # it ends in the box's top

    def test_a_wall_typed_a_key_at_a_time_never_breaks_the_pipe(self):
        """Engine batch 8, step 40 (the user's journal): 1/32 typed into Wall went through 1 in and 1/3 in walls on a
        1/4 in pipe, and each put the pipe in error with a traceback (once FreeCAD's recompute even ran inside
        itself). The panel says what is wrong and leaves the pipe alone until the numbers make one."""
        self.pick(self.spline)
        panel = self.tool()
        panel.hollow.setChecked(True)
        settle(300)
        (made,) = self.pipes()
        self.assertTrue(made.isValid(), made.getStatusString())
        self.assertTrue(StudioGui.click_into("pipeWall"), "no Wall box")
        settle(200)
        for typed, key in (("1", "1"), ("1/", "/"), ("1/1", "1"), ("1/16", "6")):  # (1/32 is the wall it starts with)
            StudioGui.type_keys(key)
            settle(200)
            self.assertTrue(made.isValid(), f"after {typed!r}: {made.getStatusString()}")
            if typed in ("1", "1/1"):
                self.assertIn("as thick as the pipe", panel.problem.text(), f"after {typed!r}")
        self.assertAlmostEqual(made.Wall.Value, INCH / 16, places=6)
        self.assertEqual(panel.problem.text(), "")

    def test_ok_keeps_it_as_one_undo_step_and_hides_the_spline(self):
        self.pick(self.spline)
        panel = self.tool()
        self.assertTrue(panel.accept())
        settle(200)
        self.assertIsNone(pipe.current_panel())
        self.assertFalse(self.spline.Visibility)
        self.assertEqual(self.doc.UndoNames[:1], ["Pipe"])
        self.doc.undo()
        self.doc.recompute()
        self.assertEqual(self.pipes(), [])
        self.assertTrue(self.spline.Visibility)

    def test_cancel_takes_it_away(self):
        self.pick(self.spline)
        panel = self.tool()
        panel.reject()
        settle(200)
        self.assertEqual(self.pipes(), [])
        self.assertTrue(self.spline.Visibility)

    def test_with_nothing_picked_it_waits_for_the_path(self):
        FreeCADGui.Selection.clearSelection()
        settle(100)
        self.assertTrue(FreeCADGui.Command.get("Studio_Pipe").isActive())
        panel = self.tool()
        self.assertEqual(self.pipes(), [])
        self.assertIn("Pick the path", panel.path_label.text())
        FreeCADGui.Selection.addSelection(self.doc.Name, self.spline.Name, "Edge1")
        settle(400)
        (made,) = self.pipes()
        self.assertEqual(made.Path, (self.spline, []), "all of the spline, though its edge was clicked")
        self.assertTrue(made.isValid(), made.getStatusString())

    def test_a_models_edge_is_a_path_too(self):
        edge = next(f"Edge{n}" for n, e in enumerate(self.box.Shape.Edges, 1)
                    if all(abs(v.Point.z - 10) < 1e-9 for v in e.Vertexes))
        self.pick(self.box, edge)
        panel = self.tool()
        (made,) = self.pipes()
        self.assertEqual(made.Path, (self.box, [edge]))
        self.assertTrue(made.isValid(), made.getStatusString())
        self.assertEqual(panel.path_label.text(), f"{edge} of Box")

    def test_double_click_edits_it(self):
        made = pipe_service.make(self.body, self.spline, size=3.0, hollow=True, wall=0.5)
        self.doc.recompute()
        pipe.PipeView(made.ViewObject)
        FreeCADGui.ActiveDocument.setEdit(made.Name, 0)
        settle(300)
        panel = pipe.current_panel()
        self.assertIsNotNone(panel)
        self.assertTrue(panel.hollow.isChecked())
        self.assertAlmostEqual(float(panel.size.property("rawValue")), 3.0, places=9)
        panel.section.setCurrentText("Triangle")
        settle(200)
        self.assertEqual(made.Section, "Triangle")
        panel.reject()
        settle(200)
        self.assertEqual(made.Section, "Circle", "Cancel puts it back")

    def test_editing_the_spline_moves_the_pipe(self):
        self.pick(self.spline)
        self.tool().accept()
        settle(200)
        (made,) = self.pipes()
        before = made.AddSubShape.copy()
        FreeCADGui.ActiveDocument.setEdit(self.spline.Name, 0)
        settle(300)
        panel = spline3d.current_panel()
        self.assertIsNotNone(panel)
        self.assertTrue(self.spline.Visibility, "shown while its panel is open")
        panel.editing.select(1)
        self.assertTrue(StudioGui.set_field("splineZ", 25.0), "no Z box")
        settle(300)
        self.assertEqual(self.spline.Points[1], V(-25, 20, 25))
        self.assertTrue(panel.accept())
        settle(300)
        self.assertTrue(made.isValid(), made.getStatusString())
        self.assertTrue(made.Shape.isValid())
        self.assertGreater(made.AddSubShape.BoundBox.ZMax, before.BoundBox.ZMax + 5, "the pipe went up with it")
        self.assertFalse(self.spline.Visibility, "hidden again")


if __name__ == "__main__":
    unittest.main()
