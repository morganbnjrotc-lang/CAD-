# SPDX-License-Identifier: LGPL-2.1-or-later
"""One design, many parts in the app (PLAN 5.1, docs/adr/0019; studio.shell.assembly): New Part on the toolbar
for nothing picked and in the Assemble group; in a design with one part it makes an assembly holding both, as
one undo step, the new part the active body; Ground fixes or frees the picked part. Work on This Part makes the
picked part the active one, and a modeling tool started on another part's geometry switches to that part."""

import unittest
import uuid

import FreeCAD
import FreeCADGui

from StudioTests.gui.sketch_input import settle
from studio.services import assembly


class Parts(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("Parts" + uuid.uuid4().hex[:8])
        self.addCleanup(self.close)
        self.first = self.doc.addObject("PartDesign::Body", "Body")
        box = self.first.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 10, 10, 10
        self.doc.recompute()
        FreeCADGui.Selection.clearSelection()
        settle(100)

    def close(self):
        FreeCAD.closeDocument(self.doc.Name)
        settle(50)

    def run_command(self, name):
        self.assertTrue(FreeCADGui.Command.get(name).isActive(), f"{name} isn't active")
        FreeCADGui.runCommand(name, 0)
        settle(300)

    def active_body(self):
        return FreeCADGui.ActiveDocument.ActiveView.getActiveObject("pdbody")

    def test_the_toolbar_offers_new_part_with_nothing_picked(self):
        from studio.shell import window

        window.current().show_tools_for([], None)
        settle(100)
        self.assertIn("New Part", [a.text() for a in window.current().tools.actions()])

    def test_new_part_makes_an_assembly_as_one_undo_step(self):
        self.run_command("Studio_NewPart")
        made = assembly.assembly_of(self.doc)
        self.assertIsNotNone(made)
        first, second = assembly.parts(self.doc)
        self.assertEqual(first, self.first)
        self.assertEqual(second.Label, "Part 2")
        self.assertEqual(self.active_body(), second, "new sketches go into the new part")
        self.assertTrue(assembly.is_grounded(self.first))
        self.assertEqual(self.doc.UndoNames[:1], ["New Part"])
        self.doc.undo()
        self.doc.recompute()
        settle(100)
        self.assertIsNone(assembly.assembly_of(self.doc))
        self.assertEqual(assembly.parts(self.doc), [self.first])
        self.assertIsNone(self.first.getParentGeoFeatureGroup())

    def test_ground_fixes_and_frees_the_picked_part(self):
        self.run_command("Studio_NewPart")
        _, second = assembly.parts(self.doc)
        FreeCADGui.Selection.addSelection(self.doc.Name, second.Name)
        settle(100)
        self.run_command("Studio_Ground")
        self.assertTrue(assembly.is_grounded(second))
        self.assertEqual(self.doc.UndoNames[:1], ["Ground"])
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.doc.Name, second.Name)
        settle(100)
        self.run_command("Studio_Ground")
        self.assertFalse(assembly.is_grounded(second))

    def test_work_on_this_part(self):
        self.run_command("Studio_NewPart")
        FreeCADGui.Selection.addSelection(self.doc.Name, self.first.Name)
        settle(100)
        self.run_command("Studio_ActivatePart")
        self.assertEqual(self.active_body(), self.first)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.doc.Name, self.first.Name)
        settle(100)
        self.assertFalse(FreeCADGui.Command.get("Studio_ActivatePart").isActive(), "it already is")

    def test_a_tool_started_on_another_parts_face_switches_to_that_part(self):
        from studio.shell import app

        self.run_command("Studio_NewPart")
        _, second = assembly.parts(self.doc)
        self.assertEqual(self.active_body(), second)
        service = app.command_service()
        ran = []
        backend = service._backend
        backend.run = lambda *args: ran.append(args)
        self.addCleanup(delattr, backend, "run")
        FreeCADGui.Selection.addSelection(self.doc.Name, self.first.Name, "Face6")
        settle(100)
        service.run("Std_ViewFitSelection")
        self.assertEqual(self.active_body(), second, "not for a view tool")
        service.run("PartDesign_NewSketch")
        self.assertEqual(ran[-1], ("PartDesign_NewSketch",))
        self.assertEqual(self.active_body(), self.first, "the picked face's part")

    def turned_on_a_joint(self):
        """A second part, a pin standing on the box's top, turning there (Revolute); turned a third of a turn."""
        from studio.services import joints

        self.run_command("Studio_NewPart")
        _, pin = assembly.parts(self.doc)
        cylinder = pin.newObject("PartDesign::AdditiveCylinder", "Cylinder")
        cylinder.Radius, cylinder.Height = 2, 5
        pin.Placement = FreeCAD.Placement(FreeCAD.Vector(5, 5, 10), FreeCAD.Rotation())
        self.doc.recompute()
        joints.make(self.doc, "Revolute", (self.first, ["Box.Face6"]), (pin, ["Cylinder.Face2"]))
        built = FreeCAD.Placement(pin.Placement)
        pin.Placement = FreeCAD.Placement(built.Base, FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), 120))
        assembly.assembly_of(self.doc).solve()
        self.assertFalse(pin.Placement.isSame(built, 1e-6), "turned")
        return pin, built

    def test_put_back_turns_a_part_back_as_one_undo_step(self):
        pin, built = self.turned_on_a_joint()
        turned = FreeCAD.Placement(pin.Placement)
        self.run_command("Studio_PutBack")
        self.assertTrue(pin.Placement.isSame(built, 1e-6), f"back where it was joined: {pin.Placement}")
        self.assertEqual(self.doc.UndoNames[:1], ["Put Back"])
        self.doc.undo()
        settle(100)
        self.assertTrue(pin.Placement.isSame(turned, 1e-6), "Ctrl+Z: turned again")

    def test_put_back_waits_for_a_part_moving_on_a_joint(self):
        self.assertFalse(FreeCADGui.Command.get("Studio_PutBack").isActive(), "one part")
        self.run_command("Studio_NewPart")
        self.assertFalse(FreeCADGui.Command.get("Studio_PutBack").isActive(), "no joint")

    def test_clone_of_a_part_of_the_design_is_another_of_it_as_one_undo_step(self):
        """Engine batch 9's exhaust tappet: Construct › Clone with the Tappet picked. FreeCAD's Clone made a body
        outside the assembly on top of the part (nothing seemed to happen) that moved whenever the part did."""
        from studio.viewmodels.tool_groups import MODEL

        self.assertIn("Studio_Clone", [tool.command for tool in dict(MODEL)["Construct"] if tool is not None])
        self.run_command("Studio_NewPart")
        FreeCADGui.Selection.addSelection(self.doc.Name, assembly.assembly_of(self.doc).Name, f"{self.first.Name}.")
        settle(100)
        self.run_command("Studio_Clone")
        copy = next(p for p in assembly.parts(self.doc) if p.TypeId == "App::Link")
        self.assertEqual(copy.getLinkedObject(), self.first)
        from studio.shell import assembly as assembly_shell

        self.assertEqual(assembly_shell.picked_parts(), [copy], "the copy picked, to join it")
        self.assertEqual(self.doc.UndoNames[:1], ["Clone"])
        self.doc.undo()
        settle(100)
        self.assertNotIn(copy.Name, [o.Name for o in self.doc.Objects])

    def test_clone_in_a_single_part_is_freecads(self):
        FreeCADGui.Selection.addSelection(self.doc.Name, self.first.Name)
        settle(100)
        self.run_command("Studio_Clone")
        clones = [o for o in self.doc.Objects if o.TypeId == "PartDesign::FeatureBase"]
        self.assertEqual(len(clones), 1, "FreeCAD's: a new body starting from its shape")
        self.assertIsNone(assembly.assembly_of(self.doc))

    def test_ground_waits_for_a_part_of_an_assembly(self):
        self.assertFalse(FreeCADGui.Command.get("Studio_Ground").isActive(), "nothing picked")
        FreeCADGui.Selection.addSelection(self.doc.Name, self.first.Name)
        settle(100)
        self.assertFalse(FreeCADGui.Command.get("Studio_Ground").isActive(), "no assembly yet")


if __name__ == "__main__":
    unittest.main()
