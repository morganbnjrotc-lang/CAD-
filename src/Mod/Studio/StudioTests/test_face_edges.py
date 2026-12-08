# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch started on a face shows that face's edges (studio.services.face_edges).

The user, 2026-12-07: "when starting a sketch on an already existing face, that face's geometry should already be
projected like in Fusion." The face's edges become the sketch's reference geometry (FreeCAD's external geometry,
not part of the sketch's shape): something to snap to and dimension from, as a projection by hand gives.
"""

import unittest
import uuid

import FreeCAD
import Part

from studio.services import face_edges

V = FreeCAD.Vector
IN = 25.4


class _Block(unittest.TestCase):
    """A body holding a 3 x 2 x 1 in block, its top face holding a 1 in hole if `hole`."""

    hole = False

    def setUp(self):
        self.doc = FreeCAD.newDocument("FaceEdges" + uuid.uuid4().hex[:8])
        self.addCleanup(FreeCAD.closeDocument, self.doc.Name)
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        base = self.sketch_on(self.xy(), "")
        corners = [V(0, 0, 0), V(3 * IN, 0, 0), V(3 * IN, 2 * IN, 0), V(0, 2 * IN, 0)]
        for i in range(4):
            base.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
        if self.hole:
            base.addGeometry(Part.Circle(V(1.5 * IN, 1 * IN, 0), V(0, 0, 1), 0.5 * IN))
        self.block = self.body.newObject("PartDesign::Pad", "Block")
        self.block.Profile = base
        self.block.Length = 1 * IN
        self.doc.recompute()

    def xy(self):
        return next(f for f in self.body.Origin.OriginFeatures if f.Role == "XY_Plane")

    def top(self):
        faces = self.block.Shape.Faces
        return f"Face{max(range(len(faces)), key=lambda i: faces[i].CenterOfMass.z) + 1}"

    def sketch_on(self, support, sub):
        sketch = self.body.newObject("Sketcher::SketchObject", "Sketch")
        sketch.AttachmentSupport = [(support, sub)]
        sketch.MapMode = "FlatFace"
        self.doc.recompute()
        return sketch

    def corners(self, sketch):
        """The ends of the sketch's projected lines, in its global frame, in inches."""
        ends = set()
        for geometry in sketch.ExternalGeo[2:]:  # the first two are the sketch's axes
            if isinstance(geometry, Part.LineSegment):
                for point in (geometry.StartPoint, geometry.EndPoint):
                    p = sketch.getGlobalPlacement().multVec(point)
                    ends.add((round(p.x / IN, 6), round(p.y / IN, 6), round(p.z / IN, 6)))
        return ends


class OnABlocksTop(_Block):
    def test_the_faces_four_edges_are_projected(self):
        sketch = self.sketch_on(self.block, self.top())
        self.assertEqual(face_edges.project_face(sketch), 4)
        self.doc.recompute()
        self.assertEqual(self.corners(sketch), {(0, 0, 1), (3, 0, 1), (3, 2, 1), (0, 2, 1)})

    def test_they_are_for_reference_not_part_of_the_sketch(self):
        sketch = self.sketch_on(self.block, self.top())
        face_edges.project_face(sketch)
        self.doc.recompute()
        self.assertEqual(len(sketch.Shape.Edges), 0)  # what Extrude would take: nothing yet
        self.assertEqual(sketch.Geometry, [])

    def test_projecting_again_adds_nothing(self):
        sketch = self.sketch_on(self.block, self.top())
        face_edges.project_face(sketch)
        self.assertEqual(face_edges.project_face(sketch), 0)
        self.assertEqual(sum(len(subs) for _obj, subs in sketch.ExternalGeometry), 4)

    def test_a_sketch_on_a_plane_has_nothing_to_project(self):
        sketch = self.sketch_on(self.xy(), "")
        self.assertIsNone(face_edges.face_of(sketch))
        self.assertEqual(face_edges.project_face(sketch), 0)

    def test_the_face_it_is_on(self):
        sketch = self.sketch_on(self.block, self.top())
        self.assertEqual(face_edges.face_of(sketch), (self.block, self.top()))


class OnAFaceWithAHole(_Block):
    hole = True

    def test_the_holes_edge_too(self):
        sketch = self.sketch_on(self.block, self.top())
        self.assertEqual(face_edges.project_face(sketch), 5)
        self.doc.recompute()
        circles = [g for g in sketch.ExternalGeo[2:] if isinstance(g, Part.Circle)]
        self.assertEqual(len(circles), 1)
        self.assertAlmostEqual(circles[0].Radius, 0.5 * IN, places=6)
