# SPDX-License-Identifier: LGPL-2.1-or-later
"""The journal in the app (studio.shell.journal; the user, 2026-12-09: "log what I do in the cad software so if
something goes wrong you can better help fix it"): panels, undo steps with what was typed, FreeCAD's warnings and
Python's errors, and a problem marked with F9 (a note, a picture of the window, a copy of the design)."""

import os

import FreeCAD
import FreeCADGui
from PySide import QtCore  # FreeCAD's PySide shim

import StudioGui
from StudioTests.gui.sketch_input import settle
from StudioTests.gui.test_extrude import Extruding
from studio.interaction.keymap import GLOBAL, STUDIO_DEFAULTS
from studio.services import journal as service
from studio.shell import journal


class JournalInTheApp(Extruding):
    def setUp(self):
        super().setUp()
        self.session = journal.current()
        self.assertIsNotNone(self.session, "no journal this session")
        with open(self.session.book.path, encoding="utf-8") as f:
            self.before = len(f.read().splitlines())

    def written(self):
        settle(100)
        with open(self.session.book.path, encoding="utf-8") as f:
            return "\n".join(f.read().splitlines()[self.before:])

    def open_extrude(self):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.sketch)
        FreeCADGui.runCommand("PartDesign_Pad", 0)
        settle(600)

    def test_the_session_says_what_the_app_is(self):
        with open(self.session.book.path, encoding="utf-8") as f:
            head = f.read().splitlines()[:3]
        self.assertTrue(head[0].startswith("Studio journal, session started"), head)
        self.assertIn("FreeCAD", "\n".join(head))

    def test_a_panel_opened_and_closed(self):
        self.open_extrude()
        FreeCADGui.Control.activeTaskDialog().reject()
        settle(400)
        text = self.written()
        self.assertIn("Extrude (Pad) opened", text)
        self.assertIn("Extrude (Pad) closed", text)

    def test_an_extrude_with_the_distance_typed(self):
        self.open_extrude()
        StudioGui.focus_field("lengthEdit")
        StudioGui.type_keys("1.5{Return}")
        settle(600)
        steps = [line for line in self.written().splitlines() if "  step  " in line]
        self.assertTrue(any("Pad.Length = 1.5 in" in line for line in steps), steps)

    def test_freecads_warnings_and_a_python_error(self):
        FreeCAD.Console.PrintWarning("Studio journal test: a warning\n")

        def fail():
            raise ValueError("Studio journal test: an error")

        QtCore.QTimer.singleShot(0, fail)
        settle(400)
        text = self.written()
        self.assertIn("Studio journal test: a warning", text)
        self.assertIn("ValueError: Studio journal test: an error", text)
        entry = text[text.index("Traceback"):]
        self.assertTrue(entry.splitlines()[1].startswith(" " * 20), "the traceback isn't one entry")

    def test_the_same_warning_again_is_counted(self):
        for _ in range(3):
            FreeCAD.Console.PrintWarning("Studio journal test: again")
        settle(300)
        lines = [line for line in self.written().splitlines() if "Studio journal test: again" in line]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("3 times", lines[0])

    def test_mark_a_problem(self):
        self.assertTrue(self.session.mark_problem(ask=lambda: "the hole went red"))
        text = self.written()
        self.assertIn("PROBLEM   the hole went red", text)
        named = [w.rstrip(",") for w in text.split() if w.rstrip(",").endswith(("problem.png", "problem.FCStd"))]
        self.assertEqual([n.rsplit(".", 1)[1] for n in named], ["png", "FCStd"], text)
        names = os.listdir(self.session.folder)
        for name in named:  # "2026-12-09 14-04-05 problem.png": the time's two words were split off
            self.assertTrue(any(n.endswith(name) for n in names), (name, names))

    def test_esc_marks_nothing(self):
        names = set(os.listdir(self.session.folder))
        self.assertFalse(self.session.mark_problem(ask=lambda: None))
        self.assertNotIn("PROBLEM", self.written())
        self.assertEqual(set(os.listdir(self.session.folder)), names)

    def test_f9_marks_a_problem(self):
        self.assertEqual(STUDIO_DEFAULTS[GLOBAL]["F9"], "Studio_MarkProblem")

    def test_turned_off_it_writes_nothing(self):
        journal.keep_journal(False)
        self.addCleanup(journal.keep_journal, True)
        self.open_extrude()
        FreeCADGui.Control.activeTaskDialog().reject()
        settle(400)
        text = self.written()
        self.assertNotIn("opened", text)
        self.assertIn("the journal turned off", text)

    def test_a_second_or_more_without_answering_is_written(self):
        import re
        import time

        settle(300)  # what the setting up kept the app busy with, written first
        with open(self.session.book.path, encoding="utf-8") as f:
            self.before = len(f.read().splitlines())
        QtCore.QTimer.singleShot(50, lambda: time.sleep(1.3))  # the app busy, as at a long recompute
        settle(300)
        settle(300)
        text = self.written()  # with whatever else kept it busy meanwhile (the setting up's work left for later)
        busy = [float(b) for b in re.findall(r"busy +(\d+\.\d) s, from", text)]
        self.assertTrue(any(1.1 <= b < 3 for b in busy), text)

    def test_the_journal_folder(self):
        self.assertEqual(self.session.folder, service.folder())
        self.assertTrue(self.session.folder.startswith(FreeCAD.getUserAppDataDir()))
