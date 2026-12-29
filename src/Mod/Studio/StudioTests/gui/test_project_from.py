# SPDX-License-Identifier: LGPL-2.1-or-later
"""Project clicked on another part's edge (studio.services.project_from, POLISH #196).

The user, 2026-12-28: "I can't project another object's geometry onto a sketch."
"""

import unittest
import uuid

import FreeCAD
import FreeCADGui
import Part
import StudioGui

from StudioTests.gui.sketch_input import INCH, SketchInput, settle

V = FreeCAD.Vector


class ProjectFromAnotherPart(SketchInput):
    """The sketch in a part of its own; a block imported beside it, in a part of its own, its near edges at x = 1 in and
    x = 3 in, y = 0.5 in and 1.5 in."""

    def setUp(self):
        super().setUp()
        self.reference = self.doc.addObject("App::Part", "Reference")
        block = self.doc.addObject("Part::Feature", "Block")
        block.Shape = Part.makeBox(2 * INCH, INCH, INCH / 2)
        self.reference.addObject(block)
        self.reference.Placement.Base = V(INCH, INCH / 2, -INCH / 2)
        self.doc.recompute()
        settle(200)

    def start(self, command):
        from studio.shell import app

        app.command_service().run(command)
        settle(250)

    def lines(self):
        return [tuple(sorted((round(p.x / INCH, 4), round(p.y / INCH, 4)) for p in (g.StartPoint, g.EndPoint)))
                for g in self.sketch.ExternalGeo[2:] if isinstance(g, Part.LineSegment)]

    def test_an_edge_clicked_is_projected(self):
        self.start("Sketcher_Projection")
        self.click(2.0, 1.5)
        settle(300)
        self.assertEqual(self.lines(), [((1.0, 1.5), (3.0, 1.5))])
        self.click(2.0, 0.5)  # the tool stays on for the next
        settle(300)
        self.assertEqual(len(self.lines()), 2)
        self.type("{Escape}")
        settle(200)
        self.doc.undo()
        self.assertEqual(len(self.lines()), 1, "one undo takes one back")


class ExtrudeUpToAnotherPart(unittest.TestCase):
    """A post 10 mm up, extruded to the underside of a lid 50 mm up, a part of its own (POLISH #200): it ended 10 mm
    too far, the lid's place not counted."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("UpToFace" + uuid.uuid4().hex[:8])
        self.addCleanup(self.close)
        self.lid = self.doc.addObject("PartDesign::Body", "Lid")
        self.box = self.lid.newObject("PartDesign::AdditiveBox", "Box")
        self.box.Length = self.box.Width = 40
        self.post = self.doc.addObject("PartDesign::Body", "Post")
        self.sketch = self.post.newObject("Sketcher::SketchObject", "Sketch")
        self.sketch.addGeometry(Part.Circle(V(5, 5, 0), V(0, 0, 1), 2))
        self.lid.Placement.Base = V(-10, -10, 50)
        self.post.Placement.Base = V(0, 0, 10)
        self.doc.recompute()
        FreeCADGui.ActiveDocument.ActiveView.setActiveObject("pdbody", self.post)
        FreeCADGui.SendMsgToActiveView("ViewFit")
        settle(200)

    def close(self):
        dialog = FreeCADGui.Control.activeTaskDialog()
        if dialog is not None:
            dialog.reject()
            settle(300)
        FreeCAD.closeDocument(self.doc.Name)
        settle(50)

    def test_it_ends_at_the_face_picked(self):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.sketch)
        FreeCADGui.runCommand("PartDesign_Pad", 0)
        settle(500)
        self.assertTrue(StudioGui.set_choice("changeMode", 3))  # to a face: the panel waits for one
        settle(300)
        under = next(n for n, f in enumerate(self.box.Shape.Faces, 1) if f.normalAt(0, 0).z < -0.9)
        FreeCADGui.Selection.addSelection(self.doc.Name, self.lid.Name, f"Box.Face{under}")
        settle(500)
        pad = self.post.Tip
        self.assertEqual(pad.UpToFace[0].Label, "Projected from Lid")
        self.assertAlmostEqual(pad.Shape.BoundBox.ZLength, 40, 6)
        FreeCADGui.Control.activeTaskDialog().accept()  # OK writes what its boxes say
        settle(500)
        self.assertTrue(pad.isValid(), pad.getStatusString())
        self.assertAlmostEqual(pad.Shape.BoundBox.ZLength, 40, 6)
