# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sheet metal laid flat (PLAN 6, docs/adr/0044; studio.services.unfold)."""

import math
import unittest

import FreeCAD
import Part

from studio.services import unfold

V = FreeCAD.Vector
T, R, WIDE = 2.0, 3.0, 40.0
K = 0.44
QUARTER = math.pi / 2 * (R + K * T)  # a quarter bend's length laid flat


def bent(*steps, wide=WIDE, t=T, r=R):
    """A strip `wide` along Y, `t` thick, made in the XZ plane: lengths and turns (degrees, up is +) in turn; its
    bottom starts along +X from the origin."""
    solids, at, turn = [], FreeCAD.Placement(), 0
    for n, step in enumerate(steps):
        if n % 2 == 0:
            piece = Part.makeBox(step, wide, t)
            piece.Placement = at.multiply(piece.Placement)
            at = at.multiply(FreeCAD.Placement(V(step, 0, 0), FreeCAD.Rotation()))
        else:
            up = step > 0
            axis = V(0, 0, t + r) if up else V(0, 0, -r)
            section = Part.Face(Part.Wire(Part.makePolygon([V(0, 0, 0), V(0, wide, 0), V(0, wide, t), V(0, 0, t),
                                                            V(0, 0, 0)])))
            piece = section.revolve(axis, V(0, -1 if up else 1, 0), abs(step))
            piece.Placement = at.multiply(piece.Placement)
            spin = FreeCAD.Rotation(V(0, -1, 0), step)
            at = at.multiply(FreeCAD.Placement(axis - spin.multVec(axis), spin))
        solids.append(piece)
    return solids[0].multiFuse(solids[1:]).removeSplitter() if len(solids) > 1 else solids[0]


class Unfolded(unittest.TestCase):
    def size(self, flat):
        box = flat.solid().BoundBox
        return sorted((round(box.XLength, 4), round(box.YLength, 4)), reverse=True), round(box.ZLength, 4)

    def test_a_bracket(self):
        shape = bent(50, 90, 30)
        sheet = unfold.Sheet(shape, k=K)
        self.assertAlmostEqual(sheet.thickness, T, 6)
        (bend,) = sheet.bends
        self.assertAlmostEqual(bend.angle, 90, 4)
        self.assertAlmostEqual(bend.radius, R, 6)
        flat = sheet.flat()
        long = 50 + QUARTER + 30
        self.assertEqual(self.size(flat), ([round(long, 4), WIDE], T))
        self.assertAlmostEqual(flat.face.Area, long * WIDE, 3)
        self.assertEqual(len(flat.face.Edges), 4, "one clean outline")

    def test_from_either_side_it_is_the_same_size(self):
        shape = bent(50, 90, 30)
        for n, face in enumerate(shape.Faces, 1):
            if face.Surface.TypeId == "Part::GeomPlane" and abs(face.Area - 50 * WIDE) < 1e-6:
                flat = unfold.Sheet(shape, f"Face{n}", k=K).flat()
                self.assertAlmostEqual(flat.face.Area, (80 + QUARTER) * WIDE, 3)

    def test_which_way_each_bend_goes(self):
        sheet = unfold.Sheet(bent(50, 90, 20, -90, 30), k=K)
        self.assertEqual(sorted(b.up for b in sheet.bends), [False, True])
        self.assertAlmostEqual(sheet.flat().face.Area, (100 + 2 * QUARTER) * WIDE, 3)

    def test_any_angle_and_a_hem(self):
        for angle in (30, 120, 180):
            sheet = unfold.Sheet(bent(50, angle, 20), k=K)
            self.assertAlmostEqual(sheet.bends[0].angle, angle, 4)
            self.assertAlmostEqual(sheet.flat().face.Area, (70 + math.radians(angle) * (R + K * T)) * WIDE, 3)

    def test_bend_lines_are_down_the_middle_of_each_bend(self):
        flat = unfold.Sheet(bent(50, 90, 30), k=K).flat()
        (line,) = flat.bends
        self.assertAlmostEqual((line.end - line.start).Length, WIDE, 4)
        box = flat.face.BoundBox
        across = (line.end - line.start).cross(V(0, 0, 1)).normalize()
        corners = [V(box.XMin, box.YMin, 0), V(box.XMax, box.YMax, 0)]
        ends = sorted(abs((c - line.start).dot(across)) for c in corners)
        self.assertAlmostEqual(ends[0], 30 + QUARTER / 2, 4)
        self.assertAlmostEqual(ends[1], 50 + QUARTER / 2, 4)

    def test_a_hole_in_the_wall_stays_round(self):
        shape = bent(50, 90, 30)
        wall = shape.BoundBox.XMax
        shape = shape.cut(Part.makeCylinder(4, 20, V(wall - 10, 15, 20), V(1, 0, 0)))
        flat = unfold.Sheet(shape, k=K).flat()
        self.assertAlmostEqual(flat.face.Area, (80 + QUARTER) * WIDE - math.pi * 16, 3)
        rounds = [e for e in flat.face.Edges if e.Curve.TypeId == "Part::GeomCircle"]
        self.assertTrue(rounds and all(abs(e.Curve.Radius - 4) < 1e-6 for e in rounds))

    def test_a_hole_across_the_bend(self):
        middle = V(50, 20, T + R)  # drilled square through the bend, from the inside out
        shape = bent(50, 90, 30).cut(Part.makeCylinder(2, 20, middle, V(1, 0, -1)))
        for n, face in enumerate(shape.Faces, 1):
            if face.Surface.TypeId != "Part::GeomPlane" or abs(face.Area - 50 * WIDE) > 1e-6:
                continue
            sheet = unfold.Sheet(shape, f"Face{n}", k=K)
            flat = sheet.flat()
            self.assertEqual(len(flat.face.Wires), 2)
            r = R if sheet.bends[0].up else R + T  # the side of the sheet laid flat: the hole's width on it, in angle
            steps = [2 * (i + 0.5) / 4000 for i in range(4000)]
            hole = sum(4 * (R + K * T) * math.asin(math.sqrt(4 - y * y) / r) * 2 / 4000 for y in steps)
            self.assertAlmostEqual((80 + QUARTER) * WIDE - flat.face.Area, hole, 2)

    def test_a_box_with_a_wall_on_each_side(self):
        """Four walls off one plate: a cross laid flat."""
        plate = Part.makeBox(60, 40, T)
        walls = []
        for at, turn, wide in ((V(60, 0, 0), 0, 40), (V(60, 40, 0), 90, 60), (V(0, 40, 0), 180, 40),
                               (V(0, 0, 0), 270, 60)):
            wall = bent(1, 90, 15, wide=wide)
            wall.Placement = FreeCAD.Placement(at, FreeCAD.Rotation(V(0, 0, 1), turn)).multiply(
                FreeCAD.Placement(V(-1, 0, 0), FreeCAD.Rotation()))
            walls.append(wall)
        shape = plate.multiFuse(walls).removeSplitter()
        sheet = unfold.Sheet(shape, k=K)
        self.assertEqual(len(sheet.bends), 4)
        flat = sheet.flat()
        self.assertAlmostEqual(flat.face.Area, 60 * 40 + 200 * (QUARTER + 15), 3)
        self.assertEqual(self.size(flat)[0], [round(60 + 2 * (QUARTER + 15), 4), round(40 + 2 * (QUARTER + 15), 4)])
        self.assertFalse(flat.overlaps)

    def test_where_it_stands_makes_no_difference(self):
        shape = bent(50, 90, 30)
        shape.Placement = FreeCAD.Placement(V(100, -20, 7), FreeCAD.Rotation(V(1, 2, 3), 77))
        flat = unfold.Sheet(shape, k=K).flat()
        self.assertEqual(self.size(flat), ([round(80 + QUARTER, 4), WIDE], T))
        self.assertAlmostEqual(flat.face.BoundBox.ZLength, 0, 6)

    def test_what_isnt_sheet_metal_says_so(self):
        with self.assertRaisesRegex(ValueError, "too thick"):
            unfold.Sheet(Part.makeBox(20, 20, 20))
        with self.assertRaisesRegex(ValueError, "one thickness"):
            unfold.Sheet(Part.makeBox(80, 80, 2).fuse(Part.makeBox(20, 20, 30)).removeSplitter())
        with self.assertRaisesRegex(ValueError, "flat face"):
            unfold.Sheet(Part.makeSphere(10))


class Unfolding(unittest.TestCase):
    """Partway, for the animation: the pieces swing, nothing stretches."""

    def points(self, sheet, part):
        return sheet.skin(part)[0]

    def test_it_starts_folded_and_ends_flat(self):
        shape = bent(50, 90, 30)
        sheet = unfold.Sheet(shape, k=K)
        folded, there = Part.makeCompound(shape.Faces), [Part.Vertex(p) for p in self.points(sheet, 0.0)]
        self.assertLess(max(folded.distToShape(p)[0] for p in there), 0.05)
        flat = self.points(sheet, 1.0)
        normal = sheet.base_normal
        heights = {round((p - flat[0]).dot(normal), 4) + 0.0 for p in flat}
        self.assertEqual(len(heights), 2, "a top and a bottom")
        self.assertAlmostEqual(max(heights) - min(heights), T, 3)

    def test_halfway_the_wall_is_at_half_the_angle(self):
        sheet = unfold.Sheet(bent(50, 90, 30), k=K)
        wall = next(i for i, piece in enumerate(sheet.pieces) if abs(piece.face.Area - 30 * WIDE) < 1e-3)
        was = sheet.pieces[wall].face.normalAt(0, 0)
        now = sheet.placement(wall, 0.5).Rotation.multVec(was)
        self.assertAlmostEqual(math.degrees(now.getAngle(sheet.base_normal)), 45, 3)

    def test_the_triangles_are_the_same_all_the_way(self):
        sheet = unfold.Sheet(bent(50, 90, 20, -60, 30), k=K)
        points, triangles = sheet.skin(0.3)
        self.assertEqual(sheet.skin(0.9)[1], triangles)
        self.assertEqual(len(sheet.skin(0.9)[0]), len(points))
        self.assertLess(max(max(t) for t in triangles), len(points))

    def test_the_bend_lines_ride_along(self):
        """Drawn on the sheet while it folds: down each bend's middle, on both sides of the metal."""
        shape = bent(50, 90, 20, -60, 30)
        sheet = unfold.Sheet(shape, k=K)
        folded = Part.makeCompound(shape.Faces)
        lines = sheet.bend_lines(0.0)
        self.assertEqual(sorted(line.up for line in lines), [False, False, True, True])
        for line in lines:
            self.assertAlmostEqual((line.end - line.start).Length, WIDE, 4)
            self.assertLess(folded.distToShape(Part.Vertex((line.start + line.end) / 2))[0], 1e-6)
        points = sheet.skin(1.0)[0]
        heights = [(p - points[0]).dot(sheet.base_normal) for p in points]
        for line in sheet.bend_lines(1.0):
            at = (line.start - points[0]).dot(sheet.base_normal)
            self.assertLess(min(abs(at - max(heights)), abs(at - min(heights))), 1e-6)

    def test_the_outline_leaves_out_where_bends_begin(self):
        sheet = unfold.Sheet(bent(50, 90, 30), k=K)
        points = sheet.skin(1.0)[0]
        long = sum((points[a] - points[b]).Length for a, b in sheet.outline())
        self.assertAlmostEqual(long, 2 * 2 * (80 + QUARTER + WIDE), 3)

    def test_up_is_up(self):
        """Walked from the side that is seen: of two alike, the one on top."""
        self.assertGreater(unfold.Sheet(bent(50, 90, 30)).base_normal.z, 0.9)
        self.assertTrue(unfold.Sheet(bent(50, 90, 30)).bends[0].up)
        self.assertFalse(unfold.Sheet(bent(50, -90, 30)).bends[0].up)
        over = bent(50, 90, 30)
        over.rotate(V(), V(1, 0, 0), 180)
        self.assertGreater(unfold.Sheet(over).base_normal.z, 0.9)
        self.assertFalse(unfold.Sheet(over).bends[0].up)
