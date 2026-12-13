# SPDX-License-Identifier: LGPL-2.1-or-later
"""A name the user types is theirs (POLISH #77): studio.services.names, through FreeCAD.setLabelYield.

FreeCAD keeps names (labels) unique in a design. The user named the engine's head part "Head" and got "Head004":
each library screw has a feature called Head. Now a name held by something inside a library part goes to the
part the user names, and the library part's feature takes FreeCAD's next number instead. A name another part of
the user's holds is still numbered, as before.
"""

import unittest
import uuid

import FreeCAD

from studio.services import assembly, library


class _Design:
    def setUp(self):
        self.addCleanup(self.close)
        self.doc = FreeCAD.newDocument(f"Names_{uuid.uuid4().hex[:8]}")
        self.part = assembly.new_part(self.doc)
        self.box = self.part.newObject("PartDesign::AdditiveBox", "Box")
        self.screw = library.make(self.doc, "Socket head screw", "M6", length=16)
        self.doc.recompute()
        self.head = next(f for f in self.screw.Group if f.Label == "Head")  # the screw's head feature

    def close(self):
        if self.doc.Name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(self.doc.Name)


class TheUsersName(_Design, unittest.TestCase):
    def test_a_part_named_as_a_library_screws_feature_gets_that_name(self):
        self.part.Label = "Head"

        self.assertEqual(self.part.Label, "Head")
        self.assertNotEqual(self.head.Label, "Head")
        self.assertTrue(self.head.Label.startswith("Head"), self.head.Label)  # FreeCAD's next number

    def test_renamed_in_one_undo_step(self):
        before = self.part.Label
        self.doc.openTransaction("Rename")  # as FreeCAD's tree renames
        self.part.Label = "Head"
        self.doc.commitTransaction()

        self.doc.undo()

        self.assertEqual(self.part.Label, before)
        self.assertEqual(self.head.Label, "Head")

    def test_a_formula_naming_the_screws_feature_follows_it(self):
        self.box.setExpression("Height", "<<Head>>.Length * 2")  # by its name (label), as a user types it
        self.doc.recompute()
        height = self.box.Height.Value

        self.part.Label = "Head"
        self.doc.recompute()

        self.assertIn(f"<<{self.head.Label}>>", dict(self.box.ExpressionEngine)["Height"])
        self.assertAlmostEqual(self.box.Height.Value, height)

    def test_another_part_keeps_its_name(self):
        other = assembly.new_part(self.doc)
        other.Label = "Bracket"

        self.part.Label = "Bracket"

        self.assertEqual(other.Label, "Bracket")
        self.assertNotEqual(self.part.Label, "Bracket")  # numbered, as before

    def test_a_new_library_screw_takes_no_names(self):
        """Only a rename asks: a new object's first name (FreeCAD gives the second screw's head feature "Head", then
        numbers it) never takes one from another library part."""
        library.make(self.doc, "Socket head screw", "M6", length=16)

        self.assertEqual(self.head.Label, "Head")

    def test_a_copy_takes_no_names(self):
        """A copy read in (Insert Part's copy, paste) is numbered as before: it isn't a rename."""
        self.doc.copyObject(self.screw, True)

        self.assertEqual(self.head.Label, "Head")

    def test_a_library_part_keeps_its_own_name(self):
        self.part.Label = self.screw.Label

        self.assertNotEqual(self.part.Label, self.screw.Label)


class TheRule(_Design, unittest.TestCase):
    def test_what_gives_its_name_up(self):
        from studio.services import names

        sketch = next(f for f in self.screw.Group if f.TypeId == "Sketcher::SketchObject")
        self.assertTrue(names.yields_label(self.head, self.part))
        self.assertTrue(names.yields_label(sketch, self.part))
        self.assertFalse(names.yields_label(self.screw, self.part))  # the library part itself
        self.assertFalse(names.yields_label(self.box, self.part))  # inside the user's own part
        self.assertFalse(names.yields_label(self.part, self.box))

    def test_the_library_parts_mark(self):
        from studio.services import names

        self.assertEqual(names.LIBRARY_ITEM, library.ITEM)


class TheHook(_Design, unittest.TestCase):
    """FreeCAD's side (a core edit, docs/CORE_PATCHES.md): with no test set, FreeCAD numbers as it always did."""

    def setUp(self):
        super().setUp()
        from studio.services import names

        self.addCleanup(FreeCAD.setLabelYield, names.yields_label)

    def test_none_numbers_as_freecad_does(self):
        FreeCAD.setLabelYield(None)

        self.part.Label = "Head"

        self.assertNotEqual(self.part.Label, "Head")
        self.assertEqual(self.head.Label, "Head")

    def test_a_test_that_fails_is_a_no(self):
        def broken(holder, claimant):
            raise RuntimeError("a broken test")

        FreeCAD.setLabelYield(broken)

        self.part.Label = "Head"  # no exception out of a rename

        self.assertNotEqual(self.part.Label, "Head")
        self.assertEqual(self.head.Label, "Head")

    def test_asked_with_the_holder_and_the_part_renamed(self):
        asked = []

        def test(holder, claimant):
            asked.append((holder.Name, claimant.Name))
            return False

        FreeCAD.setLabelYield(test)

        self.part.Label = "Head"

        self.assertEqual(asked, [(self.head.Name, self.part.Name)])

    def test_only_a_callable_or_none(self):
        with self.assertRaises(TypeError):
            FreeCAD.setLabelYield(3)
