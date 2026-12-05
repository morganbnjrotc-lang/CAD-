# SPDX-License-Identifier: LGPL-2.1-or-later
"""How a part moves when dragged, in words for the pointer (studio.services.motion; PLAN 5R, polish #15).

The user, 2026-12-04: "it needs to be way more obvious how to move the object". Over a part, the pointer says what
a drag does: "Drag to turn" (on a revolute joint), "Drag to slide" (a slider), "Drag to move" (no joint), "Fixed
in place" (grounded, or held rigidly to what is). A part held rigidly to another moves as that one does.
"""

import unittest

import FreeCAD

from StudioTests.test_interactions import _Design
from studio.services import assembly, joints, motion

V = FreeCAD.Vector


class HowItMoves(_Design, unittest.TestCase):
    def on_top(self, part):
        return (part, [f"{part.Tip.Name}.Face5"])

    def test_grounded(self):
        self.box(V(40, 40, 0), 10, 10, 10)  # a design of parts: its first part grounded
        self.assertTrue(assembly.is_grounded(self.base))
        self.assertEqual(motion.how(self.base), "fixed")
        self.assertEqual(motion.cue(self.base), "Fixed in place")

    def test_on_a_revolute_joint(self):
        disc, _ = self.disc(V(0, 0, 0), 10)
        self.held(disc, "Revolute")
        self.assertEqual(motion.how(disc), "turn")
        self.assertEqual(motion.cue(disc), "Drag to turn")

    def test_on_a_slider(self):
        block = self.box(V(40, -5, 0), 20, 10, 5)
        self.held(block, "Slider", along=V(1, 0, 0))
        self.assertEqual(motion.how(block), "slide")
        self.assertEqual(motion.cue(block), "Drag to slide")

    def test_loose(self):
        loose = self.box(V(40, 40, 0), 10, 10, 10)
        self.assertEqual(motion.how(loose), "move")
        self.assertEqual(motion.cue(loose), "Drag to move")

    def test_held_rigidly_to_the_ground(self):
        block = self.box(V(40, 40, 0), 10, 10, 10)
        joints.make(self.doc, "Rigid", (self.base, [f"{self.base.Tip.Name}.Face6"]), self.on_top(block))
        self.assertEqual(motion.how(block), "fixed")

    def test_held_rigidly_to_a_turning_part(self):
        disc, _ = self.disc(V(0, 0, 0), 10)
        self.held(disc, "Revolute")
        handle = self.box(V(-2, -2, 5), 4, 4, 10)
        joints.make(self.doc, "Rigid", (disc, [f"{disc.Tip.Name}.Face3"]), self.on_top(handle))
        self.assertEqual(motion.how(handle), "turn", "it turns with the disc")

    def test_on_a_cylindrical_joint(self):
        block = self.box(V(40, 40, 0), 10, 10, 10)
        joints.make(self.doc, "Cylindrical", (self.base, [f"{self.base.Tip.Name}.Face6"]), self.on_top(block))
        self.assertEqual(motion.how(block), "turn or slide")
        self.assertEqual(motion.cue(block), "Drag to turn or slide")

    def test_meshed_gears_still_turn(self):
        small, _ = self.disc(V(0, 0, 0), 10)
        big, _ = self.disc(V(30, 0, 0), 20)
        self.held(small, "Revolute")
        self.held(big, "Revolute")
        from studio.services import interactions

        interactions.mesh_gears(small, 20, big, 40, 1.0)
        self.assertEqual(motion.how(big), "turn", "the gear joint couples them; each still turns on its axle")

    def test_an_arm_on_an_arm_moves_freely(self):
        disc, _ = self.disc(V(0, 0, 0), 10)
        self.held(disc, "Revolute")
        arm = self.box(V(20, -2, 5), 20, 4, 4)
        joints.make(self.doc, "Revolute", (disc, [f"{disc.Tip.Name}.Face3"]), self.on_top(arm))
        self.assertEqual(motion.how(arm), "move", "two joints between it and the ground")


if __name__ == "__main__":
    unittest.main()
