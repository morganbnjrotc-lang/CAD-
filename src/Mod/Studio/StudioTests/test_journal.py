# SPDX-License-Identifier: LGPL-2.1-or-later
"""The journal: what is done in the app, written to a file on this computer (studio.services.journal).

The user, 2026-12-09: "is there any way that you can log what I do in the cad software so if something goes wrong
you can better help fix it." Each session writes a text file: the undo steps and what they changed, panels, undo and
redo, files opened and saved, warnings and errors, and the problems the user marks (F9). Kept 30 days (the user's
pick); nothing leaves the computer.
"""

import datetime
import os
import shutil
import tempfile
import unittest
import uuid

import FreeCAD

from studio.services import journal

IN = 25.4
START = datetime.datetime(2026, 12, 9, 14, 3, 5)


class _Clock:
    def __init__(self, at=START):
        self.at = at

    def __call__(self):
        return self.at

    def tick(self, seconds=1):
        self.at += datetime.timedelta(seconds=seconds)


class _Folder(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="studio-journal-")
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.clock = _Clock()

    def lines(self, book):
        with open(book.path, encoding="utf-8") as f:
            return f.read().splitlines()


class TheFile(_Folder):
    def test_a_session_writes_a_file_named_by_its_start(self):
        book = journal.Journal(self.folder, now=self.clock)
        self.assertEqual(os.path.basename(book.path), "2026-12-09 14-03-05.txt")
        self.assertIn("2026-12-09 14:03:05", self.lines(book)[0])

    def test_each_line_has_its_time_and_kind(self):
        book = journal.Journal(self.folder, now=self.clock)
        self.clock.tick(4)
        book.write("step", "Pad: Pad.Length = 1.00 in")
        self.assertEqual(self.lines(book)[-1], "14:03:09  step      Pad: Pad.Length = 1.00 in")

    def test_more_lines_of_one_entry_are_indented(self):
        book = journal.Journal(self.folder, now=self.clock)
        book.write("error", "Traceback (most recent call last):\n  File x\nValueError: no")
        self.assertEqual(self.lines(book)[-3:], ["14:03:05  error     Traceback (most recent call last):",
                                                 "                      File x", "                    ValueError: no"])

    def test_a_line_is_on_disk_as_soon_as_it_is_written(self):
        # a crash loses nothing written before it
        book = journal.Journal(self.folder, now=self.clock)
        book.write("open", "Engine.FCStd")
        with open(book.path, encoding="utf-8") as f:
            self.assertIn("Engine.FCStd", f.read())

    def test_a_problem_marked_with_its_note_and_files(self):
        book = journal.Journal(self.folder, now=self.clock)
        self.clock.tick(60)
        base = book.problem_base()
        self.assertEqual(os.path.basename(base), "2026-12-09 14-04-05 problem")
        book.mark("the hole went red", [base + ".png", base + ".FCStd"])
        text = "\n".join(self.lines(book))
        self.assertIn("PROBLEM", text)
        self.assertIn("the hole went red", text)
        self.assertIn("2026-12-09 14-04-05 problem.png", text)

    def test_the_end_of_a_session(self):
        book = journal.Journal(self.folder, now=self.clock)
        book.close()
        self.assertEqual(self.lines(book)[-1][10:].split(None, 1), ["end", journal.CLOSED])

    def test_a_session_that_did_not_end_is_told_by_the_next(self):
        first = journal.Journal(self.folder, now=self.clock)
        first.write("step", "Pad")
        self.clock.tick(3600)
        second = journal.Journal(self.folder, now=self.clock)
        self.assertEqual(journal.unfinished_before(second), os.path.basename(first.path))
        first.close()
        self.assertIsNone(journal.unfinished_before(second))


class Pruning(_Folder):
    def make(self, name, days_old):
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write("x")
        when = (START - datetime.timedelta(days=days_old)).timestamp()
        os.utime(path, (when, when))
        return path

    def test_what_is_older_than_30_days_goes(self):
        old = [self.make("old.txt", 31), self.make("old problem.png", 40), self.make("old problem.FCStd", 45)]
        new = [self.make("new.txt", 29), self.make("new problem.png", 1)]
        other = self.make("notes.doc", 90)  # not the journal's
        gone = journal.prune(self.folder, now=self.clock)
        self.assertEqual(sorted(gone), sorted(os.path.basename(p) for p in old))
        for path in new + [other]:
            self.assertTrue(os.path.exists(path), path)


class Busy(_Folder):
    """How long the app didn't answer, when it was a second or more: the lines before it say what ran. The user's try
    of engine batch 10: "some things were slow", and the journal said what was done but not how long it took
    (POLISH #170)."""

    def setUp(self):
        super().setUp()
        self.book = journal.Journal(self.folder, now=self.clock)
        self.seconds = 100.0
        self.busy = journal.Busy(self.book.write, every=0.1, clock=lambda: self.seconds, now=self.clock)

    def after(self, seconds):
        """The timer, due every 0.1 s, comes after `seconds`."""
        self.seconds += seconds
        self.clock.tick(seconds)
        self.busy.tick()

    def test_a_second_or_more_without_answering(self):
        self.after(0.1)
        self.after(1.7)
        self.assertEqual(self.lines(self.book)[-1], "14:03:06  busy      1.6 s, from 14:03:05")

    def test_less_than_a_second_isnt_written(self):
        count = len(self.lines(self.book))
        for seconds in (0.1, 0.3, 1.0, 0.1):
            self.after(seconds)
        self.assertEqual(len(self.lines(self.book)), count)

    def test_the_computer_asleep_isnt_written(self):
        count = len(self.lines(self.book))
        self.after(3600)
        self.assertEqual(len(self.lines(self.book)), count)


class Values(unittest.TestCase):
    def setUp(self):
        before = FreeCAD.Units.getSchema()
        self.addCleanup(FreeCAD.Units.setSchema, before)
        FreeCAD.Units.setSchema(FreeCAD.Units.listSchemas().index("ImperialDecimal"))

    def test_a_length_in_the_users_units_not_rounded(self):
        # the boxes show two decimals (1/8 in as 0.12 in): the journal keeps what was set
        self.assertEqual(journal.value_text(FreeCAD.Units.Quantity(2.5 * IN, FreeCAD.Units.Length)), "2.5 in")
        self.assertEqual(journal.value_text(FreeCAD.Units.Quantity(0.125 * IN, FreeCAD.Units.Length)), "0.125 in")

    def test_what_a_sketch_is_on_is_named(self):
        doc = FreeCAD.newDocument("JournalValues" + uuid.uuid4().hex[:8])
        self.addCleanup(FreeCAD.closeDocument, doc.Name)
        box = doc.addObject("Part::Box", "Box")
        self.assertEqual(journal.value_text([(box, ("Face6",))]), "Box Face6")

    def test_lists_are_counted_and_long_text_cut(self):
        self.assertEqual(journal.value_text([1, 2, 3]), "3 items")
        self.assertEqual(len(journal.value_text("x" * 500)), journal.LONGEST)


class Recording(unittest.TestCase):
    """The document side, App only: undo steps and what they changed."""

    def setUp(self):
        before = FreeCAD.Units.getSchema()
        self.addCleanup(FreeCAD.Units.setSchema, before)
        FreeCAD.Units.setSchema(FreeCAD.Units.listSchemas().index("ImperialDecimal"))
        self.doc = FreeCAD.newDocument("Journal" + uuid.uuid4().hex[:8])
        self.addCleanup(FreeCAD.closeDocument, self.doc.Name)
        self.doc.UndoMode = 1
        self.written = []
        self.recorder = journal.Recorder(lambda kind, text: self.written.append((kind, text)))
        FreeCAD.addDocumentObserver(self.recorder)
        self.addCleanup(FreeCAD.removeDocumentObserver, self.recorder)

    def kinds(self, kind):
        return [text for k, text in self.written if k == kind]

    def test_a_step_with_what_it_made_and_changed(self):
        self.doc.openTransaction("Make a box")
        box = self.doc.addObject("Part::Box", "Box")
        box.Length = 2 * IN
        self.doc.commitTransaction()
        [step] = self.kinds("step")
        self.assertTrue(step.startswith("Make a box:"), step)
        self.assertIn("Box made", step)
        self.assertIn("Box.Length = 2 in", step)

    def test_what_a_recompute_works_out_is_left_out(self):
        self.doc.openTransaction("Make a box")
        box = self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()
        self.doc.commitTransaction()
        [step] = self.kinds("step")
        self.assertNotIn("Shape", step)

    def test_freecads_bookkeeping_is_left_out(self):
        self.doc.openTransaction("Make a box")
        body = self.doc.addObject("PartDesign::Body", "Body")
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length = 2 * IN
        self.doc.recompute()
        self.doc.commitTransaction()
        [step] = self.kinds("step")
        self.assertIn("Box.Length = 2 in", step)
        for noise in ("._", "Group", "Tip", "AllowMultiFace"):
            self.assertNotIn(noise, step)

    def test_a_cancelled_step(self):
        self.doc.openTransaction("Make a box")
        self.doc.addObject("Part::Box", "Box")
        self.doc.abortTransaction()
        self.assertEqual(self.kinds("cancel"), ["Make a box"])

    def test_undo_and_redo(self):
        self.doc.openTransaction("Make a box")
        self.doc.addObject("Part::Box", "Box")
        self.doc.commitTransaction()
        self.doc.undo()
        self.doc.redo()
        self.assertEqual(self.kinds("undo"), ["Make a box"])
        self.assertEqual(self.kinds("redo"), ["Make a box"])

    def test_a_feature_that_fails(self):
        self.doc.addObject("Part::Cut", "Cut")  # nothing to cut: FreeCAD marks it in error
        self.doc.recompute()
        self.assertTrue(any(text.startswith("Cut") for text in self.kinds("error")), self.written)
