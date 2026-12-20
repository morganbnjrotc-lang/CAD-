# SPDX-License-Identifier: LGPL-2.1-or-later
"""Rectangular Pattern, Draft and Multi-Transform Inventor's way, in the app (the user, 2026-12-10: "let's make all of
the toolbars more Inventor inspired", batch 3's tools first; studio.viewmodels.feature_layouts, ADR 0039).

The part: a 2 x 2 x 1/2 in block and a 1/2 in square boss on it, in inches.
"""

import unittest
import uuid

import FreeCAD
import FreeCADGui
import Part

import StudioGui
from studio.services import units as unit_service
from studio.services.settings import Settings
from studio.shell import units
from StudioTests.gui.sketch_input import INCH, settle

V = FreeCAD.Vector


class _Part(unittest.TestCase):
    def setUp(self):
        original = Settings().get(unit_service.UNITS)
        self.addCleanup(units.current().set_choice, original)
        units.current().set_choice("inches")
        self.doc = FreeCAD.newDocument("PatternTools" + uuid.uuid4().hex[:8])
        self.addCleanup(self.close)
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        FreeCADGui.ActiveDocument.ActiveView.setActiveObject("pdbody", self.body)
        self.block = self.pad(self.square(0, -1, -1, 2), 0.5, "Block")
        self.boss = self.pad(self.square(0.5, -0.75, -0.75, 0.5), 0.25, "Boss")
        FreeCADGui.getDocument(self.doc.Name).activeView().viewIsometric()
        FreeCADGui.getDocument(self.doc.Name).activeView().fitAll()
        settle(200)

    def square(self, z, x, y, size):
        sketch = self.body.newObject("Sketcher::SketchObject", "Sketch")
        sketch.AttachmentSupport = [(self.body.Origin.OriginFeatures[3], "")]
        sketch.MapMode = "FlatFace"
        sketch.AttachmentOffset = FreeCAD.Placement(V(0, 0, z * INCH), FreeCAD.Rotation())
        corners = [V(x * INCH, y * INCH, 0), V((x + size) * INCH, y * INCH, 0), V((x + size) * INCH, (y + size) * INCH, 0),
                   V(x * INCH, (y + size) * INCH, 0)]
        for a, b in zip(corners, corners[1:] + corners[:1]):
            sketch.addGeometry(Part.LineSegment(a, b))
        return sketch

    def pad(self, sketch, length, name):
        pad = self.body.newObject("PartDesign::Pad", name)
        pad.Profile = sketch
        pad.Length = length * INCH
        self.doc.recompute()
        sketch.Visibility = False
        return pad

    def close(self):
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
        settle(100)
        FreeCAD.closeDocument(self.doc.Name)
        settle(50)

    def start(self, command, *picks):
        FreeCADGui.Selection.clearSelection()
        for obj, sub in picks:
            FreeCADGui.Selection.addSelection(self.doc.Name, obj.Name, sub)
        FreeCADGui.runCommand(command, 0)
        settle(900)
        view_provider = FreeCADGui.ActiveDocument.getInEdit()
        return getattr(view_provider, "Object", None)

    def state(self, name):
        state = StudioGui.widget_state(name)
        self.assertIsNotNone(state, f"no widget {name}")
        return state

    def click(self, name, wait=600):
        self.assertTrue(StudioGui.click_widget(name), f"{name} doesn't show")
        settle(wait)

    def side_face(self, feature):
        """A face of `feature`'s shape on the block's side at y = -1 in."""
        for n, face in enumerate(feature.Shape.Faces, 1):
            if face.Surface.TypeId == "Part::GeomPlane" and abs(face.BoundBox.YMax + INCH) < 1e-6 \
                    and abs(face.BoundBox.YMin + INCH) < 1e-6:
                return f"Face{n}"
        raise AssertionError("no side face")


class RectangularPatternPanel(_Part):
    def open(self):
        pattern = self.start("PartDesign_LinearPattern", (self.boss, ""))
        self.assertEqual(getattr(pattern, "TypeId", None), "PartDesign::LinearPattern")
        StudioGui.set_choice("comboMode", 1)  # Spacing
        settle(400)
        return pattern

    def test_count_and_spacing_and_the_toolbar(self):
        self.open()
        self.assertEqual(self.state("labelOccurrences")["text"], "Count")
        self.assertEqual(self.state("labelMode")["text"], "Space by")
        for name in ("studioExtrudeBar", "studioBarDistance", "studioBarCount", "studioBarFlip", "studioBarOk"):
            self.assertTrue(self.state(name)["visible"], name)
        self.assertIsNone(StudioGui.widget_state("studioDirectionOneWay"), "a pattern has no Direction row")
        self.assertIsNone(StudioGui.widget_state("studioOutputJoin"), "a pattern has no Output row")

    def test_its_icons_are_studios_not_freecads_colored_ones(self):
        """As Circular Pattern's (engine batch 8, step 37): the same widget, the same icons."""
        self.open()
        for name in ("PushButtonReverse", "comboMode"):
            self.assertFalse(self.state(name)["icon_colored"], f"{name}'s icon is FreeCAD's colored one")

    def test_the_toolbars_count_and_spacing_drive_it(self):
        pattern = self.open()
        self.assertTrue(StudioGui.set_field("studioBarCount", 4))
        self.assertTrue(StudioGui.set_field("studioBarDistance", 0.75 * INCH))
        settle(600)
        self.assertEqual(pattern.Occurrences, 4)
        self.assertAlmostEqual(pattern.Offset.Value, 0.75 * INCH, places=6)

    def test_flip_on_the_toolbar(self):
        pattern = self.open()
        before = pattern.Reversed
        self.click("studioBarFlip")
        self.assertNotEqual(pattern.Reversed, before)

    def test_what_is_copied_is_under_more(self):
        self.open()
        self.assertFalse(self.state("radioTransformBody")["visible"])
        self.click("studioExtrudeMoreButton", 300)
        self.assertTrue(self.state("radioTransformBody")["visible"])
        self.assertEqual(self.state("radioTransformBody")["text"], "Pattern the whole part")


class CircularPatternPanel(_Part):
    """Circular Pattern as Rectangular Pattern (engine batch 8, step 37: the flywheel's spoke windows)."""

    def open(self):
        pattern = self.start("PartDesign_PolarPattern", (self.boss, ""))
        self.assertEqual(getattr(pattern, "TypeId", None), "PartDesign::PolarPattern")
        return pattern

    def test_count_and_total_angle_and_the_toolbar(self):
        self.open()
        self.assertEqual(self.state("labelOccurrences")["text"], "Count")
        self.assertEqual(self.state("labelLength")["text"], "Total angle")
        for name in ("studioExtrudeBar", "studioBarDistance", "studioBarCount", "studioBarFlip", "studioBarOk"):
            self.assertTrue(self.state(name)["visible"], name)
        self.assertEqual(self.state("studioBarDistanceLabel")["text"], "Total angle")

    def test_its_icons_are_studios_not_freecads_colored_ones(self):
        """Engine batch 8, step 37: the user saw an icon in FreeCAD's old colors in Circular Pattern."""
        self.open()
        for name in ("PushButtonReverse", "comboMode"):
            self.assertFalse(self.state(name)["icon_colored"], f"{name}'s icon is FreeCAD's colored one")

    def test_the_toolbars_count_and_angle_drive_it(self):
        pattern = self.open()
        self.assertTrue(StudioGui.set_field("studioBarCount", 5))
        self.assertTrue(StudioGui.set_field("studioBarDistance", 180))
        settle(600)
        self.assertEqual(pattern.Occurrences, 5)
        self.assertAlmostEqual(pattern.Angle.Value, 180, places=6)

    def test_a_click_in_the_count_then_a_number_typed_replaces_it(self):
        """The spoke windows: Count clicked, 5 typed, and FreeCAD's 2 became 25 (the 5 went in after it)."""
        pattern = self.open()
        before = pattern.Occurrences
        self.assertTrue(StudioGui.click_into("studioBarCount"), "no Count on the toolbar")
        settle(300)
        StudioGui.type_keys("5")
        settle(300)
        shown = StudioGui.field_text("studioBarCount")
        StudioGui.type_keys("{Tab}")
        settle(600)
        self.assertEqual(pattern.Occurrences, 5, f"Count was {before}, a click in it, 5 typed: {shown!r}")

    def test_what_is_copied_is_under_more(self):
        self.open()
        self.assertFalse(self.state("radioTransformBody")["visible"])
        self.click("studioExtrudeMoreButton", 300)
        self.assertEqual(self.state("radioTransformBody")["text"], "Pattern the whole part")


class DraftPanel(_Part):
    def open(self):
        draft = self.start("PartDesign_Draft", (self.boss, self.side_face(self.boss)))
        self.assertEqual(getattr(draft, "TypeId", None), "PartDesign::Draft")
        return draft

    def test_pull_direction_faces_angle_and_the_toolbar(self):
        self.open()
        self.assertEqual(self.state("buttonLine")["text"], "Pull direction")
        self.assertEqual(self.state("label")["text"], "Angle")
        for name in ("studioExtrudeBar", "studioBarDistance", "studioBarFlip"):
            self.assertTrue(self.state(name)["visible"], name)

    def test_it_hinges_where_the_faces_meet_the_part(self):
        # Engine batch 4: with no neutral plane picked FreeCAD hinged it on the global XY plane, and the solid came out
        # invalid. The face drafted here is the block's front side (y = -1 in): it stands on the block's bottom. Set
        # before FreeCAD's first recompute of it, which otherwise printed "Draft: " in red.
        from StudioTests.console import said_during

        opened = []
        said = said_during(lambda: opened.append(self.open()))
        draft = opened[0]
        self.assertNotIn("Draft:", said)
        settle(400)
        self.assertIsNotNone(draft.NeutralPlane, "no neutral plane set")
        self.assertEqual(draft.NeutralPlane[0], self.boss)
        face = self.boss.Shape.getElement(draft.NeutralPlane[1][0])
        self.assertAlmostEqual(face.BoundBox.ZMax, 0, places=6)
        self.assertAlmostEqual(face.BoundBox.ZMin, 0, places=6)
        self.assertTrue(StudioGui.set_field("studioBarDistance", 3))
        settle(800)
        self.assertTrue(draft.isValid() and draft.Shape.isValid(), draft.getStatusString())

    def test_the_toolbars_angle_and_flip_drive_it(self):
        draft = self.open()
        self.assertTrue(StudioGui.set_field("studioBarDistance", 3))
        settle(600)
        self.assertAlmostEqual(draft.Angle.Value, 3, places=6)
        before = draft.Reversed
        self.click("studioBarFlip")
        self.assertNotEqual(draft.Reversed, before)


class MultiTransformPanel(_Part):
    def test_buttons_add_its_transformations(self):
        multi = self.start("PartDesign_MultiTransform", (self.boss, ""))
        self.assertEqual(getattr(multi, "TypeId", None), "PartDesign::MultiTransform")
        for name in ("studioActionMirror", "studioActionRectangularPattern", "studioActionCircularPattern",
                     "studioActionScale"):
            self.assertTrue(self.state(name)["visible"], name)
        self.click("studioActionRectangularPattern", 900)
        self.assertEqual([t.TypeId for t in multi.Transformations], ["PartDesign::LinearPattern"])


class PlanePanel(_Part):
    """Plane (engine batch 4): what it is on and its offset, the rest under More; the toolbar's offset drives it."""

    def test_on_and_offset_and_the_toolbar(self):
        xy = next(f for f in self.body.Origin.OriginFeatures if f.Role == "XY_Plane")
        plane = self.start("PartDesign_Plane", (xy, ""))
        self.assertEqual(getattr(plane, "TypeId", None), "PartDesign::Plane")
        self.assertEqual(self.state("labelOffsetZ")["text"], "Offset")
        self.assertFalse(self.state("listOfModes")["visible"], "FreeCAD's modes are under More")
        self.assertTrue(StudioGui.set_field("studioBarDistance", 4.25 * INCH))
        settle(600)
        FreeCADGui.Control.activeTaskDialog().accept()
        settle(600)
        self.assertAlmostEqual(plane.Placement.Base.z, 4.25 * INCH, places=6)
