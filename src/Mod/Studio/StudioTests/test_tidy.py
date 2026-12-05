# SPDX-License-Identifier: LGPL-2.1-or-later
"""What FreeCAD leaves loose after Ctrl+Z, redo and deleting, tidied (studio.services.tidy; docs/adr/0031).

The user, 2026-12-04, trying 5.11: screws inserted with the wrong hole, Ctrl+Z, then dowel pins at the same points:
"this broke a lot and wouldn't let me redo it with the dowel pins even after I Ctrl+Z'd it. FreeCAD has a habit of
remembering mistakes." Two loose ends:

- FreeCAD's assembly remembers where each part was before its last solve, so a joint being changed can put them
  back (AssemblyObject::undoSolve). A part taken away since then (Ctrl+Z, Delete) stayed remembered, and the next
  joint made crashed on it ("Access violation"): the pins' joints. The assembly now forgets it.
- Ctrl+Z puts things back but leaves them marked to recompute (the mark on their icons), as if out of date:
  `catch_up` recomputes them (the app does it right after each Ctrl+Z and redo).
"""

import unittest
import uuid

import FreeCAD

from studio.services import assembly, holes_for, joints, library, tidy

V = FreeCAD.Vector
DOWN = V(0, 0, -1)


class _Design:
    """A plate (60 x 40 x 10, grounded) with a sketch of three points on its top, as the user's practice design."""

    def setUp(self):
        self.addCleanup(self.close)
        self.doc = FreeCAD.newDocument(f"Tidy_{uuid.uuid4().hex[:8]}")
        self.doc.UndoMode = 1
        self.plate = assembly.new_part(self.doc)
        box = self.plate.newObject("PartDesign::AdditiveBox", "Shape")
        box.Length, box.Width, box.Height = 60, 40, 10
        self.doc.recompute()
        self.spots = [V(x, 20, 10) for x in (10, 30, 50)]

    def close(self):
        if self.doc.Name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(self.doc.Name)

    def step(self, name, work):
        self.doc.openTransaction(name)
        try:
            made = work()
        finally:
            self.doc.commitTransaction()
        return made

    def screws_with_clearance_holes(self):
        made = []
        for at in self.spots:
            screw = library.make(self.doc, "Socket head screw", "M6", length=16)
            holes_for.make(self.plate, screw, at, DOWN, how="clearance")
            made.append(screw)
        return made

    def pins_with_holes(self):
        made = []
        for at in self.spots:
            pin = library.make(self.doc, "Dowel pin", "6 mm", length=8)
            holes_for.make(self.plate, pin, at, DOWN)
            made.append(pin)
        return made

    def joined_to_the_plate(self, part):
        made = assembly.assembly_of(self.doc)
        return [j.JointType for j in assembly.joint_group(made).Group
                if hasattr(j, "JointType") and joints._joins(j) == {part, self.plate}]


class AfterUndo(_Design, unittest.TestCase):
    def test_installed_when_the_app_starts(self):
        self.assertTrue(tidy.installed())

    def test_pins_where_undone_screws_were(self):
        """The user's steps: screws with clearance holes at the sketch's points, Ctrl+Z, then pins there."""
        self.step("Library", self.screws_with_clearance_holes)
        self.doc.undo()
        self.assertEqual(len(assembly.parts(self.doc)), 1, "the screws went")
        pins = self.step("Library", self.pins_with_holes)
        for pin in pins:
            self.assertEqual(self.joined_to_the_plate(pin), ["Revolute"])
            self.assertAlmostEqual(pin.Shape.BoundBox.ZMax, 10, places=4, msg="flush")
        holes = [o for o in self.doc.Objects if o.TypeId == "PartDesign::Hole"]
        self.assertEqual(len(holes), 3)
        self.assertTrue(all(h.isValid() for h in holes))

    def test_a_joint_after_a_redo(self):
        self.step("Library", self.screws_with_clearance_holes)
        self.doc.undo()
        self.doc.redo()
        self.doc.undo()
        pins = self.step("Library", self.pins_with_holes)
        self.assertEqual(self.joined_to_the_plate(pins[0]), ["Revolute"])

    def test_a_joint_after_a_part_is_deleted(self):
        screw = library.make(self.doc, "Socket head screw", "M6", length=16)
        holes_for.make(self.plate, screw, self.spots[0], DOWN, how="clearance")
        for joint in assembly.joint_group(assembly.assembly_of(self.doc)).Group:
            if hasattr(joint, "JointType") and screw in joints._joins(joint):
                self.doc.removeObject(joint.Name)
        for feature in list(screw.Group):
            self.doc.removeObject(feature.Name)
        self.doc.removeObject(screw.Name)
        self.doc.recompute()
        pin = library.make(self.doc, "Dowel pin", "6 mm", length=8)
        holes_for.make(self.plate, pin, V(30, 30, 10), DOWN)
        self.assertEqual(self.joined_to_the_plate(pin), ["Revolute"])


class CatchUp(_Design, unittest.TestCase):
    def test_after_undo_nothing_is_left_to_recompute(self):
        self.step("Library", self.screws_with_clearance_holes)
        self.doc.undo()
        tidy.catch_up(self.doc)
        self.assertEqual([o.Label for o in self.doc.Objects if "Touched" in o.State], [])
        self.assertEqual(self.doc.RedoCount, 1, "and the step can still be redone")
        self.doc.redo()
        tidy.catch_up(self.doc)
        self.assertEqual([o.Label for o in self.doc.Objects if "Touched" in o.State], [])
        self.assertEqual(len(assembly.parts(self.doc)), 4)

    def test_nothing_to_do_when_nothing_is_marked(self):
        self.assertFalse(tidy.catch_up(self.doc), "nothing recomputed")
        self.plate.Tip.Length = 70
        self.assertTrue(tidy.catch_up(self.doc))
        self.assertAlmostEqual(self.plate.Shape.BoundBox.XLength, 70, places=6)


if __name__ == "__main__":
    unittest.main()
