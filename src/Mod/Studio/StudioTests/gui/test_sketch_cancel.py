# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch's Cancel asks before it throws away what was drawn (the user's notes on engine batch 5, 2026-12-13, POLISH
#83: "I lost all progress"; "I probably cancelled by mistake but it happened too fast to remember"). FreeCAD's Cancel
put the sketch back as it was when it opened, without a word, an hour's work with it. Now, when something changed, it
asks, "Keep sketching" first (Enter and Esc keep it too), as SolidWorks does; with nothing changed it closes as before.

The question is answered by clicking its buttons by name, from a timer: it waits for an answer, as the user's does.
"""

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore  # FreeCAD's PySide shim

import StudioGui
from StudioTests.gui.sketch_input import INCH, SketchInput, settle

KEEP = "SketchCancelKeep"
THROW_AWAY = "SketchCancelThrowAway"


class CancelAsksFirst(SketchInput):
    def later(self, ms, action):
        timer = QtCore.QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(action)
        timer.start(ms)
        self.addCleanup(timer.stop)  # not into the next test

    def answer(self, button):
        """Clicks `button` of the question once it shows; what each try found, in a list."""
        tries = []
        self.later(300, lambda: tries.append(StudioGui.click_widget(button)))
        # never left waiting: a question still up after 3 s is answered Keep sketching, and the test fails
        self.later(3000, lambda: StudioGui.click_widget(KEEP) and tries.append("late"))
        return tries

    def cancel(self):
        FreeCADGui.Control.activeTaskDialog().reject()  # the panel's own Cancel button, clicked
        settle(500)

    def editing(self):
        return FreeCADGui.getDocument(self.doc.Name).getInEdit() is not None

    def test_with_something_drawn_it_asks_and_keep_sketching_keeps_it_all(self):
        self.line((0.5, 0.5), (2, 0.5))
        tries = self.answer(KEEP)
        self.cancel()
        self.assertEqual(tries, [True], "Cancel didn't ask")
        self.assertTrue(self.editing(), "the sketch closed")
        self.assertEqual(len(self.sketch.Geometry), 1, "the line went")

    def test_throw_it_away_puts_the_sketch_back(self):
        self.line((0.5, 0.5), (2, 0.5))
        tries = self.answer(THROW_AWAY)
        self.cancel()
        self.assertEqual(tries, [True], "Cancel didn't ask")
        self.assertFalse(self.editing(), "the sketch is still open")
        self.assertEqual(len(self.sketch.Geometry), 0, "the line is still there")

    def test_with_nothing_changed_it_closes_without_asking(self):
        tries = self.answer(KEEP)
        self.cancel()
        settle(300)
        self.assertEqual(tries, [False], "asked though nothing changed")
        self.assertFalse(self.editing())

    def test_with_only_edges_projected_it_closes_without_asking(self):
        """A sketch started on a face opens with the face's edges projected (studio.shell.sketching), after FreeCAD
        has opened it: nothing drawn."""
        self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()
        self.sketch.addExternal("Box", "Edge1")
        settle(200)
        tries = self.answer(KEEP)
        self.cancel()
        settle(300)
        self.assertEqual(tries, [False], "asked though nothing was drawn")
        self.assertFalse(self.editing())

    def test_a_drawn_sketch_opened_again_and_left_as_it_was_closes_without_asking(self):
        gui = FreeCADGui.getDocument(self.doc.Name)
        gui.resetEdit()
        settle(200)
        start, end = FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(INCH, 0, 0)
        self.sketch.addGeometry(Part.LineSegment(start, end))
        self.sketch.addGeometry(Part.Circle(FreeCAD.Vector(2 * INCH, INCH, 0), FreeCAD.Vector(0, 0, 1), INCH / 2))
        self.doc.recompute()
        gui.setEdit(self.sketch.Name)
        settle(400)
        tries = self.answer(KEEP)
        self.cancel()
        settle(300)
        self.assertEqual(tries, [False], "asked though nothing changed")
        self.assertFalse(self.editing())
        self.assertEqual(len(self.sketch.Geometry), 2)
