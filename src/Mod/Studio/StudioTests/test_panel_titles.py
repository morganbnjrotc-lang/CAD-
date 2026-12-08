# SPDX-License-Identifier: LGPL-2.1-or-later
"""The titles of a feature's panels (POLISH #44; studio.services.panel_titles).

FreeCAD titles a feature's panel with its own word and "Parameters": "Pad Parameters" for Extrude, "Thickness
Parameters" for Shell. The user, 2026-12-07: "Pad is still showing up on the extrude menu". A panel is titled with the
tool's name, as the toolbar and the model tree name it.
"""

import unittest

from studio.services.panel_titles import title


class Titles(unittest.TestCase):
    def test_extrude_and_cut(self):
        self.assertEqual(title("Pad Parameters", "PartDesign::Pad"), "Extrude")
        self.assertEqual(title("Pocket Parameters", "PartDesign::Pocket"), "Cut")

    def test_shell_mirror_and_revolve(self):
        self.assertEqual(title("Thickness Parameters", "PartDesign::Thickness"), "Shell")
        self.assertEqual(title("Mirror parameters", "PartDesign::Mirrored"), "Mirror")
        self.assertEqual(title("Revolution Parameters", "PartDesign::Revolution"), "Revolve")

    def test_a_tool_named_as_freecad_names_it_loses_parameters(self):
        self.assertEqual(title("Fillet Parameters", "PartDesign::Fillet"), "Fillet")
        self.assertEqual(title("Hole Parameters", "PartDesign::Hole"), "Hole")

    def test_other_boxes_keep_their_titles(self):
        self.assertIsNone(title("Preview", "PartDesign::Pad"))
        self.assertIsNone(title("Extrude", "PartDesign::Pad"))  # already Studio's
        self.assertIsNone(title("", "PartDesign::Pad"))
