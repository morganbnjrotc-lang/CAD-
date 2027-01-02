# SPDX-License-Identifier: LGPL-2.1-or-later
"""Patterns in the model (the user, 2026-11-19: "patterns, both in sketches and regular modeling").

The toolbar's Pattern button lists Rectangular Pattern, Circular Pattern and Mirror (Part Design's Linear
Pattern, Polar Pattern and Mirrored). With a feature picked, that feature. With nothing picked they ask for the
feature to pattern, Inventor's way (studio.shell.pick_first, ADR 0040; the user's batch 3 notes, 2026-12-11: picking a
feature in the view was hard): FreeCAD patterned the whole part, still there under More ("Pattern the whole part").
"""

import FreeCADGui

from StudioTests.gui.sketch_input import settle, until
from StudioTests.gui.test_extrude import Extruding
from studio.shell import window


class ModelPatterns(Extruding):
    def setUp(self):
        super().setUp()
        self.addCleanup(window.current().choose_way, "PartDesign_LinearPattern", 0)
        self.pad = self.extrude("1{Return}")
        FreeCADGui.Selection.clearSelection()
        settle(300)  # the toolbar follows the selection

    def pick(self, way):
        def shown():
            return window.current().tool_widget("Pattern")

        self.assertIsNotNone(until(shown), "no Pattern button on the toolbar")
        self.assertTrue(until(lambda: shown() is not None and shown().isEnabled()), "Pattern is off with a part to pattern")
        button = shown()
        action = next((a for a in button.menu().actions() if a.text() == way), None)
        self.assertIsNotNone(action, [a.text() for a in button.menu().actions()])
        action.trigger()
        settle(600)

    def made(self, type_id):
        return [o for o in self.doc.Objects if o.TypeId == type_id]

    def test_with_nothing_selected_it_asks_for_the_feature(self):
        self.pick("Rectangular Pattern")
        self.assertEqual(self.made("PartDesign::LinearPattern"), [], "patterned before anything was picked")
        until(lambda: "Pick the feature" in window.current().hint.text())
        self.assertIn("Pick the feature to pattern", window.current().hint.text())
        self.assertEqual(self.made("PartDesign::LinearPattern"), [], "patterned before anything was picked")
        FreeCADGui.Selection.addSelection(self.pad)  # picked: in the tree, as in the view
        until(lambda: self.made("PartDesign::LinearPattern"))
        settle(600)  # its panel open, and no second one made
        patterns = self.made("PartDesign::LinearPattern")
        self.assertEqual(len(patterns), 1)
        self.assertEqual(patterns[0].Originals, [self.pad])

    def test_a_feature_picked_in_the_tree_is_patterned(self):
        FreeCADGui.Selection.addSelection(self.pad)
        settle(300)
        self.pick("Circular Pattern")
        until(lambda: self.made("PartDesign::PolarPattern"))
        patterns = self.made("PartDesign::PolarPattern")
        self.assertEqual(len(patterns), 1)
        self.assertEqual(patterns[0].Originals, [self.pad])

    def test_mirror(self):
        self.pick("Mirror")
        until(lambda: "Pick the feature" in window.current().hint.text())
        FreeCADGui.Selection.addSelection(self.pad)  # the feature it asks for
        until(lambda: self.made("PartDesign::Mirrored"))
        settle(600)
        self.assertEqual(len(self.made("PartDesign::Mirrored")), 1)
