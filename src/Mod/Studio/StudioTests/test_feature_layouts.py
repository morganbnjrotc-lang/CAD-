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
                                                "more_text", "directions", "outputs", "two_ways", "bar", "flip",
                                                "actions"]))
        self.assertEqual(given["top"][0], ["textLabel1", "axis"])
        self.assertEqual(given["lists"]["changeMode"]["Dimension"], "Distance")


class BatchThreesOthers(unittest.TestCase):
    """Rectangular Pattern, Draft and Multi-Transform, the rest of batch 3's tools (the user's pick, 2026-12-10)."""

    def test_each_has_one(self):
        self.assertIs(layouts.for_type("PartDesign::LinearPattern"), layouts.RECTANGULAR_PATTERN)
        self.assertIs(layouts.for_type("PartDesign::Draft"), layouts.DRAFT)
        self.assertIs(layouts.for_type("PartDesign::MultiTransform"), layouts.MULTI_TRANSFORM)

    def test_no_direction_or_output_rows(self):
        for layout in (layouts.RECTANGULAR_PATTERN, layouts.DRAFT, layouts.MULTI_TRANSFORM):
            self.assertFalse(layout.directions or layout.outputs)

    def test_a_pattern_reads_count_and_spacing_with_a_flip(self):
        pattern = layouts.RECTANGULAR_PATTERN
        self.assertEqual(pattern.labels["parametersWidgetPlaceholder/labelOccurrences"], "Count")
        self.assertEqual(pattern.labels["parametersWidgetPlaceholder2/labelOccurrences"], "Count")
        self.assertEqual(pattern.size, "parametersWidgetPlaceholder/spinSpacing")
        self.assertIn(("parametersWidgetPlaceholder/spinOccurrences", "Count"), pattern.bar)
        self.assertEqual(pattern.flip, "parametersWidgetPlaceholder/PushButtonReverse")
        self.assertEqual(pattern.lists["parametersWidgetPlaceholder/comboMode"]["Extent"], "Total length")

    def test_draft_reads_pull_direction_faces_angle(self):
        rows = [layouts.DRAFT.labels[label] for label, _field in layouts.DRAFT.top]
        self.assertEqual(rows, ["Pull direction", "Neutral plane", "Faces", "Angle"])
        self.assertEqual(layouts.DRAFT.flip, "checkReverse")

    def test_multi_transform_gets_buttons_for_its_right_click_menu(self):
        self.assertEqual([button for _widget, _action, button in layouts.MULTI_TRANSFORM.actions],
                         ["Mirror", "Rectangular Pattern", "Circular Pattern", "Scale"])

    def test_a_plane_reads_on_and_offset(self):
        plane = layouts.for_type("PartDesign::Plane")
        self.assertIs(plane, layouts.PLANE)
        self.assertEqual([plane.labels[label] for label, _field in plane.top], ["On", "Offset"])
        self.assertEqual(plane.size, "attachmentOffsetZ")
        self.assertIn(("listOfModes",), plane.more)


class BatchEights(unittest.TestCase):
    """Circular Pattern Inventor's way, as Rectangular Pattern (engine batch 8, step 37: the flywheel's spoke windows;
    FreeCAD's panel said Occurrences, Mode, Transform tool shapes)."""

    ONE = "parametersWidgetPlaceholder"

    def test_it_has_one(self):
        self.assertIs(layouts.for_type("PartDesign::PolarPattern"), layouts.CIRCULAR_PATTERN)

    def test_it_reads_count_and_total_angle_with_a_flip(self):
        pattern, one = layouts.CIRCULAR_PATTERN, self.ONE
        self.assertEqual(pattern.labels[f"{one}/labelOccurrences"], "Count")
        self.assertEqual(pattern.labels[f"{one}/labelMode"], "Space by")
        self.assertEqual(pattern.labels[f"{one}/labelLength"], "Total angle")
        self.assertEqual(pattern.labels[f"{one}/labelOffset"], "Angle between")
        self.assertEqual(pattern.lists[f"{one}/comboMode"], {"Total Angle": "Total angle",
                                                             "Angular Spacing": "Angle between"})
        self.assertEqual(pattern.size, f"{one}/spinExtent")
        self.assertEqual(pattern.bar, ((f"{one}/spinOccurrences", "Count"),))
        self.assertEqual(pattern.flip, f"{one}/PushButtonReverse")
        self.assertFalse(pattern.directions or pattern.outputs)

    def test_what_is_copied_is_under_more(self):
        more = [row[0] for row in layouts.CIRCULAR_PATTERN.more]
        self.assertEqual(more[:2], ["radioTransformToolShapes", "radioTransformBody"])
