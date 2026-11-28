# SPDX-License-Identifier: LGPL-2.1-or-later
"""Placing and dragging a 3D spline's points in the view (PLAN 4.5, docs/adr/0017): studio.interaction.spline_points.

Synthetic clicks and drags on a fake view. A click places a point: on the model under the cursor, or else in
space on the plane through the last point facing you (the first: through the origin); at the end, or at the
start when asked. A click on the curve puts a point between its neighbours. A press on a point's dot picks it;
dragging moves it on the plane through it facing you, or onto the model under the cursor. A drag that starts
elsewhere is the view's (navigation). Delete takes the picked point out; typed coordinates move it. Mistakes
are named and change nothing.
"""

import unittest

import FreeCAD

from studio.interaction import spline_points
from studio.services import spline3d

V = FreeCAD.Vector
CX, CY, SCALE = 400, 300, 10.0  # the fake top view: the origin at pixel (400, 300), 10 pixels a millimetre


class TopView:
    """Looking down -Z, orthographic; the model is a 20 mm box's top, at Z 5, from (0, 0) to (20, 20)."""

    def __init__(self):
        self.curve_hits = {}  # pixel -> the curve's point there

    def screen(self, point):
        return CX + point.x * SCALE, CY + point.y * SCALE

    def ray(self, x, y):
        return V((x - CX) / SCALE, (y - CY) / SCALE, 1000), V(0, 0, -1)

    def facing(self):
        return V(0, 0, -1)

    def model_at(self, x, y):
        wx, wy = (x - CX) / SCALE, (y - CY) / SCALE
        return V(wx, wy, 5) if 0 <= wx <= 20 and 0 <= wy <= 20 else None

    def curve_at(self, x, y):
        return self.curve_hits.get((x, y))


class Perspective(TopView):
    """Looking down -Z from a camera at (0, 0, 100), in perspective, 500 pixels of focal length; no model."""

    CAMERA, FOCAL = V(0, 0, 100), 500.0

    def screen(self, point):
        depth = self.CAMERA.z - point.z
        return CX + self.FOCAL * point.x / depth, CY + self.FOCAL * point.y / depth

    def ray(self, x, y):
        return self.CAMERA, V((x - CX) / self.FOCAL, (y - CY) / self.FOCAL, -1).normalize()

    def model_at(self, x, y):
        return None


def px(point):
    return TopView().screen(point)


class _Editing:
    view_kind = TopView

    def editing(self, points=(), closed=False):
        self.view = self.view_kind()
        self.done, self.during, self.picks = [], [], 0

        def points_changed(done):
            (self.done if done else self.during).append(list(editing.points))

        def picked():
            self.picks += 1

        editing = spline_points.SplinePoints(self.view, points, closed, points_changed=points_changed, picked=picked)
        return editing

    def click(self, editing, x, y):
        editing.press(x, y)
        editing.release(x, y)

    def assertNear(self, a, b, places=9):
        self.assertLess(V(a).distanceToPoint(V(b)), 10 ** -places, f"{a} isn't {b}")


class Placing(_Editing, unittest.TestCase):
    def test_a_click_in_space_goes_on_the_plane_through_the_last_point_facing_you(self):
        editing = self.editing()
        self.click(editing, 300, 300)  # nothing yet: the plane through the origin
        self.assertEqual(editing.points, [V(-10, 0, 0)])
        editing.set_point(0, V(-10, 0, 7))
        self.click(editing, 300, 200)
        self.assertEqual(editing.points, [V(-10, 0, 7), V(-10, -10, 7)])
        self.assertEqual(editing.selected, 1, "the new point is picked")
        self.assertEqual(self.done[-1], editing.points)

    def test_a_click_on_the_model_puts_the_point_on_it(self):
        editing = self.editing([V(-10, 0, 0)])
        self.click(editing, 450, 350)
        self.assertEqual(editing.points, [V(-10, 0, 0), V(5, 5, 5)])

    def test_new_points_go_at_the_start_when_asked(self):
        editing = self.editing([V(-10, 0, 3), V(-20, 0, 9)])
        editing.at_start = True
        self.click(editing, 300, 250)  # on the plane through the first point
        self.assertEqual(editing.points, [V(-10, -5, 3), V(-10, 0, 3), V(-20, 0, 9)])
        self.assertEqual(editing.selected, 0)

    def test_a_click_on_the_curve_puts_a_point_between_its_neighbours(self):
        points = [V(-30, 0, 0), V(-20, -10, 4), V(-10, 0, 8), V(0, -20, 2)]
        editing = self.editing(points)
        curve = spline3d.curve(points)
        between = curve.value((curve.parameter(points[1]) + curve.parameter(points[2])) / 2)
        self.view.curve_hits[(250, 200)] = between
        self.click(editing, 250, 200)
        self.assertEqual(editing.points, points[:2] + [between] + points[2:])
        self.assertEqual(editing.selected, 2)

    def test_a_drag_from_elsewhere_is_the_views(self):
        editing = self.editing([V(-10, 0, 0)])
        editing.press(100, 100)
        editing.drag(130, 100)
        editing.release(130, 100)
        self.assertEqual(editing.points, [V(-10, 0, 0)])
        self.assertEqual(self.done + self.during, [])

    def test_a_click_on_a_dot_picks_its_point(self):
        editing = self.editing([V(-10, 0, 0), V(-20, 0, 0)])
        x, y = px(V(-20, 0, 0))
        self.click(editing, x + 4, y - 3)
        self.assertEqual(editing.selected, 1)
        self.assertEqual(len(editing.points), 2, "no point added")
        self.assertEqual(self.picks, 1)
        self.assertEqual(self.done, [])

    def test_the_nearest_dot_is_picked(self):
        editing = self.editing([V(-10, 0, 0), V(-11, 0, 0)])  # 10 pixels apart
        x, y = px(V(-11, 0, 0))
        self.click(editing, x + 1, y)
        self.assertEqual(editing.selected, 1)


class Dragging(_Editing, unittest.TestCase):
    def test_a_dragged_dot_follows_the_cursor_on_the_plane_through_its_point(self):
        editing = self.editing([V(-10, 0, 7), V(-30, 0, 0)])
        x, y = px(V(-10, 0, 7))
        editing.press(x + 2, y + 1)
        editing.drag(x + 2 - 50, y + 1 - 100)
        self.assertNear(editing.points[0], V(-15, -10, 7))
        self.assertTrue(self.during, "shown while dragging")
        self.assertEqual(self.done, [])
        editing.release(x + 2 - 50, y + 1 - 100)
        self.assertEqual(len(self.done), 1)
        self.assertNear(self.done[0][0], V(-15, -10, 7))

    def test_over_the_model_it_lands_on_the_model(self):
        editing = self.editing([V(-10, 0, 7), V(-30, 0, 0)])
        x, y = px(V(-10, 0, 7))
        editing.press(x, y)
        editing.drag(500, 400)
        editing.release(500, 400)
        self.assertNear(editing.points[0], V(10, 10, 5))

    def test_a_little_wobble_doesnt_move_it(self):
        editing = self.editing([V(-10, 0, 7), V(-30, 0, 0)])
        x, y = px(V(-10, 0, 7))
        editing.press(x, y)
        editing.drag(x + 2, y + 1)
        editing.release(x + 2, y + 1)
        self.assertEqual(editing.points[0], V(-10, 0, 7))
        self.assertEqual(self.done + self.during, [])
        self.assertEqual(editing.selected, 0)

    def test_onto_its_neighbour_is_refused_and_named(self):
        editing = self.editing([V(-30, 0, 0), V(-10, 0, 0), V(-20, 0, 0)])
        x, y = px(V(-10, 0, 0))
        editing.press(x, y)
        editing.drag(*px(V(-15, 0, 0)))
        editing.drag(*px(V(-20, 0, 0)))  # on point 3
        self.assertNear(editing.points[1], V(-15, 0, 0))
        self.assertEqual(editing.problem, "Points 2 and 3 are at the same place")
        editing.drag(*px(V(-16, 0, 0)))
        self.assertEqual(editing.problem, "")
        editing.release(*px(V(-16, 0, 0)))
        self.assertNear(editing.points[1], V(-16, 0, 0))


class PerspectiveDragging(_Editing, unittest.TestCase):
    view_kind = Perspective

    def test_in_perspective_it_lands_under_the_cursor_at_its_depth(self):
        editing = self.editing([V(-10, 5, 20), V(-30, 0, 0)])
        x, y = self.view_kind().screen(V(-10, 5, 20))
        editing.press(x, y)
        editing.drag(x + 37, y - 23)
        editing.release(x + 37, y - 23)
        moved = editing.points[0]
        self.assertAlmostEqual(moved.z, 20, places=9)
        sx, sy = self.view.screen(moved)
        self.assertAlmostEqual(sx, x + 37, places=6)
        self.assertAlmostEqual(sy, y - 23, places=6)


class Changing(_Editing, unittest.TestCase):
    POINTS = [V(-30, 0, 0), V(-20, 0, 5), V(-10, 0, 0)]

    def test_delete_takes_the_picked_point_out(self):
        editing = self.editing(self.POINTS)
        editing.select(1)
        editing.delete()
        self.assertEqual(editing.points, [self.POINTS[0], self.POINTS[2]])
        self.assertEqual(self.done[-1], editing.points)
        self.assertEqual(editing.selected, 1, "the next point is picked")

    def test_a_spline_keeps_at_least_two_points(self):
        editing = self.editing(self.POINTS[:2])
        editing.select(0)
        editing.delete()
        self.assertEqual(editing.points, self.POINTS[:2])
        self.assertEqual(editing.problem, "A 3D spline needs at least 2 points")
        self.assertEqual(self.done, [])

    def test_a_point_placed_alone_can_go(self):
        editing = self.editing()
        self.click(editing, 300, 300)
        editing.delete()
        self.assertEqual(editing.points, [])
        self.assertIsNone(editing.selected)

    def test_typed_coordinates_move_the_picked_point(self):
        editing = self.editing(self.POINTS)
        editing.set_point(1, V(-20, 3, 6))
        self.assertEqual(editing.points[1], V(-20, 3, 6))
        self.assertEqual(self.done[-1], editing.points)
        editing.set_point(1, self.POINTS[0])
        self.assertEqual(editing.problem, "Points 1 and 2 are at the same place")
        self.assertEqual(editing.points[1], V(-20, 3, 6))

    def test_closing_takes_three_points(self):
        editing = self.editing(self.POINTS[:2])
        editing.set_closed(True)
        self.assertFalse(editing.closed)
        self.assertEqual(editing.problem, "A closed 3D spline needs at least 3 points")
        editing = self.editing(self.POINTS)
        editing.set_closed(True)
        self.assertTrue(editing.closed)
        self.assertEqual(editing.problem, "")
        self.assertEqual(len(self.done), 1)


if __name__ == "__main__":
    unittest.main()
