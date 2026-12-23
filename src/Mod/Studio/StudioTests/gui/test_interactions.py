# SPDX-License-Identifier: LGPL-2.1-or-later
"""Interactions in the app (PLAN 5.10, docs/adr/0028; studio.shell.interactions).

A hammer dragged into a pin (real mouse events through the view, seen from the top) stops where it touches it.
Mesh Gears turns two picked gears together; Follow Cam holds a picked flat face against a picked round face.
"""

import unittest

import FreeCAD
import FreeCADGui

import StudioGui
from StudioTests.gui.sketch_input import camera_still, settle
from StudioTests.test_interactions import _Design
from studio.services import assembly, library

V = FreeCAD.Vector


class InTheApp(_Design, unittest.TestCase):
    def setUp(self):
        super().setUp()
        FreeCADGui.setActiveDocument(self.doc.Name)
        FreeCADGui.Selection.clearSelection()
        settle(50)

    def close(self):
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
        FreeCADGui.Selection.clearSelection()
        super().close()
        settle(50)

    def top(self, middle, height):
        view = FreeCADGui.ActiveDocument.ActiveView
        view.setCameraType("Orthographic")
        view.viewTop()
        camera_still(view)
        camera = view.getCameraNode()
        camera.height.setValue(height)
        camera.position.setValue(middle.x, middle.y, 300)
        camera_still(view)

    def drag(self, start, end, steps=12):
        x0, y0 = StudioGui.view_point(start.x, start.y, start.z)
        x1, y1 = StudioGui.view_point(end.x, end.y, end.z)
        StudioGui.view_mouse("press", x0, y0)
        settle()
        for n in range(1, steps + 1):
            StudioGui.view_mouse("move", x0 + (x1 - x0) * n / steps, y0 + (y1 - y0) * n / steps)
            settle(30)
        StudioGui.view_mouse("release", x1, y1)
        settle(300)

    def test_a_dragged_hammer_stops_at_the_pin(self):
        pin = self.box(V(50, -5, 0), 10, 10, 10)
        self.held(pin, "Slider", along=V(1, 0, 0))
        hammer = self.box(V(0, -5, 0), 10, 10, 10)
        self.held(hammer, "Slider", along=V(1, 0, 0))  # a hammer on its guide: part of a mechanism
        self.top(V(40, 0, 0), 160)
        self.drag(V(5, 0, 10), V(85, 0, 10))
        self.assertAlmostEqual(hammer.Shape.BoundBox.XMax, 50, delta=0.2, msg="stopped where it touches")
        self.assertLessEqual(hammer.Shape.common(pin.Shape).Volume, 0.01)

    def case_round(self, part, clearance):
        """A block round `part`, not joined to it, its bore `clearance` wider than `part` all round."""
        box = part.Shape.BoundBox
        radius = max(box.XLength, box.YLength) / 2 + clearance
        case = self.box(V(box.Center.x - radius - 5, box.Center.y - radius - 5, box.ZMin), 2 * radius + 10,
                        2 * radius + 10, box.ZLength)
        bore = case.newObject("PartDesign::SubtractiveCylinder", "Bore")
        bore.Radius, bore.Height = radius, box.ZLength
        bore.Placement.Base = V(radius + 5, radius + 5, 0)
        self.doc.recompute()
        return case

    def turn(self, middle, radius, degrees=90, steps=12):
        """Drag from `radius` off `middle` round it by `degrees`; the time a step took, waits left out."""
        import math
        import time

        path = [middle + V(radius * math.cos(math.radians(a)), radius * math.sin(math.radians(a)), 0)
                for a in (degrees * n / steps for n in range(steps + 1))]
        pixels = [StudioGui.view_point(p.x, p.y, p.z) for p in path]
        StudioGui.view_mouse("move", *pixels[0])
        settle(100)
        StudioGui.view_mouse("press", *pixels[0])
        settle()
        started = time.perf_counter()
        for px in pixels[1:]:
            StudioGui.view_mouse("move", *px)
            settle(30)
        step = (time.perf_counter() - started) / steps - 0.030
        StudioGui.view_mouse("release", *pixels[-1])
        settle(300)
        return step

    def turned(self, part, was):
        import math

        start, now = was.Rotation.multVec(V(1, 0, 0)), part.Placement.Rotation.multVec(V(1, 0, 0))
        return abs(math.degrees(math.atan2(start.cross(now).z, start.dot(now))))

    def test_a_gear_turning_near_a_part_turns_without_a_wait(self):
        """The user's try of engine batch 9: the flywheel dragged round shuddered, and with the solve quick (each
        screw held to two parts, #153) a step still took 14 s: every step, each moving part was cut against each part
        round it (the crankcase's box holds them all) to see whether they touched, 0.4 s a gear."""
        gear = library.make(self.doc, "Spur gear", "module 1", teeth=32)
        self.doc.recompute()
        self.held(gear, "Revolute")
        self.case_round(gear, clearance=1)
        middle = gear.Shape.BoundBox.Center
        top = gear.Shape.BoundBox.ZMax
        self.top(middle, 80)
        was = FreeCAD.Placement(gear.Placement)
        step = self.turn(V(middle.x, middle.y, top), 12)
        self.assertAlmostEqual(self.turned(gear, was), 90, delta=12, msg="the gear turned: nothing in its way")
        self.assertLess(step, 0.1, f"a step of the drag took {step:.2f} s")

    def test_a_part_turning_in_a_bore_it_just_fits_turns(self):
        """A shaft in a bearing it isn't joined to (the engine's second bearing): their round faces touch, and
        touching isn't running into it."""
        disc, _ = self.disc(V(0, 0, 0), 15)
        self.held(disc, "Revolute")
        self.case_round(disc, clearance=0)
        self.top(V(0, 0, 0), 80)
        was = FreeCAD.Placement(disc.Placement)
        self.turn(V(0, 0, 5), 10)
        self.assertAlmostEqual(self.turned(disc, was), 90, delta=12, msg="the disc turned in its bore")

    def test_a_loose_part_passes_to_be_placed(self):
        pin = self.box(V(50, -5, 0), 10, 10, 10)
        self.held(pin, "Slider", along=V(1, 0, 0))
        loose = self.box(V(0, -5, 0), 10, 10, 10)
        self.top(V(40, 0, 0), 160)
        self.drag(V(5, 0, 10), V(85, 0, 10))
        self.assertGreater(loose.Shape.BoundBox.XMin, 70, "a loose part isn't stopped: it is being placed")

    def test_mesh_gears_on_two_picked_gears(self):
        small = library.make(self.doc, "Spur gear", "module 1", teeth=20)
        big = library.make(self.doc, "Spur gear", "module 1", teeth=40)
        big.Placement.Base = V(30, 0, 0)
        self.doc.recompute()
        self.held(small, "Revolute")
        self.held(big, "Revolute")
        FreeCADGui.Selection.addSelection(small)
        FreeCADGui.Selection.addSelection(big)
        settle()
        self.assertTrue(FreeCADGui.Command.get("Studio_MeshGears").isActive())
        steps = self.doc.UndoCount
        FreeCADGui.runCommand("Studio_MeshGears", 0)
        settle()
        made = assembly.joint_group(assembly.assembly_of(self.doc)).Group
        self.assertIn("Gears", [getattr(j, "JointType", "") for j in made])
        self.assertEqual(self.doc.UndoCount, steps + 1)

    def test_a_failure_puts_everything_back_and_says_so(self):
        """Not only a refusal (a ValueError): anything that goes wrong part way (FreeCAD's joint code once
        crashed with "Access violation") leaves nothing half made and no undo step open."""
        from studio.services import interactions as service
        from PySide import QtWidgets  # FreeCAD's PySide shim

        small = library.make(self.doc, "Spur gear", "module 1", teeth=20)
        big = library.make(self.doc, "Spur gear", "module 1", teeth=40)
        big.Placement.Base = V(30, 0, 0)
        self.doc.recompute()
        original = service.mesh

        def half_then_fail(a, b):
            self.doc.addObject("App::FeaturePython", "HalfMade")
            raise OSError("Access violation")

        service.mesh = half_then_fail
        self.addCleanup(setattr, service, "mesh", original)
        FreeCADGui.Selection.addSelection(small)
        FreeCADGui.Selection.addSelection(big)
        settle()
        steps = self.doc.UndoCount
        FreeCADGui.runCommand("Studio_MeshGears", 0)
        settle()
        self.assertIsNone(self.doc.getObject("HalfMade"), "nothing half made")
        self.assertIsNone(FreeCAD.getActiveTransaction(), "no undo step left open")
        self.assertEqual(self.doc.UndoCount, steps)
        boxes = FreeCADGui.getMainWindow().findChildren(QtWidgets.QMessageBox, "StudioInteractionMessage")
        said = [box.text() for box in boxes if box.isVisible()]
        for box in boxes:
            box.close()
        self.assertTrue(any("Access violation" in text for text in said), said)

    def test_follow_cam_on_two_picked_faces(self):
        cam, _ = self.disc(V(0, 0, 0), 20, offset=V(8, 0, 0))
        self.held(cam, "Revolute")
        follower = self.box(V(40, -5, 0), 20, 10, 5)
        self.held(follower, "Slider", along=V(1, 0, 0))
        made = assembly.assembly_of(self.doc)
        round_face = next(f"Face{n}" for n, f in enumerate(cam.Shape.Faces, 1)
                          if f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - 20) < 1e-6)
        FreeCADGui.Selection.addSelection(self.doc.Name, made.Name, f"{follower.Name}.{follower.Tip.Name}.Face1")
        FreeCADGui.Selection.addSelection(self.doc.Name, made.Name, f"{cam.Name}.{cam.Tip.Name}.{round_face}")
        settle()
        picks = [(s.ObjectName, s.SubElementNames) for s in FreeCADGui.Selection.getSelectionEx("", 0)]
        self.assertTrue(FreeCADGui.Command.get("Studio_FollowCam").isActive(), picks)
        FreeCADGui.runCommand("Studio_FollowCam", 0)
        settle()
        self.assertAlmostEqual(follower.Shape.BoundBox.XMin, 28, places=3)

    def test_follow_cam_on_another_of_a_part(self):
        """The engine's exhaust tappet (batch 9): Clone's other of the intake tappet, a link. A click on it lands on
        the first tappet's feature: the part picked is the copy, not the first one."""
        import Part

        follower = self.box(V(40, -5, 0), 20, 10, 5)
        self.held(follower, "Slider", along=V(1, 0, 0))
        copy = assembly.another(follower)
        copy.Placement.Base = V(40, -45, 0)
        self.doc.recompute()
        self.held(copy, "Slider", along=V(1, 0, 0))
        cam, _ = self.disc(V(0, -40, 0), 20, offset=V(8, 0, 0))
        self.held(cam, "Revolute")
        made = assembly.assembly_of(self.doc)
        round_face = next(f"Face{n}" for n, f in enumerate(cam.Shape.Faces, 1)
                          if f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - 20) < 1e-6)
        FreeCADGui.Selection.addSelection(self.doc.Name, made.Name, f"{copy.Name}.{follower.Tip.Name}.Face2")
        FreeCADGui.Selection.addSelection(self.doc.Name, made.Name, f"{cam.Name}.{cam.Tip.Name}.{round_face}")
        settle()
        self.assertTrue(FreeCADGui.Command.get("Studio_FollowCam").isActive())
        FreeCADGui.runCommand("Studio_FollowCam", 0)
        settle()
        self.assertAlmostEqual(Part.getShape(copy).BoundBox.XMin, 28, places=3, msg="the copy against the cam")
        self.assertAlmostEqual(follower.Shape.BoundBox.XMin, 40, places=3, msg="the first one where it was")

    def test_another_of_a_part_dragged_loose_isnt_stopped_by_the_first_ones_joint(self):
        """Clone's copy is loose till it is joined: dragged to where it goes, it may pass over others (as a part
        being placed does), though the part it is another of is on a joint."""
        from studio.shell import interactions as shell

        pin = self.box(V(50, -5, 0), 10, 10, 10)
        self.held(pin, "Slider", along=V(1, 0, 0))
        hammer = self.box(V(0, -5, 0), 10, 10, 10)
        self.held(hammer, "Slider", along=V(1, 0, 0))
        copy = assembly.another(hammer)
        copy.Placement.Base = V(0, 20, 0)
        self.doc.recompute()
        made = assembly.assembly_of(self.doc)
        grabbed = f"{copy.Name}.{hammer.Tip.Name}.Face6"
        shell.heard("start", self.doc.Name, made.Name, grabbed)
        copy.Placement.Base = V(50, -5, 0)  # dragged onto the pin, on its way
        shell.heard("step", self.doc.Name, made.Name, grabbed)
        shell.heard("end", self.doc.Name, made.Name, grabbed)
        self.assertEqual(copy.Placement.Base, V(50, -5, 0), "not stopped")


if __name__ == "__main__":
    unittest.main()
