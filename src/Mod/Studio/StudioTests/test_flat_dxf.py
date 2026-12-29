# SPDX-License-Identifier: LGPL-2.1-or-later
"""A flat pattern saved for the shop's laser (PLAN 6; studio.services.flat_dxf): the file read back piece by piece."""

import math
import os
import tempfile
import unittest

import FreeCAD
import Part

from StudioTests.test_unfold import K, QUARTER, R, T, WIDE, bent
from studio.services import flat_dxf, unfold

V = FreeCAD.Vector


def read(path):
    """[(kind, {code: [values]})] of the entities in a DXF."""
    with open(path, encoding="ascii") as file:
        lines = [line.strip() for line in file]
    pairs = list(zip(map(int, lines[::2]), lines[1::2]))
    assert len(lines) % 2 == 0 and pairs[-1] == (0, "EOF")
    start = pairs.index((2, "ENTITIES")) + 1
    found = []
    for code, value in pairs[start:]:
        if code == 0:
            if value == "ENDSEC":
                break
            found.append((value, {}))
        else:
            found[-1][1].setdefault(code, []).append(value)
    return found


def ends(kind, data):
    """Where an entity starts and ends."""
    x, y = float(data[10][0]), float(data[20][0])
    if kind == "LINE":
        return (x, y), (float(data[11][0]), float(data[21][0]))
    r = float(data[40][0])
    return tuple((x + r * math.cos(math.radians(float(data[c][0]))), y + r * math.sin(math.radians(float(data[c][0]))))
                 for c in (50, 51))


class Dxf(unittest.TestCase):
    def saved(self, shape, **options):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = os.path.join(folder.name, "flat.dxf")
        flat = unfold.Sheet(shape, k=K).flat()
        flat_dxf.save(flat, path, **options)
        return flat, read(path)

    def closed(self, entities):
        """Every end of a cut meets another: the laser goes all the way round."""
        spots = [p for kind, data in entities if data[8] == ["CUT"] and kind in ("LINE", "ARC") for p in ends(kind, data)]
        for p in spots:
            self.assertEqual(sum(math.dist(p, q) < 1e-4 for q in spots), 2, f"the outline is open at {p}")

    def test_outline_hole_and_bend_line(self):
        shape = bent(50, 90, 30)
        shape = shape.cut(Part.makeCylinder(4, 200, V(20, 15, -50), V(0, 0, 1)))
        _, entities = self.saved(shape)
        self.closed(entities)
        cuts = [e for e in entities if e[1][8] == ["CUT"]]
        self.assertEqual(sorted(kind for kind, _ in cuts), ["CIRCLE"] + ["LINE"] * 4)
        circle = next(d for kind, d in cuts if kind == "CIRCLE")
        self.assertAlmostEqual(float(circle[40][0]), 4, 5)
        spots = [p for kind, d in cuts if kind == "LINE" for p in ends(kind, d)]
        self.assertAlmostEqual(max(x for x, _ in spots) - min(x for x, _ in spots), 80 + QUARTER, 4)
        self.assertAlmostEqual(max(y for _, y in spots) - min(y for _, y in spots), WIDE, 4)
        bends = [e for e in entities if e[1][8] != ["CUT"]]
        self.assertEqual(len(bends), 1)
        self.assertIn(bends[0][1][8], (["BEND_UP"], ["BEND_DOWN"]))

    def test_up_and_down_on_their_own_layers(self):
        _, entities = self.saved(bent(50, 90, 20, -90, 30))
        self.assertEqual({d[8][0] for _, d in entities}, {"CUT", "BEND_UP", "BEND_DOWN"})

    def test_in_inches(self):
        _, entities = self.saved(bent(50, 90, 30), inches=True)
        spots = [p for kind, d in entities if d[8] == ["CUT"] for p in ends(kind, d)]
        self.assertAlmostEqual(max(x for x, _ in spots) - min(x for x, _ in spots), (80 + QUARTER) / 25.4, 5)

    def test_rounded_corners_are_arcs(self):
        plate = Part.makeBox(60, 40, T)
        plate = plate.makeFillet(5, [e for e in plate.Edges if abs(e.Length - T) < 1e-6])
        _, entities = self.saved(plate)
        self.closed(entities)
        self.assertEqual(sorted(kind for kind, _ in entities), ["ARC"] * 4 + ["LINE"] * 4)
        for kind, data in entities:
            if kind == "ARC":  # DXF's arcs go counterclockwise from the first angle: a quarter, not three
                self.assertAlmostEqual((float(data[51][0]) - float(data[50][0])) % 360, 90, 4)

    def test_a_curve_goes_in_as_a_fine_polyline(self):
        middle = V(50, 20, T + R)
        shape = bent(50, 90, 30).cut(Part.makeCylinder(2, 20, middle, V(1, 0, -1)))
        _, entities = self.saved(shape)
        self.assertEqual(sum(kind == "POLYLINE" for kind, _ in entities), 1)
        self.assertGreater(sum(kind == "VERTEX" for kind, _ in entities), 20)

    def test_one_that_overlaps_itself_isnt_saved(self):
        flat = unfold.Sheet(bent(50, 90, 30), k=K).flat()
        flat.overlaps = True
        with self.assertRaisesRegex(ValueError, "overlaps"):
            flat_dxf.save(flat, "never.dxf")
        self.assertFalse(os.path.exists("never.dxf"))
