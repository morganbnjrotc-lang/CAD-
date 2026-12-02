# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Joint tool in the app (PLAN 5.4, docs/adr/0022; studio.shell.joints).

Joint (Assemble, J) opens FreeCAD's joint panel with Fusion's kinds in a row at its top, without an assembly
mode to switch to: the assembly is FreeCAD's "in edit" only while the panel is open. Two spots picked (a face
of each part) make the joint of the kind chosen and bring the parts together; a screw too, with its pitch.
Show motion plays the joint's motion and puts the part back.
"""

import unittest
import uuid
from unittest import mock

import FreeCAD
import FreeCADGui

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
