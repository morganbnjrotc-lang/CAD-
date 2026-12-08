# SPDX-License-Identifier: LGPL-2.1-or-later
"""A feature's panel is titled with the tool's name in the app (POLISH #44; studio.shell.feature_panels).

The titles are read and set by StudioGui (Python wrappers of FreeCAD's panels make FreeCAD abort at exit).
"""

import FreeCADGui

import StudioGui
from StudioTests.gui.sketch_input import settle
from StudioTests.gui.test_extrude import Extruding


class PanelTitles(Extruding):
    def open(self, command):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.sketch)
        FreeCADGui.runCommand(command, 0)
        settle(600)

    def test_extrudes_panel_says_extrude(self):
        self.open("PartDesign_Pad")
        titles = StudioGui.task_titles()
        self.assertIn("Extrude", titles)
        self.assertFalse([t for t in titles if "Pad" in t], titles)

    def test_a_cuts_panel_says_cut(self):
        self.open("PartDesign_Pad")
        StudioGui.focus_field("lengthEdit")
        StudioGui.type_keys("1{Return}")
        settle(500)
        self.open("PartDesign_Pocket")
        titles = StudioGui.task_titles()
        self.assertIn("Cut", titles)
        self.assertFalse([t for t in titles if "Pocket" in t], titles)
