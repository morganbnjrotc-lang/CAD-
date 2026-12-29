# SPDX-License-Identifier: LGPL-2.1-or-later
"""Align: a part, or a whole imported assembly, brought to another by clicking a spot on each (studio.services.align,
POLISH #197, ADR 0043).

The user, 2026-12-28: "I need a good way to align multiple assemblies I have imported in as a reference." There was
only typing numbers in Move, or joints, which reshape the design's assembly and can't hold a plain import.
"""

import unittest
import uuid

import FreeCAD
import Part

from studio.services import align, assembly

V = FreeCAD.Vector
Turn = FreeCAD.Rotation


class _Imports(unittest.TestCase):
    """As a STEP file's assembly comes in: "Motor", a part holding a part ("Case") holding a plain shape, a
    40 x 30 x 20 block with a 6 mm hole through it at (10, 10), stood somewhere, turned; and a "Frame", likewise, a
    100 x 80 x 5 plate with a 6 mm hole at (70, 50)."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("Align" + uuid.uuid4().hex[:8])
        self.addCleanup(FreeCAD.closeDocument, self.doc.Name)
        self.motor, self.case, self.block = self.imported("Motor", 40, 30, 20, V(10, 10, 0))
        self.frame, self.rail, self.plate = self.imported("Frame", 100, 80, 5, V(70, 50, 0))
        self.motor.Placement = FreeCAD.Placement(V(300, 40, 70), Turn(V(0, 0, 1), 30))
        self.case.Placement = FreeCAD.Placement(V(5, 6, 7), Turn(V(1, 0, 0), 90))
        self.frame.Placement = FreeCAD.Placement(V(-50, 0, 10), Turn())
        self.doc.recompute()

    def imported(self, name, x, y, z, hole, into=None):
        top = self.doc.addObject("App::Part", name)
        inner = top.newObject("App::Part", name + "Inner")
        solid = inner.newObject("Part::Feature", name + "Solid")
        solid.Shape = Part.makeBox(x, y, z).cut(Part.makeCylinder(3, z, hole))
        return top, inner, solid

    def path(self, *objs):
        return "".join(o.Name + "." for o in objs)

    def face(self, top, inner, solid, normal):
        """The sub-element name of the flat face of `solid` facing `normal` in its own frame."""
        for n, face in enumerate(solid.Shape.Faces, 1):
            if face.Surface.TypeId == "Part::GeomPlane" and face.normalAt(0, 0).dot(normal) > 0.999:
                return top, self.path(inner, solid) + f"Face{n}"
        raise AssertionError("no such face")

    def edge(self, top, inner, solid, test):
        for n, edge in enumerate(solid.Shape.Edges, 1):
            if test(edge):
                return top, self.path(inner, solid) + f"Edge{n}"
        raise AssertionError("no such edge")

    def ring(self, top, inner, solid, z):
        return self.edge(top, inner, solid, lambda e: e.Curve.TypeId == "Part::GeomCircle"
                         and abs(e.Curve.Center.z - z) < 1e-6)

    def motor_face(self, normal):
        return self.face(self.motor, self.case, self.block, normal)

    def frame_face(self, normal):
        return self.face(self.frame, self.rail, self.plate, normal)

    def close(self, a, b, what=""):
        self.assertLess((a - b).Length, 1e-6, f"{what} {a} is not {b}")

    def now(self, pick):
        spot = align.spot(*pick)
        return spot.point, spot.direction


class Spots(_Imports):
    """What a click means."""

    def test_a_flat_face_is_its_middle_facing_out(self):
        spot = align.spot(*self.frame_face(V(0, 0, 1)))
        self.close(spot.point, V(0, 40, 15))
        self.close(spot.direction, V(0, 0, 1))
        self.assertTrue(spot.faces_out)
        self.close(align.spot(*self.frame_face(V(0, 0, -1))).direction, V(0, 0, -1))

    def test_a_click_near_a_hole_in_a_face_is_the_hole(self):
        self.close(align.spot(*self.frame_face(V(0, 0, 1)), V(22, 46, 15)).point, V(20, 50, 15))

    def test_a_holes_rim_is_its_middle_facing_out_of_the_face_it_is_in(self):
        for z, out in ((5, 1), (0, -1)):
            spot = align.spot(*self.ring(self.frame, self.rail, self.plate, z))
            self.close(spot.point, V(20, 50, 10 + z))
            self.close(spot.direction, V(0, 0, out))
            self.assertTrue(spot.faces_out)

    def test_inside_a_hole_is_the_nearer_rim(self):
        n = next(n for n, f in enumerate(self.plate.Shape.Faces, 1) if f.Surface.TypeId == "Part::GeomCylinder")
        sub = self.path(self.rail, self.plate) + f"Face{n}"
        self.close(align.spot(self.frame, sub, V(23, 50, 14)).point, V(20, 50, 15))
        self.close(align.spot(self.frame, sub, V(23, 50, 11)).point, V(20, 50, 10))

    def test_a_corner_is_a_point_with_no_direction(self):
        n = next(n for n, v in enumerate(self.plate.Shape.Vertexes, 1) if (v.Point - V(0, 0, 5)).Length < 1e-6)
        spot = align.spot(self.frame, self.path(self.rail, self.plate) + f"Vertex{n}")
        self.close(spot.point, V(-50, 0, 15))
        self.assertIsNone(spot.direction)

    def test_a_straight_edge_is_its_nearest_end_or_middle(self):
        pick = self.edge(self.frame, self.rail, self.plate, lambda e: e.Curve.TypeId == "Part::GeomLine"
                         and abs(e.Length - 100) < 1e-6 and e.BoundBox.YMin < 1 and e.BoundBox.ZMin > 1)
        self.close(align.spot(*pick, V(-45, 0, 15)).point, V(-50, 0, 15))
        self.close(align.spot(*pick, V(4, 0, 15)).point, V(0, 0, 15))
        spot = align.spot(*pick)
        self.assertAlmostEqual(abs(spot.direction.x), 1)
        self.assertFalse(spot.faces_out)

    def test_a_pick_of_nothing_in_particular_says_what_to_pick(self):
        with self.assertRaisesRegex(ValueError, "face, an edge, a hole or a corner"):
            align.spot(self.frame, "")


class Aligned(_Imports):
    def test_the_whole_import_comes_faces_against_each_other(self):
        inside = FreeCAD.Placement(self.case.Placement)
        stays = FreeCAD.Placement(self.frame.Placement)
        put = align.Align(align.spot(*self.motor_face(V(0, 0, -1))), align.spot(*self.frame_face(V(0, 0, 1))))
        self.assertEqual(put.moving, self.motor)
        put.apply()
        point, out = self.now(self.motor_face(V(0, 0, -1)))
        self.close(point, V(0, 40, 15))
        self.close(out, V(0, 0, -1))
        self.assertTrue(self.case.Placement.isSame(inside, 1e-9), "the import came apart")
        self.assertTrue(self.frame.Placement.isSame(stays, 1e-9))

    def test_a_hole_onto_a_hole(self):
        put = align.Align(align.spot(*self.ring(self.motor, self.case, self.block, 0)),
                          align.spot(*self.ring(self.frame, self.rail, self.plate, 5)))
        put.apply()
        self.close(self.now(self.ring(self.motor, self.case, self.block, 0))[0], V(20, 50, 15))
        self.close(self.now(self.ring(self.motor, self.case, self.block, 20))[0], V(20, 50, 35))

    def test_flip_turns_it_round_where_it_is(self):
        put = align.Align(align.spot(*self.motor_face(V(0, 0, -1))), align.spot(*self.frame_face(V(0, 0, 1))))
        put.flip = True
        put.apply()
        point, out = self.now(self.motor_face(V(0, 0, -1)))
        self.close(point, V(0, 40, 15))
        self.close(out, V(0, 0, 1))

    def test_the_gap_and_the_turn(self):
        put = align.Align(align.spot(*self.motor_face(V(0, 0, -1))), align.spot(*self.frame_face(V(0, 0, 1))))
        put.apply()
        before = self.now(self.motor_face(V(1, 0, 0)))[1]
        put.gap, put.turn = 25.4, 90
        put.apply()
        self.close(self.now(self.motor_face(V(0, 0, -1)))[0], V(0, 40, 15 + 25.4))
        self.close(self.now(self.motor_face(V(1, 0, 0)))[1], Turn(V(0, 0, 1), 90).multVec(before))
        put.gap, put.turn = 0, 0
        put.apply()
        self.close(self.now(self.motor_face(V(1, 0, 0)))[1], before)

    def test_it_turns_no_more_than_it_has_to(self):
        """An import already the right way up keeps the way it points."""
        self.case.Placement = FreeCAD.Placement()
        self.motor.Placement = FreeCAD.Placement(V(300, 40, 70), Turn())
        align.Align(align.spot(*self.motor_face(V(0, 0, -1))), align.spot(*self.frame_face(V(0, 0, 1)))).apply()
        self.assertTrue(self.motor.Placement.Rotation.isSame(Turn(), 1e-9))
        # side to same side: right round, still the right way up
        align.Align(align.spot(*self.motor_face(V(1, 0, 0))), align.spot(*self.frame_face(V(1, 0, 0)))).apply()
        self.close(self.now(self.motor_face(V(0, 0, 1)))[1], V(0, 0, 1))
        self.close(self.now(self.motor_face(V(1, 0, 0)))[1], V(-1, 0, 0))

    def test_a_corner_only_slides_it(self):
        was = self.motor.Placement.Rotation
        n = next(n for n, v in enumerate(self.block.Shape.Vertexes, 1) if v.Point.Length < 1e-6)
        corner = (self.motor, self.path(self.case, self.block) + f"Vertex{n}")
        align.Align(align.spot(*corner), align.spot(*self.frame_face(V(0, 0, 1)))).apply()
        self.close(self.now(corner)[0], V(0, 40, 15))
        self.assertTrue(self.motor.Placement.Rotation.isSame(was, 1e-9))

    def test_a_second_pair_of_spots_settles_the_turn(self):
        """Holes on one bolt line: the first pair meet, the second come as near as they can."""
        put = align.Align(align.spot(*self.ring(self.motor, self.case, self.block, 0)),
                          align.spot(*self.ring(self.frame, self.rail, self.plate, 5)))
        put.apply()
        n = next(n for n, v in enumerate(self.block.Shape.Vertexes, 1) if (v.Point - V(40, 30, 0)).Length < 1e-6)
        corner = (self.motor, self.path(self.case, self.block) + f"Vertex{n}")
        m = next(m for m, v in enumerate(self.plate.Shape.Vertexes, 1) if (v.Point - V(0, 0, 5)).Length < 1e-6)
        target = (self.frame, self.path(self.rail, self.plate) + f"Vertex{m}")
        put.line_up(align.spot(*target), align.spot(*corner))  # either first
        put.apply()
        hole = V(20, 50, 15)
        self.close(self.now(self.ring(self.motor, self.case, self.block, 0))[0], hole)
        self.close((self.now(corner)[0] - hole).normalize(), (V(-50, 0, 15) - hole).normalize())

    def test_two_sides_as_the_second_pair_come_flush(self):
        put = align.Align(align.spot(*self.motor_face(V(0, 0, -1))), align.spot(*self.frame_face(V(0, 0, 1))))
        put.apply()
        put.line_up(align.spot(*self.motor_face(V(0, -1, 0))), align.spot(*self.frame_face(V(0, -1, 0))))
        put.apply()
        self.close(self.now(self.motor_face(V(0, -1, 0)))[1], V(0, -1, 0))

    def test_put_back(self):
        was = FreeCAD.Placement(self.motor.Placement)
        put = align.Align(align.spot(*self.motor_face(V(0, 0, -1))), align.spot(*self.frame_face(V(0, 0, 1))))
        put.apply()
        put.put_back()
        self.assertTrue(self.motor.Placement.isSame(was, 1e-12))

    def test_a_part_linked_from_its_file_or_twice(self):
        link = self.doc.addObject("App::Link", "Second")
        link.LinkedObject = self.motor
        link.Placement = FreeCAD.Placement(V(-300, 0, 0), Turn(V(1, 1, 0), 40))
        self.doc.recompute()
        first = FreeCAD.Placement(self.motor.Placement)
        pick = (link, self.motor_face(V(0, 0, -1))[1])
        put = align.Align(align.spot(*pick), align.spot(*self.frame_face(V(0, 0, 1))))
        self.assertEqual(put.moving, link)
        put.apply()
        self.close(self.now(pick)[0], V(0, 40, 15))
        self.close(self.now(pick)[1], V(0, 0, -1))
        self.assertTrue(self.motor.Placement.isSame(first, 1e-12))


class WhatMoves(_Imports):
    def test_two_imports_in_one_container(self):
        """Both put in one part, itself turned: the one clicked first moves, in there."""
        both = self.doc.addObject("App::Part", "References")
        both.addObjects([self.motor, self.frame])
        both.Placement = FreeCAD.Placement(V(7, 8, 9), Turn(V(1, 2, 3), 50))
        self.doc.recompute()
        def inside(pick):
            return both, pick[0].Name + "." + pick[1]
        mine, theirs = inside(self.motor_face(V(0, 0, -1))), inside(self.frame_face(V(0, 0, 1)))
        put = align.Align(align.spot(*mine), align.spot(*theirs))
        self.assertEqual(put.moving, self.motor)
        put.apply()
        self.close(self.now(mine)[0], self.now(theirs)[0])
        self.close(self.now(mine)[1], self.now(theirs)[1] * -1)

    def test_in_a_folder_of_the_tree(self):
        folder = self.doc.addObject("App::DocumentObjectGroup", "Folder")
        folder.addObjects([self.motor, self.frame])
        put = align.Align(align.spot(*self.motor_face(V(0, 0, -1))), align.spot(*self.frame_face(V(0, 0, 1))))
        self.assertEqual(put.moving, self.motor)

    def test_two_spots_on_one_shape(self):
        with self.assertRaisesRegex(ValueError, "Both spots are on MotorSolid"):
            align.Align(align.spot(*self.motor_face(V(0, 0, -1))), align.spot(*self.motor_face(V(0, 0, 1))))

    def test_two_spots_in_one_body(self):
        body = self.doc.addObject("PartDesign::Body", "Body")
        for name, at in (("One", 0), ("Two", 5)):
            made = body.newObject("PartDesign::AdditiveBox", name)
            made.Placement.Base = V(at, 0, 0)
        self.doc.recompute()
        with self.assertRaisesRegex(ValueError, "Both spots are on Body"):
            align.Align(align.spot(body, "One.Face1"), align.spot(body, "Two.Face2"))


class InTheAssembly(unittest.TestCase):
    """The design's own parts: Align moves a loose one; one held stays, and the other comes to it."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("AlignParts" + uuid.uuid4().hex[:8])
        self.addCleanup(FreeCAD.closeDocument, self.doc.Name)
        self.parts = []
        for at in (0, 50, 100):
            part = assembly.new_part(self.doc)
            box = part.newObject("PartDesign::AdditiveBox", "Box")
            box.Length = box.Width = box.Height = 10
            part.Placement.Base = V(at, 0, 0) if at else V()
            self.parts.append(part)
        self.doc.recompute()
        self.made = assembly.assembly_of(self.doc)

    def spot(self, part, face="Face6"):
        return align.spot(self.made, f"{part.Name}.{part.Tip.Name}.{face}")

    def test_a_held_part_stays_and_the_other_comes(self):
        first, second, _ = self.parts
        self.assertTrue(assembly.is_grounded(first))
        put = align.Align(self.spot(first), self.spot(second))
        self.assertEqual((put.moving, put.staying), (second, first))
        put.apply()
        self.assertLess((self.spot(first).point - self.spot(second).point).Length, 1e-6)

    def test_both_held_says_so(self):
        first, second, _ = self.parts
        assembly.set_grounded(second, True)
        with self.assertRaisesRegex(ValueError, "are both held"):
            align.Align(self.spot(first), self.spot(second))

    def test_a_joined_part_is_held(self):
        from studio.services import joints

        first, second, third = self.parts
        joints.make(self.doc, "Rigid", (second, [f"{second.Tip.Name}.Face6"]),
                    (third, [f"{third.Tip.Name}.Face5"]))
        self.doc.recompute()
        with self.assertRaisesRegex(ValueError, "are both held"):
            align.Align(self.spot(first), self.spot(second))
