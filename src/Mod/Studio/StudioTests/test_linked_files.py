# SPDX-License-Identifier: LGPL-2.1-or-later
"""Linked parts whose file changed on disk (PLAN 5.3, docs/adr/0021): studio.services.linked_files.

A linked part follows its file while the design is open, but only as the file was when it was loaded: once
another app (or another window) saves the file, the part is out of date until updated. Updating reloads the
file; the part keeps where it was placed and its joints. A copy is never out of date.
"""

import os
import shutil
import time
import unittest

import FreeCAD

from studio.services import assembly, linked_files
from StudioTests.test_insert import _Files

V = FreeCAD.Vector


class _Linked(_Files):
    def linked(self, length=10.0):
        """(the design, its part linked from a saved design "Peg", that design's path)."""
        source = self.source(length=length)
        doc = self.design()
        (part,) = assembly.insert(doc, source, link=True)
        doc.recompute()
        return doc, part, source

    def saved_elsewhere(self, path, length):
        """Another app saves the design at `path` with its box `length` long: a copy changed and saved, then
        copied over the file. The copy here keeps the old one. Saved in a later second than the copy here, as
        a design's save date (what tells them apart) counts whole seconds; and than the file's last save. The
        design active here stays so, as another app leaves it."""
        active = FreeCAD.ActiveDocument
        here = next(doc for doc in FreeCAD.listDocuments().values()
                    if doc.FileName and assembly._same_file(doc.FileName, path))
        folder = os.path.join(self.folder, "elsewhere")
        os.makedirs(folder, exist_ok=True)
        copy = os.path.join(folder, os.path.basename(path))
        shutil.copyfile(path, copy)
        other = FreeCAD.openDocument(copy, True)
        other.getObject("Box0").Length = length
        other.recompute()
        other.save()
        while other.LastModifiedDate in (here.LastModifiedDate, linked_files.saved_date(path)):
            time.sleep(1.01 - time.time() % 1)
            other.save()
        FreeCAD.closeDocument(other.Name)
        if active is not None:
            FreeCAD.setActiveDocument(active.Name)
        shutil.copyfile(copy, path)

    @staticmethod
    def length(part):
        return part.Shape.BoundBox.XLength


class SavedDate(_Linked, unittest.TestCase):
    def test_a_designs_saved_date_is_read_from_its_file(self):
        doc, part, source = self.linked()
        self.assertEqual(linked_files.saved_date(source), part.LinkedObject.Document.LastModifiedDate)

    def test_a_file_that_isnt_a_design_has_none(self):
        path = self.path("Notes.FCStd")
        with open(path, "w") as f:
            f.write("not a design")
        self.assertIsNone(linked_files.saved_date(path))
        self.assertIsNone(linked_files.saved_date(self.path("Gone.FCStd")))


class OutOfDate(_Linked, unittest.TestCase):
    def test_a_part_whose_file_was_saved_elsewhere_is_out_of_date(self):
        doc, part, source = self.linked()
        self.saved_elsewhere(source, 30)
        changed = linked_files.changed(doc)
        self.assertEqual(list(changed), [part.LinkedObject.Document.FileName])
        self.assertEqual(changed[part.LinkedObject.Document.FileName], [part])
        doc.recompute()
        self.assertAlmostEqual(self.length(part), 10, places=9, msg="nothing changes until it is updated")

    def test_a_part_whose_file_is_as_it_was_loaded_is_not(self):
        doc, part, source = self.linked()
        self.assertEqual(linked_files.changed(doc), {})
        # changed here and saved here: the copy here is the file
        linked = part.LinkedObject.Document
        linked.getObject("Box0").Length = 20
        linked.recompute()
        time.sleep(1.01 - time.time() % 1)
        linked.save()
        self.assertEqual(linked_files.changed(doc), {})

    def test_a_copy_is_never_out_of_date(self):
        source = self.source()
        doc = self.design()
        assembly.insert(doc, source, link=False)
        peg = FreeCAD.openDocument(source, True)  # someone opens the file and saves it elsewhere
        self.saved_elsewhere(source, 30)
        FreeCAD.closeDocument(peg.Name)
        self.assertEqual(linked_files.changed(doc), {})

    def test_a_file_gone_from_disk_is_not_out_of_date(self):
        doc, part, source = self.linked()
        os.remove(source)
        self.assertEqual(linked_files.changed(doc), {}, "nothing to update from")

    def test_parts_from_one_file_are_listed_together(self):
        source = self.source(bodies=2)
        doc = self.design()
        parts = assembly.insert(doc, source, link=True)
        self.assertEqual(len(parts), 2)
        self.saved_elsewhere(source, 30)
        self.assertEqual(list(linked_files.changed(doc).values()), [parts])


class Updating(_Linked, unittest.TestCase):
    def test_updating_brings_the_change(self):
        doc, part, source = self.linked()
        self.saved_elsewhere(source, 30)
        path = part.LinkedObject.Document.FileName
        self.assertEqual(linked_files.update(path), [part])
        self.assertAlmostEqual(self.length(part), 30, places=9)
        self.assertEqual(linked_files.changed(doc), {})

    def test_updating_keeps_where_it_was_placed(self):
        doc, part, source = self.linked()
        part.Placement = FreeCAD.Placement(V(40, 5, 2), FreeCAD.Rotation(V(0, 0, 1), 30))
        doc.recompute()
        place = FreeCAD.Placement(part.Placement)
        self.saved_elsewhere(source, 30)
        linked_files.update(part.LinkedObject.Document.FileName)
        self.assertTrue(part.Placement.isSame(place, 1e-9), part.Placement)

    def test_updating_keeps_its_joints(self):
        import JointObject

        doc, part, source = self.linked()
        body = doc.getObject("Body")
        joint = assembly.joint_group(assembly.assembly_of(doc)).newObject("App::FeaturePython", "Fixed")
        JointObject.Joint(joint, 0)
        # the bottom of the peg on the top of the cylinder; the peg growing along x keeps both
        joint.Proxy.setJointConnectors(joint, [[body, ["Cylinder.Face2", "Cylinder.Vertex1"]],
                                               [part, ["Face5", "Vertex1"]]])
        doc.recompute()
        place = FreeCAD.Placement(part.Placement)
        self.saved_elsewhere(source, 30)
        linked_files.update(part.LinkedObject.Document.FileName)
        self.assertEqual(joint.Reference1, (body, ["Cylinder.Face2", "Cylinder.Vertex1"]))
        self.assertEqual(joint.Reference2, (part, ["Face5", "Vertex1"]))
        self.assertTrue(part.Placement.isSame(place, 1e-6), "still where the joint holds it")
        self.assertAlmostEqual(self.length(part), 30, places=9)

    def test_the_active_design_stays_so(self):
        """Reloading the linked design made it, opened hidden, the active one."""
        doc, part, source = self.linked()
        FreeCAD.setActiveDocument(doc.Name)
        self.saved_elsewhere(source, 30)
        linked_files.update(part.LinkedObject.Document.FileName)
        self.assertEqual(FreeCAD.ActiveDocument, doc)

    def test_every_design_linking_the_file_follows(self):
        doc, part, source = self.linked()
        other = self.design()
        (also,) = assembly.insert(other, source, link=True)
        other.recompute()
        self.saved_elsewhere(source, 30)
        # in no particular order: the designs', by name
        self.assertCountEqual(linked_files.update(part.LinkedObject.Document.FileName), [part, also])
        self.assertAlmostEqual(self.length(also), 30, places=9)
