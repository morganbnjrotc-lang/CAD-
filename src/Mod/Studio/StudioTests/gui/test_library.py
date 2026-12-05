# SPDX-License-Identifier: LGPL-2.1-or-later
"""The library in the app (PLAN 5.11, 5.12; docs/adr/0029, 0030; studio.shell.library).

Library (Assemble) opens its panel: a part by size goes beside the design with nothing picked, one at each point
of a picked sketch, or on a picked face; a screw on a face with Make its hole cuts its hole there, its head flush.
Save to Library keeps the picked part in My Parts.
"""

import shutil
import tempfile
import unittest

import FreeCAD
import FreeCADGui
import Part

from StudioTests.gui.sketch_input import settle
from StudioTests.test_library import _Design
from studio.services import assembly, holes_for
from studio.services import library as service
from studio.shell import library

V = FreeCAD.Vector


class LibraryPanel(_Design, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.other = assembly.new_part(self.doc)  # a design of parts
        self.other.newObject("PartDesign::AdditiveBox", "Shape")
        self.doc.recompute()
        self.other.Placement.Base = V(0, 80, 0)
        self.doc.recompute()
        FreeCADGui.setActiveDocument(self.doc.Name)
        FreeCADGui.Selection.clearSelection()
        settle(50)

    def close(self):
        panel = library.current_panel()
        if panel is not None:
            panel.reject()
        FreeCADGui.Selection.clearSelection()
        super().close()
        settle(50)

    def open_panel(self):
        FreeCADGui.runCommand("Studio_Library", 0)
        settle()
        panel = library.current_panel()
        self.assertIsNotNone(panel)
        return panel

    def choose(self, panel, item, size, hole="No"):
        panel.item.setCurrentText(item)
        panel.size.setCurrentText(size)
        panel.hole.setCurrentText(hole)

    def test_in_assemble(self):
        from studio.viewmodels.tool_groups import MODEL

        tools = [tool.command for tool in dict(MODEL)["Assemble"]]
        self.assertIn("Studio_Library", tools)
        self.assertIn("Studio_SaveToLibrary", tools)

    def test_beside_the_design_with_nothing_picked(self):
        panel = self.open_panel()
        self.choose(panel, "Socket head screw", "M6")
        steps = self.doc.UndoCount
        (screw,) = panel.insert()
        self.assertEqual(screw.Label, "Socket head screw M6 x 20 mm")
        self.assertEqual(self.doc.UndoCount, steps + 1)

    def test_one_at_each_point_of_a_picked_sketch(self):
        sketch = self.plate.newObject("Sketcher::SketchObject", "Spots")
        sketch.AttachmentSupport = [(self.plate.Origin.OriginFeatures[3], "")]
        sketch.MapMode = "FlatFace"
        sketch.AttachmentOffset = FreeCAD.Placement(V(0, 0, 10), FreeCAD.Rotation())
        for x in (10, 30, 50):
            sketch.addGeometry(Part.Point(V(x, 20, 0)))
        self.doc.recompute()
        FreeCADGui.Selection.addSelection(sketch)
        settle()
        panel = self.open_panel()
        self.choose(panel, "Dowel pin", "4 mm")
        made = panel.insert()
        self.assertEqual(sorted(round(p.Shape.BoundBox.Center.x) for p in made), [10, 30, 50])

    def test_a_screw_on_a_face_cuts_its_hole_flush(self):
        made = assembly.assembly_of(self.doc)
        FreeCADGui.Selection.addSelection(self.doc.Name, made.Name, f"{self.plate.Name}.Shape.Face6", 30, 20, 10)
        settle()
        panel = self.open_panel()
        self.choose(panel, "Socket head screw", "M5", hole="Threaded")
        panel.length.setProperty("rawValue", 8.0)
        (screw,) = panel.insert()
        (hole,) = holes_for.holes_for(screw)
        self.assertTrue(hole.Threaded)
        self.assertEqual(hole.HoleCutType, "Counterbore")
        self.assertAlmostEqual(screw.Shape.BoundBox.ZMax, 10, places=4, msg="flush")
        self.assertAlmostEqual(screw.Shape.BoundBox.Center.x, 30, places=4)

    def sketch_of_points(self):
        sketch = self.plate.newObject("Sketcher::SketchObject", "Spots")
        sketch.AttachmentSupport = [(self.plate.Origin.OriginFeatures[3], "")]
        sketch.MapMode = "FlatFace"
        sketch.AttachmentOffset = FreeCAD.Placement(V(0, 0, 10), FreeCAD.Rotation())
        for x in (10, 30, 50):
            sketch.addGeometry(Part.Point(V(x, 20, 0)))
        self.doc.recompute()
        return sketch

    def test_where_it_goes_follows_the_pick(self):
        panel = self.open_panel()
        self.assertIn("beside the design", panel.where.text())
        FreeCADGui.Selection.addSelection(self.sketch_of_points())
        settle()
        self.assertIn("Goes at 3 picked spots", panel.where.text())
        FreeCADGui.Selection.clearSelection()
        settle()
        self.assertIn("beside the design", panel.where.text())

    def test_pins_where_undone_screws_were(self):
        """The user's steps, 2026-12-04: pins at a sketch's points, then screws there by mistake with clearance
        holes, Ctrl+Z, then pins with their holes there: they wouldn't go (FreeCAD's joint code crashed on a screw
        Ctrl+Z had taken away, and left the step half made), and the panel still said where the pick had been."""
        sketch = self.sketch_of_points()
        FreeCADGui.Selection.addSelection(sketch)
        settle()
        panel = self.open_panel()
        self.choose(panel, "Dowel pin", "6 mm")
        self.assertEqual(len(panel.insert()), 3)
        self.choose(panel, "Socket head screw", "M6", hole="Clearance")
        self.assertEqual(len(panel.insert()), 3)
        FreeCADGui.runCommand("Std_Undo", 0)
        settle(300)
        picked = bool(FreeCADGui.Selection.getSelection())
        said_after_undo = panel.where.text()
        result_after_undo = panel.said.text()
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(sketch)
        settle()
        self.choose(panel, "Dowel pin", "6 mm", hole="Yes")
        pins = panel.insert()
        self.assertEqual(len(pins), 3, panel.said.text())
        self.assertIsNone(FreeCAD.getActiveTransaction())
        holes = [o for o in self.doc.Objects if o.TypeId == "PartDesign::Hole"]
        self.assertEqual(len(holes), 3)
        self.assertTrue(all(h.isValid() for h in holes))
        self.assertIn("Goes at 3 picked spots" if picked else "beside the design", said_after_undo,
                      "after Ctrl+Z the panel said where the parts would go")
        self.assertEqual(result_after_undo, "", "after Ctrl+Z, \"Inserted 3: Socket head screw...\" isn't true any more")

    def test_a_failure_puts_everything_back_and_says_so(self):
        """Not only a refusal (a ValueError): anything that goes wrong part way (FreeCAD's joint code crashed with
        "Access violation" for the user) leaves nothing half made and no undo step open."""
        FreeCADGui.Selection.addSelection(self.sketch_of_points())
        settle()
        panel = self.open_panel()
        self.choose(panel, "Socket head screw", "M6", hole="Clearance")
        original, calls = holes_for.make, []

        def second_fails(*args, **kwargs):
            calls.append(1)
            if len(calls) == 2:
                raise OSError("Access violation")
            return original(*args, **kwargs)

        holes_for.make = second_fails
        self.addCleanup(setattr, holes_for, "make", original)
        parts, steps = len(assembly.parts(self.doc)), self.doc.UndoCount
        self.assertEqual(panel.insert(), [])
        self.assertEqual(len(assembly.parts(self.doc)), parts, "nothing half made")
        self.assertEqual([o for o in self.doc.Objects if o.TypeId == "PartDesign::Hole"], [])
        self.assertIsNone(FreeCAD.getActiveTransaction(), "no undo step left open")
        self.assertEqual(self.doc.UndoCount, steps)
        self.assertIn("Access violation", panel.said.text())

    def test_inch_pins_start_at_an_inch_length(self):
        panel = self.open_panel()
        panel.item.setCurrentText("Dowel pin")
        panel.size.setCurrentText("1/4 in")
        settle()
        self.assertAlmostEqual(float(panel.length.property("rawValue")), 0.75 * 25.4, places=6)
        panel.size.setCurrentText("6 mm")
        settle()
        self.assertAlmostEqual(float(panel.length.property("rawValue")), 20, places=6)
        panel.length.setProperty("rawValue", 12.0)
        panel.size.setCurrentText("8 mm")
        settle()
        self.assertAlmostEqual(float(panel.length.property("rawValue")), 12, places=6, msg="the user's length kept")

    def test_save_to_library_and_back(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        original = service.folder
        service.folder = lambda: folder
        self.addCleanup(setattr, service, "folder", original)
        FreeCADGui.Selection.addSelection(self.other)
        settle()
        self.assertTrue(FreeCADGui.Command.get("Studio_SaveToLibrary").isActive())
        FreeCADGui.runCommand("Studio_SaveToLibrary", 0)
        settle()
        FreeCADGui.Selection.clearSelection()
        panel = self.open_panel()
        panel.item.setCurrentText(library.OWN)
        self.assertEqual([panel.size.itemText(n) for n in range(panel.size.count())], [self.other.Label])
        made = panel.insert()
        self.assertEqual(len(made), 1)


if __name__ == "__main__":
    unittest.main()
