# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Joint tool in the app (PLAN 5.4, docs/adr/0022; studio.shell.joints).

Joint (Assemble, J) opens FreeCAD's joint panel with Fusion's kinds in a row at its top, without an assembly
mode to switch to: the assembly is FreeCAD's "in edit" only while the panel is open. Two spots picked (a face
of each part) make the joint of the kind chosen and bring the parts together; a screw too, with its pitch.
Show motion plays the joint's motion and puts the part back.
"""

import os
import shutil
import tempfile
import unittest
import uuid
from unittest import mock

import FreeCAD
import FreeCADGui

from StudioTests import console
from StudioTests.gui.sketch_input import settle
from studio.services import assembly, joints
from studio.shell import joints as joints_shell


class JointTool(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument(f"Joints{uuid.uuid4().hex[:8]}")
        self.addCleanup(self.close)
        self.block = assembly.new_part(self.doc)
        box = self.block.newObject("PartDesign::AdditiveBox", "Box")
        box.Length = box.Width = box.Height = 20
        self.doc.recompute()
        self.pin = assembly.new_part(self.doc)
        cylinder = self.pin.newObject("PartDesign::AdditiveCylinder", "Cylinder")
        cylinder.Radius, cylinder.Height = 4, 30
        self.doc.recompute()
        self.pin.Placement.Base = FreeCAD.Vector(40, 0, 0)
        self.doc.recompute()
        self.made = assembly.assembly_of(self.doc)
        FreeCADGui.setActiveDocument(self.doc.Name)
        FreeCADGui.Selection.clearSelection()
        settle(100)

    def close(self):
        panel = joints_shell.current_panel()
        if panel is not None:
            panel.reject()
        elif FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
        settle(50)
        if self.doc.Name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(self.doc.Name)
        settle(50)

    def open_tool(self):
        FreeCADGui.runCommand("Studio_Joint", 0)
        settle(100)
        panel = joints_shell.current_panel()
        self.assertIsNotNone(panel, "the panel opened")
        return panel

    def pick(self, part, element):
        """A spot picked in the view: a click at the middle of its part's face, seen through the assembly
        (FreeCAD's joint panel takes picks as the assembly sees them, and the spot where the click is nearest: a
        corner, or the face's middle)."""
        middle = part.getSubObject(element).CenterOfMass
        FreeCADGui.Selection.addSelection(self.doc.Name, self.made.Name, f"{part.Name}.{element}",
                                          middle.x, middle.y, middle.z)
        settle(50)

    def wait_for(self, panel):
        """Until the panel's motion has played (a few times its length at most); the pin's places meanwhile."""
        seen = []
        for _ in range(int(joints.PREVIEW_SECONDS * 1000 / 50) * 3):
            settle(50)
            seen.append(FreeCAD.Placement(self.pin.Placement))
            if not panel.playing():
                break
        return seen

    def in_edit(self):
        edit = FreeCADGui.getDocument(self.doc.Name).getInEdit()
        return edit is not None and type(edit).__name__ == "ViewProviderAssembly"

    def joint_objects(self):
        return [o for o in assembly.joint_group(self.made).Group if hasattr(o, "JointType")]

    def test_it_is_in_assemble_and_needs_two_parts(self):
        from studio.viewmodels.tool_groups import MODEL

        assemble = dict(MODEL)["Assemble"]
        self.assertIn("Studio_Joint", [getattr(tool, "command", None) for tool in assemble])
        self.assertTrue(FreeCADGui.Command.get("Studio_Joint").isActive())
        single = FreeCAD.newDocument(f"Single{uuid.uuid4().hex[:8]}")
        self.addCleanup(FreeCAD.closeDocument, single.Name)
        assembly.new_part(single).newObject("PartDesign::AdditiveBox", "Box")
        single.recompute()
        FreeCADGui.setActiveDocument(single.Name)
        settle(50)
        self.assertFalse(FreeCADGui.Command.get("Studio_Joint").isActive(), "one part: nothing to join")

    def test_it_shows_fusions_kinds_and_leaves_no_mode_behind(self):
        panel = self.open_tool()
        self.assertEqual([button.toolTip().split(":")[0] for button in panel.kind_buttons], list(joints.KINDS))
        self.assertEqual([button.objectName() for button in panel.kind_buttons], [f"joint{kind}" for kind in joints.KINDS],
                         "named, for a check or a how-to to find (engine batch 7)")
        self.assertEqual(panel.jForm.jointType.itemText(0), "Rigid", "FreeCAD's Fixed, by Fusion's name")
        self.assertTrue(self.in_edit(), "the assembly is FreeCAD's 'in edit' while the panel is open")
        panel.reject()
        settle(100)
        self.assertFalse(self.in_edit(), "and not after: no mode left behind")
        self.assertEqual(self.joint_objects(), [], "Cancel makes nothing")

    def test_two_faces_picked_make_the_joint_of_the_kind_chosen(self):
        panel = self.open_tool()
        panel.choose("Revolute")
        self.assertEqual(panel.jForm.jointType.currentIndex(), panel.jForm.jointType.findText("Revolute"))
        self.pick(self.block, "Box.Face6")
        self.pick(self.pin, "Cylinder.Face2")
        self.assertTrue(panel.accept())
        settle(100)
        (joint,) = self.joint_objects()
        self.assertEqual((joint.JointType, joint.Label), ("Revolute", "Revolute"))
        self.doc.recompute()
        self.assertAlmostEqual(self.pin.Shape.BoundBox.Center.x, self.block.Shape.BoundBox.Center.x, places=4)
        self.assertFalse(self.in_edit())

    def test_the_picked_faces_end_up_against_each_other(self):
        """The user's try (2026-12-01): a part joined by a face pointing the same way as the other's went into it.
        Now the faces meet, as in Fusion; FreeCAD's Reverse still turns it the other way."""
        panel = self.open_tool()
        self.pick(self.block, "Box.Face6")
        self.pick(self.pin, "Cylinder.Face3")  # the pin's top: its outside up, as the block's top
        self.doc.recompute()
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMin, 20, places=4, msg="standing on the block")
        self.assertAlmostEqual(self.block.Shape.common(self.pin.Shape).Volume, 0, places=3, msg="not in it")
        panel.onReverseClicked()
        self.doc.recompute()
        self.assertGreater(self.block.Shape.common(self.pin.Shape).Volume, 1, "Reverse: into the block")
        self.assertTrue(panel.accept())
        settle(100)
        self.doc.recompute()
        self.assertGreater(self.block.Shape.common(self.pin.Shape).Volume, 1, "kept as the user turned it")

    def test_the_grounded_part_stays_whichever_is_picked_first(self):
        """The user's try (2026-12-01): a joint moved the grounded part. Their design was made before Studio marked
        its assembly as FreeCAD's New Assembly does; unmarked, FreeCAD's joint moved the part picked second."""
        self.made.Type = ""  # as New Part made it before the mark
        start = FreeCAD.Placement(self.block.Placement)
        panel = self.open_tool()
        self.pick(self.pin, "Cylinder.Face2")  # the free part first
        self.pick(self.block, "Box.Face6")  # the grounded one second
        self.assertTrue(self.block.Placement.isSame(start, 1e-6), f"the block stays: {self.block.Placement}")
        self.doc.recompute()
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMin, 20, places=4, msg="the pin comes onto the block")
        self.assertTrue(panel.accept())
        settle(100)
        self.assertTrue(self.block.Placement.isSame(start, 1e-6), "and stays once made")

    def test_a_part_already_lined_up_stays_where_it_was_built(self):
        """Engine batch 7 (POLISH #100): the crankshaft, made in place through its bearings, moved to put FreeCAD's
        spots together. Lined up on the joint's axis, it stays; the panel's Offset says how far apart the spots are."""
        built = FreeCAD.Placement(FreeCAD.Vector(10, 10, 25), FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), 37))
        self.pin.Placement = FreeCAD.Placement(built)
        self.doc.recompute()
        panel = self.open_tool()
        panel.choose("Revolute")
        self.pick(self.block, "Box.Face6")
        self.pick(self.pin, "Cylinder.Face2")
        self.assertTrue(self.pin.Placement.isSame(built, 1e-6), f"where it was built: {self.pin.Placement}")
        self.assertAlmostEqual(abs(panel.jForm.offsetSpinbox.property("rawValue")), 5, places=4, msg="5 mm apart")
        self.assertTrue(panel.accept())
        settle(100)
        self.assertTrue(self.pin.Placement.isSame(built, 1e-6), "and once made")

    def test_a_click_near_a_round_faces_rim_joins_at_its_middle(self):
        """Engine batch 7 (POLISH #110): a click on the front bearing's face near its rim put the joint's spot on the
        rim, at the one vertex of its outer circle (where the circle starts, no place anyone means): the crankshaft
        went to turn about the bearing's edge. Its middle, as a click nearer the middle gives."""
        built = FreeCAD.Placement(FreeCAD.Vector(10, 10, 25), FreeCAD.Rotation())
        self.pin.Placement = FreeCAD.Placement(built)
        self.doc.recompute()
        panel = self.open_tool()
        panel.choose("Revolute")
        self.pick(self.block, "Box.Face6")
        shape = self.pin.Shape
        end = max((n for n, f in enumerate(shape.Faces, 1) if f.Surface.TypeId == "Part::GeomPlane"),
                  key=lambda n: shape.Faces[n - 1].CenterOfMass.z)
        face = shape.Faces[end - 1]
        (seam,) = face.Vertexes
        near_rim = seam.Point + (face.CenterOfMass - seam.Point) * 0.1  # 0.4 mm in from the rim, 3.6 from the middle
        tip = self.pin.Tip.Name
        FreeCADGui.Selection.addSelection(self.doc.Name, self.made.Name, f"{self.pin.Name}.{tip}.Face{end}",
                                          near_rim.x, near_rim.y, near_rim.z)
        settle(50)
        self.assertTrue(self.pin.Placement.isSame(built, 1e-6), f"lined up: where it was built: {self.pin.Placement}")
        self.assertTrue(panel.accept())
        settle(100)
        (joint,) = self.joint_objects()
        spot = joint.Reference2 if joint.Reference2[0] == self.pin else joint.Reference1
        self.assertFalse(spot[1][1].split(".")[-1].startswith("Vertex"), f"not the circle's vertex: {spot[1]}")
        self.assertTrue(self.pin.Placement.isSame(built, 1e-6), "and once made")

    def test_lined_up_on_another_circle_of_the_face_clicked(self):
        """Engine batch 7 (POLISH #112): Slider, a click on the cylinder's underside nearer a screw hole than the
        bore: FreeCAD took the screw hole's center for the spot, and the piston, built in the bore, was thrown over
        to the screw hole's axis and turned over. Another circle of the face clicked lines up with the part as built:
        that one, and the part stays."""
        bore = self.block.newObject("PartDesign::SubtractiveCylinder", "Bore")
        bore.Radius, bore.Height = 5, 20
        bore.Placement.Base = FreeCAD.Vector(10, 10, 0)
        screw = self.block.newObject("PartDesign::SubtractiveCylinder", "ScrewHole")
        screw.Radius, screw.Height = 1, 20
        screw.Placement.Base = FreeCAD.Vector(16, 16, 0)
        self.doc.recompute()
        built = FreeCAD.Placement(FreeCAD.Vector(10, 10, 25), FreeCAD.Rotation())
        self.pin.Placement = FreeCAD.Placement(built)
        self.doc.recompute()
        shape = self.block.Shape
        top = next(n for n, f in enumerate(shape.Faces, 1)
                   if f.Surface.TypeId == "Part::GeomPlane" and abs(f.CenterOfMass.z - 20) < 1e-6)
        panel = self.open_tool()
        panel.choose("Slider")
        FreeCADGui.Selection.addSelection(self.doc.Name, self.made.Name, f"{self.block.Name}.{self.block.Tip.Name}.Face{top}",
                                          15, 15, 20)  # 1.4 from the screw hole's center, 7 from the bore's
        settle(50)
        self.pick(self.pin, "Cylinder.Face1")
        self.assertTrue(self.pin.Placement.isSame(built, 1e-6), f"where it was built: {self.pin.Placement}")
        self.assertTrue(panel.accept())
        settle(100)
        self.assertTrue(self.pin.Placement.isSame(built, 1e-6), "and once made")
        (joint,) = self.joint_objects()
        self.assertTrue(joints.is_met(joint))
        self.assertTrue(joints.lined_up(joint), "on the bore's axis")

    def test_lined_up_picked_as_rigid_then_made_revolute(self):
        """The panel starts on Rigid, which brings the spots together; Revolute chosen after the picks puts the part
        back where it was built."""
        built = FreeCAD.Placement(FreeCAD.Vector(10, 10, 25), FreeCAD.Rotation())
        self.pin.Placement = FreeCAD.Placement(built)
        self.doc.recompute()
        panel = self.open_tool()
        self.pick(self.block, "Box.Face6")
        self.pick(self.pin, "Cylinder.Face2")
        self.doc.recompute()
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMin, 20, places=4, msg="Rigid: down on the block")
        panel.choose("Revolute")
        self.assertTrue(self.pin.Placement.isSame(built, 1e-6), f"back where it was built: {self.pin.Placement}")
        self.assertTrue(panel.accept())
        settle(100)
        self.assertTrue(self.pin.Placement.isSame(built, 1e-6), "and once made")

    def test_a_joint_that_cant_be_met_says_why_and_isnt_kept(self):
        """The user's try (2026-12-01): the pin grounded as well as the base, each try at joining them kept a joint
        that couldn't be met, and the design couldn't be solved any more."""
        assembly.set_grounded(self.pin, True)
        start = FreeCAD.Placement(self.pin.Placement)
        panel = self.open_tool()
        self.pick(self.block, "Box.Face6")
        self.pick(self.pin, "Cylinder.Face2")
        self.assertIn("both grounded", panel.problem.text(), "the panel says why")
        self.assertFalse(panel.problem.isHidden())
        asked = []
        with mock.patch.object(joints_shell, "keep_anyway", lambda reason: asked.append(reason) or False):
            self.assertTrue(panel.accept())
        settle(100)
        self.assertEqual(len(asked), 1, "OK asks")
        self.assertEqual(self.joint_objects(), [], "Remove it: nothing kept")
        self.assertTrue(self.pin.Placement.isSame(start, 1e-6))
        self.assertFalse(self.in_edit(), "and no mode left behind")

    def test_a_joint_that_cant_be_met_is_kept_when_asked(self):
        assembly.set_grounded(self.pin, True)
        panel = self.open_tool()
        self.pick(self.block, "Box.Face6")
        self.pick(self.pin, "Cylinder.Face2")
        with mock.patch.object(joints_shell, "keep_anyway", lambda reason: True):
            self.assertTrue(panel.accept())
        settle(100)
        self.assertEqual(len(self.joint_objects()), 1, "Keep it")

    def test_a_joint_that_is_met_says_nothing_and_asks_nothing(self):
        panel = self.open_tool()
        self.pick(self.block, "Box.Face6")
        self.pick(self.pin, "Cylinder.Face2")
        self.assertTrue(panel.problem.isHidden())

        def never(reason):
            raise AssertionError(f"asked: {reason}")

        with mock.patch.object(joints_shell, "keep_anyway", never):
            self.assertTrue(panel.accept())
        settle(100)
        self.assertEqual(len(self.joint_objects()), 1)

    def solver_says(self):
        """What FreeCAD's Solver messages, over the joint panel, says."""
        import StudioGui
        from PySide import QtCore, QtWidgets

        # a design closed before (the test before) has its own, deleted only later, and maybe not yet
        QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        state = StudioGui.widget_state("labelStatus")
        self.assertIsNotNone(state, "FreeCAD's Solver messages is shown")
        return state["text"]

    def test_a_part_held_twice_over_isnt_called_over_constrained(self):
        """Engine batch 7, step 31 (POLISH #116): the cylinder held to the crankcase by four library screws, each
        held to both, and the head to the cylinder by four more, every joint met. Each Joint panel after said
        "Over-constrained: (Rigid, Rigid001, and 14 more)" in red: FreeCAD counted a part held twice over as a
        conflict, and each hold again in its count of what's left to move. The pin held on the block's top twice,
        both holds met: nothing wrong, and nothing left to move."""
        for _ in range(2):
            joints.make(self.doc, "Rigid", (self.block, ["Box.Face6"]), (self.pin, ["Cylinder.Face2"]))
        self.doc.recompute()
        self.assertTrue(all(joints.is_met(j) for j in self.joint_objects()))
        self.open_tool()
        self.assertEqual(self.solver_says(), "Fully constrained")

    def test_a_part_held_two_ways_that_disagree_is_still_called_over_constrained(self):
        """#116's other side: two holds that can't both be met are still FreeCAD's "Over-constrained"."""
        joints.make(self.doc, "Rigid", (self.block, ["Box.Face6"]), (self.pin, ["Cylinder.Face2"]))  # on its top
        joints.make(self.doc, "Rigid", (self.block, ["Box.Face1"]), (self.pin, ["Cylinder.Face2"]))  # on a side
        self.doc.recompute()
        self.assertFalse(all(joints.is_met(j) for j in self.joint_objects()), "the two can't both be met")
        self.open_tool()
        self.assertTrue(self.solver_says().startswith("Over-constrained"), self.solver_says())

    def test_the_question_offers_remove_and_keep(self):
        box, remove, keep = joints_shell.problem_question("Base and Pin are both grounded.")
        self.assertIn("both grounded", box.text())
        self.assertEqual((remove.text(), keep.text()), ("Remove it", "Keep it"))
        self.assertIs(box.defaultButton(), remove, "removing is the default")
        box.deleteLater()

    def test_a_rigid_joint_is_called_rigid(self):
        panel = self.open_tool()
        self.pick(self.block, "Box.Face6")
        self.pick(self.pin, "Cylinder.Face2")
        panel.accept()
        settle(100)
        (joint,) = self.joint_objects()
        self.assertEqual((joint.JointType, joint.Label), ("Fixed", "Rigid"))

    def test_a_screw_brings_the_parts_together_with_its_pitch(self):
        panel = self.open_tool()
        panel.choose("Screw")
        panel.jForm.distanceSpinbox.setProperty("rawValue", 1.5)
        self.pick(self.block, "Box.Face6")
        self.pick(self.pin, "Cylinder.Face2")
        panel.accept()
        settle(100)
        (joint,) = self.joint_objects()
        self.assertEqual((joint.JointType, joint.Label, joint.Distance), ("Screw", "Screw", 1.5))
        self.doc.recompute()
        self.assertAlmostEqual(self.pin.Shape.BoundBox.Center.x, self.block.Shape.BoundBox.Center.x, places=4,
                               msg="on the block's axis")

    def test_show_motion_moves_the_part_and_brings_it_back(self):
        panel = self.open_tool()
        panel.choose("Revolute")
        self.pick(self.block, "Box.Face6")
        self.pick(self.pin, "Cylinder.Face2")
        self.assertTrue(panel.playing(), "plays once by itself when both spots are picked")
        self.wait_for(panel)
        start = FreeCAD.Placement(self.pin.Placement)
        names = sorted(o.Name for o in self.doc.Objects)
        panel.motion_button.click()
        seen = self.wait_for(panel)
        self.assertFalse(panel.playing(), "it ends")
        self.assertTrue(any(not p.isSame(start, 1e-3) for p in seen), "the part moved")
        self.assertTrue(self.pin.Placement.isSame(start, 1e-6), "and is back where it was")
        self.assertEqual(sorted(o.Name for o in self.doc.Objects), names, "nothing left behind")
        panel.reject()
        settle(100)


class JointViews(unittest.TestCase):
    """Studio's joints read back say nothing wrong (polish #35). The user's clamp try (2026-12-06): inserting the nut
    "flagged a lot of errors", and Ctrl+Z threw one: "'int' object has no attribute 'redrawJointPlacements'".
    Studio's joints (snap, the library, a nut's clamp: made in services) have no view of FreeCAD's; FreeCAD marks
    such a view 1 when the design is read back, and its joint redrew through that at every solve. (Giving them
    FreeCAD's joint view instead drew their frames in the 3D view, which took the presses that drag parts:
    test_drag.)"""

    def setUp(self):
        self.doc = FreeCAD.newDocument("JointViews" + uuid.uuid4().hex[:8])
        self.names = [self.doc.Name]
        self.addCleanup(self.close)
        self.base = self.box(FreeCAD.Vector(0, 0, 0))
        self.top = self.box(FreeCAD.Vector(0, 0, 30))
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        self.path = os.path.join(folder, "joints.FCStd")

    def box(self, where):
        body = assembly.new_part(self.doc)
        shape = body.newObject("PartDesign::AdditiveBox", "Shape")
        shape.Length = shape.Width = 20
        shape.Height = 10
        body.Placement.Base = where
        self.doc.recompute()
        return body

    def close(self):
        for name in self.names:
            if name in FreeCAD.listDocuments():
                FreeCAD.closeDocument(name)
        settle(50)

    def test_a_joint_made_in_the_session_says_nothing_wrong(self):
        def make_solve_undo_redo():
            self.doc.openTransaction("Joint")
            joints.make(self.doc, "Revolute", (self.base, ["Shape.Face6"]), (self.top, ["Shape.Face5"]))
            self.doc.commitTransaction()
            settle()
            assembly.assembly_of(self.doc).solve()
            self.doc.undo()
            self.doc.redo()
            settle()
            self.doc.recompute()
            assembly.assembly_of(self.doc).solve()

        said = console.said_during(make_solve_undo_redo)
        self.assertNotIn("redrawJointPlacements", said, said[-600:])

    def test_a_design_saved_with_studios_joints_read_back_says_nothing_wrong(self):
        """The clamp try's design was saved with joints like that (and so were the user's designs before)."""
        joint = joints.make(self.doc, "Revolute", (self.base, ["Shape.Face6"]), (self.top, ["Shape.Face5"]))
        settle()
        name = joint.Name
        self.doc.saveAs(self.path)
        FreeCAD.closeDocument(self.doc.Name)
        settle(100)
        said = console.said_during(lambda: self.reopen_and_solve(name))
        doc = self.reopened
        joint = doc.getObject(name)
        self.assertNotIn("redrawJointPlacements", said, said[-600:])
        self.assertNotIsInstance(joint.ViewObject.Proxy, int)
        self.assertFalse(self.opened_changed, "only opened, it isn't marked changed (Save? on closing)")

        def remove_then_undo():  # as Ctrl+Z after the nut took the turning joint away
            doc.openTransaction("Clamp")
            doc.removeObject(name)
            doc.commitTransaction()
            doc.undo()
            settle(100)
            doc.getObject(name).touch()
            doc.recompute()
            assembly.assembly_of(doc).solve()

        said = console.said_during(remove_then_undo)
        self.assertNotIn("redrawJointPlacements", said, said[-600:])

    def test_joints_saved_the_old_way_are_put_right_when_opened(self):
        """Polish #29: joints Studio saved before 2026-12-05 name a part's faces through its features ("Shape.Face6"),
        and jumped as the part got new features; opened, they are named as FreeCAD's own (docs/adr/0033)."""
        original = joints._by_part
        joints._by_part = lambda part, element: element  # the joints as Studio made them before
        try:
            joint = joints.make(self.doc, "Revolute", (self.base, ["Shape.Face6"]), (self.top, ["Shape.Face5"]))
        finally:
            joints._by_part = original
        self.assertEqual(joint.Reference1[1][0], "Shape.Face6", "made the old way")
        name = joint.Name
        self.doc.saveAs(self.path)
        FreeCAD.closeDocument(self.doc.Name)
        settle(100)
        self.reopen_and_solve(name)
        joint = self.reopened.getObject(name)
        self.assertEqual([joint.Reference1[1][0], joint.Reference2[1][0]], ["Face6", "Face5"])
        self.assertFalse(self.opened_changed, "only opened, it isn't marked changed")

    def reopen_and_solve(self, name):
        doc = FreeCAD.openDocument(self.path)
        self.names.append(doc.Name)
        self.reopened = doc
        settle(200)
        self.opened_changed = FreeCADGui.getDocument(doc.Name).Modified
        doc.getObject(name).touch()
        doc.recompute()
        assembly.assembly_of(doc).solve()
        settle(100)

