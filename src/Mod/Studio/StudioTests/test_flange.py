# SPDX-License-Identifier: LGPL-2.1-or-later
"""A wall folded up from a sheet's edge (PLAN 6, docs/adr/0044; studio.services.flange)."""

import math
import os
import tempfile
import unittest
import uuid

import FreeCAD
import Part

from studio.services import flange, unfold

V = FreeCAD.Vector
T, R = 2.0, 2.0


class _Plate(unittest.TestCase):
    """A part with a 60 x 40 x 2 plate, its corner at the origin."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("Flange" + uuid.uuid4().hex[:8])
        self.addCleanup(lambda: FreeCAD.closeDocument(self.doc.Name))
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        self.plate = self.body.newObject("PartDesign::AdditiveBox", "Plate")
        self.plate.Length, self.plate.Width, self.plate.Height = 60, 40, T
        self.doc.recompute()

    def edge(self, middle, feature=None):
        """The edge with its middle at `middle`."""
        shape = (feature or self.body.Tip).Shape
        for n, edge in enumerate(shape.Edges, 1):
            if (edge.valueAt(sum(edge.ParameterRange) / 2) - V(*middle)).Length < 1e-4:
                return f"Edge{n}"
        raise AssertionError(f"no edge at {middle}")

    def make(self, *middles, **settings):
        settings.setdefault("length", 20)
        settings.setdefault("radius", R)
        feature = self.body.Tip
        made = flange.make(self.body, feature, [self.edge(m) for m in middles], **settings)
        self.doc.recompute()
        self.assertTrue(made.isValid(), made.getStatusString())
        self.assertTrue(made.Shape.isValid())
        self.assertEqual(len(made.Shape.Solids), 1)
        return made

    def box(self, shape):
        box = shape.BoundBox
        return tuple(round(v, 4) + 0.0 for v in (box.XMin, box.XMax, box.YMin, box.YMax, box.ZMin, box.ZMax))


class Folded(_Plate):
    RIGHT = (60, 20, T)
    RIGHT_BELOW = (60, 20, 0)

    def test_up_from_the_edge_picked(self):
        """Its length is what a rule reads, from the sheet's underside to the wall's end."""
        made = self.make(self.RIGHT)
        self.assertEqual(self.box(made.Shape), (0, 60 + R + T, 0, 40, 0, 20))
        wall = 20 - R - T
        bend = math.pi / 4 * ((R + T) ** 2 - R ** 2) * 40
        self.assertAlmostEqual(made.Shape.Volume, 60 * 40 * T + bend + wall * T * 40, 4)

    def test_the_edge_underneath_folds_it_down(self):
        self.assertEqual(self.box(self.make(self.RIGHT_BELOW).Shape), (0, 60 + R + T, 0, 40, T - 20, T))

    def test_an_angle(self):
        made = self.make(self.RIGHT, angle=45)
        normal = V(-math.sin(math.radians(45)), 0, math.cos(math.radians(45)))
        self.assertTrue(any(f.Surface.TypeId == "Part::GeomPlane" and f.normalAt(0, 0).dot(normal) > 1 - 1e-9
                            for f in made.Shape.Faces))
        sheet = unfold.Sheet(made.Shape)
        self.assertAlmostEqual(sheet.bends[0].angle, 45, 4)

    def test_it_lays_flat_again(self):
        """PLAN 6: the flat pattern's area is the plate's, the wall's and the bend's allowance."""
        made = self.make(self.RIGHT, (0, 20, T), (30, 0, T), (30, 40, T))
        flat = unfold.Sheet(made.Shape, k=0.44).flat()
        out = math.pi / 2 * (R + 0.44 * T) + 20 - R - T
        self.assertAlmostEqual(flat.face.Area, 60 * 40 + 200 * out, 3)
        self.assertEqual(len(flat.bends), 4)
        self.assertFalse(flat.overlaps)

    def test_part_of_the_edge_with_a_notch_at_each_end(self):
        """Cut free beside the bend, or the metal tears there."""
        made = self.make(self.RIGHT, start=5, end=10)
        self.assertEqual(self.box(made.Shape)[1], 60 + R + T)
        plain = self.make_plain_volume(25)
        notch = T * (R + T) * T
        self.assertAlmostEqual(made.Shape.Volume, plain - 2 * notch, 4)
        sheet = unfold.Sheet(made.Shape)
        self.assertEqual(len(sheet.flat().face.Wires), 1)

    def make_plain_volume(self, wide):
        return 60 * 40 * T + (math.pi / 4 * ((R + T) ** 2 - R ** 2) + (20 - R - T) * T) * wide

    def test_no_notch_or_a_round_one(self):
        whole = self.make(self.RIGHT, start=5, end=10, relief="None")
        self.assertAlmostEqual(whole.Shape.Volume, self.make_plain_volume(25), 4)
        whole.Relief = "Round"
        self.doc.recompute()
        deep = R + T - T / 2  # straight sides, then a half circle as wide as the notch
        notch = (T * deep + math.pi * (T / 2) ** 2 / 2) * T
        self.assertAlmostEqual(whole.Shape.Volume, self.make_plain_volume(25) - 2 * notch, 4)

    def test_a_notch_only_where_the_wall_stops_short(self):
        made = self.make(self.RIGHT, start=5)
        self.assertAlmostEqual(made.Shape.Volume, self.make_plain_volume(35) - T * (R + T) * T, 4)

    def test_a_wall_on_a_wall(self):
        first = self.make(self.RIGHT)
        end = next(e for e in first.Shape.Edges if e.Curve.TypeId == "Part::GeomLine" and abs(e.Length - 40) < 1e-6
                   and abs(e.valueAt(e.FirstParameter).z - 20) < 1e-6
                   and abs(e.valueAt(e.FirstParameter).x - (60 + R)) < 1e-6)
        made = self.make(tuple(end.valueAt(sum(end.ParameterRange) / 2)), length=10)
        self.assertEqual(len(unfold.Sheet(made.Shape).bends), 2)
        self.assertLess(self.box(made.Shape)[1], 60 + R + T + 1e-3, "folded inward")

    def test_it_follows_the_plate(self):
        made = self.make(self.RIGHT)
        self.plate.Length, self.plate.Height = 80, 3
        self.doc.recompute()
        self.assertTrue(made.isValid(), made.getStatusString())
        self.assertEqual(self.box(made.Shape), (0, 80 + R + 3, 0, 40, 0, 20))

    def test_saved_and_read_back(self):
        made = self.make(self.RIGHT, start=5, relief="Round", angle=60)
        volume = made.Shape.Volume
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "flange.FCStd")
            self.doc.saveAs(path)
            FreeCAD.closeDocument(self.doc.Name)
            self.doc = FreeCAD.openDocument(path)
            again = self.doc.getObject("Flange")
            again.touch()
            self.doc.recompute()
            self.assertTrue(again.isValid(), again.getStatusString())
            self.assertAlmostEqual(again.Shape.Volume, volume, 6)
            FreeCAD.closeDocument(self.doc.Name)
            self.doc = FreeCAD.newDocument("Flange" + uuid.uuid4().hex[:8])


class Refused(_Plate):
    def refused(self, words, feature, subs, **settings):
        with self.assertRaisesRegex(ValueError, words):
            flange.tool(feature.Shape, subs, **{"length": 20, "radius": R, **settings})

    def test_in_words(self):
        right = [self.edge((60, 20, T))]
        self.refused("longer than", self.plate, right, length=3)
        self.refused("angle", self.plate, right, angle=0)
        self.refused("angle", self.plate, right, angle=200)
        self.refused("nothing left", self.plate, right, start=20, end=20)
        self.refused("edge", self.plate, [])
        self.refused("radius", self.plate, right, radius=-1)
        self.refused("along the sheet", self.plate, [self.edge((60, 0, 1))])

    def test_a_rounded_edge(self):
        round_one = self.body.newObject("PartDesign::Fillet", "Round")
        round_one.Base = (self.plate, [self.edge((60, 40, 1), self.plate)])
        round_one.Radius = 5
        self.doc.recompute()
        arc = next(f"Edge{n}" for n, e in enumerate(round_one.Shape.Edges, 1)
                   if e.Curve.TypeId == "Part::GeomCircle")
        self.refused("straight", round_one, [arc])


class Corners(_Plate):
    """PLAN 6.3: the part's outside size kept, and walls that meet at a corner closed with a miter."""

    RIGHT, LEFT, BACK, FRONT = (60, 20, T), (0, 20, T), (30, 40, T), (30, 0, T)
    ALL = (RIGHT, LEFT, BACK, FRONT)
    GAP = 0.5

    def flat(self, shape):
        flat = unfold.Sheet(shape).flat()
        self.assertFalse(flat.overlaps, "laid flat it overlaps itself")
        self.assertEqual(len(flat.face.Faces), 1)
        rim = Part.makeCompound(flat.face.Edges)
        for line in flat.bends:
            for end in (line.start, line.end):
                self.assertLess(rim.distToShape(Part.Vertex(end))[0], 1e-3, "a bend's line ends at the metal's edge")
        return flat

    def walls(self, shape, low, high):
        """What of it is between two heights, each wall a solid."""
        return shape.common(Part.makeBox(400, 400, high - low, V(-200, -200, low))).Solids

    def gaps(self, walls):
        near = sorted(a.distToShape(b)[0] for n, a in enumerate(walls) for b in walls[n + 1:])
        return near[:4]

    def test_the_outside_size_is_kept(self):
        made = self.make(self.RIGHT, position="Inside")
        self.assertEqual(self.box(made.Shape), (0, 60, 0, 40, 0, 20))
        flat = self.flat(made.Shape)
        long = (60 - R - T) + (20 - R - T) + math.pi / 2 * (R + unfold.K_FACTOR * T)
        self.assertAlmostEqual(flat.face.Area, long * 40, 3)

    def test_kept_at_other_angles_too(self):
        for angle in (30, 120, 180):
            with self.subTest(angle=angle):
                made = self.make(self.RIGHT, position="Inside", angle=angle, length=30)
                box = made.Shape.BoundBox
                if angle >= 90:
                    self.assertAlmostEqual(box.XMax, 60, 4)
                else:  # the outsides of the sheet and of the wall would meet at the edge
                    x, z = 60 + 10 * math.cos(math.radians(angle)), 10 * math.sin(math.radians(angle))
                    self.assertLess(made.Shape.distToShape(Part.Vertex(x, 20, z))[0], 1e-6)
                self.flat(made.Shape)
                self.body.removeObject(made)
                self.doc.removeObject(made.Name)
                self.doc.recompute()

    def test_a_box_from_four_edges_closes(self):
        for position, box in (("Inside", (0, 60, 0, 40, 0, 20)), ("Outside", (-4, 64, -4, 44, 0, 20))):
            with self.subTest(position=position):
                made = self.make(*self.ALL, position=position, gap=self.GAP)
                self.assertEqual(self.box(made.Shape), box)
                walls = self.walls(made.Shape, 10, 19)
                self.assertEqual(len(walls), 4)
                for gap in self.gaps(walls):
                    self.assertAlmostEqual(gap, self.GAP, 4)
                self.flat(made.Shape)
                self.body.removeObject(made)
                self.doc.removeObject(made.Name)
                self.doc.recompute()

    def test_leaning_walls_close_too(self):
        for angle in (45, 110):
            with self.subTest(angle=angle):
                made = self.make(*self.ALL, position="Inside", gap=self.GAP, angle=angle, length=12)
                for gap in self.gaps(self.walls(made.Shape, 6, 8)):
                    self.assertAlmostEqual(gap, self.GAP, 4)
                self.flat(made.Shape)
                self.body.removeObject(made)
                self.doc.removeObject(made.Name)
                self.doc.recompute()

    def test_corners_that_are_not_square(self):
        ring = [V(40 * math.cos(math.radians(60 * n)), 40 * math.sin(math.radians(60 * n)), 0) for n in range(6)]
        plate = Part.Face(Part.makePolygon(ring + ring[:1])).extrude(V(0, 0, T))
        subs = [f"Edge{n}" for n, e in enumerate(plate.Edges, 1) if e.CenterOfMass.z > T - 1e-6]
        self.assertEqual(len(subs), 6)
        adds, cuts = flange.tool(plate, subs, 15, 90, R, position="Inside", gap=self.GAP)
        made = plate.cut(cuts).fuse(adds).removeSplitter()
        self.assertEqual(len(made.Solids), 1)
        for gap in self.gaps(self.walls(made, 8, 14)):
            self.assertAlmostEqual(gap, self.GAP, 4)
        self.flat(made)

    def test_one_up_and_one_down_at_a_corner(self):
        made = self.make(self.RIGHT, (30, 0, 0), position="Inside", gap=self.GAP)
        self.assertEqual(self.box(made.Shape), (0, 60, 0, 40, -18, 20))
        self.flat(made.Shape)

    def test_part_of_the_edge(self):
        made = self.make(self.RIGHT, position="Inside", start=10, end=5)
        self.assertEqual(self.box(made.Shape), (0, 60, 0, 40, 0, 20))
        self.flat(made.Shape)

    def test_an_inside_corner_in_words(self):
        ring = [V(0, 0), V(60, 0), V(60, 20), V(30, 20), V(30, 40), V(0, 40)]
        plate = Part.Face(Part.makePolygon(ring + ring[:1])).extrude(V(0, 0, T))
        subs = [f"Edge{n}" for n, e in enumerate(plate.Edges, 1)
                if min((e.CenterOfMass - V(*m)).Length for m in ((45, 20, T), (30, 30, T))) < 1e-6]
        self.assertEqual(len(subs), 2)
        with self.assertRaisesRegex(ValueError, "inside corner"):
            flange.tool(plate, subs, 15, 90, R)

    def test_an_older_flange_stays_outside(self):
        """One saved before the choice: as it was made."""
        self.assertEqual(self.make(self.RIGHT).Position, "Outside")
