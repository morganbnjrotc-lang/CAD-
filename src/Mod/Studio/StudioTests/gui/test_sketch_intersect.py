# SPDX-License-Identifier: LGPL-2.1-or-later
"""Intersect in a sketch opened sliced (studio.shell.sketching, engine batch 8).

Studio opens sketches sliced at their plane, what is in front of it hidden (Inventor's Slice Graphics; engine batch
4). Intersect puts a dot where something crosses the sketch's plane, so what it is for runs out of the plane: the
exhaust's 3D spline left the head's side toward the viewer, the slice hid it, and the click for Intersect landed on
the plane under it. While Intersect is on the slice is lifted; it comes back when the tool ends.
"""

import FreeCAD
import FreeCADGui

from StudioTests.gui.sketch_input import INCH, SketchInput, settle

V = FreeCAD.Vector


class IntersectInFront(SketchInput):
    def setUp(self):
        super().setUp()
        path = self.doc.addObject("Part::Line", "Path")  # from (1, 1) on the sketch up toward the viewer
        path.X1, path.Y1, path.Z1 = INCH, INCH, 0
        path.X2, path.Y2, path.Z2 = 2 * INCH, INCH, INCH
        self.doc.recompute()
        if not self.sketch.ViewObject.SectionView:
            FreeCADGui.runCommand("Sketcher_ViewSection", 0)  # sliced, as Studio opens new sketches
            settle(200)
        self.assertTrue(self.sketch.ViewObject.SectionView, "the sketch sliced")

    def start(self, command):
        from studio.shell import app

        app.command_service().run(command)
        settle(250)

    def dots(self):
        return [(round(g.X / INCH, 4), round(g.Y / INCH, 4)) for g in self.sketch.ExternalGeo
                if g.TypeId == "Part::GeomPoint"]

    def test_intersect_takes_a_path_in_front_of_the_sketch(self):
        self.start("Sketcher_Intersection")
        self.assertFalse(self.sketch.ViewObject.SectionView, "the slice lifted while Intersect is on")
        self.click(1.5, 1.0)  # on the path, half an inch in front of the plane
        settle(300)
        self.assertIn((1.0, 1.0), self.dots(), "a dot where the path leaves the plane")

    def test_the_slice_comes_back_when_it_ends(self):
        self.start("Sketcher_Intersection")
        self.type("{Escape}")
        settle(600)
        self.assertTrue(self.sketch.ViewObject.SectionView, "sliced again")

    def test_project_keeps_the_slice(self):
        """Project picks the edges at and behind the plane (batch 4: a section through the head, under its front
        half): the slice stays."""
        self.start("Sketcher_Projection")
        self.assertTrue(self.sketch.ViewObject.SectionView)
        self.type("{Escape}")
        settle(300)

    def test_the_display_menus_section_view_is_the_slice(self):
        """Engine batch 11, the user: "I can't find Section View": looked for under Display."""
        from studio.shell import display

        menu = display.current()
        for on in (False, True):
            menu.section_action.trigger()
            settle(200)
            self.assertEqual(self.sketch.ViewObject.SectionView, on)
            self.assertEqual(menu.section_action.isChecked(), on)
