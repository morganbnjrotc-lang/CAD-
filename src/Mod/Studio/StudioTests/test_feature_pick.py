# SPDX-License-Identifier: LGPL-2.1-or-later
"""The feature that made a face (studio.services.feature_pick; the user, engine batch 3, 2026-12-11: "selecting the brim
as a feature should be easier"). A face clicked in the view belongs to the part's last feature as FreeCAD picks it, so a
Rectangular Pattern started from a click on the fin copied the last feature instead of the fin."""

import unittest
import uuid

import FreeCAD
import Part

from studio.services import feature_pick

V = FreeCAD.Vector


class FeatureOfAFace(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("FeaturePick" + uuid.uuid4().hex[:8])
        self.addCleanup(lambda: FreeCAD.closeDocument(self.doc.Name))
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        self.base = self.pad(self.square(0, -10, -10, 20), 5, "Base")
        self.boss = self.pad(self.square(5, -2, -2, 4), 3, "Boss")

    def square(self, z, x, y, size):
        sketch = self.body.newObject("Sketcher::SketchObject", "Sketch")
        sketch.AttachmentSupport = [(self.body.Origin.OriginFeatures[3], "")]  # XY
        sketch.MapMode = "FlatFace"
        sketch.AttachmentOffset = FreeCAD.Placement(V(0, 0, z), FreeCAD.Rotation())
        corners = [V(x, y, 0), V(x + size, y, 0), V(x + size, y + size, 0), V(x, y + size, 0)]
        for a, b in zip(corners, corners[1:] + corners[:1]):
            sketch.addGeometry(Part.LineSegment(a, b))
        return sketch

    def pad(self, sketch, length, name):
        pad = self.body.newObject("PartDesign::Pad", name)
        pad.Profile = sketch
        pad.Length = length
        self.doc.recompute()
        return pad

    def face_at(self, feature, x, y, z):
        vertex = Part.Vertex(V(x, y, z))
        for n, face in enumerate(feature.Shape.Faces, 1):
            if face.distToShape(vertex)[0] < 1e-7:
                return f"Face{n}"
        raise AssertionError(f"no face of {feature.Name} at {(x, y, z)}")

    def test_a_face_of_the_last_feature(self):
        self.assertIs(feature_pick.feature_of(self.boss, self.face_at(self.boss, 0, 0, 8)), self.boss)

    def test_a_face_an_earlier_feature_made(self):
        self.assertIs(feature_pick.feature_of(self.boss, self.face_at(self.boss, 10, 0, 2.5)), self.base)

    def test_the_face_of_a_patterned_copy_gives_the_feature_patterned(self):
        pattern = self.body.newObject("PartDesign::LinearPattern", "Pattern")
        pattern.Originals = [self.boss]
        pattern.Direction = (self.body.Origin.OriginFeatures[0], [""])  # the X axis
        pattern.Length = 10
        pattern.Occurrences = 2
        self.doc.recompute()
        self.assertTrue(pattern.isValid(), pattern.getStatusString())
        self.assertIs(feature_pick.feature_of(pattern, self.face_at(pattern, 10, 0, 8)), self.boss)

    def test_an_edge_too(self):
        edge = next(f"Edge{n}" for n, e in enumerate(self.boss.Shape.Edges, 1)
                    if abs(e.BoundBox.ZMin - 8) < 1e-7 and abs(e.BoundBox.ZMax - 8) < 1e-7)
        self.assertIs(feature_pick.feature_of(self.boss, edge), self.boss)

    def test_no_history(self):
        self.assertIs(feature_pick.feature_of(self.boss, "Face999"), self.boss)
