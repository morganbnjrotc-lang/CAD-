# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a draft hinges (studio.services.draft_plane; engine batch 4, 2026-12-12): Draft on a boss's sides with no
neutral plane picked hinged on the global XY plane, 5 in below the boss, and gave an invalid solid. Inventor's Face
Draft hinges where the faces meet the part: the flat face they stand on."""

import unittest

import FreeCAD
import Part

from studio.services import draft_plane

V = FreeCAD.Vector


def faces_where(shape, test):
    return [f"Face{n}" for n, face in enumerate(shape.Faces, 1) if test(face)]


class NeutralFace(unittest.TestCase):
    def setUp(self):
        # a 60 mm block, 20 high, with a 20 mm boss 10 high on it
        self.part = Part.makeBox(60, 60, 20, V(-30, -30, 0)).fuse(Part.makeBox(20, 20, 10, V(-10, -10, 20))).removeSplitter()

    def plane_face(self, z):
        return faces_where(self.part, lambda f: f.Surface.TypeId == "Part::GeomPlane" and abs(f.BoundBox.ZMin - z) < 1e-7
                           and abs(f.BoundBox.ZMax - z) < 1e-7)

    def test_a_bosss_sides_stand_on_the_blocks_top(self):
        sides = faces_where(self.part, lambda f: abs(f.BoundBox.ZMin - 20) < 1e-7 and abs(f.BoundBox.ZMax - 30) < 1e-7)
        self.assertEqual(len(sides), 4)
        self.assertEqual(draft_plane.neutral_face(self.part, sides), self.plane_face(20)[0])

    def test_the_blocks_sides_stand_on_its_bottom(self):
        sides = faces_where(self.part, lambda f: abs(f.BoundBox.ZMin) < 1e-7 and abs(f.BoundBox.ZMax - 20) < 1e-7
                            and f.Surface.TypeId == "Part::GeomPlane")
        self.assertEqual(draft_plane.neutral_face(self.part, sides[:1]), self.plane_face(0)[0])

    def test_nothing_for_no_faces_or_a_round_one(self):
        self.assertIsNone(draft_plane.neutral_face(self.part, []))
        cylinder = Part.makeCylinder(5, 10)
        side = faces_where(cylinder, lambda f: f.Surface.TypeId == "Part::GeomCylinder")
        self.assertIsNotNone(draft_plane.neutral_face(cylinder, side), "a round side stands on its flat ends too")
