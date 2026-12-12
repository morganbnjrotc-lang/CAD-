# SPDX-License-Identifier: LGPL-2.1-or-later
"""How each feature's panel is laid out Inventor's way (studio.viewmodels.feature_layouts; the user, 2026-12-10: "let's
make all of the toolbars more Inventor inspired", every tool like Extrude, batch 3's tools first)."""

import unittest

from studio.viewmodels import feature_layouts as layouts


class Layouts(unittest.TestCase):
    def test_extrude_and_cut_share_one(self):
        self.assertIs(layouts.for_type("PartDesign::Pad"), layouts.EXTRUDE)
        self.assertIs(layouts.for_type("PartDesign::Pocket"), layouts.EXTRUDE)

    def test_revolve_and_revolve_cut_share_one(self):
        self.assertIs(layouts.for_type("PartDesign::Revolution"), layouts.REVOLVE)
        self.assertIs(layouts.for_type("PartDesign::Groove"), layouts.REVOLVE)

    def test_revolve_reads_axis_extents_angle(self):
        rows = [label for label, _field in layouts.REVOLVE.top]
        self.assertEqual([layouts.REVOLVE.labels[r] for r in rows], ["Axis", "Extents", "Angle"])
        self.assertTrue(layouts.REVOLVE.directions and layouts.REVOLVE.outputs)
        self.assertEqual(layouts.REVOLVE.size, "revolveAngle")

    def test_a_feature_without_one_keeps_freecads_panel(self):
        self.assertIsNone(layouts.for_type("PartDesign::Fillet"))

    def test_what_studio_gui_gets(self):
        given = layouts.REVOLVE.as_dict()
        self.assertEqual(sorted(given), sorted(["marker", "size", "top", "labels", "lists", "replaced", "more",
                                                "more_text", "directions", "outputs", "two_ways"]))
        self.assertEqual(given["top"][0], ["textLabel1", "axis"])
        self.assertEqual(given["lists"]["changeMode"]["Dimension"], "Distance")
