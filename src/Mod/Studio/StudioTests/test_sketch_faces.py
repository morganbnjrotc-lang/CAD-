# SPDX-License-Identifier: LGPL-2.1-or-later
"""The flat face beside an edge, to sketch on (studio.services.sketch_faces): a sketch started with an edge picked
goes on the face next to it (the user, engine batch 3, 2026-12-11: picking the cylinder's brim took its edge)."""

import unittest

import FreeCAD
import Part

from studio.services import sketch_faces

V = FreeCAD.Vector


def name_of(shape, face):
    for n, f in enumerate(shape.Faces, 1):
        if f.isSame(face):
            return f"Face{n}"
    raise AssertionError("not a face of the shape")


def edge_name(shape, test):
    for n, e in enumerate(shape.Edges, 1):
        if test(e):
            return f"Edge{n}"
    raise AssertionError("no such edge")


class FaceBeside(unittest.TestCase):
    def setUp(self):
        # a brim (a disk 30 mm across its radius, 5 thick) under a barrel (20 mm, 40 tall): a hat
        self.hat = Part.makeCylinder(30, 5).fuse(Part.makeCylinder(20, 40)).removeSplitter()
        self.box = Part.makeBox(10, 10, 10)

    def face_at(self, shape, x, y, z):
        point = V(x, y, z)
        return next(f for f in shape.Faces if f.distToShape(Part.Vertex(point))[0] < 1e-7
                    and f.Surface.TypeId == "Part::GeomPlane")

    def test_the_edge_where_the_barrel_meets_the_brim_gives_the_brims_top(self):
        edge = edge_name(self.hat, lambda e: e.Curve.TypeId == "Part::GeomCircle" and abs(e.Curve.Radius - 20) < 1e-7
                         and abs(e.Vertexes[0].Z - 5) < 1e-7)
        self.assertEqual(sketch_faces.face_beside(self.hat, edge, V(1, -1, 1)),
                         name_of(self.hat, self.face_at(self.hat, 25, 0, 5)))

    def test_the_brims_outer_edge_too(self):
        edge = edge_name(self.hat, lambda e: e.Curve.TypeId == "Part::GeomCircle" and abs(e.Curve.Radius - 30) < 1e-7
                         and abs(e.Vertexes[0].Z - 5) < 1e-7)
        self.assertEqual(sketch_faces.face_beside(self.hat, edge, V(1, -1, 1)),
                         name_of(self.hat, self.face_at(self.hat, 25, 0, 5)))

    def test_a_boxs_edge_gives_the_face_toward_the_viewer(self):
        # the edge along x at y = 0, z = 10: between the top (z = 10) and the front (y = 0)
        edge = edge_name(self.box, lambda e: abs(e.BoundBox.YMax) < 1e-7 and abs(e.BoundBox.ZMin - 10) < 1e-7)
        top, front = self.face_at(self.box, 5, 5, 10), self.face_at(self.box, 5, 0, 5)
        self.assertEqual(sketch_faces.face_beside(self.box, edge, V(0, 0, 1)), name_of(self.box, top))
        self.assertEqual(sketch_faces.face_beside(self.box, edge, V(0, -1, 0.2)), name_of(self.box, front))

    def test_no_flat_face_beside_a_round_faces_seam(self):
        cylinder = Part.makeCylinder(5, 10)
        seam = edge_name(cylinder, lambda e: e.Curve.TypeId == "Part::GeomLine")
        self.assertIsNone(sketch_faces.face_beside(cylinder, seam, V(0, 0, 1)))

    def test_not_an_edge(self):
        self.assertIsNone(sketch_faces.face_beside(self.box, "Face1", V(0, 0, 1)))
        self.assertIsNone(sketch_faces.face_beside(self.box, "Edge99", V(0, 0, 1)))
