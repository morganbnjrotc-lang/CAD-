# SPDX-License-Identifier: LGPL-2.1-or-later
"""The flat pattern kept in the design (PLAN 6, docs/adr/0044; studio.services.flat_pattern): it follows its part."""

import math
import os
import tempfile
import unittest
import uuid

import FreeCAD
import Part

from studio.services import flange, flat_pattern, unfold

V = FreeCAD.Vector


class Kept(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("Flat" + uuid.uuid4().hex[:8])
        self.addCleanup(lambda: FreeCAD.closeDocument(self.doc.Name))
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        self.body.Label = "Bracket"
        self.plate = self.body.newObject("PartDesign::AdditiveBox", "Plate")
        self.plate.Length, self.plate.Width, self.plate.Height = 60, 40, 2
        self.doc.recompute()
        edge = next(f"Edge{n}" for n, e in enumerate(self.plate.Shape.Edges, 1)
                    if (e.CenterOfMass - V(60, 20, 2)).Length < 1e-6)
        self.wall = flange.make(self.body, self.plate, [edge], length=20, radius=2)
        self.body.Placement = FreeCAD.Placement(V(5, 6, 7), FreeCAD.Rotation(V(1, 1, 0), 30))
        self.doc.recompute()

    def long(self, plate=60, length=20, k=0.44):
        return plate + length - 4 + math.pi / 2 * (2 + k * 2)

    def made(self):
        flat = flat_pattern.make(self.body)
        self.doc.recompute()
        self.assertTrue(flat.isValid(), flat.getStatusString())
        return flat

    def test_it_is_the_sheet_laid_flat_beside_the_part(self):
        flat = self.made()
        self.assertEqual(flat.Label, "Bracket, flat")
        self.assertAlmostEqual(flat.Shape.Volume, self.long() * 40 * 2, 3)
        self.assertGreater(flat.Shape.BoundBox.XMin, self.body.Shape.BoundBox.XMax)
        self.assertAlmostEqual(flat.Shape.BoundBox.ZLength, 2, 6)

    def test_it_follows_the_part_and_stays_where_it_is_put(self):
        flat = self.made()
        flat.Placement = FreeCAD.Placement(V(200, 0, 0), FreeCAD.Rotation())
        self.wall.Length = 30
        self.doc.recompute()
        self.assertAlmostEqual(flat.Shape.Volume, self.long(length=30) * 40 * 2, 3)
        self.assertAlmostEqual(flat.Placement.Base.x, 200)
        flat.KFactor = 0.5
        self.doc.recompute()
        self.assertAlmostEqual(flat.Shape.Volume, self.long(length=30, k=0.5) * 40 * 2, 3)

    def test_saved_and_read_back(self):
        flat = self.made()
        volume = flat.Shape.Volume
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "flat.FCStd")
            self.doc.saveAs(path)
            name, there = flat.Name, FreeCAD.Placement(flat.Placement)
            FreeCAD.closeDocument(self.doc.Name)
            self.doc = FreeCAD.openDocument(path)
            flat = self.doc.getObject(name)
            flat.touch()
            self.doc.recompute()
            self.assertTrue(flat.isValid(), flat.getStatusString())
            self.assertAlmostEqual(flat.Shape.Volume, volume, 6)
            self.assertTrue(flat.Placement.isSame(there, 1e-9))
            FreeCAD.closeDocument(self.doc.Name)
            self.doc = FreeCAD.newDocument("Flat" + uuid.uuid4().hex[:8])

    def test_a_plain_shape_from_a_file(self):
        part = self.doc.addObject("Part::Feature", "Imported")
        part.Shape = self.body.Shape.copy()
        flat = flat_pattern.make(part)
        self.doc.recompute()
        self.assertAlmostEqual(flat.Shape.Volume, self.long() * 40 * 2, 3)

    def test_not_sheet_metal(self):
        count = len(self.doc.Objects)
        block = self.doc.addObject("Part::Feature", "Block")
        block.Shape = Part.makeBox(20, 20, 20)
        with self.assertRaisesRegex(ValueError, "too thick"):
            flat_pattern.make(block)
        self.assertEqual(len(self.doc.Objects), count + 1)


class Overlapping(unittest.TestCase):
    def test_walls_that_would_lie_on_each_other(self):
        """Two walls folded up off the two sides of a slot narrower than they are tall."""
        plate = Part.makeBox(80, 80, 2).cut(Part.makeBox(60, 20, 2, V(20, 30, 0)))
        edges = [f"Edge{n}" for n, e in enumerate(plate.Edges, 1)
                 if any((e.CenterOfMass - V(50, y, 2)).Length < 1e-6 for y in (30, 50))]
        self.assertEqual(len(edges), 2)
        adds, _ = flange.tool(plate, edges, 18, radius=1)
        folded = plate.fuse(adds).removeSplitter()
        self.assertTrue(unfold.Sheet(folded).flat().overlaps)
