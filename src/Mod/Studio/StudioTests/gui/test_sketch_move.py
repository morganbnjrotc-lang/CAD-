# SPDX-License-Identifier: LGPL-2.1-or-later
"""Move, Copy and Clone in a sketch say what their one click does, in the status bar as Rotate does (POLISH #143,
engine batch 9's cams): the click is where the picked geometry goes, from its point (the last point picked, else
the start of what was picked last, a circle's center) along the line drawn to the pointer. Nothing said so, and a
click on the circle's center first, as Rotate asks for its center, moved it nowhere.
"""

import FreeCAD
import FreeCADGui
import Part
import StudioGui

from StudioTests.gui.sketch_input import INCH, SketchInput, settle


class Hints(SketchInput):
    def hint_of(self, command):
        self.sketch.addGeometry(Part.Circle(FreeCAD.Vector(INCH, INCH, 0), FreeCAD.Vector(0, 0, 1), INCH / 4))
        self.doc.recompute()
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.doc.Name, self.sketch.Name, "Edge1")
        settle(100)
        self.tool(command)
        hint = StudioGui.input_hints()
        self.finish()
        return hint

    def test_move_says_its_click_is_where_it_goes(self):
        hint = self.hint_of("Sketcher_Move")
        self.assertIn("pick where it goes", hint)
        self.assertIn("5° steps", hint, "Ctrl's steps, as the line's")

    def test_copy_and_clone_say_where_theirs_goes(self):
        self.assertIn("pick where the copy goes", self.hint_of("Sketcher_Copy"))
        self.assertIn("pick where the clone goes", self.hint_of("Sketcher_Clone"))

    def test_rotate_still_says_its_own(self):
        self.assertIn("pick center point", self.hint_of("Sketcher_Rotate"))
