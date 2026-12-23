# SPDX-License-Identifier: LGPL-2.1-or-later
"""Parts dragged in the view as their joints allow (PLAN 5.5, docs/adr/0023; studio.shell.part_drag), the mouse
going through FreeCAD's 3D view (StudioGui's synthetic events), seen from the top.

The design: a base (grounded, the first part), an arm on a revolute joint on its top, a block on a slider on its
right side, and a free part with no joint. A part grabbed and dragged moves as its joints allow, the solver
live (FreeCAD's drag, without its assembly mode); one undo step. A click still only picks; a drag that starts
beside the parts, on the grounded base, or with a tool open moves nothing.
"""

import math
import unittest
import uuid

import FreeCAD
import FreeCADGui
from PySide import QtWidgets  # FreeCAD's PySide shim
from pivy import coin  # noqa: F401  (FreeCAD hands out Coin nodes, the camera's, only once pivy is loaded)

import StudioGui
from StudioTests.gui.sketch_input import CUBE, TASKS, camera_still, settle
from studio.services import assembly
from studio.services import joints
from studio.shell import part_drag

V = FreeCAD.Vector
HEIGHT = 250.0  # mm across the view's height
MIDDLE = (35.0, 30.0)  # mm: the middle of the design, seen from the top
NEAR = 1.5  # mm: a few pixels' worth (250 mm over some 700 pixels), where a drag ends


class _Tool:
    """A tool's panel, open while a drag is tried."""

    def __init__(self):
        self.form = QtWidgets.QWidget()

    def accept(self):
        return True

    def reject(self):
        return True


class PartDrag(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("PartDrag" + uuid.uuid4().hex[:8])
        self.addCleanup(self.close)
        self.base = self.part(V(0, 0, 0), 100, 60, 20)  # the first part: grounded
        self.arm = self.part(V(0, 100, 0), 60, 10, 5)
        self.block = self.part(V(150, 0, 0), 10, 10, 10)
        self.free = self.part(V(-50, -5, 0), 10, 10, 10)
        # the arm's bottom on the base's top, turning about the middle of both; the block's left side on the base's
        # right side, sliding along X
        self.revolute = joints.make(self.doc, "Revolute", (self.base, ["Shape.Face6"]), (self.arm, ["Shape.Face5"]))
        self.slider = joints.make(self.doc, "Slider", (self.base, ["Shape.Face2"]), (self.block, ["Shape.Face1"]))
        self.doc.recompute()
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.setActiveDocument(self.doc.Name)
        view = FreeCADGui.ActiveDocument.ActiveView
        view.setCameraType("Orthographic")
        view.viewTop()
        self.assertTrue(camera_still(view), "the camera kept moving after turning to the top")
        camera = view.getCameraNode()
        camera.height.setValue(HEIGHT)
        camera.position.setValue(MIDDLE[0], MIDDLE[1], 300)
        self.assertTrue(camera_still(view), "the camera kept moving after zooming")
        self.assertTrue(assembly.is_grounded(self.base), "the first part is grounded")
        self.assertTrue(joints.is_met(self.revolute) and joints.is_met(self.slider), "the joints hold to start")
        self.placements = {part.Name: FreeCAD.Placement(part.Placement) for part in self.parts()}

    def part(self, where, length, width, height):
        body = assembly.new_part(self.doc)
        box = body.newObject("PartDesign::AdditiveBox", "Shape")
        box.Length, box.Width, box.Height = length, width, height
        self.doc.recompute()
        body.Placement.Base = where
        return body

    def parts(self):
        return self.base, self.arm, self.block, self.free

    def close(self):
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
            settle(100)
        FreeCAD.closeDocument(self.doc.Name)
        settle(50)

    # -- input ------------------------------------------------------------------------------------------

    def at(self, point):
        px, py = StudioGui.view_point(point.x, point.y, point.z)
        width, height = StudioGui.view_size()
        where = f"{point} is at pixel ({px:.0f}, {py:.0f}) of a {width} x {height} view"
        self.assertTrue(20 <= px <= width - 20 and 20 <= py <= height - 20, f"{where}: outside it")
        self.assertFalse(px > width - CUBE and py < CUBE, f"{where}: under the navigation cube")
        if FreeCADGui.Control.activeDialog():
            self.assertFalse(px > width - TASKS and py > CUBE, f"{where}: under the Tasks panel")
        return px, py

    def drag(self, start, end, steps=8):
        self.drag_pixels(self.at(start), self.at(end), steps)

    def drag_pixels(self, start, end, steps=8, slow=0):
        """Pressed at pixel `start`, moved to `end` in `steps`, let go there; the first `slow` pixels one at a time
        (a slow hand)."""
        (x0, y0), (x1, y1) = start, end
        StudioGui.view_mouse("press", x0, y0)  # the pointer comes over the part first, as a real one does
        settle()
        length = math.hypot(x1 - x0, y1 - y0)
        for n in range(1, slow + 1):
            StudioGui.view_mouse("move", x0 + (x1 - x0) * n / length, y0 + (y1 - y0) * n / length)
            settle(5)
        for n in range(1, steps + 1):
            StudioGui.view_mouse("move", x0 + (x1 - x0) * n / steps, y0 + (y1 - y0) * n / steps)
            settle(30)
        StudioGui.view_mouse("release", x1, y1)
        settle(150)

    # -- checks -----------------------------------------------------------------------------------------

    def moved(self, part):
        return not part.Placement.isSame(self.placements[part.Name], 1e-6)

    def assertStill(self, *parts):
        for part in parts:
            self.assertFalse(self.moved(part), f"{part.Label} moved: {part.Placement}")

    def turned(self, part):
        """How far `part` has turned about Z since the start, in degrees (-180..180)."""
        start = self.placements[part.Name].Rotation.multVec(V(1, 0, 0))
        now = part.Placement.Rotation.multVec(V(1, 0, 0))
        return math.degrees(math.atan2(start.cross(now).z, start.dot(now)))

    # -- tests ------------------------------------------------------------------------------------------

    def test_a_part_on_a_revolute_joint_turns_about_its_axis(self):
        # the arm's right end (on top of it, x 75) dragged round to above the axis (50, 30): a quarter turn
        self.drag(V(75, 30, 25), V(50, 55, 25))
        self.assertTrue(60 < abs(self.turned(self.arm)) < 120, f"the arm turned {self.turned(self.arm):.1f}°")
        self.assertTrue(joints.is_met(self.revolute), "the arm still on its joint")
        self.assertAlmostEqual(self.arm.Placement.Base.z, self.placements[self.arm.Name].Base.z, places=6)
        self.assertStill(self.base, self.block, self.free)

    def test_a_part_on_a_slider_moves_only_along_it(self):
        # the block's top dragged right and up: it slides right only (the slider runs along X)
        start = self.block.Placement.Base
        self.drag(V(105, 30, 10), V(125, 50, 10))
        moved = self.block.Placement.Base - start
        self.assertGreater(moved.x, 10, f"the block slid {moved}")
        self.assertAlmostEqual(moved.y, 0, places=4)
        self.assertAlmostEqual(moved.z, 0, places=4)
        self.assertTrue(joints.is_met(self.slider), "the block still on its slider")
        self.assertStill(self.base, self.arm, self.free)

    def test_a_free_part_follows_the_pointer(self):
        start = self.free.Placement.Base
        self.drag(V(-45, 0, 10), V(-45, 40, 10))
        moved = self.free.Placement.Base - start
        self.assertLess((moved - V(0, 40, 0)).Length, NEAR, f"the free part moved {moved}")
        self.assertStill(self.base, self.arm, self.block)

    def test_a_slow_drag_moves_the_part_not_a_box(self):
        """The user's drags on their 125 % screen (2026-12-05): "instead of moving the object it goes into box select
        mode if I don't click, hold and move just right". Moved slowly, FreeCAD's box selection started first: it
        starts once the pointer has gone the drag distance in the screen's own pixels, and Studio waited for that
        distance in scaled ones, farther on any screen above 100 % (run at 125 %: TestStudioScaledGui)."""
        start = self.free.Placement.Base
        self.drag_pixels(self.at(V(-45, 0, 10)), self.at(V(-45, 40, 10)), slow=30)
        moved = self.free.Placement.Base - start
        self.assertLess((moved - V(0, 40, 0)).Length, NEAR, f"the free part moved {moved}")

    def test_a_press_just_beside_a_part_that_moves_takes_it(self):
        """The user, 2026-12-05: "the selectable area to actuate the move needs to increase". A press a few pixels
        off a part that moves takes it, as one on it (its cue shows there too: test_hover)."""
        start = self.free.Placement.Base
        x, y = self.at(V(-45, 0, 10))
        edge, _ = self.at(V(-50, 0, 10))  # the free part's left side; nothing beyond it
        StudioGui.view_mouse("move", x, y)  # the pointer over the part, then just off it
        settle()
        StudioGui.view_mouse("move", edge - 6, y)
        settle(100)
        self.drag_pixels((edge - 6, y), (edge - 6, self.at(V(-45, 40, 10))[1]))
        moved = self.free.Placement.Base - start
        self.assertLess((moved - V(0, 40, 0)).Length, NEAR, f"the free part moved {moved}")

    def test_the_grounded_part_stays_and_nothing_else_moves(self):
        steps, heard = self.doc.UndoCount, []

        def listener(kind, document, made, sub):
            heard.append(kind)

        part_drag.listen(listener)
        self.addCleanup(part_drag._listeners.remove, listener)
        self.drag(V(10, 10, 20), V(10, 50, 20))
        self.assertStill(*self.parts())
        self.assertEqual(self.doc.UndoCount, steps, "no undo step for nothing")
        self.assertEqual(heard, [], "not a drag: the snap and the contact stop hear of none")

    def test_a_drag_is_one_undo_step(self):
        steps = self.doc.UndoCount
        self.drag(V(75, 30, 25), V(50, 55, 25))
        self.assertTrue(self.moved(self.arm))
        self.assertEqual(self.doc.UndoCount, steps + 1)
        self.doc.undo()
        settle(100)
        self.assertStill(*self.parts())

    def test_a_drag_on_the_grounded_part_leaves_the_picked_parts_too(self):
        # FreeCAD's own drag (in its assembly mode) moves the picked parts when the one grabbed can't move
        FreeCADGui.Selection.addSelection(self.free)
        settle()
        self.drag(V(10, 10, 20), V(10, 50, 20))
        self.assertStill(*self.parts())

    def test_a_click_picks_and_moves_nothing(self):
        # a hand's click: the pointer moves a few pixels between press and release
        steps = self.doc.UndoCount
        x, y = self.at(V(-45, 0, 10))
        StudioGui.view_mouse("move", x, y)
        settle()
        StudioGui.view_mouse("press", x, y)
        settle()
        StudioGui.view_mouse("move", x + 3, y + 2)
        settle()
        StudioGui.view_mouse("release", x + 3, y + 2)
        settle(150)
        picked = [assembly.part_of(obj) for obj in FreeCADGui.Selection.getSelection()]  # its shape, in the part
        self.assertEqual([part.Name for part in picked if part is not None], [self.free.Name])
        self.assertStill(*self.parts())
        self.assertEqual(self.doc.UndoCount, steps)

    def test_after_a_click_the_pointer_moving_on_moves_nothing(self):
        # FreeCAD's picking takes the click's release (2026-12-03: the part then followed the pointer, no button
        # held, as the pointer went on to something else)
        steps = self.doc.UndoCount
        x, y = self.at(V(-45, 0, 10))
        StudioGui.view_mouse("move", x, y)
        settle()
        StudioGui.view_mouse("press", x, y)
        settle()
        StudioGui.view_mouse("release", x, y)
        settle(150)
        for n in range(1, 9):  # on to the middle of the view, no button held
            StudioGui.view_mouse("move", x + 30 * n, y - 10 * n)
            settle(30)
        StudioGui.view_mouse("click", x + 240, y - 80)  # and a click there: a drag left running would end here
        settle(150)
        self.assertStill(*self.parts())
        self.assertEqual(self.doc.UndoCount, steps)

    def test_a_drag_beside_the_parts_moves_nothing_picked(self):
        # FreeCAD's own drag (in its assembly mode) moves what is picked wherever the drag starts
        FreeCADGui.Selection.addSelection(self.free)
        settle()
        self.drag(V(-20, 110, 0), V(-20, 140, 0))
        self.assertStill(*self.parts())

    def test_nothing_moves_while_a_tool_is_open(self):
        FreeCADGui.Control.showDialog(_Tool())
        settle(200)
        self.drag(V(-45, 0, 10), V(-45, 40, 10))
        self.assertStill(*self.parts())



class Clamped(unittest.TestCase):
    """An arm clamped by a nut (the clamp try, 2026-12-06; studio.services.fasten): a 1/4 in screw fast in a grounded
    base's threaded hole, the arm on it, then a nut on the screw under the base. The arm says "Fixed in place"
    (test_hover's words), yet a drag from it started FreeCAD's drag, which solved it back only to 0.2 mm off and kept
    that as an undo step, which Ctrl+Z then took instead of the nut. Only after the arm had been swung and the swing
    taken back (the try's steps): FreeCAD's drag then takes the clamped arm, before that it leaves it. A drag from a
    part that doesn't move does nothing."""

    IN = 25.4

    def setUp(self):
        from dataclasses import replace

        from studio.services import blocks, fasten, library, snap

        self.doc = FreeCAD.newDocument("Clamped" + uuid.uuid4().hex[:8])
        self.addCleanup(self.close)
        pivot = V(self.IN, 1.25 * self.IN, 0)
        base = assembly.new_part(self.doc)
        box = base.newObject("PartDesign::AdditiveBox", "Shape")
        box.Length, box.Width, box.Height = 4 * self.IN, 2.5 * self.IN, 0.5 * self.IN
        box.Placement.Base = V(-pivot.x, -pivot.y, 0)
        self.doc.recompute()
        library._threaded_hole(base, 0.25 * self.IN, 0.5 * self.IN, "inches")
        base.Placement.Base = pivot
        self.arm = assembly.new_part(self.doc)
        box = self.arm.newObject("PartDesign::AdditiveBox", "Shape")
        box.Length, box.Width, box.Height = 3 * self.IN, 0.75 * self.IN, 0.25 * self.IN
        box.Placement.Base = V(-0.375 * self.IN, -0.375 * self.IN, 0)
        bore = self.arm.newObject("PartDesign::SubtractiveCylinder", "Bore")
        bore.Radius, bore.Height = 0.281 * self.IN / 2, 0.25 * self.IN
        self.doc.recompute()
        self.arm.Placement = FreeCAD.Placement(pivot + V(0, 0, 0.5 * self.IN), FreeCAD.Rotation(V(0, 0, 1), 20))
        self.doc.recompute()
        screw = library.make(self.doc, "Socket head screw", "1/4", length=1.25 * self.IN)
        library.place_at(screw, pivot + V(0, 0, 0.75 * self.IN), V(0, 0, -1))
        thread = fasten.thread_of(screw)

        def mouth(part, kind, z):
            return next(p for p in blocks.found(part) if p.kind == kind and p.direction.z > 0.9
                        and abs(p.origin.z - z) < 1e-4)

        def on_screw(z):
            return replace(thread, origin=V(thread.origin.x, thread.origin.y, z))

        snap.join("Rigid", base, mouth(base, "threaded hole", 0.5 * self.IN), screw, on_screw(0.5 * self.IN))
        snap.join("Revolute", self.arm, mouth(self.arm, "hole", 0.75 * self.IN), screw, on_screw(0.75 * self.IN))
        self.screw = screw
        self.doc.recompute()
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.setActiveDocument(self.doc.Name)
        view = FreeCADGui.ActiveDocument.ActiveView
        view.setCameraType("Orthographic")
        view.viewTop()
        self.assertTrue(camera_still(view))
        camera = view.getCameraNode()
        camera.height.setValue(HEIGHT)
        camera.position.setValue(2 * self.IN, 1.25 * self.IN, 300)
        self.assertTrue(camera_still(view))

    def close(self):
        FreeCAD.closeDocument(self.doc.Name)
        settle(50)

    def drag_arm(self):
        end = self.arm.Placement.multVec(V(2.4 * self.IN, 0, 0.25 * self.IN))
        x0, y0 = StudioGui.view_point(end.x, end.y, end.z)
        x1, y1 = StudioGui.view_point(end.x - 20, end.y + 30, end.z)
        StudioGui.view_mouse("move", x0, y0)
        settle(100)
        StudioGui.view_mouse("press", x0, y0)
        settle()
        for n in range(1, 9):
            StudioGui.view_mouse("move", x0 + (x1 - x0) * n / 8, y0 + (y1 - y0) * n / 8)
            settle(30)
        StudioGui.view_mouse("release", x1, y1)
        settle(150)

    def test_a_drag_from_the_clamped_arm_does_nothing(self):
        from studio.services import fasten, motion

        swung = FreeCAD.Placement(self.arm.Placement)
        self.drag_arm()
        self.assertFalse(self.arm.Placement.isSame(swung, 1e-6), "the arm swings on the screw")
        self.doc.undo()
        settle(150)
        self.doc.openTransaction("Library")
        fasten.onto(self.screw, "Hex nut")
        self.doc.commitTransaction()
        self.assertEqual(motion.how(self.arm), "fixed", "the nut clamps the arm")
        where, steps = FreeCAD.Placement(self.arm.Placement), self.doc.UndoCount
        heard = []

        def listener(kind, document, made, sub):
            heard.append(kind)

        part_drag.listen(listener)
        self.addCleanup(part_drag._listeners.remove, listener)
        self.drag_arm()
        # not a drag at all: one was started on it before FreeCAD's drag was asked whether it moves ("start" with no
        # "end" for the snap and the contact stop), and FreeCAD's answer changes (after a swing taken back: yes)
        self.assertEqual(heard, [], "a drag on the clamped arm")
        self.assertTrue(self.arm.Placement.isSame(where, 1e-9), f"moved from {where} to {self.arm.Placement}")
        self.assertEqual(self.doc.UndoCount, steps, "no undo step for nothing: Ctrl+Z takes the nut")


class SliderCrank(unittest.TestCase):
    """A crank, a rod and a piston in a loop, as the engine's (engine batch 7, step 35; POLISH #114), seen from the
    top: a crank disc turning on a grounded base's top, the rod's big end on its pin (Cylindrical), its small end on
    the piston's pin (Revolute), the piston sliding along the base's right side. All built in place, so the joints
    leave them there. The crank dragged round: it turns, and the rod and the piston follow; the engine's crankshaft
    didn't turn at all."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("SliderCrank" + uuid.uuid4().hex[:8])
        self.addCleanup(self.close)
        self.base = assembly.new_part(self.doc)  # the first part: grounded
        box = self.base.newObject("PartDesign::AdditiveBox", "Shape")
        box.Length, box.Width, box.Height = 100, 60, 20
        self.crank = assembly.new_part(self.doc)
        disc = self.crank.newObject("PartDesign::AdditiveCylinder", "Disc")
        disc.Radius, disc.Height = 15, 5
        pin = self.crank.newObject("PartDesign::AdditiveCylinder", "Pin")
        pin.Radius, pin.Height = 3, 5
        pin.Placement.Base = V(10, 0, 5)
        self.rod = assembly.new_part(self.doc)
        beam = self.rod.newObject("PartDesign::AdditiveBox", "Beam")
        beam.Length, beam.Width, beam.Height = 60, 6, 5
        beam.Placement.Base = V(0, -3, 0)
        for x, name in ((0, "BigEnd"), (60, "SmallEnd")):
            end = self.rod.newObject("PartDesign::AdditiveCylinder", name)
            end.Radius, end.Height = 6, 5
            end.Placement.Base = V(x, 0, 0)
        self.piston = assembly.new_part(self.doc)
        block = self.piston.newObject("PartDesign::AdditiveBox", "Block")
        block.Length, block.Width, block.Height = 40, 20, 20
        wrist = self.piston.newObject("PartDesign::AdditiveCylinder", "Wrist")
        wrist.Radius, wrist.Height = 3, 10
        wrist.Placement.Base = V(20, 10, 20)
        self.doc.recompute()
        self.crank.Placement.Base = V(50, 30, 20)  # on the base's top, turning about its middle
        self.rod.Placement.Base = V(60, 30, 25)  # on the crank's pin, above the disc
        self.piston.Placement.Base = V(100, 20, 0)  # its pin under the rod's small end (120, 30)
        self.doc.recompute()
        self.joints = [
            joints.make(self.doc, "Revolute", (self.base, ["Shape.Face6"]), (self.crank, ["Disc.Face3"])),
            joints.make(self.doc, "Cylindrical", (self.crank, [self.round(self.crank, 3)]),
                        (self.rod, [self.round(self.rod, 6, 0)])),
            joints.make(self.doc, "Revolute", (self.piston, [self.round(self.piston, 3)]),
                        (self.rod, [self.round(self.rod, 6, 60)])),
            joints.make(self.doc, "Slider", (self.base, ["Shape.Face2"]), (self.piston, ["Block.Face1"])),
        ]
        self.doc.recompute()
        self.was = {p.Name: FreeCAD.Placement(p.Placement) for p in (self.crank, self.rod, self.piston)}
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.setActiveDocument(self.doc.Name)
        view = FreeCADGui.ActiveDocument.ActiveView
        view.setCameraType("Orthographic")
        view.viewTop()
        self.assertTrue(camera_still(view))
        camera = view.getCameraNode()
        camera.height.setValue(HEIGHT)
        camera.position.setValue(70, 30, 300)
        self.assertTrue(camera_still(view))

    def round(self, part, radius, x=None):
        """`part`'s round face of `radius` (on the axis at `x` in the part), as the joints take it."""
        for n, face in enumerate(part.Shape.Faces, 1):
            surface = face.Surface
            if surface.TypeId == "Part::GeomCylinder" and abs(surface.Radius - radius) < 1e-6:
                at = part.Placement.inverse().multVec(surface.Center)
                if x is None or abs(at.x - x) < 1e-6:
                    tip = part.Tip.Name
                    return f"{tip}.Face{n}"
        raise AssertionError(f"no round face of radius {radius} on {part.Label}")

    def close(self):
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
            settle(100)
        FreeCAD.closeDocument(self.doc.Name)
        settle(50)

    def test_built_in_place_nothing_moved(self):
        for part in (self.crank, self.rod, self.piston):
            self.assertTrue(part.Placement.isSame(self.was[part.Name], 1e-6), f"{part.Label}: {part.Placement}")
        self.assertTrue(all(joints.is_met(j) for j in self.joints), [j.Label for j in self.joints])
        self.assertEqual(assembly.assembly_of(self.doc).solve(), 0)

    def test_the_crank_dragged_round_moves_the_piston(self):
        middle = V(50, 30, 25)
        path = [middle + V(12 * math.sin(math.radians(a)), -12 * math.cos(math.radians(a)), 0) for a in range(0, 91, 5)]
        pixels = [StudioGui.view_point(p.x, p.y, p.z) for p in path]
        StudioGui.view_mouse("move", *pixels[0])
        settle(100)
        StudioGui.view_mouse("press", *pixels[0])
        settle()
        for px in pixels[1:]:
            StudioGui.view_mouse("move", *px)
            settle(30)
        StudioGui.view_mouse("release", *pixels[-1])
        settle(150)
        start = self.was[self.crank.Name].Rotation.multVec(V(1, 0, 0))
        now = self.crank.Placement.Rotation.multVec(V(1, 0, 0))
        turned = math.degrees(math.atan2(start.cross(now).z, start.dot(now)))
        self.assertAlmostEqual(abs(turned), 90, delta=15, msg=f"the crank turned {turned:.1f}")
        self.assertGreater(abs(self.piston.Placement.Base.x - 100), 3, f"the piston moved: {self.piston.Placement}")
        self.assertTrue(all(joints.is_met(j) for j in self.joints), "the joints still hold")

    def turn_the_crank(self):
        middle = V(50, 30, 25)
        path = [middle + V(12 * math.sin(math.radians(a)), -12 * math.cos(math.radians(a)), 0) for a in range(0, 91, 5)]
        pixels = [StudioGui.view_point(p.x, p.y, p.z) for p in path]
        StudioGui.view_mouse("move", *pixels[0])
        settle(100)
        StudioGui.view_mouse("press", *pixels[0])
        settle()
        for px in pixels[1:]:
            StudioGui.view_mouse("move", *px)
            settle(30)
        StudioGui.view_mouse("release", *pixels[-1])
        settle(400)

    def test_turned_with_parts_held_twice_each_step_is_quick(self):
        """The user's try of engine batch 9: the flywheel dragged round shuddered. Each of the engine's eight screws is
        held to two parts, and so held, the solve round the turned crankshaft (#114) took 0.7 s a step. Parts held
        rigidly together are one body to that solve, as they are when a drag starts."""
        import time

        from StudioTests.test_joints import screwed_down

        below = self.base  # three plates stacked beside the crank, as the engine's cylinder and head on its crankcase
        for z in (20, 23, 26):
            below, _ = screwed_down(self, below, (2, 2, z), (28, 56, 3))
        self.assertEqual(assembly.assembly_of(self.doc).solve(), 0)
        middle = V(50, 30, 25)
        path = [middle + V(12 * math.sin(math.radians(a)), -12 * math.cos(math.radians(a)), 0) for a in range(0, 91, 5)]
        pixels = [StudioGui.view_point(p.x, p.y, p.z) for p in path]
        StudioGui.view_mouse("move", *pixels[0])
        settle(100)
        StudioGui.view_mouse("press", *pixels[0])
        settle()
        started = time.perf_counter()
        for px in pixels[1:]:
            StudioGui.view_mouse("move", *px)
            settle(30)
        step = (time.perf_counter() - started) / (len(pixels) - 1) - 0.030
        StudioGui.view_mouse("release", *pixels[-1])
        settle(400)
        start = self.was[self.crank.Name].Rotation.multVec(V(1, 0, 0))
        now = self.crank.Placement.Rotation.multVec(V(1, 0, 0))
        turned = math.degrees(math.atan2(start.cross(now).z, start.dot(now)))
        self.assertAlmostEqual(abs(turned), 90, delta=15, msg=f"the crank turned {turned:.1f}")
        self.assertTrue(all(joints.is_met(j) for j in self.joints), "the joints still hold")
        self.assertLess(step, 0.15, f"a step of the drag took {step:.2f} s")

    def test_turned_on_its_joints_it_isnt_snapped_when_let_go(self):
        """The engine's crankshaft, turned and let go, was snapped into the back bearing and then the crankcase's
        holes, its journal on their axis: two more joints, and it turned no more (POLISH #115). A part its joints hold
        moves only as they let it; only a loose part snaps when let go."""
        ring = assembly.new_part(self.doc)  # loose, round the disc's top: a hole of the disc's size
        outside = ring.newObject("PartDesign::AdditiveCylinder", "Outside")
        outside.Radius, outside.Height = 20, 5
        bore = ring.newObject("PartDesign::SubtractiveCylinder", "Bore")
        bore.Radius, bore.Height = 15, 5
        self.doc.recompute()
        ring.Placement.Base = V(50, 30, 25)
        self.doc.recompute()
        made = assembly.assembly_of(self.doc)
        before = {j.Name for j in assembly.joint_group(made).Group}
        self.turn_the_crank()
        added = [j.Label for j in assembly.joint_group(made).Group if j.Name not in before]
        self.assertEqual(added, [], "no joint made by letting go")
        from studio.shell import snap as snap_shell

        self.assertIsNone(snap_shell.current_box(), "no snap box")

    def test_the_rod_dragged_moves_the_crank_and_the_piston(self):
        """The user's batch 7 drags (POLISH #118): the connecting rod dragged moved off its joints (the crank and the
        piston stayed), the head tipped 2.6 degrees, and "Ignoring bad solve, a grounded object moved" twice. A rod
        can't go wherever the pointer goes, as a crank can turn wherever it's turned: held there (#114), the design was
        solved round a place it can't be. Dragged, it takes the crank and the piston along as far as they let it."""
        from StudioTests import console
        from StudioTests.test_joints import screwed_down

        plate, where = screwed_down(self, self.base, (5, 15, 20), (25, 30, 3))
        made = assembly.assembly_of(self.doc)
        self.assertEqual(made.solve(), 0)
        base = FreeCAD.Placement(self.base.Placement)
        grab = V(90, 30, 30)  # on the rod's top, between its ends
        path = [grab + V(0, -2 * n, 0) for n in range(10)]  # across the piston's way: the crank turns
        pixels = [StudioGui.view_point(p.x, p.y, p.z) for p in path]
        broken, moved = [], []

        def drag():
            StudioGui.view_mouse("move", *pixels[0])
            settle(100)
            StudioGui.view_mouse("press", *pixels[0])
            settle()
            for step, px in enumerate(pixels[1:], 1):
                StudioGui.view_mouse("move", *px)
                settle(30)
                broken.extend((step, j.Label) for j in self.joints if not joints.is_met(j))
                moved.extend((step, part.Label) for part, placement in where.items()
                             if not part.Placement.isSame(placement, 1e-6))
                if not self.base.Placement.isSame(base, 1e-9):
                    moved.append((step, self.base.Label))
            StudioGui.view_mouse("release", *pixels[-1])
            settle(150)

        said = console.said_during(drag)
        self.assertEqual(broken, [], "every joint holds at every step")
        self.assertEqual(moved, [], "nothing held to the base moves")
        self.assertNotIn("Ignoring bad solve", said)
        self.assertGreater(abs(self.piston.Placement.Base.x - 100), 1, f"the piston moved: {self.piston.Placement}")
        self.assertFalse(self.crank.Placement.isSame(self.was[self.crank.Name], 1e-3), "the crank turned")

    def test_a_part_screwed_down_isnt_dragged(self):
        """A part held rigidly to the grounded one (the engine's head, screwed to the cylinder as the cylinder is to
        the crankcase), dragged, moves no more than it does, and FreeCAD says nothing."""
        from StudioTests import console
        from StudioTests.test_joints import screwed_down

        plate, where = screwed_down(self, self.base, (5, 15, 20), (25, 30, 3))
        made = assembly.assembly_of(self.doc)
        self.assertEqual(made.solve(), 0)
        base = FreeCAD.Placement(self.base.Placement)
        grab = V(17, 22, 23)  # on the plate's top, between its screws
        path = [grab + V(3 * n, 2 * n, 0) for n in range(12)]
        pixels = [StudioGui.view_point(p.x, p.y, p.z) for p in path]
        moved = []

        def drag():
            StudioGui.view_mouse("move", *pixels[0])
            settle(100)
            StudioGui.view_mouse("press", *pixels[0])
            settle()
            for step, px in enumerate(pixels[1:], 1):
                StudioGui.view_mouse("move", *px)
                settle(30)
                moved.extend((step, part.Label) for part, placement in where.items()
                             if not part.Placement.isSame(placement, 1e-6))
                if not self.base.Placement.isSame(base, 1e-9):
                    moved.append((step, self.base.Label))
            StudioGui.view_mouse("release", *pixels[-1])
            settle(150)

        said = console.said_during(drag)
        self.assertEqual(moved, [], "nothing screwed down moves")
        self.assertNotIn("Ignoring bad solve", said)


if __name__ == "__main__":
    unittest.main()
