# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawing in a sketch the way the user's engine batch 3 (2026-12-11) asked, with synthetic input
(StudioTests/gui/sketch_input.py):

- Line goes on from where the last line ended, like AutoCAD's, Fusion's and Inventor's, until the shape closes or
  Escape ("the line tool should continue point to point until a complete section of the sketch or the user hits
  escape"). FreeCAD's Line drew one piece per two clicks.
- A Point typed onto a spot it snaps to (a round's center) is held by the snap alone: FreeCAD's Point added the typed
  x and y as well, a constraint too many.
- Fillet takes its radius typed while it's on, Inventor's way, and dimensions the round itself; the next rounds of
  the same go are Equal to the first. FreeCAD's guessed a fifth of the shorter side, tiny on short sides and hard
  to click for its Dimension ("you never have to ask if you feel like something is too hard to click").
"""

import math

import FreeCAD
import FreeCADGui
import Part
import Sketcher
import StudioGui

from StudioTests.gui.sketch_input import INCH, SketchInput, settle


class Lines(SketchInput):
    def ends(self, geo_id):
        line = self.sketch.Geometry[geo_id]
        return ((round(line.StartPoint.x / INCH, 3), round(line.StartPoint.y / INCH, 3)),
                (round(line.EndPoint.x / INCH, 3), round(line.EndPoint.y / INCH, 3)))

    def joined(self, first, second):
        """Is `second`'s start held on `first`'s end?"""
        for c in self.sketch.Constraints:
            if c.Type == "Coincident" and {(c.First, c.FirstPos), (c.Second, c.SecondPos)} == {(first, 2), (second, 1)}:
                return True
        return False

    def lines(self):
        return [g for g in self.sketch.Geometry if g.TypeId == "Part::GeomLineSegment"]

    def assertNear(self, got, wanted, msg):
        """A clicked spot: within a few pixels (the view shows 8 in in some 600-800 px)."""
        self.assertTrue(all(abs(g - w) < 0.05 for g, w in zip(got, wanted)), f"{msg}: {got}, not {wanted}")

    def test_the_next_line_starts_where_the_last_one_ended(self):
        self.tool("Sketcher_CreateLine")
        self.click(0.5, 0.5)
        self.click(2, 0.5)
        self.click(2, 1.5)
        self.finish()
        self.assertEqual(len(self.lines()), 2, "a third click didn't draw on from the first line's end")
        self.assertEqual(self.ends(1)[0], self.ends(0)[1])
        self.assertTrue(self.joined(0, 1), f"not joined: {self.kinds()}")

    def test_typed_lines_go_on_from_each_end_and_close(self):
        self.tool("Sketcher_CreateLine")
        self.move(2, 2)
        self.type("0.5{Tab}0.5{Return}")  # where it starts
        self.move(2, 0.6)
        self.type("1.5{Tab}0{Return}")  # length, angle
        self.move(2.1, 1.5)
        self.type("1{Tab}90{Return}")
        self.move(1.5, 1.6)
        self.type("1.5{Tab}180{Return}")
        self.click(0.5, 0.5)  # back on the start: closed
        self.finish()
        self.assertEqual(len(self.lines()), 4)
        self.assertEqual([self.ends(i) for i in range(4)],
                         [((0.5, 0.5), (2.0, 0.5)), ((2.0, 0.5), (2.0, 1.5)), ((2.0, 1.5), (0.5, 1.5)),
                          ((0.5, 1.5), (0.5, 0.5))])
        for i in range(3):
            self.assertTrue(self.joined(i, i + 1), f"line {i + 1} isn't joined to line {i}")
        self.assertEqual(self.sketch.solve(), 0)
        self.assertEqual(self.sketch.DoF, 0, "the typed shape isn't fully placed")
        self.assertFalse(self.sketch.RedundantConstraints, self.kinds())
        self.assertFalse(self.sketch.ConflictingConstraints, self.kinds())

    def test_a_closed_shape_ends_the_chain(self):
        self.tool("Sketcher_CreateLine")
        for x, y in ((0.5, 0.5), (2, 0.5), (2, 1.5), (0.5, 0.5)):
            self.click(x, y)
        self.click(3, 0.5)  # starts a new line
        self.click(3.5, 1.2)
        self.finish()
        self.assertEqual(len(self.lines()), 4)
        self.assertNear(self.ends(3)[0], (3.0, 0.5), "the line after a closed shape went on from it")
        self.assertFalse(self.joined(2, 3))

    def test_a_line_ending_on_a_centre_goes_on(self):
        # A circle's center, or the origin, is no shape's end: nothing closes there (batch 4's chamber goes from
        # its arc's start to its center and on up the axis).
        self.sketch.addGeometry(Part.Circle(FreeCAD.Vector(2 * INCH, INCH, 0), FreeCAD.Vector(0, 0, 1), 0.5 * INCH))
        self.doc.recompute()
        settle(100)
        self.tool("Sketcher_CreateLine")
        self.click(0.5, 0.5)
        self.click(2, 1)  # the circle's center: it snaps
        self.click(2.2, 2.4)
        self.click(0, 0)  # the origin
        self.click(-0.5, 1.5)
        self.finish()
        self.assertEqual(len(self.lines()), 4, "the chain stopped on a center or the origin")
        self.assertTrue(self.joined(1, 2) and self.joined(2, 3))

    def test_no_size_boxes_left_behind(self):
        # Engine batch 4's pictures: typed lines, Escape, then Arc, and the Line's boxes stayed in the view. They go
        # once Qt deletes what it was asked to later, which is when the app's own event loop next runs: a test (or a
        # step script) waiting in loops of its own never gets there, so it is done here as the app would.
        import StudioGui
        from PySide import QtCore, QtWidgets

        self.tool("Sketcher_CreateLine")
        self.move(2, 2)
        self.type("0.5{Tab}0.5{Return}")
        self.move(2, 0.6)
        self.type("1.5{Tab}0{Return}")
        self.move(2.1, 1.5)
        self.type("1{Tab}90{Return}")
        self.type("{Escape}")
        self.tool("Sketcher_CreateArc")
        self.move(1, 1)  # as a user's pointer does: the Arc's boxes show and take the keys (finish() needs them)
        self.finish()
        self.finish()
        settle(300)
        QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        settle(100)
        import SketcherGui

        self.assertFalse(SketcherGui.isSketchToolActive(), "Escape left a tool on")
        self.assertEqual(StudioGui.view_boxes(), [], "size boxes left in the view")

    def test_escape_ends_the_chain_and_the_tool_stays(self):
        self.tool("Sketcher_CreateLine")
        self.click(0.5, 0.5)
        self.click(2, 0.5)
        self.type("{Escape}")  # ends this line's chain; Line is still on
        self.click(0.5, 1.5)
        self.click(2, 1.5)
        self.finish()
        self.assertEqual(len(self.lines()), 2, "Escape left the tool, or the chain went on")
        self.assertNear(self.ends(1)[0], (0.5, 1.5), "the line after Escape went on from the last")
        self.assertFalse(self.joined(0, 1))


class Points(SketchInput):
    def round_at_1_1(self):
        """A quarter-inch circle centered at (1, 1) in, fully placed."""
        self.sketch.addGeometry(Part.Circle(FreeCAD.Vector(INCH, INCH, 0), FreeCAD.Vector(0, 0, 1), 0.25 * INCH))
        self.sketch.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, 0, 3, INCH))
        self.sketch.addConstraint(Sketcher.Constraint("DistanceY", -1, 1, 0, 3, INCH))
        self.sketch.addConstraint(Sketcher.Constraint("Radius", 0, 0.25 * INCH))
        self.doc.recompute()
        settle(100)

    def test_a_point_typed_on_a_snapped_center_is_not_held_twice(self):
        self.round_at_1_1()
        self.tool("Sketcher_CreatePoint")
        self.move(1, 1)  # on the round's center: it snaps there
        self.type("1{Tab}1{Return}")
        self.finish()
        self.assertEqual(len(self.sketch.Geometry), 2)
        point = self.sketch.Geometry[1]
        self.assertAlmostEqual(point.X / INCH, 1, places=4)
        self.assertAlmostEqual(point.Y / INCH, 1, places=4)
        self.assertEqual(self.sketch.solve(), 0)
        self.assertFalse(self.sketch.RedundantConstraints, f"a constraint too many: {self.kinds()}")
        self.assertFalse(self.sketch.ConflictingConstraints, self.kinds())
        self.assertIn("Coincident", self.kinds(), "the snap to the center was dropped")


class Fillets(SketchInput):
    def rectangle(self):
        """A 2 x 1 in rectangle from (0.5, 0.5), fully placed, made directly."""
        corners = [(0.5, 0.5), (2.5, 0.5), (2.5, 1.5), (0.5, 1.5)]
        for i in range(4):
            (x1, y1), (x2, y2) = corners[i], corners[(i + 1) % 4]
            self.sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(x1 * INCH, y1 * INCH, 0),
                                                     FreeCAD.Vector(x2 * INCH, y2 * INCH, 0)))
        for i in range(4):
            self.sketch.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1))
        self.sketch.addConstraint(Sketcher.Constraint("Horizontal", 0))
        self.sketch.addConstraint(Sketcher.Constraint("Horizontal", 2))
        self.sketch.addConstraint(Sketcher.Constraint("Vertical", 1))
        self.sketch.addConstraint(Sketcher.Constraint("Vertical", 3))
        self.sketch.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, 0, 1, 0.5 * INCH))
        self.sketch.addConstraint(Sketcher.Constraint("DistanceY", -1, 1, 0, 1, 0.5 * INCH))
        self.sketch.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 2 * INCH))
        self.sketch.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, INCH))
        self.doc.recompute()
        settle(100)
        self.assertEqual(self.sketch.solve(), 0)

    def rounds(self):
        return [g for g in self.sketch.Geometry if g.TypeId == "Part::GeomArcOfCircle"]

    def check_two_equal_rounds(self, radius):
        rounds = self.rounds()
        self.assertEqual(len(rounds), 2, f"rounds made: {len(rounds)}")
        for arc in rounds:
            self.assertAlmostEqual(arc.Radius / INCH, radius, places=4)
        radii = [round(c.Value / INCH, 4) for c in self.constraints("Radius")]
        self.assertEqual(radii, [round(radius, 4)], "the first round isn't dimensioned once")
        self.assertEqual(len(self.constraints("Equal")), 1, "the second round isn't Equal to the first")
        self.assertEqual(self.sketch.solve(), 0)
        self.assertEqual(self.sketch.DoF, 0, "the rounds aren't fully placed")
        self.assertFalse(self.sketch.RedundantConstraints, self.kinds())
        self.assertFalse(self.sketch.ConflictingConstraints, self.kinds())

    def test_a_typed_radius_rounds_each_corner_clicked(self):
        self.rectangle()
        self.tool("Sketcher_CreateFillet")
        self.move(1.5, 1.0)
        self.type("0.25{Return}")
        self.click(0.5, 0.5)
        self.click(2.5, 0.5)
        self.finish()
        self.check_two_equal_rounds(0.25)

    def test_a_typed_fraction(self):
        self.rectangle()
        self.tool("Sketcher_CreateFillet")
        self.move(1.5, 1.0)
        self.type("3/16{Return}")
        self.click(2.5, 1.5)
        self.click(0.5, 1.5)
        self.finish()
        self.check_two_equal_rounds(0.1875)

    def test_without_a_typed_radius_the_rounds_are_one_size_and_dimensioned(self):
        self.rectangle()
        self.tool("Sketcher_CreateFillet")
        self.click(0.5, 0.5)
        self.click(2.5, 0.5)
        self.finish()
        rounds = self.rounds()
        self.assertEqual(len(rounds), 2)
        self.check_two_equal_rounds(rounds[0].Radius / INCH)


class Chamfers(SketchInput):
    """A chamfer typed is held as a fillet is: the first one's setback dimensioned (along a side, from the corner it
    keeps), the next ones of the same go Equal to it, fully constrained (engine batch 11: a nameplate's four 1/16
    chamfers left the sketch 4 degrees of freedom short, each size held by nothing but a tiny corner to dimension)."""

    rectangle = Fillets.rectangle

    def cuts(self):
        return [g for i, g in enumerate(self.sketch.Geometry) if g.TypeId == "Part::GeomLineSegment"
                and not self.sketch.getConstruction(i) and g.length() < 0.5 * INCH]

    def test_a_typed_chamfer_cuts_each_corner_clicked_and_holds_its_size(self):
        self.rectangle()
        self.tool("Sketcher_CreateChamfer")
        self.move(1.5, 1.0)
        self.type("1/16{Return}")
        self.click(0.5, 0.5)
        self.click(2.5, 0.5)
        self.finish()
        cuts = self.cuts()
        self.assertEqual(len(cuts), 2, f"chamfers made: {len(cuts)}")
        for cut in cuts:
            self.assertAlmostEqual(cut.length() / INCH, 0.0625 * 2 ** 0.5, places=4)
        setbacks = [round(c.Value / INCH, 4) for c in self.constraints("Distance")]
        self.assertEqual(setbacks, [0.0625], f"the first chamfer's setback isn't dimensioned once: {self.kinds()}, "
                         f"{[(g.TypeId[11:], self.sketch.getConstruction(i)) for i, g in enumerate(self.sketch.Geometry)]}")
        self.assertEqual(len(self.constraints("Equal")), 1, "the second chamfer isn't Equal to the first")
        self.assertEqual(self.sketch.solve(), 0)
        self.assertEqual(self.sketch.DoF, 0, "the chamfers aren't fully placed")
        self.assertFalse(self.sketch.RedundantConstraints, self.kinds())
        self.assertFalse(self.sketch.ConflictingConstraints, self.kinds())


class Joins(SketchInput):
    """Join, the point where two splines meet picked: one curve (engine batch 11: the fuel tank's top). The spline tool
    leaves a sketch point at each spot clicked; FreeCAD's Join counted those as curves ending there ("too many curves
    on point"), and a click there picks one of them, the splines' own ends lying under it."""

    def spline(self, *spots):
        self.tool("Sketcher_CreateBSplineByInterpolation")
        for x, y in spots:
            self.click(x, y)
        StudioGui.view_mouse("right_click", *self.at(spots[-1][0] + 0.2, spots[-1][1] + 0.3))
        settle(400)
        self.finish()

    def curves(self):
        return [g for i, g in enumerate(self.sketch.Geometry)
                if g.TypeId == "Part::GeomBSplineCurve" and not self.sketch.getConstruction(i)]

    def join_where_they_meet(self):
        self.spline((0.25, 0.5), (0.75, 0.9), (1.25, 1.0))
        self.spline((1.25, 1.0), (1.75, 0.9), (2.25, 0.5))
        self.assertEqual(len(self.curves()), 2, "precondition: two splines")
        FreeCADGui.Selection.clearSelection()
        self.click(1.25, 1.0)
        picked = FreeCADGui.Selection.getSelectionEx()
        self.assertTrue(picked and picked[0].SubElementNames[0].startswith("Vertex"), "precondition: the point picked")
        FreeCADGui.runCommand("Sketcher_JoinCurves", 0)
        settle(300)
        self.assertEqual(len(self.curves()), 1, "not joined")

    def test_two_splines_joined_where_they_meet(self):
        self.join_where_they_meet()
        joined = self.curves()[0]
        ends = sorted((joined.StartPoint.x / INCH, joined.EndPoint.x / INCH))
        self.assertLess(abs(ends[0] - 0.25), 0.02, ends)  # where the first and last clicks were (a pixel's width)
        self.assertLess(abs(ends[1] - 2.25), 0.02, ends)

    def test_no_point_is_left_loose(self):
        # The spline tool holds each point it was drawn through on its curve, between the ends (its knots are its own):
        # the second curve's was let go when Join deleted that curve, held by nothing, so the fuel tank's top, fixed,
        # was 2 more short of fully constrained (engine batch 11)
        self.join_where_they_meet()
        curve = next(i for i, g in enumerate(self.sketch.Geometry) if g.TypeId == "Part::GeomBSplineCurve")
        held = {c.First for c in self.sketch.Constraints
                if c.Type in ("InternalAlignment", "PointOnObject") and c.Second == curve}
        points = [i for i, g in enumerate(self.sketch.Geometry) if g.TypeId == "Part::GeomPoint"]
        self.assertEqual([i for i in points if i not in held], [],
                         [(c.Type, c.First, c.FirstPos, c.Second) for c in self.sketch.Constraints])
        through = [self.sketch.getPoint(i, 1) for i in points]
        for x in (0.75, 1.75):  # the two clicked between the ends
            self.assertTrue(any(abs(p.x / INCH - x) < 0.02 for p in through), (x, through))


    def test_joined_where_a_construction_line_ends_too(self):
        """The line the point was placed with isn't a curve to join (engine batch 11, the user's fuel tank: "Too many
        curves on point"; core, POLISH #188)."""
        self.sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(1.25 * INCH, 0, 0),
                                                 FreeCAD.Vector(1.25 * INCH, INCH, 0)), True)
        self.doc.recompute()
        settle(100)
        self.join_where_they_meet()
        self.assertEqual(len([g for g in self.sketch.Geometry if g.TypeId == "Part::GeomLineSegment"]), 1,
                         "the construction line kept")

    def test_joined_with_a_splines_point_picked(self):
        # the point the spline tool left there picked, as a click there may pick it
        self.spline((0.25, 0.5), (0.75, 0.9), (1.25, 1.0))
        self.spline((1.25, 1.0), (1.75, 0.9), (2.25, 0.5))
        end = self.sketch.getPoint(next(i for i, g in enumerate(self.sketch.Geometry)
                                        if g.TypeId == "Part::GeomBSplineCurve"), 2)
        point = next(i for i, g in enumerate(self.sketch.Geometry)
                     if g.TypeId == "Part::GeomPoint" and (self.sketch.getPoint(i, 1) - end).Length < 1e-6)
        vertex = next(v for v in range(200) if self.sketch.getGeoVertexIndex(v) == (point, 1))
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.doc.Name, self.sketch.Name, f"Vertex{vertex + 1}")
        self.assertTrue(FreeCADGui.Command.get("Sketcher_JoinCurves").isActive(), "Join greyed for the point")
        FreeCADGui.runCommand("Sketcher_JoinCurves", 0)
        settle(300)
        self.assertEqual(len(self.curves()), 1, "not joined")


class TextAlongALine(SketchInput):
    """FreeCAD's own Text tool (Text › Along a Line): its Text box keeps the keyboard. Started from its menu or the
    search, the pointer not yet over the view, the first key typed in the box changed the text, and FreeCAD handed
    the keyboard to the size box in the view: "Text" became "Tex", and FUEL went on to the shortcuts (engine batch
    11: F fitted the view, E started Extrude)."""

    def test_typed_into_its_box_before_the_pointer_is_over_the_view(self):
        self.tool("Sketcher_CreateText")
        self.addCleanup(self.finish)
        self.assertTrue(StudioGui.click_into("lineEdit1"), "no Text box")
        self.type("{Backspace}" * 4 + "FUEL")
        self.assertEqual(StudioGui.field_text("lineEdit1"), "FUEL")


class Polygons(SketchInput):
    """A polygon typed at the origin (engine batch 4: the spark plug's hexagon, its center typed 0, 0 and its size): no
    red "Redundant constraint is not an autoconstraint ... Please report!" from FreeCAD, and fully constrained. The
    Inscribed way's corner typed at angle 0 with the pointer resting on the X axis snaps onto it too: FreeCAD's filter
    of a snap's constraints gave up when the solver named the typed one, not the snap (POLISH #69)."""

    def typed_at_the_origin(self, method):
        from studio.shell import sketching
        from StudioTests.console import said_during

        def draw():
            self.tool("Sketcher_CreateHexagon")
            if method is not None:
                sketching.use_method(method)
                settle(300)
            self.move(0.12, 0.1)
            self.type("0{Tab}0{Return}")
            self.move(0.42, 0.06)
            self.type("13/32{Tab}0{Return}")
            self.finish()

        said = said_during(draw)
        self.assertNotIn("Redundant constraint", said)
        self.assertNotIn("Please report", said)
        self.assertEqual(len([g for g in self.sketch.Geometry if g.TypeId == "Part::GeomLineSegment"]), 6)
        self.assertEqual(self.sketch.solve(), 0)
        self.assertEqual(self.sketch.DoF, 0, self.kinds())
        self.assertFalse(self.sketch.RedundantConstraints, self.kinds())

    def test_circumscribed(self):
        self.typed_at_the_origin(1)

    def test_inscribed_with_the_pointer_on_an_axis(self):
        self.typed_at_the_origin(0)

    def test_inscribed_wherever_the_pointer_rests(self):
        # CI's smaller view, and some of these spots here (which, varies from run to run): the two snaps repeat what
        # was typed (the center's Coincident with the origin, the corner's level with it) and the solver named one
        # constraint for both; FreeCAD dropped that one and took the rest to be fine, and the sketch came out with
        # the typed Coincident twice (redundant)
        from studio.shell import sketching
        from StudioTests.console import said_during

        for center in ((0.12, 0.1), (0.0, 0.0), (0.25, 0.2)):
            for corner in ((0.42, 0.06), (0.42, 0.02), (0.41, 0.0), (0.45, -0.04)):
                with self.subTest(center=center, corner=corner):
                    self.sketch.deleteAllGeometry()
                    self.doc.recompute()
                    settle(100)

                    def draw():
                        self.tool("Sketcher_CreateHexagon")
                        sketching.use_method(0)
                        settle(300)
                        self.move(*center)
                        self.type("0{Tab}0{Return}")
                        self.move(*corner)
                        self.type("13/32{Tab}0{Return}")
                        self.finish()

                    said = said_during(draw)
                    self.assertNotIn("Please report", said)
                    self.assertEqual(self.sketch.solve(), 0, [(c.Type, c.First, c.Second) for c in self.sketch.Constraints[17:]])
                    self.assertEqual(self.sketch.DoF, 0)


class TypedAngles(SketchInput):
    """An angle typed is kept exactly (POLISH #68): FreeCAD wrote typed angles in radians to 6 decimals (1.570796 for
    90), so engine batch 4's chamber, a quarter circle typed 90 with its end on the axis, came out 0.0000003 off level
    at its start, and its section revolved into an invalid solid."""

    def angle(self):
        values = [c.Value for c in self.constraints("Angle")]
        self.assertEqual(len(values), 1, self.kinds())
        return values[0]

    def test_an_arcs_typed_sweep(self):
        self.tool("Sketcher_CreateArc")
        self.move(1.1, 1.05)
        self.type("1{Tab}1{Return}")  # its center
        self.move(1.6, 1.05)
        self.type("0.5{Tab}0{Return}")  # radius, start angle
        self.move(1.05, 1.6)
        self.type("90{Return}")  # sweep
        self.finish()
        self.assertAlmostEqual(self.angle(), math.pi / 2, delta=1e-12)

    def test_a_lines_typed_angle(self):
        self.tool("Sketcher_CreateLine")
        self.move(0.6, 0.55)
        self.type("0.5{Tab}0.5{Return}")  # where it starts
        self.move(1.4, 1.0)
        self.type("1{Tab}30{Return}")  # length, angle
        self.finish()
        self.assertAlmostEqual(self.angle(), math.radians(30), delta=1e-12)
