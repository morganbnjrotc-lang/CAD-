# SPDX-License-Identifier: LGPL-2.1-or-later
"""Enter starts the tool used last again, as in AutoCAD (studio.shell.repeat; the user, engine batch 3, 2026-12-11),
with synthetic input in a sketch (StudioTests/gui/sketch_input.py)."""

import SketcherGui

from studio.shell import repeat, window
from StudioTests.gui.sketch_input import SketchInput, settle


class EnterRepeats(SketchInput):
    def start(self, command, method=0):
        window.current().run_tool(command, method)  # as its button does
        settle(300)

    def leave_tool(self):
        for _ in range(3):
            if not SketcherGui.isSketchToolActive():
                return
            self.type("{Escape}")
        self.assertFalse(SketcherGui.isSketchToolActive(), "Escape didn't leave the tool")

    def lines(self):
        return [g for g in self.sketch.Geometry if g.TypeId == "Part::GeomLineSegment"]

    def test_enter_starts_the_last_tool_again(self):
        self.start("Sketcher_CreateLine")
        self.click(0.5, 0.5)
        self.click(2, 0.5)
        self.leave_tool()
        self.assertEqual(repeat.hint(), "Enter: Line again")
        self.type("{Return}")
        settle(300)
        self.assertTrue(SketcherGui.isSketchToolActive(), "Enter didn't start Line again")
        self.click(0.5, 1.5)
        self.click(2, 1.5)
        self.leave_tool()
        self.assertEqual(len(self.lines()), 2)

    def test_the_way_it_drew(self):
        self.start("Sketcher_CreateRectangle", method=2)  # 3-point rectangle
        self.leave_tool()
        self.assertEqual(repeat.hint(), "Enter: 3-Point Rectangle again")

    def test_enter_is_left_to_a_tool_that_is_on(self):
        self.start("Sketcher_CreateCircle")
        self.assertIsNone(repeat.what(), "a tool is on: Enter is its")
        self.assertEqual(repeat.hint(), "")
        self.leave_tool()
        self.assertEqual(repeat.what().command, "Sketcher_CreateCircle")

    def test_the_status_bar_says_it(self):
        self.start("Sketcher_CreateCircle")
        self.leave_tool()
        settle(500)  # the window's hint follows every 400 ms
        self.assertIn("Enter: Center Diameter Circle again", window.current().hint.text())
