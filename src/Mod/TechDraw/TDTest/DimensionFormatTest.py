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


if __name__ == "__main__":
    unittest.main()
