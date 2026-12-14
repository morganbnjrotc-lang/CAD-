# SPDX-License-Identifier: LGPL-2.1-or-later
"""Revolve and Revolve Cut Inventor's way, in the app (the user, 2026-12-10: "let's make all of the toolbars more Inventor
inspired", every tool like Extrude, batch 3's first; studio.viewmodels.feature_layouts.REVOLVE).

Its panel reads Direction, Axis, Extents, Angle, then Output (Join, Cut, Intersect) and More, with the toolbar in
the 3D view, as Extrude's. Join, Cut and Intersect are Revolve, Revolve Cut and Revolve Cut's Common.
"""

import FreeCAD
import FreeCADGui
import Part

import StudioGui
from StudioTests.gui.sketch_input import INCH, settle
from StudioTests.gui.test_extrude import Extruding

V = FreeCAD.Vector
REVOLUTION, GROOVE = "PartDesign::Revolution", "PartDesign::Groove"


def rectangle(sketch, x0, z0, x1, z1):
    corners = [V(x0 * INCH, z0 * INCH, 0), V(x1 * INCH, z0 * INCH, 0), V(x1 * INCH, z1 * INCH, 0), V(x0 * INCH, z1 * INCH, 0)]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        sketch.addGeometry(Part.LineSegment(a, b))


class _Revolving(Extruding):
    """A block (from Extruding's circle, 1 in down), and a ring's profile beside the Z axis sketched on XZ."""

    def setUp(self):
        super().setUp()
        self.body = self.sketch.getParentGeoFeatureGroup()
        self.block = self.body.newObject("PartDesign::Pad", "Block")
        self.block.Profile = self.sketch
        self.block.Length = 1 * INCH
        self.block.Reversed = True  # down from the XY plane: z -1..0
        self.profile = self.body.newObject("Sketcher::SketchObject", "Ring")
        self.profile.AttachmentSupport = [(next(f for f in self.body.Origin.OriginFeatures if f.Role == "XZ_Plane"), "")]
        self.profile.MapMode = "FlatFace"
        rectangle(self.profile, 1, -0.25, 1.5, 0.25)  # half in the block, half above it
        self.doc.recompute()

    def open_revolve(self):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.profile)
        FreeCADGui.runCommand("PartDesign_Revolution", 0)
        settle(900)
        view_provider = FreeCADGui.ActiveDocument.getInEdit()
        return getattr(view_provider, "Object", None)

    def in_edit(self):
        view_provider = FreeCADGui.ActiveDocument.getInEdit()
        return getattr(view_provider, "Object", None)

    def state(self, name):
        state = StudioGui.widget_state(name)
        self.assertIsNotNone(state, f"no widget {name}")
        return state

    def click(self, name, wait=500):
        self.assertTrue(StudioGui.click_widget(name), f"{name} doesn't show")
        settle(wait)


class RevolvePanel(_Revolving):
    def test_direction_axis_extents_angle_output_and_more(self):
        revolve = self.open_revolve()
        self.assertEqual(revolve.TypeId, REVOLUTION)
        self.assertIn("Revolve", StudioGui.task_titles())
        for name in ("studioDirectionOneWay", "axis", "changeMode", "revolveAngle", "studioOutputJoin",
                     "studioOutputCut", "studioExtrudeMoreButton"):
            self.assertTrue(self.state(name)["visible"], name)
        self.assertEqual(self.state("textLabel1")["text"], "Axis")
        self.assertEqual(self.state("textLabelMode")["text"], "Extents")
        self.assertEqual(self.state("labelAngle")["text"], "Angle")
        self.assertTrue(self.state("studioOutputJoin")["checked"])
        for name in ("sidesMode", "checkBoxReversed", "startMode"):
            self.assertFalse(self.state(name)["visible"], name)

    def test_symmetric(self):
        revolve = self.open_revolve()
        self.click("studioDirectionSymmetric")
        self.assertEqual(revolve.SideType, "Symmetric")

    def test_the_toolbars_angle_drives_it(self):
        revolve = self.open_revolve()
        self.assertTrue(self.state("studioExtrudeBar")["visible"])
        self.assertTrue(StudioGui.set_field("studioBarDistance", 90))
        settle(400)
        self.assertAlmostEqual(revolve.Angle.Value, 90, places=6)
        self.assertIn("90", StudioGui.field_text("revolveAngle"))


class RevolveStart(_Revolving):
    """On a sketch its up-and-down axis runs through, Revolve opens on one that works, with no error (the user's notes
    on engine batch 5, POLISH #84: "error when I start the revolve"; studio.services.revolve_axis)."""

    def test_opens_on_the_axis_that_works(self):
        journal = self.body.newObject("Sketcher::SketchObject", "Journal")
        journal.AttachmentSupport = self.profile.AttachmentSupport
        journal.MapMode = "FlatFace"
        rectangle(journal, -1, 0, 1, 0.25)  # across the up-and-down axis, on the sideways one
        self.doc.recompute()
        self.profile = journal
        revolve = self.open_revolve()
        self.assertEqual(list(revolve.ReferenceAxis[1]), ["H_Axis"])
        self.assertTrue(revolve.isValid(), revolve.getStatusString())
        self.assertEqual(self.state("axis")["text"], "Horizontal sketch axis")


class RevolveOutput(_Revolving):
    def test_cut_puts_a_revolve_cut_in_its_place_with_its_angle_and_axis(self):
        self.open_revolve()
        StudioGui.set_field("revolveAngle", 180)
        settle(300)
        axis = self.state("axis")["text"]
        self.click("studioOutputCut", 1800)
        cut = self.in_edit()
        self.assertEqual(getattr(cut, "TypeId", None), GROOVE)
        self.assertAlmostEqual(cut.Angle.Value, 180, places=6)
        self.assertEqual(self.state("axis")["text"], axis)
        self.assertTrue(self.state("studioOutputCut")["checked"])
        self.assertEqual([o.TypeId for o in self.doc.Objects if o.TypeId in (REVOLUTION, GROOVE)], [GROOVE])

    def test_intersect(self):
        self.open_revolve()
        self.click("studioOutputIntersect", 1800)
        cut = self.in_edit()
        self.assertEqual(getattr(cut, "TypeId", None), GROOVE)
        self.assertEqual(cut.Operation, "Common")
