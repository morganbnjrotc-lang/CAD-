# SPDX-License-Identifier: LGPL-2.1-or-later
"""Project takes another part's edges too (studio.services.project_from, POLISH #196, ADR 0042).

The user, 2026-12-28: "I can't project another object's geometry onto a sketch." FreeCAD's sketch takes only its own
part's; anything else was refused: another part of the design, an imported reference, a part linked from its file.
"""

import os
import tempfile
import unittest
import uuid

import FreeCAD
import Part

from studio.services import project_from

V = FreeCAD.Vector
IN = 25.4


def rounded(point):
    return tuple(round(c, 5) + 0.0 for c in point)


class _TwoParts(unittest.TestCase):
    """A part with an empty sketch on its XY plane, moved 5 mm along Z and turned a quarter; and beside it a part with
    a 20 x 10 x 5 mm block on a sketch of its own."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("ProjectFrom" + uuid.uuid4().hex[:8])
        self.addCleanup(FreeCAD.closeDocument, self.doc.Name)
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        self.sketch = self.body.newObject("Sketcher::SketchObject", "Sketch")
        self.body.Placement = FreeCAD.Placement(V(0, 0, 5), FreeCAD.Rotation(V(0, 0, 1), 90))
        self.other = self.doc.addObject("PartDesign::Body", "Other")
        self.other.Placement = FreeCAD.Placement(V(100, 30, 0), FreeCAD.Rotation(V(1, 0, 0), 90))
        self.block = self.make_block(self.doc, self.other)
        self.doc.recompute()

    @staticmethod
    def make_block(doc, body, long=20):
        base = body.newObject("Sketcher::SketchObject", "Base")
        base.Placement = FreeCAD.Placement(V(0, 0, 3), FreeCAD.Rotation())
        corners = [V(0, 0, 0), V(long, 0, 0), V(long, 10, 0), V(0, 10, 0)]
        for i in range(4):
            base.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
        block = body.newObject("PartDesign::Pad", "Block")
        block.Profile = base
        block.Length = 5
        doc.recompute()
        return block

    def drawn(self, sketch=None):
        """The ends of the projected lines in the design's frame."""
        sketch = sketch or self.sketch
        where = sketch.getGlobalPlacement()
        return [{rounded(where.multVec(p)) for p in (g.StartPoint, g.EndPoint)} for g in sketch.ExternalGeo[2:]
                if isinstance(g, Part.LineSegment)]

    def expected(self, root, sub, sketch=None):
        """Where the edge clicked falls on the sketch's plane, in the design's frame."""
        plane = (sketch or self.sketch).getGlobalPlacement()
        ends = [v.Point for v in root.getSubObject(sub).Vertexes]
        flat = [plane.inverse().multVec(p) for p in ends]
        return {rounded(plane.multVec(V(p.x, p.y, 0))) for p in flat}

    def lying(self, root, prefix):
        """An edge that shows as a line on the sketch's plane."""
        shape = root.getSubObject(prefix)
        up = self.sketch.getGlobalPlacement().Rotation.multVec(V(0, 0, 1))
        for i, edge in enumerate(shape.Edges):
            a, b = (v.Point for v in edge.Vertexes)
            if abs((b - a).normalize().dot(up)) < 0.5:
                return f"Edge{i + 1}"
        raise AssertionError("no edge lies along the sketch")


class AnotherPart(_TwoParts):
    def test_an_edge_lands_where_it_is_seen(self):
        sub = "Block." + self.lying(self.other, "Block.")
        self.assertEqual(project_from.project(self.sketch, self.other, sub), 1)
        self.doc.recompute()
        self.assertEqual(self.drawn(), [self.expected(self.other, sub)])

    def test_a_face_brings_its_edges(self):
        self.other.Placement = FreeCAD.Placement(V(100, 30, 0), FreeCAD.Rotation())
        self.doc.recompute()
        top = max(range(6), key=lambda i: self.block.Shape.Faces[i].CenterOfMass.z)
        self.assertEqual(project_from.project(self.sketch, self.other, f"Block.Face{top + 1}"), 4)
        self.doc.recompute()
        corners = {p for line in self.drawn() for p in line}
        self.assertEqual(corners, {(100, 30, 5), (120, 30, 5), (120, 40, 5), (100, 40, 5)})

    def test_it_follows_the_other_parts_size(self):
        sub = "Block." + self.lying(self.other, "Block.")
        project_from.project(self.sketch, self.other, sub)
        self.block.Profile[0].Placement = FreeCAD.Placement(V(0, 2, 4), FreeCAD.Rotation())
        self.doc.recompute()
        self.assertEqual(self.drawn(), [self.expected(self.other, sub)])

    def test_moving_the_other_part_leaves_the_drawing(self):
        """A piston sliding on its joint doesn't reshape what was drawn from it."""
        sub = "Block." + self.lying(self.other, "Block.")
        project_from.project(self.sketch, self.other, sub)
        self.doc.recompute()
        before = self.drawn()
        self.other.Placement = FreeCAD.Placement(V(0, 0, 0), FreeCAD.Rotation())
        self.doc.recompute()
        self.assertEqual(self.drawn(), before)

    def test_projected_again_after_a_move_it_comes_from_the_new_place(self):
        sub = "Block." + self.lying(self.other, "Block.")
        project_from.project(self.sketch, self.other, sub)
        self.doc.recompute()
        before = self.drawn()
        self.other.Placement.Base.x += 40
        self.doc.recompute()
        self.assertEqual(project_from.project(self.sketch, self.other, sub), 1)
        self.doc.recompute()
        self.assertEqual(self.drawn(), before + [self.expected(self.other, sub)])

    def test_two_edges_share_one_reference_out_of_sight(self):
        count = len(self.doc.Objects)
        for name in ("Edge1", "Edge2"):
            project_from.project(self.sketch, self.other, "Block." + name)
        self.doc.recompute()
        made = self.doc.Objects[count:]
        self.assertEqual(len(made), 1)
        self.assertFalse(made[0].Visibility)
        self.assertEqual(made[0].getParentGeoFeatureGroup(), self.body)
        self.assertEqual(self.body.Tip, None)

    def test_an_edge_already_projected_is_not_added_again(self):
        sub = "Block." + self.lying(self.other, "Block.")
        self.assertEqual(project_from.project(self.sketch, self.other, sub), 1)
        self.assertEqual(project_from.project(self.sketch, self.other, sub), 0)

    def test_the_other_part_deleted_the_drawing_stays(self):
        sub = "Block." + self.lying(self.other, "Block.")
        project_from.project(self.sketch, self.other, sub)
        self.doc.recompute()
        before = self.drawn()
        for obj in [self.block, self.block.Profile[0], self.other]:
            self.doc.removeObject(obj.Name)
        self.doc.recompute()
        self.assertEqual(self.drawn(), before)
        self.assertNotIn("Invalid", self.sketch.State)

    def test_a_part_made_from_this_one_is_refused_in_plain_words(self):
        """The other part is built from this one's shape: it can't also shape this one."""
        mine = self.make_block(self.doc, self.body)
        theirs = self.other.newObject("Sketcher::SketchObject", "Theirs")
        self.doc.recompute()
        project_from.project(theirs, self.body, "Block001.Edge1")
        self.doc.recompute()
        base = mine.Profile[0]
        with self.assertRaisesRegex(ValueError, "made from this one"):
            project_from.project(base, self.other, "Theirs.Edge1")

    def test_the_two_can_take_from_each_other_in_turn(self):
        """This part's first block shapes the other part, which then shapes this part's next sketch."""
        self.make_block(self.doc, self.body)
        theirs = self.other.newObject("Sketcher::SketchObject", "Theirs")
        self.doc.recompute()
        project_from.project(theirs, self.body, "Block001.Edge1")
        self.doc.recompute()
        self.assertEqual(project_from.project(self.sketch, self.other, "Block.Edge1"), 1)
        self.doc.recompute()
        self.assertNotIn("Invalid", self.sketch.State)

    def test_a_sketch_line_of_another_part(self):
        self.assertEqual(project_from.project(self.sketch, self.other, "Base.Edge1"), 1)
        self.doc.recompute()
        self.assertEqual(self.drawn(), [self.expected(self.other, "Base.Edge1")])

    def test_saved_and_opened_it_still_follows(self):
        sub = "Block." + self.lying(self.other, "Block.")
        project_from.project(self.sketch, self.other, sub)
        self.doc.recompute()
        path = os.path.join(tempfile.mkdtemp(), "two.FCStd")
        self.doc.saveCopy(path)
        again = FreeCAD.openDocument(path, True)
        self.addCleanup(FreeCAD.closeDocument, again.Name)
        again.Block.Profile[0].Placement = FreeCAD.Placement(V(0, 2, 4), FreeCAD.Rotation())
        again.recompute()
        self.assertEqual(self.drawn(again.Sketch), [self.expected(again.Other, sub, again.Sketch)])


class InADesign(_TwoParts):
    """Both parts in an assembly; and references the user brought in."""

    def test_through_the_assembly(self):
        assembly = self.doc.addObject("Assembly::AssemblyObject", "Assembly")
        assembly.addObjects([self.body, self.other])
        self.doc.recompute()
        sub = "Other.Block." + self.lying(assembly, "Other.Block.")
        self.assertEqual(project_from.project(self.sketch, assembly, sub), 1)
        self.doc.recompute()
        self.assertEqual(self.drawn(), [self.expected(assembly, sub)])

    def test_an_imported_assemblys_part(self):
        """As a STEP file comes in: shapes in parts in a part, each placed."""
        whole = self.doc.addObject("App::Part", "Reference")
        inner = self.doc.addObject("App::Part", "Inner")
        whole.addObject(inner)
        shape = self.doc.addObject("Part::Feature", "Shape")
        shape.Shape = Part.makeBox(4, 6, 8)
        shape.Placement = FreeCAD.Placement(V(1, 2, 3), FreeCAD.Rotation(V(0, 0, 1), 30))
        inner.addObject(shape)
        inner.Placement.Base = V(10, 0, 0)
        whole.Placement = FreeCAD.Placement(V(0, 50, 0), FreeCAD.Rotation(V(0, 0, 1), 45))
        self.doc.recompute()
        sub = "Inner.Shape." + self.lying(whole, "Inner.Shape.")
        self.assertEqual(project_from.project(self.sketch, whole, sub), 1)
        self.doc.recompute()
        self.assertEqual(self.drawn(), [self.expected(whole, sub)])

    def test_a_part_linked_from_its_own_file(self):
        folder = tempfile.mkdtemp()
        own = FreeCAD.newDocument("Own" + uuid.uuid4().hex[:8])
        self.addCleanup(FreeCAD.closeDocument, own.Name)
        body = own.addObject("PartDesign::Body", "Body")
        block = self.make_block(own, body)
        own.saveAs(os.path.join(folder, "own.FCStd"))
        self.doc.saveAs(os.path.join(folder, "design.FCStd"))
        link = self.doc.addObject("App::Link", "Link")
        link.LinkedObject = body
        link.Placement = FreeCAD.Placement(V(7, 8, 9), FreeCAD.Rotation(V(0, 0, 1), 20))
        self.doc.recompute()
        sub = "Block." + self.lying(link, "Block.")
        self.assertEqual(project_from.project(self.sketch, link, sub), 1)
        self.doc.recompute()
        self.assertEqual(self.drawn(), [self.expected(link, sub)])
        block.Profile[0].Placement = FreeCAD.Placement(V(0, 2, 4), FreeCAD.Rotation())
        own.recompute()
        self.doc.recompute()
        self.assertEqual(self.drawn(), [self.expected(link, sub)])

    def test_its_own_parts_geometry_is_left_to_freecad(self):
        self.make_block(self.doc, self.body)
        self.assertFalse(project_from.from_outside(self.sketch, self.body, "Block001.Edge1"))
        self.assertTrue(project_from.from_outside(self.sketch, self.other, "Block.Edge1"))


class UpToAnotherPart(unittest.TestCase):
    """Extruding up to a face of another part (POLISH #200): FreeCAD's Pad took the face in the other part's own
    frame, so a part moved there gave 50 mm for 40."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("UpTo" + uuid.uuid4().hex[:8])
        self.addCleanup(FreeCAD.closeDocument, self.doc.Name)
        self.lid = self.doc.addObject("PartDesign::Body", "Lid")
        self.box = self.lid.newObject("PartDesign::AdditiveBox", "Box")
        self.box.Length = self.box.Width = 40
        self.post = self.doc.addObject("PartDesign::Body", "Post")
        sketch = self.post.newObject("Sketcher::SketchObject", "Sketch")
        sketch.addGeometry(Part.Circle(V(5, 5, 0), V(0, 0, 1), 2))
        self.lid.Placement.Base = V(-10, -10, 50)
        self.post.Placement.Base = V(0, 0, 10)
        self.pad = self.post.newObject("PartDesign::Pad", "Pad")
        self.pad.Profile = sketch
        self.doc.recompute()
        self.under = next(f"Face{n}" for n, f in enumerate(self.box.Shape.Faces, 1) if f.normalAt(0, 0).z < -0.9)

    def up_to(self, root, sub):
        found = project_from.stand_in(self.pad, root, sub)
        self.pad.Type = "UpToFace"
        self.pad.UpToFace = (found[0], [found[1]])
        self.doc.recompute()
        self.assertTrue(self.pad.isValid(), self.pad.getStatusString())
        return round(self.pad.Shape.BoundBox.ZLength, 6)

    def test_it_ends_at_the_face_where_it_is(self):
        self.assertEqual(self.up_to(self.lid, f"Box.{self.under}"), 40)

    def test_in_an_assembly_itself_moved(self):
        both = self.doc.addObject("App::Part", "Both")
        both.addObjects([self.lid, self.post])
        both.Placement = FreeCAD.Placement(V(3, 4, 5), FreeCAD.Rotation(V(1, 1, 0), 30))
        self.doc.recompute()
        self.assertEqual(self.up_to(both, f"Lid.Box.{self.under}"), 40)

    def test_its_own_part_is_left_to_freecad(self):
        self.assertIsNone(project_from.stand_in(self.pad, self.post, "Sketch.Edge1"))
        self.assertIsNone(project_from.stand_in(self.pad, self.lid, ""))

    def test_a_part_made_from_this_one(self):
        cut = self.lid.newObject("PartDesign::SubShapeBinder", "FromPost")
        cut.Support = [(self.pad, "")]
        self.doc.recompute()
        with self.assertRaisesRegex(ValueError, "made from this one"):
            project_from.stand_in(self.pad, self.lid, "FromPost.Face1")
