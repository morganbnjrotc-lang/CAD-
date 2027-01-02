# SPDX-License-Identifier: LGPL-2.1-or-later

import unittest

import FreeCAD
from .TechDrawTestUtilities import createPageWithSVGTemplate


class DimensionFormatTest(unittest.TestCase):
    """How a dimension's FormatSpec writes its number; the hidden lines are found at once without the GUI."""

    def setUp(self):
        self.document = FreeCAD.newDocument("TDDimFormatTest")
        self.box = self.document.addObject("Part::Box", "Box")
        page = createPageWithSVGTemplate(self.document)
        view = self.document.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [self.box]
        self.document.recompute()
        self.schema = FreeCAD.Units.getSchema()
        FreeCAD.Units.setSchema(3)  # decimal inches
        self.dimension = self.document.addObject("TechDraw::DrawViewDimension", "Dimension")
        page.addView(self.dimension)
        self.dimension.Type = "Distance"
        self.dimension.References2D = [(view, "Edge1")]

    def tearDown(self):
        FreeCAD.closeDocument(self.document.Name)
        FreeCAD.Units.setSchema(self.schema)

    def testNoLeadingZero(self):
        """%n: as %f, without the zero before the point (ASME Y14.5); an exact half goes to the even digit"""
        for spec, length, text in (
            ("%.3n", 0.25, ".250"), ("%.3n", 1.25, "1.250"), ("%.3n", 0.0625, ".062"), ("%.3n", 10, "10.000"),
            ("2X %.2n THRU", 0.5, "2X .50 THRU"), ("%.3f", 0.25, "0.250"), ("%.3w", 0.25, "0.25"),
        ):
            with self.subTest(spec=spec, length=length):
                self.box.Length = self.box.Width = self.box.Height = length * 25.4
                self.dimension.FormatSpec = spec
                self.document.recompute()
                self.assertEqual(self.dimension.getText(True), text)

    def testUnitsOfTheSheet(self):
        """%n is in inches and %m in millimeters, whatever units the user works in; %m: no zeros at the end"""
        self.box.Length = self.box.Width = self.box.Height = 12.7
        for schema in (0, 3):  # millimeters, decimal inches
            FreeCAD.Units.setSchema(schema)
            for spec, text in (("%.3n", ".500"), ("%.2m", "12.7"), ("2X %.1m THRU", "2X 12.7 THRU")):
                with self.subTest(schema=schema, spec=spec):
                    self.dimension.FormatSpec = spec
                    self.document.recompute()
                    self.assertEqual(self.dimension.getText(True), text)

    def testWhatItIsCloseTo(self):
        """[%b]: after a number, the fraction of an inch or the metric size it is close to, or nothing"""
        for spec, inches, text in (
            ("%.3n [%b]", 0.125, ".125 [1/8]"),
            ("%.3n [%b]", 1.5, "1.500 [1 1/2]"),
            ("%.3n [%b]", 0.3135, ".314 [5/16]"),  # a thousandth off
            ("%.3n [%b]", 0.37, ".370"),  # five off: nothing, nor the space before it
            ("%.3n [%b]", 2, "2.000"),  # it says so itself
            ("%.3n [%b]", 8 / 25.4, ".315 [8 mm]"),
            ("%.3n [%b]", 2.5 / 25.4, ".098 [2.5 mm]"),
            ("%.3n [%b]", 1.3, "1.300"),  # near 33 mm by chance
            ("%.3n [%b]", 5.5 / 25.4, ".217 [5.5 mm]"),  # drills go by 64ths and half millimeters
            ("%.3n [%b]", 20.51 / 25.4, ".807"),  # so large, near 20.5 mm by chance
            ("%.3n [%b]", 20.5 / 25.4, ".807 [20.5 mm]"),  # meant to be it
            ("%.3n [%b]", 0.844, ".844 [27/32]"),
            ("%.3n [%b]", 0.8285, ".829"),  # a third of a thousandth and more off 53/64
            ("2X %.3n [%b] THRU", 0.25, "2X .250 [1/4] THRU"),
            ("2X %.3n [%b] THRU", 0.4, "2X .400 THRU"),
            ("%.3n\n[%b]", 0.25, ".250\n[1/4]"),
            ("%.3n\n[%b]", 0.4, ".400"),
            ("%.2m [%b]", 0.5, "12.7 [1/2]"),
            ("%.2m [%b]", 2, "50.8 [2]"),
            ("%.2m [%b]", 50 / 25.4, "50"),  # 1 31/32 by chance
        ):
            with self.subTest(spec=spec, inches=inches):
                self.box.Length = self.box.Width = self.box.Height = inches * 25.4
                self.dimension.FormatSpec = spec
                self.document.recompute()
                self.assertEqual(self.dimension.getText(True), text)


if __name__ == "__main__":
    unittest.main()
