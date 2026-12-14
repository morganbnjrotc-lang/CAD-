# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tools started with nothing picked ask for it in the view (studio.shell.pick_first; the user, engine batch 3,
2026-12-11: "selecting the brim ... should be easier", and "I couldn't select the sketch in the model space and had to
select it in the tree"). Clicks are real mouse clicks in the 3D view.

The part: a 40 x 20 x 5 mm block extruded from a sketch on XY, and a 10 x 10 mm square sketched on its top, extruded
up 5 mm: both sketches used, so Part Design has hidden them.
"""

import unittest
import uuid

import FreeCAD
import FreeCADGui
import Part

import StudioGui
from studio.shell import app, pick_first, window
from StudioTests.gui.sketch_input import settle

V = FreeCAD.Vector
TOP = 5.0


class PickFirst(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("PickFirst" + uuid.uuid4().hex[:8])
        self.addCleanup(self.close)
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        FreeCADGui.ActiveDocument.ActiveView.setActiveObject("pdbody", self.body)
        self.base = self.new_sketch(0)
        self.square(self.base, -5, -5, 40, 20)
        block = self.body.newObject("PartDesign::Pad", "Block")
        block.Profile = self.base
        block.Length = TOP
        self.top = self.new_sketch(TOP)
        self.square(self.top, 0, 0, 10, 10)
        boss = self.body.newObject("PartDesign::Pad", "Boss")
        boss.Profile = self.top
        boss.Length = 5
        self.doc.recompute()
        self.base.Visibility = False
        self.top.Visibility = False
        view = FreeCADGui.getDocument(self.doc.Name).activeView()
        view.viewIsometric()
        view.fitAll()
        settle(300)
        FreeCADGui.Selection.clearSelection()

    def new_sketch(self, height):
        sketch = self.body.newObject("Sketcher::SketchObject", "Sketch")
        sketch.AttachmentSupport = [(self.body.Origin.OriginFeatures[3], "")]  # the XY plane
        sketch.MapMode = "FlatFace"
        sketch.AttachmentOffset = FreeCAD.Placement(V(0, 0, height), FreeCAD.Rotation())
        return sketch

    @staticmethod
    def square(sketch, x, y, width, height):
        corners = [V(x, y, 0), V(x + width, y, 0), V(x + width, y + height, 0), V(x, y + height, 0)]
        for a, b in zip(corners, corners[1:] + corners[:1]):
            sketch.addGeometry(Part.LineSegment(a, b))

    def close(self):
        pick_first.cancel()
        gui = FreeCADGui.getDocument(self.doc.Name)
        if gui is not None and gui.getInEdit() is not None:
            dialog = FreeCADGui.Control.activeTaskDialog()
            if dialog is not None:
                dialog.reject()
            else:
                gui.resetEdit()
            settle(300)
        settle(100)
        FreeCAD.closeDocument(self.doc.Name)
        settle(50)

    # -- what the user does --------------------------------------------------------------------------
    def use(self, command):
        app.command_service().run(command)  # as its button, key or search does
        settle(600)

    def click(self, x, y, z):
        px, py = StudioGui.view_point(x, y, z)
        StudioGui.view_mouse("move", px, py)
        settle(150)
        StudioGui.view_mouse("click", px, py)
        settle(800)

    def hint(self):
        settle(450)  # the window's hint follows every 400 ms
        return window.current().hint.text()

    def in_edit(self):
        gui = FreeCADGui.getDocument(self.doc.Name)
        view_provider = gui.getInEdit() if gui is not None else None
        return getattr(view_provider, "Object", None)

    # -- Extrude with nothing picked -------------------------------------------------------------------
    def test_extrude_shows_the_parts_sketches_and_asks_for_one(self):
        self.use("PartDesign_Pad")
        self.assertIsNone(self.in_edit(), "Extrude started without asking")
        self.assertTrue(self.top.ViewObject.isVisible() and self.base.ViewObject.isVisible())
        self.assertIn("Pick a sketch", self.hint())

    def test_a_click_on_a_sketch_inside_the_part_starts_extrude_with_it(self):
        self.use("PartDesign_Pad")
        self.click(25, 5, 0)  # the base sketch, under the block (the top sketch isn't in the way there)
        extrude = self.in_edit()
        self.assertIsNotNone(extrude, "the click didn't start Extrude")
        self.assertEqual(extrude.Profile[0], self.base)
        self.assertNotIn("Pick a sketch", self.hint())

    def test_escape_puts_things_back(self):
        self.use("PartDesign_Revolution")
        StudioGui.view_mouse("move", *StudioGui.view_point(60, 60, 0))
        StudioGui.type_keys("{Escape}")
        settle(300)
        self.assertFalse(self.top.ViewObject.isVisible() or self.base.ViewObject.isVisible())
        self.assertNotIn("Pick", self.hint())
        self.assertFalse(StudioGui.selection_gate(), "the picking gate stayed on")
        self.assertIsNone(self.in_edit())

    def test_with_a_sketch_picked_extrude_starts_at_once(self):
        FreeCADGui.Selection.addSelection(self.top)
        self.use("PartDesign_Pad")
        self.assertIsNotNone(self.in_edit())

    # -- Sketch with nothing picked --------------------------------------------------------------------
    def test_sketch_asks_for_a_flat_face_or_a_plane(self):
        self.use("PartDesign_NewSketch")
        self.assertIsNone(self.in_edit(), "FreeCAD's Attachment panel opened")
        self.assertIn("Pick a flat face or a plane", self.hint())

    def test_a_click_by_a_faces_edge_takes_the_face(self):
        self.use("PartDesign_NewSketch")
        self.click(30, 7, TOP)  # the block's top, 0.5 mm from its edge
        sketch = self.in_edit()
        self.assertIsNotNone(sketch, "no sketch started")
        self.assertEqual(sketch.TypeId, "Sketcher::SketchObject")
        self.assertAlmostEqual(sketch.getGlobalPlacement().Base.z, TOP, places=6)

    # -- Sketch with something picked it can't go on (POLISH #85) --------------------------------------------
    def test_with_a_sketch_picked_sketch_asks_for_a_face_too(self):
        """A sketch just cancelled stays picked: the user's next Sketch opened FreeCAD's Attachment panel ("Not
        attached"), and its Cancel ended in an access violation (engine batch 5)."""
        FreeCADGui.Selection.addSelection(self.top)
        self.use("PartDesign_NewSketch")
        self.assertFalse(FreeCADGui.Control.activeDialog(), "FreeCAD's Attachment panel opened")
        self.assertIn("Pick a flat face or a plane", self.hint())
        sketches = [o.Name for o in self.doc.Objects if o.TypeId == "Sketcher::SketchObject"]
        self.assertEqual(sketches, [self.base.Name, self.top.Name], "a sketch was made")

    def test_with_the_whole_part_picked_too(self):
        FreeCADGui.Selection.addSelection(self.body)
        self.use("PartDesign_NewSketch")
        self.assertFalse(FreeCADGui.Control.activeDialog(), "FreeCAD's own panel opened")
        self.assertIn("Pick a flat face or a plane", self.hint())

    # -- Sketch with an edge picked ----------------------------------------------------------------------
    def test_an_edge_picked_sketches_on_the_flat_face_beside_it(self):
        tip = self.body.Tip
        edge = next(f"Edge{n}" for n, e in enumerate(tip.Shape.Edges, 1)
                    if abs(e.BoundBox.ZMin - TOP) < 1e-6 and abs(e.BoundBox.ZMax - TOP) < 1e-6
                    and abs(e.BoundBox.YMin + 5) < 1e-6 and abs(e.BoundBox.YMax + 5) < 1e-6)
        FreeCADGui.getDocument(self.doc.Name).activeView().viewTop()
        settle(300)
        FreeCADGui.Selection.addSelection(self.doc.Name, tip.Name, edge)
        self.use("PartDesign_NewSketch")
        sketch = self.in_edit()
        self.assertIsNotNone(sketch, "no sketch started")
        self.assertAlmostEqual(sketch.getGlobalPlacement().Base.z, TOP, places=6)

    # -- Patterns ------------------------------------------------------------------------------------------
    def test_a_pattern_of_a_clicked_face_copies_the_feature_that_made_it(self):
        self.click(25, 5, TOP)  # the block's top, clear of the boss: the part's last feature is the boss
        self.use("PartDesign_LinearPattern")
        pattern = self.in_edit()
        self.assertIsNotNone(pattern, "no pattern started")
        self.assertEqual([o.Name for o in pattern.Originals], ["Block"])

    def test_a_pattern_with_nothing_picked_asks_for_the_feature(self):
        self.use("PartDesign_LinearPattern")
        self.assertIsNone(self.in_edit(), "the whole part was patterned")
        self.assertIn("Pick the feature to pattern", self.hint())
        self.click(5, 5, TOP + 5)  # the boss's top
        pattern = self.in_edit()
        self.assertIsNotNone(pattern, "the click didn't start the pattern")
        self.assertEqual([o.Name for o in pattern.Originals], ["Boss"])

    # -- No part active (a design just opened) --------------------------------------------------------------
    def test_with_no_part_active_sketch_still_asks_and_the_picks_part_becomes_active(self):
        FreeCADGui.ActiveDocument.ActiveView.setActiveObject("pdbody", None)
        settle(200)
        self.use("PartDesign_NewSketch")
        self.assertIn("Pick a flat face or a plane", self.hint(), "FreeCAD's own question opened")
        self.click(25, 5, TOP + 0.0)  # the block's top, clear of the boss
        sketch = self.in_edit()
        self.assertIsNotNone(sketch, "no sketch started")
        self.assertEqual(sketch.getParentGeoFeatureGroup(), self.body)
        self.assertAlmostEqual(sketch.getGlobalPlacement().Base.z, TOP, places=6)
