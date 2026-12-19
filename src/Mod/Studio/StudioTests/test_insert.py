# SPDX-License-Identifier: LGPL-2.1-or-later
"""Insert a part from another file, as a link or a copy (PLAN 5.2, docs/adr/0020): studio.services.assembly.

A design's parts come in linked (following the file, in the session and after it changed elsewhere, keeping
their place in the design) or copied (the design's own). A STEP or IGES file comes in as a copy, one part named
after it. Inserted parts join the design as New Part's do, beside its parts. Mistakes are named.
"""

import os
import shutil
import tempfile
import unittest
import uuid

import FreeCAD
import Part

from studio.services import assembly

V = FreeCAD.Vector


def _close(*docs):
    for doc in docs:
        if doc is not None and doc.Name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(doc.Name)


class _Files:
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.addCleanup(self.close_all)
        self.opened = []

    def close_all(self):
        for name in list(FreeCAD.listDocuments()):
            if name.startswith(("Insert_", "Peg", "Pair", "Unit", "Empty", "Stack")):
                FreeCAD.closeDocument(name)

    def path(self, name):
        return os.path.join(self.folder, name)

    def source(self, name="Peg", length=10.0, bodies=1, as_assembly=False):
        """A saved design with `bodies` box bodies (an assembly of them if asked); its path."""
        doc = FreeCAD.newDocument(name)
        for n in range(bodies):
            body = doc.addObject("PartDesign::Body", f"Body{n}")
            box = body.newObject("PartDesign::AdditiveBox", f"Box{n}")
            box.Length = length
            body.Placement.Base = V(0, 20 * n, 0)
        doc.recompute()
        if as_assembly:
            assembly.new_part(doc)
            doc.recompute()
        path = self.path(name + ".FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        return path

    def stacked(self, name="Stack"):
        """A saved design of two bodies, the second built on the first (its sketch on the first's top face, as
        the user's sunflower has one); its path."""
        doc = FreeCAD.newDocument(name)
        base = doc.addObject("PartDesign::Body", "Base")
        base.newObject("PartDesign::AdditiveBox", "Box")
        doc.recompute()
        top = doc.addObject("PartDesign::Body", "Top")
        sketch = top.newObject("Sketcher::SketchObject", "Sketch")
        sketch.AttachmentSupport = [(base, "Box.Face6")]
        sketch.MapMode = "FlatFace"
        doc.recompute()
        path = self.path(name + ".FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        return path

    def design(self, saved=True, with_part=True):
        doc = FreeCAD.newDocument(f"Insert_{uuid.uuid4().hex[:8]}")
        if with_part:
            body = doc.addObject("PartDesign::Body", "Body")
            cylinder = body.newObject("PartDesign::AdditiveCylinder", "Cylinder")
            cylinder.Radius, cylinder.Height = 5, 10
            doc.recompute()
        if saved:
            doc.saveAs(self.path(doc.Name + ".FCStd"))
        return doc

    def change_on_disk(self, path, length):
        doc = FreeCAD.openDocument(path)
        doc.getObject("Box0").Length = length
        doc.recompute()
        doc.save()
        FreeCAD.closeDocument(doc.Name)


class Link(_Files, unittest.TestCase):
    def test_a_linked_part_follows_its_file(self):
        source = self.source()
        doc = self.design()
        (part,) = assembly.insert(doc, source, link=True)
        doc.recompute()
        self.assertEqual(part.TypeId, "App::Link")
        self.assertEqual(part.Label, "Peg")
        self.assertAlmostEqual(part.Shape.BoundBox.XLength, 10, places=9)
        self.assertEqual(assembly.parts(doc)[-1], part)
        self.assertIsNotNone(assembly.assembly_of(doc), "a second part: the design is an assembly")
        # in the session
        linked = part.LinkedObject.Document
        linked.getObject("Box0").Length = 20
        linked.recompute()
        doc.recompute()
        self.assertAlmostEqual(part.Shape.BoundBox.XLength, 20, places=9)
        # after the file changed elsewhere
        place = FreeCAD.Placement(part.Placement)
        name, path = part.Name, doc.FileName
        doc.save()
        _close(doc, linked)
        self.change_on_disk(source, 30)
        doc = FreeCAD.openDocument(path)
        doc.recompute()
        part = doc.getObject(name)
        self.assertAlmostEqual(part.Shape.BoundBox.XLength, 30, places=9)
        self.assertTrue(part.Placement.isSame(place, 1e-9), "its place in the design is kept")

    def test_an_assembly_is_linked_whole(self):
        source = self.source("Pair", bodies=2, as_assembly=True)
        doc = self.design()
        (part,) = assembly.insert(doc, source, link=True)
        self.assertEqual(part.LinkedObject.TypeId, "Assembly::AssemblyObject")
        self.assertEqual(part.Label, "Pair")

    def test_several_parts_are_linked_each(self):
        source = self.source("Pair", bodies=2)
        doc = self.design()
        parts = assembly.insert(doc, source, link=True)
        self.assertEqual([p.LinkedObject.Name for p in parts], ["Body0", "Body1"])
        self.assertEqual(len(assembly.parts(doc)), 3)

    def test_a_link_needs_a_saved_design(self):
        source = self.source()
        doc = self.design(saved=False)
        with self.assertRaisesRegex(ValueError, "save this design"):
            assembly.insert(doc, source, link=True)
        self.assertEqual(len(assembly.parts(doc)), 1, "nothing inserted")

    def test_the_design_stays_the_active_one(self):
        """The file opened hidden for the link became the active design: the next tools worked on it."""
        source = self.source()
        doc = self.design()
        FreeCAD.setActiveDocument(doc.Name)
        assembly.insert(doc, source, link=True)
        self.assertEqual(FreeCAD.ActiveDocument, doc)


    def test_a_pick_through_a_link_is_the_link(self):
        """Engine batch 7 (POLISH #108): a click on the linked spark plug picks a face of the feature in the plug's own
        file, and the part it belongs to there is in no assembly: Snap Together, Ground and Building Block Point were
        greyed out for it. The part picked is the link in the design."""
        source = self.source()
        doc = self.design()
        (part,) = assembly.insert(doc, source, link=True)
        doc.recompute()
        made = assembly.assembly_of(doc)
        first = doc.getObject("Body")
        tip = part.LinkedObject.Tip.Name
        for sub in (f"{part.Name}.{tip}.Face1", f"{part.Name}.Face1", f"{part.Name}."):
            self.assertIs(assembly.picked_part(made, sub), part, f"a click on it in the view: {sub}")
        self.assertIs(assembly.picked_part(made, "Body.Cylinder.Face1"), first, "a part of the design's own")
        self.assertIs(assembly.picked_part(part), part, "picked in the Model tree")
        self.assertIs(assembly.picked_part(first.getObject("Cylinder")), first, "a feature picked in the tree")
        self.assertIsNone(assembly.picked_part(made), "the assembly itself is no part")

    def test_a_pick_in_a_design_of_one_part(self):
        doc = self.design()
        body = doc.getObject("Body")
        self.assertIsNone(assembly.assembly_of(doc))
        self.assertIs(assembly.picked_part(body, "Cylinder.Face1"), body)

    def test_a_linked_part_snaps_into_a_hole(self):
        """Engine batch 7 (POLISH #104): the spark plug, inserted linked, couldn't snap into the head: a link has no
        getGlobalPlacement, and snapping asked for it ("'App.DocumentObject' object has no attribute")."""
        from studio.services import joints, snap

        source = FreeCAD.newDocument("Peg")
        body = source.addObject("PartDesign::Body", "Body")
        rod = body.newObject("PartDesign::AdditiveCylinder", "Rod")
        rod.Radius, rod.Height = 3, 20
        source.recompute()
        source_path = self.path("Peg.FCStd")
        source.saveAs(source_path)
        FreeCAD.closeDocument(source.Name)
        doc = FreeCAD.newDocument(f"Insert_{uuid.uuid4().hex[:8]}")
        plate = doc.addObject("PartDesign::Body", "Plate")
        box = plate.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 40, 10
        hole = plate.newObject("PartDesign::SubtractiveCylinder", "Hole")
        hole.Radius, hole.Height = 3, 10
        hole.Placement.Base = V(20, 20, 0)
        doc.recompute()
        doc.saveAs(self.path(doc.Name + ".FCStd"))
        (part,) = assembly.insert(doc, source_path, link=True)
        # turned over, its end 3 mm over the plate's top
        part.Placement = FreeCAD.Placement(V(21, 19, 33), FreeCAD.Rotation(V(1, 0, 0), 180))
        doc.recompute()
        joint = snap.snap(part)
        self.assertIsNotNone(joint, "snapped")
        self.assertEqual(joint.JointType, "Revolute")
        self.assertTrue(joints.is_met(joint))
        doc.recompute()
        box = part.Shape.BoundBox
        self.assertAlmostEqual(box.Center.x, 20, places=4)
        self.assertAlmostEqual(box.Center.y, 20, places=4)
        self.assertAlmostEqual(box.ZMax, 10, places=4, msg="flush with the plate's top")


class Copy(_Files, unittest.TestCase):
    def test_a_copy_is_the_designs_own(self):
        source = self.source()
        doc = self.design(saved=False)
        (part,) = assembly.insert(doc, source, link=False)
        doc.recompute()
        self.assertEqual(part.TypeId, "PartDesign::Body")
        self.assertEqual(part.Label, "Peg")
        self.assertTrue(part.isValid())
        self.assertAlmostEqual(part.Shape.BoundBox.XLength, 10, places=9)
        self.assertEqual({o.Document for o in part.OutListRecursive}, {doc}, "nothing from the file")
        self.assertNotIn(os.path.basename(source)[:-6], FreeCAD.listDocuments(), "the file isn't left open")
        self.change_on_disk(source, 30)
        doc.recompute()
        self.assertAlmostEqual(part.Shape.BoundBox.XLength, 10, places=9)

    def test_a_copy_leaves_nothing_loose(self):
        source = self.source()
        doc = self.design()
        (part,) = assembly.insert(doc, source, link=False)
        loose = [o for o in doc.Objects if o.getParentGeoFeatureGroup() is None and o.TypeId not in
                 (assembly.ASSEMBLY,)]
        self.assertEqual(loose, [], "everything copied is in the copied part")

    def test_several_parts_are_copied_each(self):
        source = self.source("Pair", bodies=2, as_assembly=True)
        doc = self.design()
        parts = assembly.insert(doc, source, link=False)
        self.assertEqual([p.TypeId for p in parts], ["PartDesign::Body"] * 3, "the assembly's parts, each")
        self.assertEqual(len(assembly.parts(doc)), 4)

    def test_a_part_built_on_another_is_copied_once(self):
        """The user's sunflower: a body whose sketch sits on another body's face. Copied one by one, that body
        came in twice, the second loose outside the assembly."""
        source = self.stacked()
        doc = self.design()
        base, top = assembly.insert(doc, source, link=False)
        bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
        self.assertEqual(len(bodies), 3, "the design's own body and the file's two, each once")
        self.assertEqual(assembly.parts(doc)[1:], [base, top])
        (sketch,) = [o for o in top.Group if o.TypeId == "Sketcher::SketchObject"]
        self.assertIs(sketch.AttachmentSupport[0][0], base, "still built on the copied base")
        loose = [o for o in doc.Objects if o.getParentGeoFeatureGroup() is None and o.TypeId not in
                 (assembly.ASSEMBLY,)]
        self.assertEqual(loose, [], "nothing copied outside the assembly")

    def test_the_design_stays_the_active_one(self):
        """The file opened hidden for the copy, then closed, left no active design: Ctrl+Z did nothing (the
        user's try, 2026-11-29)."""
        source = self.source()
        doc = self.design()
        FreeCAD.setActiveDocument(doc.Name)
        assembly.insert(doc, source, link=False)
        self.assertEqual(FreeCAD.ActiveDocument, doc)


class Step(_Files, unittest.TestCase):
    def step(self, *shapes, name="Plate.step"):
        path = self.path(name)
        Part.makeCompound(list(shapes)).exportStep(path)
        return path

    def test_a_step_file_is_one_part_named_after_it(self):
        path = self.step(Part.makeBox(40, 20, 3), Part.makeCylinder(3, 20, V(60, 0, 0)))
        doc = self.design()
        (part,) = assembly.insert(doc, path, link=True)  # a STEP file can only be copied
        doc.recompute()
        self.assertEqual(part.TypeId, "App::Part")
        self.assertEqual(part.Label, "Plate")
        self.assertEqual(len(part.Shape.Solids), 2)
        self.assertAlmostEqual(part.Shape.Volume, 40 * 20 * 3 + 3.14159265358979 * 9 * 20, places=4)
        self.assertEqual(assembly.parts(doc)[-1], part)

    def test_one_solid_comes_in_a_part_too(self):
        path = self.step(Part.makeBox(10, 10, 10), name="Cube.stp")
        doc = self.design(with_part=False)
        (part,) = assembly.insert(doc, path, link=False)
        self.assertEqual((part.TypeId, part.Label), ("App::Part", "Cube"))
        self.assertEqual(assembly.parts(doc), [part])
        self.assertIsNone(assembly.assembly_of(doc), "the first part of an empty design")


# Two solids, Pin and Block (Block lifted 30 mm by its instance), each in a named subfigure: laid out as Fusion
# writes an assembly, as in the user's 148-part rifle (the importer made a folder, an App::Part with its
# origin, around every solid: 1498 objects). Made from FreeCAD's solid IGES export; its first lines say how.
PIN_AND_BLOCK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "files", "pin_and_block.igs")


class Iges(_Files, unittest.TestCase):
    """An IGES file comes in as a STEP file does, one part named after it, its solids straight inside: named
    solids as the file names them, bare surfaces (FreeCAD's own export, many other apps') sewn into solids."""

    def fixture(self, name="Rifle.igs"):
        path = self.path(name)
        shutil.copyfile(PIN_AND_BLOCK, path)
        return path

    def iges(self, *shapes, name="Plate.iges"):
        path = self.path(name)
        Part.makeCompound(list(shapes)).exportIges(path)
        self.assertEqual(Part.read(path).Solids, [], "FreeCAD's own IGES: bare surfaces, no solids")
        return path

    def solids_of(self, part):
        return {o.Label: o for o in part.Group if o.TypeId == "Part::Feature"}

    def test_named_solids_come_in_as_one_part_named_after_the_file(self):
        doc = self.design()
        before = {o.Name for o in doc.Objects}
        (part,) = assembly.insert(doc, self.fixture(), link=True)  # an IGES file can only be copied
        self.assertEqual((part.TypeId, part.Label), ("App::Part", "Rifle"))
        self.assertEqual(assembly.parts(doc)[-1], part)
        solids = self.solids_of(part)
        self.assertEqual(sorted(solids), ["Block", "Pin"], "the file's names")
        self.assertAlmostEqual(solids["Pin"].Shape.Volume, 3.14159265358979 * 4 * 20, places=6)
        self.assertAlmostEqual(solids["Block"].Shape.Volume, 1000, places=6)
        folders = [o for o in doc.Objects if o.Name not in before and o.TypeId == "App::Part"]
        self.assertEqual(folders, [part], "no folder around each solid")

    def test_each_solid_keeps_its_place(self):
        doc = self.design()
        (part,) = assembly.insert(doc, self.fixture(), link=False)
        doc.recompute()
        solids = self.solids_of(part)
        pin, block = solids["Pin"].Shape.BoundBox, solids["Block"].Shape.BoundBox
        self.assertAlmostEqual(block.ZMin - pin.ZMin, 30, places=9, msg="lifted by its instance")
        self.assertAlmostEqual(block.XMin - pin.XMin, 12, places=9)  # the pin's radius 2, the block at x 10

    def test_bare_surfaces_are_sewn_into_solids(self):
        path = self.iges(Part.makeBox(10, 10, 10), Part.makeBox(5, 5, 20, V(30, 0, 0)))
        doc = self.design()
        (part,) = assembly.insert(doc, path, link=False)
        self.assertEqual(part.Label, "Plate")
        solids = list(self.solids_of(part).values())
        self.assertEqual(sorted(round(o.Shape.Volume, 6) for o in solids), [500, 1000])
        self.assertTrue(all(len(o.Shape.Solids) == 1 for o in solids), "each a solid")

    def test_surfaces_that_dont_close_come_in_as_surfaces(self):
        path = self.iges(Part.makeBox(10, 10, 10), Part.makePlane(20, 20, V(0, 0, 30)))
        doc = self.design()
        (part,) = assembly.insert(doc, path, link=False)
        solids = self.solids_of(part)
        surfaces = solids.pop("Surfaces")
        self.assertEqual((len(surfaces.Shape.Solids), len(surfaces.Shape.Faces)), (0, 1), "nothing lost")
        self.assertEqual([round(o.Shape.Volume, 6) for o in solids.values()], [1000])

    def test_a_file_with_no_solids_or_surfaces(self):
        path = self.path("Line.igs")
        Part.makeLine(V(0, 0, 0), V(10, 0, 0)).exportIges(path)
        doc = self.design()
        count = len(doc.Objects)
        with self.assertRaisesRegex(ValueError, "Line has no solids or surfaces to insert"):
            assembly.insert(doc, path, link=False)
        self.assertEqual(len(doc.Objects), count, "nothing left behind")


class Placing(_Files, unittest.TestCase):
    def test_beside_the_designs_parts(self):
        source = self.source()
        doc = self.design()
        first = assembly.parts(doc)[0]
        (part,) = assembly.insert(doc, source, link=False)
        doc.recompute()
        self.assertGreater(part.Shape.BoundBox.XMin, first.Shape.BoundBox.XMax)

    def test_several_keep_their_places_to_each_other(self):
        source = self.source("Pair", bodies=2)
        doc = self.design()
        a, b = assembly.insert(doc, source, link=True)
        doc.recompute()
        self.assertAlmostEqual(b.Shape.BoundBox.YMin - a.Shape.BoundBox.YMin, 20, places=9)
        self.assertAlmostEqual(b.Shape.BoundBox.XMin, a.Shape.BoundBox.XMin, places=9)


class Mistakes(_Files, unittest.TestCase):
    def test_the_design_itself(self):
        doc = self.design()
        with self.assertRaisesRegex(ValueError, "this design"):
            assembly.insert(doc, doc.FileName, link=False)

    def test_a_file_with_no_parts(self):
        empty = FreeCAD.newDocument("Empty")
        path = self.path("Empty.FCStd")
        empty.saveAs(path)
        FreeCAD.closeDocument(empty.Name)
        doc = self.design()
        with self.assertRaisesRegex(ValueError, "no parts"):
            assembly.insert(doc, path, link=False)

    def test_not_a_design_step_or_iges_file(self):
        path = self.path("notes.txt")
        open(path, "w").close()
        doc = self.design()
        with self.assertRaisesRegex(ValueError, r"a design \(\.FCStd\), a STEP file \(\.step, \.stp\) or an IGES "
                                                r"file \(\.iges, \.igs\), not notes\.txt"):
            assembly.insert(doc, path, link=False)


if __name__ == "__main__":
    unittest.main()
