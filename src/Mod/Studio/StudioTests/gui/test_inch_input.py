# SPDX-License-Identifier: LGPL-2.1-or-later
"""Inches written three ways in every size box (engine batch 1; StudioGui's InchInput through FreeCAD's QuantitySpinBox
style hook, docs/CORE_PATCHES.md).

The user, 2026-12-07: "imperial works in 3 inch types, regular decimal, thou, and fractional. The default should be
decimal but when you START with a . it should switch to thou. If you are typing in fractions you should be able to
change the fractions by 64ths by scrolling the mouse wheel." Thou shows as "125 thou" (the user's pick).
"""

import unittest

import FreeCADGui
from PySide import QtCore, QtWidgets  # FreeCAD's PySide shim

import StudioGui
from StudioTests.gui.sketch_input import INCH, settle
from studio.services import units as unit_service
from studio.services.settings import Settings
from studio.shell import units


class Rules(unittest.TestCase):
    def test_the_style_a_box_holds(self):
        self.assertEqual(StudioGui.inch_style("2.5"), "decimal")
        self.assertEqual(StudioGui.inch_style("2.50 in"), "decimal")
        self.assertEqual(StudioGui.inch_style(".125"), "thou")
        self.assertEqual(StudioGui.inch_style("-.125"), "thou")
        self.assertEqual(StudioGui.inch_style("125 thou"), "thou")
        self.assertEqual(StudioGui.inch_style("1 1/4"), "fraction")
        self.assertEqual(StudioGui.inch_style("3/8 in"), "fraction")
        self.assertEqual(StudioGui.inch_style("-1 1/4"), "fraction")
        self.assertIsNone(StudioGui.inch_style(""))
        self.assertIsNone(StudioGui.inch_style("-"))
        self.assertIsNone(StudioGui.inch_style("=Spreadsheet.size"))

    def test_fractions_are_read_as_decimals(self):
        self.assertEqual(StudioGui.inch_readable("1 1/4"), "1.25")
        self.assertEqual(StudioGui.inch_readable("1 1/4 in"), "1.25 in")
        self.assertEqual(StudioGui.inch_readable("3/8"), "0.375")
        self.assertEqual(StudioGui.inch_readable("-1 1/2"), "-1.5")
        self.assertEqual(StudioGui.inch_readable("1 17/64 in"), "1.265625 in")
        self.assertIsNone(StudioGui.inch_readable("2.5"))
        self.assertIsNone(StudioGui.inch_readable("1/0"))

    def test_shown_to_the_64th(self):
        self.assertEqual(StudioGui.inch_text(1.25 * INCH, "fraction"), "1 1/4 in")
        self.assertEqual(StudioGui.inch_text(0.375 * INCH, "fraction"), "3/8 in")
        self.assertEqual(StudioGui.inch_text(2 * INCH, "fraction"), "2 in")
        self.assertEqual(StudioGui.inch_text(-1.25 * INCH, "fraction"), "-1 1/4 in")
        self.assertEqual(StudioGui.inch_text(17 / 64 * INCH, "fraction"), "17/64 in")
        self.assertIsNone(StudioGui.inch_text(1.0, "fraction"))  # 1 mm isn't a 64th: FreeCAD's decimal

    def test_shown_in_thou(self):
        self.assertEqual(StudioGui.inch_text(0.125 * INCH, "thou"), "125 thou")
        self.assertEqual(StudioGui.inch_text(0.1255 * INCH, "thou"), "125.5 thou")
        self.assertEqual(StudioGui.inch_text(1.5 * INCH, "thou"), "1500 thou")

    def test_decimal_is_freecads(self):
        self.assertIsNone(StudioGui.inch_text(1.25 * INCH, "decimal"))
        self.assertIsNone(StudioGui.inch_stepped(1.25 * INCH, "decimal", 1))

    def test_the_wheel_steps_a_64th_or_a_thou(self):
        self.assertAlmostEqual(StudioGui.inch_stepped(1.25 * INCH, "fraction", 1), (1 + 17 / 64) * INCH, places=9)
        self.assertAlmostEqual(StudioGui.inch_stepped(1.25 * INCH, "fraction", -2), (1 + 14 / 64) * INCH, places=9)
        self.assertAlmostEqual(StudioGui.inch_stepped(0.125 * INCH, "thou", 1), 0.126 * INCH, places=9)
        self.assertAlmostEqual(StudioGui.inch_stepped(0.125 * INCH, "thou", -5), 0.120 * INCH, places=9)


class SizeBoxes(unittest.TestCase):
    """A FreeCAD size box (Gui::QuantitySpinBox, made here, a length) typed into and scrolled over."""

    def setUp(self):
        original = Settings().get(unit_service.UNITS)
        self.addCleanup(units.current().set_choice, original)
        units.current().set_choice("inches")
        self.dialog = QtWidgets.QDialog(FreeCADGui.getMainWindow())
        self.addCleanup(self.close)
        layout = QtWidgets.QVBoxLayout(self.dialog)
        self.box = FreeCADGui.UiLoader().createWidget("Gui::QuantitySpinBox", self.dialog)
        self.box.setObjectName("studioInchTestBox")
        self.box.setProperty("unit", "mm")
        self.other = QtWidgets.QLineEdit(self.dialog)  # somewhere to move the focus to
        layout.addWidget(self.box)
        layout.addWidget(self.other)
        self.dialog.show()
        settle(200)

    def close(self):
        self.dialog.hide()
        self.dialog.deleteLater()
        settle(50)

    def value(self):
        return self.box.property("rawValue")

    def type(self, text):
        from PySide6.QtTest import QTest

        self.box.lineEdit().selectAll()
        QTest.keyClicks(self.box, text)
        QTest.keyClick(self.box, QtCore.Qt.Key_Return)
        settle(50)

    def wheel(self, notches):
        self.assertTrue(StudioGui.wheel_field("studioInchTestBox", notches))
        settle(50)

    def text(self):
        return self.box.text()

    def test_a_fraction(self):
        self.type("1 1/4")
        self.assertAlmostEqual(self.value(), 1.25 * INCH, places=9)

    def test_a_fraction_scrolls_by_64ths(self):
        self.type("1 1/4")
        self.wheel(1)
        self.assertAlmostEqual(self.value(), (1 + 17 / 64) * INCH, places=9)
        self.assertEqual(self.text(), "1 17/64 in")
        self.wheel(-3)
        self.assertEqual(self.text(), "1 7/32 in")

    def test_a_leading_point_is_thou(self):
        self.type(".125")
        self.assertAlmostEqual(self.value(), 0.125 * INCH, places=9)
        self.wheel(1)
        self.assertAlmostEqual(self.value(), 0.126 * INCH, places=9)
        self.assertEqual(self.text(), "126 thou")

    def test_decimal_is_the_default_and_freecads(self):
        self.type("2.5")
        self.assertAlmostEqual(self.value(), 2.5 * INCH, places=9)
        self.wheel(1)
        self.assertAlmostEqual(self.value(), 3.5 * INCH, places=9)  # FreeCAD's step: 1 in
        self.assertEqual(self.text(), "3.50 in")

    def test_typing_decimal_after_a_fraction_goes_back_to_decimal(self):
        self.type("1 1/4")
        self.type("2.5")
        self.wheel(1)
        self.assertEqual(self.text(), "3.50 in")

    def test_in_millimeters_nothing_changes(self):
        units.current().set_choice("millimeters")
        # A box reads a plain number in the unit it last showed: this one, made in inches, shows millimeters
        # once its value is set again (a box opened after the switch already does).
        self.box.setProperty("rawValue", 0.0)
        self.type(".5")
        self.wheel(1)
        self.assertAlmostEqual(self.value(), 1.5, places=9)  # FreeCAD's step: 1 mm
