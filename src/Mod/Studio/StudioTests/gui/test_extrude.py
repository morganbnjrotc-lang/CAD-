# SPDX-License-Identifier: LGPL-2.1-or-later
"""Extruding a sketch (PLAN 3.5): select it, press E, type or drag the length.

E runs Part Design's Pad, whose panel opens with the length's number selected and a drag arrow in the 3D
view. These tests type into that panel the way the user would (StudioGui's C++ helpers; Python wrappers
of FreeCAD's panels make FreeCAD abort at exit, docs/BASELINE.md).
"""

import unittest
import uuid

import FreeCAD
import FreeCADGui
import Part

import StudioGui
from StudioTests.gui.sketch_input import INCH, settle
from studio.services import units as unit_service
from studio.services.settings import Settings
from studio.shell import units


class Extruding(unittest.TestCase):
    """A body with a 3 in circle sketched on its XY plane, in inches; `extrude` types into Pad's panel."""

    def setUp(self):
        original = Settings().get(unit_service.UNITS)
        self.addCleanup(units.current().set_choice, original)
        units.current().set_choice("inches")
        self.doc = FreeCAD.newDocument("Extrude" + uuid.uuid4().hex[:8])
        self.addCleanup(self.close)
        body = self.doc.addObject("PartDesign::Body", "Body")
        self.sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        self.sketch.AttachmentSupport = [(body.Origin.OriginFeatures[3], "")]  # the XY plane
        self.sketch.MapMode = "FlatFace"
        self.sketch.addGeometry(Part.Circle(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 3 * INCH))
        self.doc.recompute()

    def close(self):
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
        settle(100)
        FreeCAD.closeDocument(self.doc.Name)
        settle(50)

    def extrude(self, keys):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.sketch)
        FreeCADGui.runCommand("PartDesign_Pad", 0)
        settle(500)
        StudioGui.focus_field("lengthEdit")  # as the panel does when it opens (its own focus is queued)
        settle(100)
        StudioGui.type_keys(keys)
        settle(500)
        return next(o for o in self.doc.Objects if o.TypeId == "PartDesign::Pad")


class TypedLength(Extruding):
    def test_a_typed_length_in_inches(self):
        pad = self.extrude("1.5{Return}")
        self.assertAlmostEqual(pad.Length.Value, 1.5 * INCH, places=6)
        self.assertFalse(FreeCADGui.Control.activeDialog(), "Return should finish the extrude")

    def test_a_length_typed_with_a_unit_is_converted(self):
        # The panel selects only the number ("0.39| in|"): "20 mm" made "20 mm in", which Return ignored.
        pad = self.extrude("20 mm{Return}")
        self.assertAlmostEqual(pad.Length.Value, 20, places=6)
        self.assertFalse(FreeCADGui.Control.activeDialog(), "Return should finish the extrude")


class FinishOrCancel(Extruding):
    """While Extrude's panel is open the toolbar showed the tools for an empty selection; now it finishes
    or cancels the panel (PLAN 3.5)."""

    def open_extrude(self):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.sketch)
        FreeCADGui.runCommand("PartDesign_Pad", 0)
        settle(500)

    def toolbar_action(self, label):
        from studio.shell import window

        actions = {a.text(): a for a in window.current().tools.actions()}
        self.assertIn(label, actions, f"toolbar shows {list(actions)}")
        return actions[label]

    def pads(self):
        return [o for o in self.doc.Objects if o.TypeId == "PartDesign::Pad"]

    def test_the_toolbar_shows_finish_and_cancel(self):
        from studio.shell import window

        self.open_extrude()
        self.assertEqual([a.text() for a in window.current().tools.actions()], ["Finish", "Cancel"])

    def test_finish_keeps_the_extrude(self):
        self.open_extrude()
        self.toolbar_action("Finish").trigger()
        settle(500)
        self.assertFalse(FreeCADGui.Control.activeDialog(), "Finish should close the panel")
        self.assertEqual(len(self.pads()), 1)
        self.assertGreater(self.pads()[0].Shape.Volume, 0)

    def test_finish_keeps_a_size_still_being_typed(self):
        """Engine batch 6, step 29, found in the checking (2026-12-15): 1/8 typed into Shell's Thickness and
        Finish clicked made the shell FreeCAD's 0.05 in thick. Finish isn't a button that takes the keyboard,
        so the box never heard the typing was done."""
        body = self.sketch.getParentGeoFeatureGroup()
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = self.sketch
        pad.Length = 2 * INCH
        self.doc.recompute()
        faces = pad.Shape.Faces
        top = max(range(len(faces)), key=lambda i: faces[i].CenterOfMass.z)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.doc.Name, pad.Name, f"Face{top + 1}")
        FreeCADGui.runCommand("PartDesign_Thickness", 0)
        settle(800)
        StudioGui.focus_field("Value")
        settle(100)
        StudioGui.type_keys("1/8")
        settle(300)
        self.toolbar_action("Finish").trigger()
        settle(800)
        self.assertFalse(FreeCADGui.Control.activeDialog(), "Finish should close the panel")
        shell = next(o for o in self.doc.Objects if o.TypeId == "PartDesign::Thickness")
        self.assertAlmostEqual(shell.Value.Value / INCH, 1 / 8, places=6)

    def test_cancel_takes_the_extrude_away(self):
        self.open_extrude()
        self.toolbar_action("Cancel").trigger()
        settle(500)
        self.assertFalse(FreeCADGui.Control.activeDialog(), "Cancel should close the panel")
        self.assertEqual(self.pads(), [])


class StaysInStudio(Extruding):
    """Part Design asks to switch to its workbench when its panel opens. Studio came straight back, and
    the round trip took the window out of full screen (maximized: the user's report)."""

    def test_extruding_keeps_the_window_maximized(self):
        main = FreeCADGui.getMainWindow()
        if not main.isMaximized():
            self.addCleanup(main.showNormal)
            main.showMaximized()
            settle(300)
        self.assertTrue(main.isMaximized(), "precondition: the window is maximized")
        switches = []
        main.workbenchActivated.connect(switches.append)
        self.addCleanup(main.workbenchActivated.disconnect, switches.append)

        self.extrude("0.75{Return}")

        self.assertEqual(switches, [], "extruding switched workbench")
        self.assertTrue(main.isMaximized(), "extruding took the window out of full screen")
