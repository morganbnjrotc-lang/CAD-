# SPDX-License-Identifier: LGPL-2.1-or-later
"""Grounded parts shown in the model tree: a pin on their icon (PLAN 5.4; studio.shell.grounded).

The user's try (2026-12-01): a design's first part is grounded by itself and nothing said so. The pin follows
Ground both ways, undo, and a design opened again.
"""

import os
import tempfile
import unittest
import uuid

import FreeCAD
import FreeCADGui
import StudioGui

from StudioTests.gui.sketch_input import settle
from studio.services import assembly
from studio.shell import grounded


class GroundedBadge(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument(f"Grounded{uuid.uuid4().hex[:8]}")
        self.addCleanup(self.close)
        self.first, self.second = self.part(), self.part()
        self.doc.recompute()
        FreeCADGui.setActiveDocument(self.doc.Name)
        settle(100)

    def part(self):
        body = assembly.new_part(self.doc)
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length = box.Width = box.Height = 10
        return body

    def close(self):
        if self.doc.Name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(self.doc.Name)
        settle(50)

    def badge(self, part):
        return StudioGui.badge(self.doc.Name, part.Name)

    def ground(self, part, grounded_):
        """As Ground does: one undo step, the design recomputed."""
        self.doc.openTransaction("Ground")
        assembly.set_grounded(part, grounded_)
        self.doc.recompute()
        self.doc.commitTransaction()
        settle(50)

    def test_the_first_part_is_shown_grounded(self):
        self.assertEqual(self.badge(self.first), grounded.PIN)
        self.assertEqual(self.badge(self.second), "", "the second part isn't")

    def test_ground_and_unground_follow(self):
        self.ground(self.second, True)
        self.assertEqual(self.badge(self.second), grounded.PIN)
        self.ground(self.first, False)
        self.assertEqual(self.badge(self.first), "")
        self.assertEqual(self.badge(self.second), grounded.PIN)

    def lock_shown(self, part):
        """Whether FreeCAD's red lock for `part` (its grounded joint's, drawn at the part's middle) shows in the view."""
        (joint,) = [j for j in assembly.joint_group(assembly.assembly_of(self.doc)).Group
                    if getattr(j, "ObjectToGround", None) == part]
        return joint.ViewObject.Visibility

    def space_on(self, part):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.doc.Name, part.Name)
        settle(50)
        FreeCADGui.runCommand("Std_ToggleVisibility", 0)  # Space
        settle(100)
        FreeCADGui.Selection.clearSelection()

    def test_the_lock_in_the_view_goes_with_its_part(self):
        """Engine batch 7 (POLISH #109): the crankcase hidden (Space) to see inside, FreeCAD's red lock for it stayed
        in the view, over the cylinder in front of where it was: the cylinder looked held."""
        self.assertTrue(self.lock_shown(self.first))
        self.space_on(self.first)
        self.assertFalse(self.first.Visibility)
        self.assertFalse(self.lock_shown(self.first), "hidden with its part")
        self.space_on(self.first)
        self.assertTrue(self.first.Visibility)
        self.assertTrue(self.lock_shown(self.first), "shown again with it")

    def test_a_part_grounded_while_hidden_has_no_lock_showing(self):
        self.space_on(self.second)
        self.ground(self.second, True)
        self.assertFalse(self.lock_shown(self.second))
        self.space_on(self.second)
        self.assertTrue(self.lock_shown(self.second))

    def test_undo_follows(self):
        self.ground(self.second, True)
        self.doc.undo()
        settle(50)
        self.assertEqual(self.badge(self.second), "", "undone: not grounded")
        self.doc.redo()
        settle(50)
        self.assertEqual(self.badge(self.second), grounded.PIN, "redone")

    def test_a_design_opened_again(self):
        names = self.first.Name, self.second.Name
        path = os.path.join(tempfile.mkdtemp(), "Grounded.FCStd")
        self.doc.saveAs(path)
        FreeCAD.closeDocument(self.doc.Name)
        settle(50)
        self.doc = FreeCAD.openDocument(path)
        settle(100)
        self.assertEqual(StudioGui.badge(self.doc.Name, names[0]), grounded.PIN)
        self.assertEqual(StudioGui.badge(self.doc.Name, names[1]), "")
