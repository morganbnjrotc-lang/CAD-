# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch started on a face opens with the face's edges projected, in the app (studio.shell.sketching; the user,
2026-12-07: "that face's geometry should already be projected like in Fusion")."""

import FreeCAD
import FreeCADGui
import Part

from StudioTests.gui.sketch_input import INCH, settle
from StudioTests.gui.test_extrude import Extruding


class SketchOnAFace(Extruding):
    def setUp(self):
        super().setUp()
        self.block = self.sketch.getParentGeoFeatureGroup().newObject("PartDesign::Pad", "Block")
        self.block.Profile = self.sketch
        self.block.Length = 1 * INCH
        self.doc.recompute()
        faces = self.block.Shape.Faces
        self.top = f"Face{max(range(len(faces)), key=lambda i: faces[i].CenterOfMass.z) + 1}"

    def new_sketch_on_top(self):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.block, self.top)
        FreeCADGui.runCommand("PartDesign_NewSketch", 0)
        settle(800)
        view_provider = FreeCADGui.ActiveDocument.getInEdit()
        self.assertIsNotNone(view_provider, "the new sketch didn't open")
        return view_provider.Object

    def leave(self):
        FreeCADGui.runCommand("Sketcher_LeaveSketch", 0)
        settle(500)

    def projected(self, sketch):
        return sum(len(subs) for _obj, subs in sketch.ExternalGeometry)

    def test_the_top_faces_edge_is_there_when_it_opens(self):
        sketch = self.new_sketch_on_top()
        self.assertEqual(self.projected(sketch), 1)  # the 3 in circle's top face: one edge
        circles = [g for g in sketch.ExternalGeo[2:] if isinstance(g, Part.Circle)]
        self.assertEqual(len(circles), 1)
        self.assertAlmostEqual(circles[0].Radius, 3 * INCH, places=6)

    def test_a_sketch_opened_again_keeps_what_the_user_left(self):
        sketch = self.new_sketch_on_top()
        sketch.delExternal(0)
        self.doc.recompute()
        self.leave()
        FreeCADGui.ActiveDocument.setEdit(sketch.Name, 0)
        settle(800)
        self.assertEqual(self.projected(sketch), 0)
        self.leave()

    def test_a_sketch_on_a_plane_has_none(self):
        FreeCADGui.Selection.clearSelection()
        body = self.sketch.getParentGeoFeatureGroup()
        FreeCADGui.Selection.addSelection(next(f for f in body.Origin.OriginFeatures if f.Role == "XZ_Plane"))
        FreeCADGui.runCommand("PartDesign_NewSketch", 0)
        settle(800)
        sketch = FreeCADGui.ActiveDocument.getInEdit().Object
        self.assertEqual(self.projected(sketch), 0)
        self.leave()

    def a_plane(self):
        """A Plane 2 in over the part's XY plane, as Plane, Offset makes one."""
        body = self.sketch.getParentGeoFeatureGroup()
        datum = body.newObject("PartDesign::Plane", "DatumPlane")
        datum.AttachmentSupport = [(next(f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"), "")]
        datum.MapMode = "FlatFace"
        datum.AttachmentOffset = FreeCAD.Placement(FreeCAD.Vector(0, 0, 2 * INCH), FreeCAD.Rotation())
        self.doc.recompute()
        self.assertTrue(datum.Visibility, "the plane shows")
        return datum

    def new_sketch_on(self, datum):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(datum)
        FreeCADGui.runCommand("PartDesign_NewSketch", 0)
        settle(800)
        view_provider = FreeCADGui.ActiveDocument.getInEdit()
        self.assertIsNotNone(view_provider, "the new sketch didn't open")
        return view_provider.Object

    def test_a_plane_sketched_on_is_hidden_once_the_sketch_closes(self):
        """The intake's far plane, sketched on, stood over the runner's end, and the Shell's click on the end went to
        it (engine batch 8). It goes once its sketch is made, as Extrude's sketch does; Space shows it again."""
        datum = self.a_plane()
        self.new_sketch_on(datum)
        self.leave()
        self.assertFalse(datum.Visibility, "hidden")

    def test_a_plane_shown_again_stays_shown(self):
        datum = self.a_plane()
        sketch = self.new_sketch_on(datum)
        self.leave()
        datum.Visibility = True  # Space on it in the Model tree
        FreeCADGui.ActiveDocument.setEdit(sketch.Name, 0)
        settle(800)
        self.leave()
        self.assertTrue(datum.Visibility, "the user's to show")

    def test_making_an_assembly_says_nothing(self):
        # The new-sketch watcher also heard of view providers being made (FreeCADGui's observer): an assembly's has
        # no document, and each one printed an AttributeError (CI's log, 2026-12-10), into the user's journal too
        from StudioTests.console import said_during
        from studio.services import assembly

        said = said_during(lambda: (assembly.new_part(self.doc), settle(200)))
        self.assertNotIn("AttributeError", said)
