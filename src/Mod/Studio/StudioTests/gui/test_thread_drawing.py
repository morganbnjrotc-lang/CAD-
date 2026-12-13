# SPDX-License-Identifier: LGPL-2.1-or-later
"""A threaded hole's thread drawn on its wall (Part Design's cosmetic thread), on its copies too: Mirror's and the
patterns' (the user, 2026-12-13: "when I updated the base threaded holes to actually be threaded only one side
changed"; FreeCAD's Hole view drew it only where the hole's own sketch points are; docs/CORE_PATCHES.md)."""

import math
import os
import tempfile
import unittest

import FreeCAD
import Part

from StudioTests.gui.sketch_input import settle
from StudioTests.test_blocks import _Plate

V = FreeCAD.Vector
TAP_DRILL = 2.5  # an M6 thread's 5 mm hole, its radius


def drawn_threads(body):
    """The points of the walls Part Design draws a thread on in `body` (each thread a switch on the body's node
    holding FreeCAD's thread texture and the wall's mesh)."""
    from pivy import coin

    root, points = body.ViewObject.RootNode, []
    for i in range(root.getNumChildren()):
        child = root.getChild(i)
        if not child.isOfType(coin.SoSwitch.getClassTypeId()):
            continue
        search = coin.SoSearchAction()
        search.setType(coin.SoTexture2.getClassTypeId())
        search.apply(child)
        texture = search.getPath()
        if texture is None or "ThreadOverlay" not in texture.getTail().filename.getValue().getString():
            continue
        search = coin.SoSearchAction()
        search.setType(coin.SoCoordinate3.getClassTypeId())
        search.apply(child)
        points += [V(*p.getValue()) for p in search.getPath().getTail().point.getValues()]
    return points


class ThreadDrawn(_Plate, unittest.TestCase):
    def drawn_at(self, x, y):
        """Whether a thread is drawn round the axis at (x, y), on the hole's wall."""
        settle(100)
        return any(abs(math.hypot(p.x - x, p.y - y) - TAP_DRILL) < 1e-3 for p in drawn_threads(self.body))

    def test_on_the_hole_itself(self):
        # in a part placed off its origin, FreeCAD looked for the hole's wall where it would be in the part's own
        # place, and drew nothing
        self.hole(Part.Point(V(-15, 5, 0)))
        self.assertTrue(self.drawn_at(-15, 5))

    def test_when_the_file_is_opened(self):
        # FreeCAD drew a thread only once the part was recomputed: none on opening a file
        hole = self.hole(Part.Point(V(-15, 5, 0)))
        self.transform("Mirrored", hole, MirrorPlane=(hole.Profile[0], ["V_Axis"]))
        path, body = os.path.join(tempfile.mkdtemp(), "Threads.FCStd"), self.body.Name
        self.doc.saveAs(path)
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(path)
        self.body = self.doc.getObject(body)
        settle(300)
        self.assertTrue(self.drawn_at(-15, 5), "the hole itself")
        self.assertTrue(self.drawn_at(15, 5), "its copy")

    def test_on_a_mirrors_copy(self):
        hole = self.hole(Part.Point(V(-15, 5, 0)))
        self.transform("Mirrored", hole, MirrorPlane=(hole.Profile[0], ["V_Axis"]))
        self.assertTrue(self.drawn_at(15, 5), "the copy")
        self.assertTrue(self.drawn_at(-15, 5), "the hole itself")

    def test_on_a_patterns_copies(self):
        hole = self.hole(Part.Point(V(-15, 5, 0)))
        self.transform("LinearPattern", hole, Direction=(hole.Profile[0], ["H_Axis"]), Length=20, Occurrences=3)
        for x in (-15, -5, 5):
            self.assertTrue(self.drawn_at(x, 5), f"at x {x}")

    def test_made_threaded_after_its_mirror(self):
        # the user's way: the holes and their mirror made first, then the holes made threaded
        hole = self.hole(Part.Point(V(-15, 5, 0)))
        hole.Threaded = False
        self.transform("Mirrored", hole, MirrorPlane=(hole.Profile[0], ["V_Axis"]))
        self.assertFalse(self.drawn_at(15, 5), "plain")
        hole.Threaded, hole.CosmeticThread = True, True  # as the Hole panel's Threaded makes it
        self.doc.recompute()
        self.assertTrue(self.drawn_at(15, 5), "threaded")

    def test_not_on_a_plain_hole_where_a_copy_would_be(self):
        hole = self.hole(Part.Point(V(-15, 5, 0)))
        plain = self.hole(Part.Point(V(15, 5, 0)))
        plain.Threaded = False
        self.doc.recompute()
        self.assertTrue(hole.Threaded)
        self.assertFalse(self.drawn_at(15, 5))
