# SPDX-License-Identifier: LGPL-2.1-or-later
"""Enter starts the tool used last again (studio.viewmodels.repeat; the user, engine batch 3, 2026-12-11: "I like
AutoCAD's thing of reopening the previously used tool by pressing Enter")."""

import unittest
import uuid

import FreeCAD

from studio.interaction.keymap import Keymap
from studio.services.commands import CommandCatalog
from studio.services.settings import Settings
from studio.viewmodels.context_toolbar import ContextToolbar
from studio.viewmodels.repeat import LastTool, Use
from studio.viewmodels.tool_groups import ToolGroups

TEST_PARENT = "User parameter:BaseApp/Preferences/Mod/Studio/Tests"


class Remembered(unittest.TestCase):
    def setUp(self):
        name = "Repeat" + uuid.uuid4().hex[:8]
        settings = Settings(root=f"{TEST_PARENT}/{name}")
        self.addCleanup(lambda: FreeCAD.ParamGet(TEST_PARENT).RemGroup(name))
        catalog = CommandCatalog.load()
        keymap = Keymap(catalog, settings)
        self.last = LastTool(ToolGroups(catalog, ContextToolbar(catalog, keymap, settings), keymap, settings))

    def test_nothing_at_first(self):
        self.assertIsNone(self.last.last(sketching=True))
        self.assertIsNone(self.last.last(sketching=False))
        self.assertEqual(self.last.hint(sketching=True), "")

    def test_the_last_tool_in_a_sketch(self):
        self.assertTrue(self.last.record(True, "Sketcher_CreateCircle"))
        self.assertTrue(self.last.record(True, "Sketcher_CreateLine"))
        self.assertEqual(self.last.last(True), Use("Sketcher_CreateLine", label="Line"))
        self.assertEqual(self.last.hint(True), "Enter: Line again")

    def test_sketching_and_modeling_each_keep_their_own(self):
        self.last.record(True, "Sketcher_CreateLine")
        self.last.record(False, "PartDesign_Pad")
        self.assertEqual(self.last.last(True).command, "Sketcher_CreateLine")
        self.assertEqual(self.last.last(False).command, "PartDesign_Pad")
        self.assertEqual(self.last.hint(False), "Enter: Extrude again")

    def test_a_way_to_draw_is_kept(self):
        self.last.record(True, "Sketcher_CreateRectangle", method=2)  # 3-point rectangle
        use = self.last.last(True)
        self.assertEqual((use.command, use.method, use.label), ("Sketcher_CreateRectangle", 2, "3-Point Rectangle"))

    def test_views_files_undo_and_inspecting_dont_count(self):
        self.last.record(True, "Sketcher_CreateLine")
        for command in ("Std_ViewFitAll", "Std_Undo", "Std_Save", "Std_Delete", "Sketcher_ViewSketch", "Std_Measure",
                        "Studio_CommandPalette"):
            self.assertFalse(self.last.record(True, command), command)
        self.assertEqual(self.last.last(True).command, "Sketcher_CreateLine")

    def test_a_sketch_tool_isnt_a_modeling_one(self):
        self.assertFalse(self.last.record(False, "Sketcher_CreateLine"))
        self.assertIsNone(self.last.last(False))

    def test_constraints_count(self):
        self.assertTrue(self.last.record(True, "Sketcher_ConstrainDistanceY"))
        self.assertEqual(self.last.hint(True), "Enter: Vertical Dimension again")
