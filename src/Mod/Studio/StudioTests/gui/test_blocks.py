# SPDX-License-Identifier: LGPL-2.1-or-later
"""Building block points in the app (PLAN 5.8, docs/adr/0026; studio.shell.blocks).

Building Block Point (Assemble) opens a panel for the picked part: its points listed and marked in the view (found
and placed); a pick on the part places one more, its size taken from the pick; OK keeps them (one undo step),
Cancel doesn't; a placed point can be taken away.
"""

import unittest

import FreeCAD
import FreeCADGui

from StudioTests.gui.sketch_input import settle
from StudioTests.test_blocks import _Parts
from studio.services import blocks as service
from studio.shell import blocks

COMMAND = "Studio_BlockPoint"


class BlockPoints(_Parts, unittest.TestCase):
    def setUp(self):
        super().setUp()
        FreeCADGui.setActiveDocument(self.doc.Name)
        FreeCADGui.Selection.clearSelection()
        settle(100)

    def close(self):
        panel = blocks.current_panel()
        if panel is not None:
            panel.reject()
        elif FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
        settle(50)
        super().close()
        settle(50)

    def open_tool(self, part):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(part)
        settle()
        FreeCADGui.runCommand(COMMAND, 0)
        settle(100)
        panel = blocks.current_panel()
        self.assertIsNotNone(panel, "the panel opened")
        return panel

    def pick_top_of_the_boss(self):
        edge = next(f"Edge{n}" for n, e in enumerate(self.boss.Shape.Edges, 1)
                    if e.Curve.TypeId == "Part::GeomCircle" and abs(e.Curve.Center.z - 18) < 1e-6)
        made = self.plate.getParentGeoFeatureGroup()
        FreeCADGui.Selection.addSelection(self.doc.Name, made.Name, f"{self.plate.Name}.{self.boss.Name}.{edge}")
        settle(100)

    def test_in_assemble_for_a_picked_part(self):
        from studio.viewmodels.tool_groups import MODEL

        self.assertIn(COMMAND, [tool.command for tool in dict(MODEL)["Assemble"]])
        self.assertFalse(FreeCADGui.Command.get(COMMAND).isActive(), "nothing picked")
        FreeCADGui.Selection.addSelection(self.plate)
        settle()
        self.assertTrue(FreeCADGui.Command.get(COMMAND).isActive())

    def test_the_parts_points_listed_and_marked(self):
        panel = self.open_tool(self.plate)
        texts = [panel.list.item(n).text() for n in range(panel.list.count())]
        self.assertEqual(len(texts), 7, texts)
        self.assertTrue(any(t.startswith("Threaded hole M6x1.0") for t in texts), texts)
        self.assertTrue(all(t.endswith("found") for t in texts))
        self.assertEqual(panel.markers(), 7)

    def test_a_pick_places_a_point_its_size_from_the_pick(self):
        steps = self.doc.UndoCount
        panel = self.open_tool(self.plate)
        self.pick_top_of_the_boss()
        self.assertAlmostEqual(float(panel.size.property("rawValue")), 4, places=6)
        panel.kind.setCurrentIndex(service.KINDS.index("tongue"))
        panel.place()
        settle()
        self.assertEqual([(p.kind, round(p.size, 6)) for p in service.placed(self.plate)], [("tongue", 4)])
        self.assertEqual(panel.list.count(), 8)
        self.assertEqual(panel.markers(), 8)
        panel.accept()
        settle(100)
        self.assertEqual(self.doc.UndoCount, steps + 1)
        self.assertIsNone(blocks.current_panel())

    def test_cancel_places_nothing(self):
        panel = self.open_tool(self.plate)
        self.pick_top_of_the_boss()
        panel.place()
        panel.reject()
        settle(100)
        self.assertEqual(service.placed(self.plate), [])

    def test_a_placed_point_taken_away(self):
        service.place(self.plate, "groove", self.pad, "Face6", size=4)
        panel = self.open_tool(self.plate)
        panel.list.setCurrentRow(panel.list.count() - 1)
        panel.remove_picked()
        settle()
        self.assertEqual(service.placed(self.plate), [])
        panel.list.setCurrentRow(0)
        panel.remove_picked()  # a found one stays
        self.assertEqual(panel.list.count(), 7)

    def test_the_marks_go_with_the_panel(self):
        panel = self.open_tool(self.plate)
        graph = FreeCADGui.ActiveDocument.ActiveView.getSceneGraph()
        before = graph.getNumChildren()
        panel.accept()
        settle(100)
        self.assertEqual(graph.getNumChildren(), before - 1)


if __name__ == "__main__":
    unittest.main()
