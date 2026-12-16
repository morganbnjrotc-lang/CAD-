# SPDX-License-Identifier: LGPL-2.1-or-later
"""Extrude and Cut Inventor's way, in the app (engine batch 1; StudioGui's ExtrudeTools and
studio.shell.extrude_direction).

The user, 2026-12-07: "take some inspiration from Inventor's extrude toolbar for how this one should look and work".
The panel reads Direction, Extents, Distance, then Output (Join, Cut, Intersect) and More; a toolbar in the 3D view
holds the same (the user's pick). The deck plate, flipped down into the open crankcase, had become a cut on its own
("it wasn't showing what was to be extruded"): a Join the user picks stays a Join.

Clicks are real presses and releases (StudioGui.click_widget); the widgets are read through StudioGui (Python
wrappers of FreeCAD's panels make FreeCAD abort at exit).
"""

import math

import FreeCAD
import FreeCADGui
import Part

import StudioGui
from StudioTests.gui.sketch_input import INCH, settle
from StudioTests.gui.test_extrude import Extruding

PAD, POCKET = "PartDesign::Pad", "PartDesign::Pocket"


class _Tools(Extruding):
    def open_extrude(self, sketch=None):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(sketch or self.sketch)
        FreeCADGui.runCommand("PartDesign_Pad", 0)
        settle(800)
        return self.in_edit()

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


class InventorPanel(_Tools):
    def test_direction_extents_distance_output_and_more(self):
        self.open_extrude()
        for name in ("studioDirectionOneWay", "studioDirectionFlipped", "studioDirectionSymmetric",
                     "studioDirectionTwoWays", "changeMode", "lengthEdit", "studioOutputJoin", "studioOutputCut",
                     "studioOutputIntersect", "studioExtrudeMoreButton"):
            self.assertTrue(self.state(name)["visible"], name)
        self.assertTrue(self.state("studioDirectionOneWay")["checked"])
        self.assertTrue(self.state("studioOutputJoin")["checked"])
        self.assertEqual(self.state("textLabel1")["text"], "Extents")
        self.assertEqual(self.state("changeMode")["text"], "Distance")
        self.assertEqual(self.state("labelLength")["text"], "Distance")

    def test_what_the_buttons_replace_and_more_are_out_of_the_way(self):
        self.open_extrude()
        for name in ("sidesMode", "checkBoxReversed", "startMode", "taperEdit", "groupBox"):
            self.assertFalse(self.state(name)["visible"], name)

    def test_more_shows_start_taper_and_direction(self):
        self.open_extrude()
        self.click("studioExtrudeMoreButton", 200)
        for name in ("startMode", "taperEdit", "groupBox"):
            self.assertTrue(self.state(name)["visible"], name)

    def test_flipped(self):
        pad = self.open_extrude()
        self.click("studioDirectionFlipped")
        self.assertTrue(pad.Reversed)
        self.assertTrue(self.state("studioDirectionFlipped")["checked"])
        self.assertTrue(self.state("studioBarDirectionFlipped")["checked"])

    def test_symmetric_and_two_distances(self):
        pad = self.open_extrude()
        self.click("studioDirectionSymmetric")
        self.assertEqual(pad.SideType, "Symmetric")
        self.click("studioBarDirectionTwoWays")
        self.assertEqual(pad.SideType, "Two sides")
        self.assertTrue(self.state("lengthEdit2")["visible"])
        self.assertEqual(self.state("labelLength")["text"], "Distance A")
        self.assertEqual(self.state("labelLength2")["text"], "Distance B")


class ViewToolbar(_Tools):
    def test_it_shows_in_the_view_left_of_the_tasks_panel(self):
        self.open_extrude()
        settle(800)  # the Tasks panel slides in
        x, y, width, height = self.state("studioExtrudeBar")["rect"]
        self.assertTrue(self.state("studioExtrudeBar")["visible"])
        panel = StudioGui.widget_state("OverlayRight")
        if panel is not None and panel["visible"]:
            self.assertLessEqual(x + width, panel["rect"][0])
        self.assertGreater(width, 200)
        self.assertGreater(y, 400)  # at the bottom of the view, not on the toolbar

    def test_in_a_narrow_window_it_keeps_clear_of_the_tasks_panel(self):
        # CI's window (2026-12-10): one row ran on under the Tasks panel (its right end at 701 px, the panel at 604)
        main = FreeCADGui.getMainWindow()
        was_maximized, size = main.isMaximized(), main.size()

        def put_back():
            main.showMaximized() if was_maximized else (main.showNormal(), main.resize(size))
            settle(300)

        self.addCleanup(put_back)
        main.showNormal()
        main.resize(1000, 720)
        settle(500)
        self.open_extrude()
        settle(800)
        bar = self.state("studioExtrudeBar")
        panel = StudioGui.widget_state("OverlayRight")
        self.assertTrue(panel is not None and panel["visible"])
        x, _y, width, height = bar["rect"]
        self.assertLessEqual(x + width, panel["rect"][0])
        for name in ("studioBarDistance", "studioBarOk", "studioBarCancel", "studioBarOutputCut"):
            self.assertTrue(self.state(name)["visible"], name)

    def test_it_goes_with_the_panel(self):
        self.open_extrude()
        FreeCADGui.Control.activeTaskDialog().reject()
        settle(500)
        state = StudioGui.widget_state("studioExtrudeBar")
        self.assertTrue(state is None or not state["visible"])

    def test_its_distance_drives_the_extrude(self):
        pad = self.open_extrude()
        self.assertTrue(StudioGui.set_field("studioBarDistance", 2 * INCH))
        settle(400)
        self.assertAlmostEqual(pad.Length.Value, 2 * INCH, places=6)
        self.assertEqual(StudioGui.field_text("lengthEdit"), "2.00 in")

    def test_a_distance_typed_in_the_panel_shows_on_it(self):
        self.open_extrude()
        StudioGui.focus_field("lengthEdit")
        StudioGui.type_keys("1.5{Tab}")  # FreeCAD's box takes what is typed on Tab or Enter
        settle(300)
        self.assertEqual(StudioGui.field_text("studioBarDistance"), "1.50 in")

    def test_a_fraction_typed_on_it_and_enter(self):
        # Its box took "2" as the first key went in, the panel echoed it back as "2.00 in" under the keys still
        # coming, and " 1/2" went into that: the plate came out 2 in (engine batch 2's check)
        self.open_extrude()
        StudioGui.focus_field("studioBarDistance")
        StudioGui.type_keys("2 1/2{Return}")
        settle(800)
        self.assertFalse(FreeCADGui.Control.activeDialog(), "Enter on the toolbar should finish")
        pad = next(o for o in self.doc.Objects if o.TypeId == PAD)
        self.assertAlmostEqual(pad.Length.Value, 2.5 * INCH, places=6)

    def test_the_wheel_steps_a_fraction_being_typed_by_64ths(self):
        pad = self.open_extrude()
        StudioGui.focus_field("lengthEdit")
        StudioGui.type_keys("1 1/4")
        StudioGui.wheel_field("lengthEdit", 1)
        settle(300)
        self.assertEqual(StudioGui.field_text("lengthEdit"), "1 17/64 in")
        self.assertAlmostEqual(pad.Length.Value, (1 + 17 / 64) * INCH, places=6)

    def test_ok_on_it_finishes(self):
        pad = self.open_extrude()
        self.click("studioBarOk", 600)
        self.assertFalse(FreeCADGui.Control.activeDialog())
        self.assertIsNotNone(self.doc.getObject(pad.Name))

    def test_its_distance_goes_with_the_panels(self):
        self.open_extrude()
        self.assertTrue(StudioGui.set_choice("changeMode", 1))  # to the last face: no distance
        settle(300)
        self.assertFalse(self.state("studioBarDistance")["visible"])


def fill_history(doc, obj, steps=22):
    """More undo steps than FreeCAD keeps (20): a document worked on for a while, as the user's engine was."""
    for n in range(steps):
        doc.openTransaction(f"Rename {n}")
        obj.Label = f"{obj.Name} {n}"
        doc.commitTransaction()


class Output(_Tools):
    """A block under the sketch's plane and a 1 in circle sketched on its top: an extrude flipped goes into it."""

    def setUp(self):
        super().setUp()
        body = self.sketch.getParentGeoFeatureGroup()
        self.block = body.newObject(PAD, "Block")
        self.block.Profile = self.sketch
        self.block.Length = 1 * INCH
        self.block.Reversed = True  # down from the XY plane
        self.top = body.newObject("Sketcher::SketchObject", "Top")
        self.top.AttachmentSupport = [(body.Origin.OriginFeatures[3], "")]
        self.top.MapMode = "FlatFace"
        self.top.addGeometry(Part.Circle(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 1 * INCH))
        self.doc.recompute()

    def made(self):
        return [o for o in self.doc.Objects if o.TypeId in (PAD, POCKET) and o is not self.block]

    def test_a_join_flipped_into_the_part_stays_a_join(self):  # the deck plate
        self.open_extrude(self.top)
        self.click("studioDirectionFlipped", 1500)
        self.assertEqual(self.in_edit().TypeId, POCKET)  # into the part: a cut, Fusion's way
        self.assertTrue(self.state("studioOutputCut")["checked"])
        self.click("studioOutputJoin", 1500)
        pad = self.in_edit()
        self.assertEqual(pad.TypeId, PAD)
        self.assertTrue(pad.Reversed)  # still down, into the part
        self.assertTrue(self.state("studioDirectionFlipped")["checked"])
        self.click("studioBarOk", 800)
        self.assertFalse(FreeCADGui.Control.activeDialog())
        made = self.made()
        self.assertEqual([(o.TypeId, o.Reversed) for o in made], [(PAD, True)])

    def test_a_join_picked_stays_a_join_when_edited_later(self):
        self.open_extrude(self.top)
        self.click("studioDirectionFlipped", 1500)  # becomes a cut, Fusion's way
        self.click("studioOutputJoin", 1500)  # the user's pick
        self.click("studioBarOk", 800)
        pad = self.made()[0]
        pad.ViewObject.doubleClicked()  # as the user opens it again: FreeCAD makes an undo step for the edit
        settle(800)
        StudioGui.focus_field("lengthEdit")
        StudioGui.type_keys("0.5{Return}")
        settle(1200)
        self.assertFalse(FreeCADGui.Control.activeDialog())
        self.assertEqual([(o.TypeId, round(o.Length.Value / INCH, 6)) for o in self.made()], [(PAD, 0.5)])

    def test_cut_puts_a_cut_in_its_place_with_its_distance(self):
        self.open_extrude(self.top)
        StudioGui.set_field("lengthEdit", 0.5 * INCH)
        settle(300)
        self.click("studioOutputCut", 1500)
        cut = self.in_edit()
        self.assertEqual(cut.TypeId, POCKET)
        self.assertAlmostEqual(cut.Length.Value, 0.5 * INCH, places=6)
        self.assertTrue(self.state("studioOutputCut")["checked"])
        self.assertEqual([o.TypeId for o in self.made()], [POCKET])

    def test_cut_picked_on_the_parts_face_cuts_into_it(self):
        # Engine batch 6, step 28 (POLISH #95): the rod's pocket, a sketch on its front face, Extrude (out of the face),
        # Output Cut, 1/16: the cut kept the extrude's way, out of the face, and cut nothing. Inventor's Cut goes in.
        self.open_extrude(self.top)
        StudioGui.set_field("lengthEdit", 0.5 * INCH)
        settle(300)
        self.click("studioOutputCut", 1500)
        cut = self.in_edit()
        self.assertEqual(cut.TypeId, POCKET)
        self.click("studioBarOk", 800)
        self.assertFalse(FreeCADGui.Control.activeDialog())
        self.doc.recompute()
        removed = self.block.Shape.Volume - cut.Shape.Volume
        self.assertAlmostEqual(removed / INCH ** 3, math.pi * 0.5, places=3)  # 1 in round, 1/2 in deep

    def test_intersect_picked_on_the_parts_face_keeps_whats_inside_it(self):
        self.open_extrude(self.top)
        StudioGui.set_field("lengthEdit", 0.5 * INCH)
        settle(300)
        self.click("studioOutputIntersect", 1500)
        common = self.in_edit()
        self.assertEqual(common.TypeId, POCKET)
        self.click("studioBarOk", 800)
        self.doc.recompute()
        self.assertTrue(common.isValid())
        self.assertAlmostEqual(common.Shape.Volume / INCH ** 3, math.pi * 0.5, places=3)

    def test_intersect(self):
        self.open_extrude(self.top)
        self.click("studioOutputIntersect", 1500)
        cut = self.in_edit()
        self.assertEqual(cut.TypeId, POCKET)
        self.assertEqual(cut.Operation, "Common")
        self.assertTrue(self.state("studioOutputIntersect")["checked"])

    def test_cut_with_a_full_undo_history(self):
        # Engine batch 2 (the user's journal): Cut finished the extrude at 1 in and stopped there. Studio told the
        # extrude's step was the last one by counting undo steps, and FreeCAD keeps 20: past that the count stays.
        fill_history(self.doc, self.top)
        self.open_extrude(self.top)
        self.click("studioOutputCut", 1500)
        self.assertEqual(getattr(self.in_edit(), "TypeId", None), POCKET)
        self.assertEqual([o.TypeId for o in self.made()], [POCKET])

    def test_cut_then_intersect_is_the_same_cut(self):
        self.open_extrude(self.top)
        self.click("studioOutputCut", 1500)
        cut = self.in_edit()
        self.click("studioOutputIntersect", 600)
        self.assertIs(self.in_edit(), cut)
        self.assertEqual(cut.Operation, "Common")
