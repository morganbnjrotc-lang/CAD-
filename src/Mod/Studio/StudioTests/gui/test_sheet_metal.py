# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sheet metal in the app (PLAN 6, docs/adr/0044): a wall folded up from an edge picked, the part unfolding in the
view, its DXF saved and its flat piece kept."""

import math
import os
import tempfile
import time
import unittest
import uuid

import FreeCAD
import FreeCADGui
import Part
import StudioGui
from PySide import QtWidgets  # FreeCAD's PySide shim
from pivy import coin  # noqa: F401  (FreeCAD hands out Coin nodes only once pivy is loaded)

from StudioTests.gui.sketch_input import settle
from studio.services import units as unit_service
from studio.services import metals
from studio.services.settings import Settings
from studio.shell import flange as flange_shell
from studio.shell import flat_pattern as flat_shell
from studio.shell import fold as fold_shell
from studio.shell import metal as metal_shell
from studio.shell import units

V = FreeCAD.Vector
INCH = 25.4


class _Plate(unittest.TestCase):
    """A part with a 3 x 2 x 1/8 in plate, in inches."""

    def setUp(self):
        original = Settings().get(unit_service.UNITS)
        self.addCleanup(units.current().set_choice, original)
        units.current().set_choice("inches")
        self.doc = FreeCAD.newDocument("SheetMetal" + uuid.uuid4().hex[:8])
        self.doc.UndoMode = 1
        self.addCleanup(self.close)
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        self.plate = self.body.newObject("PartDesign::AdditiveBox", "Plate")
        self.plate.Length, self.plate.Width, self.plate.Height = 3 * INCH, 2 * INCH, INCH / 8
        self.doc.recompute()
        FreeCADGui.setActiveDocument(self.doc.Name)
        FreeCADGui.ActiveDocument.ActiveView.setActiveObject("pdbody", self.body)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        settle(200)

    def close(self):
        for panel in (flange_shell.current_panel(), fold_shell.current_panel(), metal_shell.current_panel(),
                      flat_shell.current_panel()):
            if panel is not None:
                panel.reject()
                settle(50)
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
            settle(50)
        FreeCAD.closeDocument(self.doc.Name)
        settle(50)

    def edge(self, feature, x, y, z):
        return next(f"Edge{n}" for n, e in enumerate(feature.Shape.Edges, 1)
                    if (e.CenterOfMass - V(x, y, z) * INCH).Length < 1e-4)

    def pick(self, feature, edge):
        FreeCADGui.Selection.addSelection(self.doc.Name, feature.Name, edge)
        settle(300)

    def bracket(self):
        """The plate with a wall on its right, OK pressed."""
        self.pick(self.plate, self.edge(self.plate, 3, 1, 0.125))
        FreeCADGui.runCommand("Studio_Flange", 0)
        settle(300)
        flange_shell.current_panel().accept()
        settle(200)
        return self.body.Tip


class FlangeTool(_Plate):
    def start(self):
        FreeCADGui.runCommand("Studio_Flange", 0)
        settle(300)
        panel = flange_shell.current_panel()
        self.assertIsNotNone(panel, "no Flange panel")
        return panel

    def test_an_edge_picked_folds_up_at_once(self):
        self.pick(self.plate, self.edge(self.plate, 3, 1, 0.125))
        panel = self.start()
        made = panel.flange
        self.assertTrue(made.isValid(), made.getStatusString())
        self.assertAlmostEqual(made.Length.Value, INCH)
        self.assertAlmostEqual(made.Radius.Value, INCH / 8, 6, "a radius as big as the metal is thick")
        self.assertAlmostEqual(made.Shape.BoundBox.ZMax, INCH, 4)
        self.assertFalse(panel.relief.isEnabled())
        self.assertFalse(panel.close_corners.isVisible(), "one wall has no corner")
        self.assertTrue(StudioGui.set_field("flangeLength", 38.1))
        self.assertTrue(StudioGui.set_field("flangeStart", 6.35))
        settle(200)
        self.assertAlmostEqual(made.Shape.BoundBox.ZMax, 38.1, 4)
        self.assertTrue(panel.relief.isEnabled())
        panel.accept()
        settle(200)
        self.assertEqual(self.body.Tip, made)
        self.doc.undo()
        self.assertEqual(self.body.Tip, self.plate, "one step to undo")

    def test_pressed_first_then_two_edges_clicked(self):
        panel = self.start()
        self.assertIn("Click an edge", panel.edges_label.text())
        self.pick(self.plate, self.edge(self.plate, 3, 1, 0.125))
        self.assertIsNotNone(panel.flange)
        # the second is clicked on the folded part, where the sheet's own edge still is
        self.pick(panel.flange, self.edge(panel.flange, 0, 1, 0.125))
        self.assertEqual(len(panel.flange.Edges[1]), 2, panel.problem.text())
        self.assertIn("2 edges", panel.edges_label.text())
        panel.clear_button.click()
        settle(100)
        self.assertIsNone(panel.flange)
        self.assertEqual(self.body.Tip, self.plate)
        panel.reject()

    def test_a_box_from_four_edges(self):
        """The part keeps the size it was drawn at, and the corners close; edges the walls before shortened still
        count when clicked."""
        panel = self.start()
        for x, y in ((3, 1), (0, 1), (1.5, 2), (1.5, 0)):
            shown = panel.flange or self.plate
            left = [f"Edge{n}" for n, e in enumerate(shown.Shape.Edges, 1)
                    if e.distToShape(Part.Vertex(V(x, y, 0.125) * INCH))[0] < 1e-6]
            self.pick(shown, left[0])
        self.assertIn("4 edges", panel.edges_label.text(), panel.problem.text())
        box = panel.flange.Shape.BoundBox
        self.assertAlmostEqual(box.XLength, 3 * INCH, 4)
        self.assertAlmostEqual(box.YLength, 2 * INCH, 4)
        self.assertTrue(panel.close_corners.isVisible() and panel.close_corners.isChecked())
        closed = panel.flange.Shape.Volume
        panel.close_corners.click()
        settle(200)
        self.assertLess(panel.flange.Shape.Volume, closed)
        self.assertFalse(panel.gap.isVisible())
        panel.position.setCurrentIndex(1)
        settle(200)
        self.assertAlmostEqual(panel.flange.Shape.BoundBox.XLength, 3.5 * INCH, 4)

    def test_a_length_too_short_is_said_and_waits(self):
        self.pick(self.plate, self.edge(self.plate, 3, 1, 0.125))
        panel = self.start()
        self.assertTrue(StudioGui.set_field("flangeLength", 2.0))
        settle(200)
        self.assertIn("longer than", panel.problem.text())
        self.assertAlmostEqual(panel.flange.Length.Value, INCH)
        self.assertTrue(panel.flange.isValid())

    def test_edited_and_cancelled(self):
        made = self.bracket()
        FreeCADGui.ActiveDocument.setEdit(made.Name, 0)
        settle(200)
        panel = flange_shell.current_panel()
        self.assertEqual(panel.flange, made)
        self.assertTrue(StudioGui.set_field("flangeAngle", 45.0))
        settle(100)
        self.assertAlmostEqual(made.Angle.Value, 45)
        panel.reject()
        settle(100)
        self.assertAlmostEqual(made.Angle.Value, 90)


class FoldTool(_Plate):
    def sketch(self, *xs):
        made = self.body.newObject("Sketcher::SketchObject", "Lines")
        made.Placement.Base = V(0, 0, INCH / 8)
        for x in xs:
            made.addGeometry(Part.LineSegment(V(x, 0, 0) * INCH, V(x, 2, 0) * INCH))
        self.doc.recompute()
        return made

    def start(self):
        FreeCADGui.runCommand("Studio_Fold", 0)
        settle(300)
        panel = fold_shell.current_panel()
        self.assertIsNotNone(panel, "no Fold panel")
        return panel

    def test_the_line_just_drawn_folds_at_once(self):
        sketch = self.sketch(2)
        panel = self.start()
        made = panel.fold
        self.assertIsNotNone(made, panel.problem.text())
        self.assertTrue(made.isValid(), made.getStatusString())
        self.assertAlmostEqual(made.Radius.Value, INCH / 8, 6, "a radius as big as the metal is thick")
        self.assertIn("1 line.", panel.lines_label.text())
        self.assertTrue(sketch.Visibility, "the line is in view while it can be clicked")
        self.assertGreater(made.Shape.BoundBox.ZMax, 0.9 * INCH)
        panel.way.setCurrentIndex(1)
        settle(100)
        self.assertLess(made.Shape.BoundBox.ZMin, -0.7 * INCH)
        self.assertTrue(StudioGui.set_field("foldAngle", 45.0))
        settle(100)
        self.assertAlmostEqual(made.Angle.Value, 45)
        low = made.Shape.BoundBox.XMin
        panel.hold_button.click()
        settle(100)
        self.assertGreater(made.Shape.BoundBox.XMin, low + 1, "the other side folds")
        panel.accept()
        settle(200)
        self.assertEqual(self.body.Tip, made)
        self.assertFalse(sketch.Visibility)
        self.doc.undo()
        self.assertEqual(self.body.Tip, self.plate, "one step to undo")

    def test_pressed_first_then_lines_clicked(self):
        panel = self.start()
        self.assertIn("Click a line", panel.lines_label.text())
        sketch = self.sketch(1, 2)
        self.pick(sketch, "Edge1")
        self.assertIsNotNone(panel.fold, panel.problem.text())
        self.assertIn("1 line.", panel.lines_label.text())
        self.pick(sketch, "Edge2")
        self.assertIn("2 lines", panel.lines_label.text(), panel.problem.text())
        self.assertTrue(panel.fold.isValid())
        panel.reject()
        settle(100)
        self.assertEqual(self.body.Tip, self.plate)

    def test_wrong_numbers_are_said_and_wait(self):
        self.sketch(2)
        panel = self.start()
        self.assertTrue(StudioGui.set_field("foldRadius", 2 * INCH))
        settle(200)
        self.assertIn("too near", panel.problem.text())
        self.assertAlmostEqual(panel.fold.Radius.Value, INCH / 8, 6)
        self.assertTrue(panel.fold.isValid())

    def test_the_line_dragged_moves_the_fold(self):
        sketch = self.sketch(2)
        made = self.start().fold
        fold_shell.current_panel().accept()
        settle(200)
        far = made.Shape.BoundBox.XMax
        for end in (1, 2):
            sketch.moveGeometry(0, end, V(1.75 * INCH, (end - 1) * 2 * INCH, 0))
        self.doc.recompute()
        self.assertAlmostEqual(made.Shape.BoundBox.XMax, far - INCH / 4, 3)

    def test_edited_and_cancelled(self):
        self.sketch(2)
        made = self.start().fold
        fold_shell.current_panel().accept()
        settle(200)
        FreeCADGui.ActiveDocument.setEdit(made.Name, 0)
        settle(200)
        panel = fold_shell.current_panel()
        self.assertEqual(panel.fold, made)
        self.assertTrue(StudioGui.set_field("foldAngle", 30.0))
        settle(100)
        self.assertAlmostEqual(made.Angle.Value, 30)
        panel.reject()
        settle(100)
        self.assertAlmostEqual(made.Angle.Value, 90)


class MetalTool(_Plate):
    def setUp(self):
        super().setUp()
        for setting in (metals.OWN, metals.LAST):
            self.addCleanup(Settings().set, setting, Settings().get(setting))
            Settings().reset(setting)

    def start(self):
        FreeCADGui.runCommand("Studio_Metal", 0)
        settle(300)
        panel = metal_shell.current_panel()
        self.assertIsNotNone(panel, "no Metal panel")
        end = time.perf_counter() + 5
        while not panel.form.isVisible() and time.perf_counter() < end:  # reopened, it comes up a little later
            settle(20)
        self.assertTrue(panel.form.isVisible())
        return panel

    def test_picked_and_the_part_follows(self):
        made = self.bracket()
        panel = self.start()
        self.assertEqual(panel.size.currentText(), "11 gauge (0.1196 in)", "the nearest to 1/8 in")
        self.assertIn("now 0.1196 in thick; it was 0.125 in", panel.note.text())
        panel.size.setCurrentText("16 gauge (0.0598 in)")
        settle(200)
        self.assertAlmostEqual(self.plate.Height.Value, 0.0598 * INCH, 6)
        self.assertAlmostEqual(made.Radius.Value, 0.0598 * INCH, 6)
        self.assertIn("Its bend takes this radius", panel.note.text())
        self.assertEqual(panel.problem.text(), "")
        self.assertIn("0.0598", panel.radius.findChild(QtWidgets.QLineEdit).text(), "not rounded to 0.06")
        self.assertFalse(panel.other.isVisible() or panel.remember_button.isVisible())
        panel.accept()
        settle(200)
        self.assertEqual(metals.of(self.body).name, "16 gauge")
        FreeCADGui.runCommand("Studio_FlatPattern", 0)
        flat = flat_shell.current_panel()
        self.assertAlmostEqual(flat.k.value(), 0.43)
        self.assertIn("Mild steel, 16 gauge", flat.what.text())
        flat.reject()
        settle(100)
        self.doc.undo()
        self.assertIsNone(metals.of(self.body), "one step to undo")
        self.assertAlmostEqual(self.plate.Height.Value, INCH / 8, 6)

    def test_cancel_leaves_the_part(self):
        self.start().reject()
        settle(100)
        self.assertIsNone(metals.of(self.body))
        self.assertAlmostEqual(self.plate.Height.Value, INCH / 8, 6)

    def test_flange_starts_from_it(self):
        """PLAN 6.5."""
        panel = self.start()
        panel.metal.setCurrentText("Aluminum 6061-T6")
        settle(200)
        panel.accept()
        settle(200)
        radius = metals.of(self.body).radius
        self.assertAlmostEqual(radius, 4 * INCH / 8, 6)
        thick = self.plate.Height.Value / INCH
        made = self.bracket_at(thick)
        self.assertAlmostEqual(made.Radius.Value, radius, 6)
        self.assertFalse(made.OwnRadius)

    def bracket_at(self, thick):
        self.pick(self.plate, self.edge(self.plate, 3, 1, thick))
        FreeCADGui.runCommand("Studio_Flange", 0)
        settle(300)
        panel = flange_shell.current_panel()
        self.assertEqual(panel.form.findChild(type(panel.problem), "flangeMetal").text(), "Aluminum 6061-T6, 0.125 in")
        panel.accept()
        settle(200)
        return self.body.Tip

    def test_a_shops_own_numbers_remembered(self):
        panel = self.start()
        self.assertTrue(StudioGui.set_field("metalRadius", 2.0))
        settle(200)
        self.assertTrue(panel.remember_button.isVisible())
        panel.remember_button.click()
        settle(200)
        self.assertFalse(panel.remember_button.isVisible())
        self.assertTrue(panel.usual_button.isVisible())
        panel.accept()
        settle(200)
        panel = self.start()
        self.assertAlmostEqual(float(panel.radius.property("rawValue")), 2.0)
        panel.usual_button.click()
        settle(200)
        self.assertAlmostEqual(float(panel.radius.property("rawValue")), 0.1196 * INCH, 6)

    def test_another_thickness(self):
        panel = self.start()
        panel.size.setCurrentIndex(panel.size.count() - 1)
        settle(100)
        self.assertTrue(panel.other.isVisible())
        self.assertTrue(StudioGui.set_field("metalOther", 0.07 * INCH))
        settle(200)
        self.assertAlmostEqual(self.plate.Height.Value, 0.07 * INCH, 6)
        self.assertAlmostEqual(float(panel.radius.property("rawValue")), 0.07 * INCH, 6)
        panel.accept()
        settle(200)
        panel = self.start()
        self.assertTrue(panel.other.isVisible(), "it is the thickness it was, not the nearest in the list")
        self.assertAlmostEqual(self.plate.Height.Value, 0.07 * INCH, 6)


class FlatPatternTool(_Plate):
    def start(self):
        self.bracket()
        FreeCADGui.runCommand("Studio_FlatPattern", 0)
        panel = flat_shell.current_panel()
        self.assertIsNotNone(panel, "no Flat Pattern panel")
        return panel

    def wait_flat(self, panel):
        end = time.perf_counter() + 10
        while panel.playing() and time.perf_counter() < end:
            settle(20)
        self.assertFalse(panel.playing())

    def test_it_opens_out_and_says_its_size(self):
        panel = self.start()
        self.assertTrue(panel.playing())
        self.assertFalse(self.body.Visibility, "the folded part is still in the way")
        self.wait_flat(panel)
        self.assertEqual(panel.slider.value(), panel.slider.maximum())
        long = 3 - 0.25 + 1 - 0.25 + math.pi / 2 * (0.125 + 0.44 * 0.125)
        self.assertIn("1 bend.", panel.what.text())
        self.assertAlmostEqual(panel.flat.face.BoundBox.XLength, long * INCH, 3)
        self.assertEqual(panel.play_button.text(), "Fold")
        self.assertEqual(panel.drawing.bends.numVertices.getValues(), [2, 2], "the bend's line, on both sides")
        self.assertIn("blue line is where it bends up", panel.legend.text())
        self.assertIn("0.125 in thick", panel.what.text())
        panel.reject()
        settle(100)
        self.assertTrue(self.body.Visibility)
        root = FreeCADGui.ActiveDocument.ActiveView.getSceneGraph()
        self.assertFalse([n for n in range(root.getNumChildren()) if root.getChild(n).getName() == flat_shell.SHOWN])

    def test_the_file_for_the_shop(self):
        panel = self.start()
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "bracket.dxf")
            panel.save(path)
            with open(path, encoding="ascii") as file:
                self.assertIn("inches", file.read(200))
        self.assertIn("in inches", panel.note.text())

    def test_kept_in_the_design(self):
        panel = self.start()
        made = panel.add()
        self.assertIn(made.Label, panel.note.text())
        panel.reject()
        settle(100)
        self.assertTrue(made.isValid(), made.getStatusString())
        self.doc.undo()
        self.assertFalse([o for o in self.doc.Objects if o.Name.startswith("FlatPattern")], "one step to undo")
