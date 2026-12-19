# SPDX-License-Identifier: LGPL-2.1-or-later
"""Insert Part in the app (PLAN 5.2, docs/adr/0020; studio.shell.assembly): a part from another file comes in as
one undo step; a refused insert says why and changes nothing; the question offers Link, Copy and Cancel."""

import os
import shutil
import tempfile
import unittest
import uuid
from unittest import mock

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets  # FreeCAD's PySide shim

from StudioTests.gui.sketch_input import settle
from studio.services import assembly
from studio.shell import assembly as assembly_shell


class InsertPart(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, True)
        source = FreeCAD.newDocument("Bracket")
        body = source.addObject("PartDesign::Body", "Body")
        body.newObject("PartDesign::AdditiveBox", "Box")
        source.recompute()
        self.source = os.path.join(self.folder, "Bracket.FCStd")
        source.saveAs(self.source)
        FreeCAD.closeDocument(source.Name)
        self.doc = FreeCAD.newDocument("Insert" + uuid.uuid4().hex[:8])
        self.addCleanup(self.close)
        self.first = self.doc.addObject("PartDesign::Body", "Body")
        self.first.newObject("PartDesign::AdditiveCylinder", "Cylinder")
        self.doc.recompute()
        settle(100)

    def close(self):
        for name in list(FreeCAD.listDocuments()):
            if name.startswith(("Insert", "Bracket")):
                FreeCAD.closeDocument(name)
        settle(50)

    def test_a_linked_part_picked_in_the_view_is_picked(self):
        """Engine batch 7 (POLISH #108): with the linked spark plug clicked in the view, Snap Together, Ground and
        Building Block Point were greyed out: the click picks a face of the plug's own file."""
        self.doc.saveAs(os.path.join(self.folder, self.doc.Name + ".FCStd"))
        parts, problem = assembly_shell.insert_file(self.source, link=True)
        self.assertEqual(problem, "")
        (link,) = parts
        made = assembly.assembly_of(self.doc)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.doc.Name, made.Name, f"{link.Name}.Box.Face1")
        settle(100)
        for command in ("Studio_SnapTogether", "Studio_Ground", "Studio_BlockPoint"):
            self.assertTrue(FreeCADGui.Command.get(command).isActive(), command)
        from studio.shell import blocks as blocks_shell, snap as snap_shell

        self.assertIs(snap_shell.picked_part(), link)
        self.assertIs(blocks_shell.picked_part(), link)
        self.assertEqual(assembly_shell.picked_parts(), [link])
        FreeCADGui.Selection.clearSelection()

    def test_it_is_in_assemble_and_active_with_a_design(self):
        self.assertTrue(FreeCADGui.Command.get("Studio_InsertPart").isActive())

    def test_a_copy_comes_in_as_one_undo_step(self):
        parts, problem = assembly_shell.insert_file(self.source, link=False)
        self.assertEqual(problem, "")
        self.assertEqual([p.Label for p in parts], ["Bracket"])
        self.assertEqual(len(assembly.parts(self.doc)), 2)
        self.assertEqual(self.doc.UndoNames[:1], ["Insert Part"])
        self.doc.undo()
        self.doc.recompute()
        self.assertEqual(assembly.parts(self.doc), [self.first])

    def test_undo_takes_a_copy_away_with_its_file_open(self):
        """The user's way: the file open in its own tab (a body built on another, as their sunflower), Copy
        into the design, then Ctrl+Z (Std_Undo) there: everything the copy brought goes."""
        source = FreeCAD.newDocument("BracketStack")
        base = source.addObject("PartDesign::Body", "Base")
        base.newObject("PartDesign::AdditiveBox", "Box")
        source.recompute()
        top = source.addObject("PartDesign::Body", "Top")
        sketch = top.newObject("Sketcher::SketchObject", "Sketch")
        sketch.AttachmentSupport = [(base, "Box.Face6")]
        sketch.MapMode = "FlatFace"
        source.recompute()
        path = os.path.join(self.folder, "BracketStack.FCStd")
        source.saveAs(path)
        FreeCADGui.setActiveDocument(self.doc.Name)
        settle(100)
        self.assertIs(FreeCADGui.activeDocument().Document, self.doc)
        before, in_file = {o.Name for o in self.doc.Objects}, len(source.Objects)
        parts, problem = assembly_shell.insert_file(path, link=False)
        self.assertEqual(problem, "")
        settle(100)
        FreeCADGui.runCommand("Std_Undo", 0)
        settle(100)
        self.assertEqual(sorted(o.Name for o in self.doc.Objects if o.Name not in before), [],
                         "Ctrl+Z took the copy away")
        self.assertEqual(len(source.Objects), in_file, "the file untouched")

    def test_ctrl_z_takes_a_copy_away_from_a_file_not_open(self):
        """The user's try (2026-11-29): Copy from a file picked, not open here, then Ctrl+Z. The file, opened
        hidden for the copy and closed again, left no design active, so Undo had nothing to work on."""
        FreeCADGui.setActiveDocument(self.doc.Name)
        settle(100)
        parts, problem = assembly_shell.insert_file(self.source, link=False)
        self.assertEqual(problem, "")
        settle(100)
        self.assertIs(FreeCADGui.activeDocument().Document, self.doc, "the design is still the one in front")
        FreeCADGui.runCommand("Std_Undo", 0)
        settle(100)
        self.assertEqual(assembly.parts(self.doc), [self.first], "Ctrl+Z took the copy away")

    def test_a_link_comes_in_once_the_design_is_saved(self):
        self.doc.saveAs(os.path.join(self.folder, "Design.FCStd"))
        FreeCADGui.setActiveDocument(self.doc.Name)
        settle(100)
        (part,), problem = assembly_shell.insert_file(self.source, link=True)
        self.assertEqual(problem, "")
        self.assertEqual(part.TypeId, "App::Link")
        self.assertTrue(part.isValid())
        settle(100)
        self.assertIs(FreeCAD.ActiveDocument, self.doc, "not the file, opened hidden for the link")
        self.assertIs(FreeCADGui.activeDocument().Document, self.doc)

    def test_a_refused_insert_says_why_and_changes_nothing(self):
        parts, problem = assembly_shell.insert_file(self.source, link=True)  # the design isn't saved
        self.assertEqual(parts, [])
        self.assertIn("save this design", problem)
        self.assertEqual(assembly.parts(self.doc), [self.first])
        self.assertNotIn("Insert Part", self.doc.UndoNames)
        self.assertIsNone(QtWidgets.QApplication.overrideCursor(), "not left busy")

    def test_the_app_shows_it_is_busy_while_a_file_comes_in(self):
        """A big file (the user's 126 MB IGES rifle) takes half a minute: the wait cursor shows meanwhile."""
        seen = []
        real = assembly.insert

        def watching(*args):
            cursor = QtWidgets.QApplication.overrideCursor()
            seen.append(cursor.shape() if cursor is not None else None)
            return real(*args)

        with mock.patch.object(assembly, "insert", watching):
            assembly_shell.insert_file(self.source, link=False)
        self.assertEqual(seen, [QtCore.Qt.WaitCursor])
        self.assertIsNone(QtWidgets.QApplication.overrideCursor(), "back to normal after")

    def test_the_file_picker_offers_designs_step_and_iges(self):
        for kind in ("*.FCStd", "*.step *.stp", "*.iges *.igs"):
            self.assertIn(kind, assembly_shell.FILE_TYPES.split(";;")[0])

    def test_the_question_offers_link_copy_and_cancel(self):
        box, link, copy = assembly_shell.link_or_copy_question("Bracket")
        self.addCleanup(box.deleteLater)
        self.assertIn("Bracket", box.text())
        self.assertEqual([b.text() for b in box.buttons() if b.text() in ("Link", "Copy")], ["Link", "Copy"])
        self.assertIsNotNone(box.button(QtWidgets.QMessageBox.Cancel))
        self.assertEqual(box.defaultButton(), link)


if __name__ == "__main__":
    unittest.main()
