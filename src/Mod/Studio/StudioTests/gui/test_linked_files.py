# SPDX-License-Identifier: LGPL-2.1-or-later
"""Linked parts whose file changed on disk, in the app (PLAN 5.3, docs/adr/0021; studio.shell.linked_files).

Back in the app after another app saved a linked file, the part gets a badge on its icon in the model tree and
a bar over the view names the file; Update brings the change, the part keeping its place and its color. A
linked design with changes here not saved asks first. The bar put away stays away until the file changes
again.
"""

import unittest
from unittest import mock

import FreeCAD
import FreeCADGui
import StudioGui
from PySide import QtCore, QtGui, QtWidgets  # FreeCAD's PySide shim

from StudioTests.gui.sketch_input import settle
from StudioTests.test_linked_files import _Linked
from studio.shell import linked_files as shell


def back_in_the_app():
    """The app comes to the front again (from another app, or the desktop)."""
    QtGui.QGuiApplication.instance().applicationStateChanged.emit(QtCore.Qt.ApplicationActive)
    settle(100)


class OutOfDate(_Linked, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(settle, 50)
        self.doc, self.part, self.source = self.linked()
        FreeCADGui.setActiveDocument(self.doc.Name)
        settle(100)
        self.watch = shell.current()
        self.assertIsNotNone(self.watch, "installed with Studio")

    def badge(self, part=None):
        part = part or self.part
        return StudioGui.badge(part.Document.Name, part.Name)

    def test_a_part_whose_file_changed_gets_a_badge_once_the_app_is_back(self):
        plain = StudioGui.tree_icon(self.doc.Name, self.part.Name)
        self.saved_elsewhere(self.source, 30)
        self.assertEqual(self.badge(), "", "not before the app looks")
        back_in_the_app()
        self.assertEqual(self.badge(), shell.BADGE)
        badged = StudioGui.tree_icon(self.doc.Name, self.part.Name)
        size = plain.width()
        corner = [(x, y) for x in range(size // 2, size) for y in range(size // 2)]
        # the badge is FreeCAD's overlays' size, 10 px on a 16 px icon at 100% scaling: past the icon's middle,
        # so the icon's far corner is what stays as it was
        far = [(x, y) for x in range(size // 4) for y in range(3 * size // 4, size)]
        self.assertTrue(any(plain.pixel(x, y) != badged.pixel(x, y) for x, y in corner), "drawn in the top right")
        self.assertTrue(all(plain.pixel(x, y) == badged.pixel(x, y) for x, y in far), "not over the whole icon")

    def test_a_part_whose_file_is_as_loaded_has_none(self):
        back_in_the_app()
        self.assertEqual(self.badge(), "")
        self.assertFalse(self.watch.bar.isVisible())

    def test_the_bar_names_the_file_and_update_brings_the_change(self):
        self.saved_elsewhere(self.source, 30)
        back_in_the_app()
        self.assertTrue(self.watch.bar.isVisible())
        self.assertIn("Peg.FCStd", self.watch.bar.label.text())
        self.watch.bar.update_button.click()
        settle(100)
        self.assertAlmostEqual(self.length(self.part), 30, places=9)
        self.assertEqual(self.badge(), "")
        self.assertFalse(self.watch.bar.isVisible())
        self.assertIs(FreeCADGui.activeDocument().Document, self.doc, "the design stays the one in front")

    def test_updating_keeps_its_place_and_color(self):
        self.part.Placement.Base = FreeCAD.Vector(40, 5, 2)
        self.doc.recompute()
        red = FreeCAD.Material()
        red.DiffuseColor = (1.0, 0.0, 0.0, 0.0)
        self.part.ViewObject.ShapeAppearance = [red]
        self.part.ViewObject.OverrideMaterial = True
        place = FreeCAD.Placement(self.part.Placement)
        self.saved_elsewhere(self.source, 30)
        back_in_the_app()
        self.watch.bar.update_button.click()
        settle(100)
        self.assertAlmostEqual(self.length(self.part), 30, places=9)
        self.assertTrue(self.part.Placement.isSame(place, 1e-9))
        self.assertTrue(self.part.ViewObject.OverrideMaterial)
        self.assertEqual(self.part.ViewObject.ShapeAppearance[0].DiffuseColor[:3], (1.0, 0.0, 0.0))

    def test_changes_here_not_saved_are_kept_unless_the_user_agrees(self):
        linked = self.part.LinkedObject.Document
        linked.getObject("Box0").Width = 15
        linked.recompute()
        settle(50)
        self.assertTrue(FreeCADGui.getDocument(linked.Name).Modified)
        self.saved_elsewhere(self.source, 30)
        back_in_the_app()
        with mock.patch.object(QtWidgets.QMessageBox, "question", return_value=QtWidgets.QMessageBox.Cancel) as ask:
            self.watch.bar.update_button.click()
            settle(50)
        self.assertIn("Peg", ask.call_args.args[2])
        self.assertAlmostEqual(self.length(self.part), 10, places=9, msg="kept")
        self.assertEqual(self.badge(), shell.BADGE)
        with mock.patch.object(QtWidgets.QMessageBox, "question", return_value=QtWidgets.QMessageBox.Yes):
            self.watch.bar.update_button.click()
            settle(100)
        self.assertAlmostEqual(self.length(self.part), 30, places=9)

    def test_the_bar_put_away_stays_away_until_the_file_changes_again(self):
        self.saved_elsewhere(self.source, 30)
        back_in_the_app()
        self.watch.bar.close_button.click()
        settle(50)
        self.assertFalse(self.watch.bar.isVisible())
        back_in_the_app()
        self.assertFalse(self.watch.bar.isVisible())
        self.assertEqual(self.badge(), shell.BADGE, "the badge stays")
        self.saved_elsewhere(self.source, 40)
        back_in_the_app()
        self.assertTrue(self.watch.bar.isVisible())

    def test_the_bar_follows_the_design_in_front(self):
        self.saved_elsewhere(self.source, 30)
        back_in_the_app()
        other = self.design()
        FreeCADGui.setActiveDocument(other.Name)
        settle(100)
        self.assertFalse(self.watch.bar.isVisible(), "nothing changed for that design")
        FreeCADGui.setActiveDocument(self.doc.Name)
        settle(100)
        self.assertTrue(self.watch.bar.isVisible())
