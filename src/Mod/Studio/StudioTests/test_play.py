# SPDX-License-Identifier: LGPL-2.1-or-later
"""Play (PLAN 5R.7, engine batch 10; POLISH #157): studio.services.play.

The user's try of engine batch 9: dragging the flywheel round stuttered, and "maybe we should have some sort of sim
mode that does all the calculation and then gives you an animation"; "will the springs be springy?". Play works
the motion out first, frame by frame (FreeCAD's solver, as the joint preview does), then shows it; a library spring
is squashed by the part pressing it.

An eccentric cam (a 20 mm disc, its middle 8 mm off its axle, toward -X) turning on the base; a follower block
sliding along X against it, from x = 12 (the cam's near side) to 28 and back; a grounded stop at x = 56.
"""

import unittest

import FreeCAD

from StudioTests.test_interactions import _Design, turned
from studio.services import assembly, interactions, joints, library, play

V = FreeCAD.Vector


class Play(_Design, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.cam, _ = self.disc(V(0, 0, 0), 20, offset=V(-8, 0, 0))
        self.axle = self.held(self.cam, "Revolute")
        self.follower = self.box(V(40, -5, 0), 20, 10, 5)
        self.slide = self.held(self.follower, "Slider", along=V(1, 0, 0))
        round_face = next(f"Face{n}" for n, f in enumerate(self.cam.Shape.Faces, 1)
                          if f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - 20) < 1e-6)
        interactions.follow(self.follower, f"{self.follower.Tip.Name}.Face1", self.cam,
                            f"{self.cam.Tip.Name}.{round_face}")
        self.assertAlmostEqual(self.follower.Shape.BoundBox.XMin, 12, places=3, msg="against the cam's near side")

    def stop_and_spring(self, length=30):
        """A grounded stop 24 mm past the follower's end, and a spring put on that end: squeezed into the room."""
        stop = self.box(V(56, -5, 0), 10, 10, 5)
        assembly.set_grounded(stop, True)
        (spring,) = library.insert(self.doc, "Compression spring", "4 mm", length=length,
                                   at=[(V(32, 0, 2.5), V(-1, 0, 0), self.follower)])
        self.assertAlmostEqual(spring.Shape.optimalBoundingBox().XMax, 56, places=3, msg="up to the stop")
        return stop, spring

    def test_the_part_picked_turns_and_the_rest_follow(self):
        start = FreeCAD.Placement(self.cam.Placement)
        motion = play.Play(self.cam, turns=1, seconds=1.0, fps=30)
        try:
            self.assertGreaterEqual(len(motion), 30)
            motion.show(len(motion) // 2)
            self.assertAlmostEqual(abs(turned(start, self.cam.Placement)), 180, delta=3, msg="half way round")
            self.assertAlmostEqual(self.follower.Shape.BoundBox.XMin, 28, delta=0.1, msg="pushed out")
            motion.show(len(motion) - 1)
            self.assertAlmostEqual(turned(start, self.cam.Placement), 0, delta=1, msg="all the way round")
            self.assertAlmostEqual(self.follower.Shape.BoundBox.XMin, 12, delta=0.1, msg="back")
        finally:
            motion.close()

    def test_closed_everything_is_back_and_nothing_is_left(self):
        self.doc.UndoMode = 1
        names = sorted(o.Name for o in self.doc.Objects)
        was = {p.Name: FreeCAD.Placement(p.Placement) for p in assembly.parts(self.doc)}
        undo = self.doc.UndoCount
        motion = play.Play(self.cam, turns=1, seconds=1.0, fps=30)
        motion.show(len(motion) // 3)
        motion.close()
        self.assertEqual(sorted(o.Name for o in self.doc.Objects), names)
        for part in assembly.parts(self.doc):
            self.assertTrue(part.Placement.isSame(was[part.Name], 1e-6), part.Label)
        self.assertEqual(self.doc.UndoCount, undo, "no step to undo")

    def test_a_part_held_rigidly_to_the_turning_one_drives_it(self):
        """The engine's flywheel is held to the crankshaft (Rigid), which turns on the bearings."""
        handle = self.box(V(-3, -3, 5), 6, 6, 3)  # on the cam's top
        top = next(f"Face{n}" for n, f in enumerate(self.cam.Shape.Faces, 1)
                   if f.Surface.TypeId == "Part::GeomPlane" and abs(f.BoundBox.ZMin - 5) < 1e-6)
        joints.make(self.doc, "Rigid", (self.cam, [f"{self.cam.Tip.Name}.{top}"]),
                    (handle, [f"{handle.Tip.Name}.Face5"]))
        self.assertIs(play.driver(handle), self.axle)
        self.assertIs(play.driver(self.cam), self.axle)

    def test_a_part_that_turns_on_nothing_is_said(self):
        with self.assertRaisesRegex(ValueError, "turns"):
            play.driver(self.follower)
        with self.assertRaisesRegex(ValueError, "turns"):
            play.Play(self.base)

    def test_a_spring_is_squashed_by_the_part_pressing_it(self):
        _, spring = self.stop_and_spring()
        motion = play.Play(self.cam, turns=0.5, seconds=1.0, fps=30)
        try:
            self.assertAlmostEqual(motion.squashes()[spring.Name], 1.0, places=6, msg="as built")
            seen = []
            for frame in range(0, len(motion), max(1, len(motion) // 6)):
                motion.show(frame)
                room = 56 - self.follower.Shape.BoundBox.XMax
                seen.append((round(motion.squashes()[spring.Name], 3), round(room / 24, 3)))
            motion.show(len(motion) - 1)
            seen.append((round(motion.squashes()[spring.Name], 3), round((56 - 48) / 24, 3)))  # half way round
        finally:
            motion.close()
        for got, expected in seen:
            self.assertAlmostEqual(got, expected, delta=0.01, msg=seen)

    def test_a_spring_let_go_grows_to_its_free_length_and_no_further(self):
        """Put in 24 mm of room, 26 mm long: let go it is 26 again."""
        stop, spring = self.stop_and_spring(length=26)
        motion = play.Play(self.cam, turns=1, seconds=1.0, fps=30)
        try:
            motion.show(len(motion) // 2)  # the follower out, the spring squashed
            self.assertLess(motion.squashes()[spring.Name], 0.5)
        finally:
            motion.close()
        stop.Placement.Base = V(60, -5, 0)  # 4 mm further off than built
        self.doc.recompute()
        motion = play.Play(self.cam, turns=1, seconds=1.0, fps=30)
        try:
            self.assertAlmostEqual(motion.squashes()[spring.Name], 26 / 24, places=3, msg="its free length")
        finally:
            motion.close()

    def test_a_spring_pressed_by_a_copy_is_squashed(self):
        """The engine's exhaust tappet is a copy (Clone, a link): its own stem was what Play took as pressing its
        spring, and Play stopped there (a link has no global placement of its own)."""
        stop, spring = self.stop_and_spring()
        copy = assembly.another(stop)
        copy.Placement = FreeCAD.Placement(stop.Placement)
        stop.Placement.Base = V(56, 40, 0)  # the copy where the stop was
        self.doc.recompute()
        assembly.set_grounded(copy, True)
        motion = play.Play(self.cam, turns=0.5, seconds=1.0, fps=30)
        try:
            self.assertEqual(motion.springs[0].presser, copy)
            motion.show(len(motion) - 1)
            self.assertAlmostEqual(motion.squashes()[spring.Name], (56 - 48) / 24, delta=0.01)
        finally:
            motion.close()

    def test_a_spring_nothing_presses_stays_as_built(self):
        (spring,) = library.insert(self.doc, "Compression spring", "4 mm", length=10,
                                   at=[(V(32, 0, 2.5), V(-1, 0, 0), self.follower)])
        motion = play.Play(self.cam, turns=1, seconds=1.0, fps=30)
        try:
            for frame in (0, len(motion) // 2, len(motion) - 1):
                motion.show(frame)
                self.assertAlmostEqual(motion.squashes()[spring.Name], 1.0, places=6)
        finally:
            motion.close()


if __name__ == "__main__":
    unittest.main()
