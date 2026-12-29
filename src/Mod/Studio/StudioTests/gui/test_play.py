# SPDX-License-Identifier: LGPL-2.1-or-later
"""Play in the app (PLAN 5R.7, engine batch 10; POLISH #157; studio.shell.play): the part picked, Assemble › Play,
Play: the motion worked out, then played; a spring drawn squashed; Close: all back as it was.

The design as the headless tests' (StudioTests.test_play): an eccentric cam turning on the base, a follower block
sliding against it, a grounded stop past it, a library spring between the follower and the stop.
"""

import time
import unittest

import FreeCAD
import FreeCADGui
from PySide import QtCore  # FreeCAD's PySide shim
from pivy import coin  # noqa: F401  (FreeCAD hands out Coin nodes only once pivy is loaded)

from StudioTests.gui.sketch_input import settle
from StudioTests.test_interactions import _Design
from StudioTests import test_joints
from studio.services import assembly, interactions, library
from studio.shell import play as shell

V = FreeCAD.Vector


class PlayPanel(_Design, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(self.close_panel)
        self.cam, _ = self.disc(V(0, 0, 0), 20, offset=V(-8, 0, 0))
        self.held(self.cam, "Revolute")
        self.follower = self.box(V(40, -5, 0), 20, 10, 5)
        self.held(self.follower, "Slider", along=V(1, 0, 0))
        round_face = next(f"Face{n}" for n, f in enumerate(self.cam.Shape.Faces, 1)
                          if f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - 20) < 1e-6)
        interactions.follow(self.follower, f"{self.follower.Tip.Name}.Face1", self.cam,
                            f"{self.cam.Tip.Name}.{round_face}")
        stop = self.box(V(56, -5, 0), 10, 10, 5)
        assembly.set_grounded(stop, True)
        (self.spring,) = library.insert(self.doc, "Compression spring", "4 mm", length=30,
                                        at=[(V(32, 0, 2.5), V(-1, 0, 0), self.follower)])
        self.doc.recompute()
        FreeCADGui.setActiveDocument(self.doc.Name)
        FreeCADGui.Selection.clearSelection()
        settle(50)

    def close_panel(self):
        panel = shell.current_panel()
        if panel is not None:
            panel.reject()
            settle(50)
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
            settle(50)

    def squash_node(self):
        root = self.spring.ViewObject.RootNode
        for i in range(root.getNumChildren()):
            child = root.getChild(i)
            if child.getName() == shell.SQUASH_NODE:
                return child
        return None

    def wait_for(self, done, seconds=10.0):
        end = time.perf_counter() + seconds
        while not done() and time.perf_counter() < end:
            settle(20)
        return done()

    def test_the_motion_plays_the_spring_squashes_and_close_puts_all_back(self):
        names = sorted(o.Name for o in self.doc.Objects)
        was = {p.Name: FreeCAD.Placement(p.Placement) for p in assembly.parts(self.doc)}
        undo = self.doc.UndoCount
        FreeCADGui.Selection.addSelection(self.doc.Name, self.cam.Name)
        FreeCADGui.runCommand("Studio_Play")
        settle(100)
        panel = shell.current_panel()
        self.assertIsNotNone(panel, "the Play panel is open")
        self.assertIn(self.cam.Label, panel.what.text())
        panel.turns.setValue(1)
        panel.seconds.setValue(1)
        panel.play_button.click()
        self.assertTrue(panel.playing())
        self.assertIn("frames", panel.note.text())
        frames = len(panel.motion)
        self.assertTrue(self.wait_for(lambda: panel.frame >= frames // 2), f"played to frame {panel.frame}")
        panel.play_button.click()  # Pause
        self.assertFalse(panel.playing())
        panel.slider.setValue(frames // 2)  # half way round: the follower out, the spring squashed
        settle(50)
        self.assertEqual(panel.frame, frames // 2)
        self.assertAlmostEqual(self.follower.Shape.BoundBox.XMin, 28, delta=0.2)
        node = self.squash_node()
        self.assertIsNotNone(node, "the spring drawn squashed")
        self.assertAlmostEqual(node.scaleFactor.getValue()[2], (56 - 48) / 24, delta=0.02)
        panel.reject()  # Close
        settle(100)
        self.assertIsNone(shell.current_panel())
        self.assertIsNone(self.squash_node(), "the spring drawn as built")
        self.assertEqual(sorted(o.Name for o in self.doc.Objects), names)
        for part in assembly.parts(self.doc):
            self.assertTrue(part.Placement.isSame(was[part.Name], 1e-6), part.Label)
        self.assertEqual(self.doc.UndoCount, undo, "no step to undo")

    def test_it_plays_in_time_every_frame_shown(self):
        """The user's engine played at 21 frames a second, its 2 second turns taking 2.9: Qt's timer on Windows ticked
        in 15.6 ms steps (a 33 ms frame came each 47 ms), and each tick showed the next frame (engine batch 10)."""
        from studio.services import play as service

        FreeCADGui.Selection.addSelection(self.doc.Name, self.cam.Name)
        FreeCADGui.runCommand("Studio_Play")
        settle(100)
        panel = shell.current_panel()
        panel.turns.setValue(2)
        panel.seconds.setValue(2)
        shown = []
        show = panel._show
        panel._show = lambda frame: (shown.append(frame), show(frame))
        panel.play_button.click()  # worked out, then played
        start, first = time.perf_counter(), panel.frame
        settle(1000)
        took = time.perf_counter() - start
        reached = panel.frame - first
        self.assertAlmostEqual(reached, took * service.FPS, delta=3, msg=f"{reached} frames in {took:.2f} s: in time")
        # each frame shown (a busy machine skips a few to keep time; Qt's coarse timer showed 71% of them)
        self.assertEqual(panel._timer.timerType(), QtCore.Qt.PreciseTimer)
        self.assertGreaterEqual(len(set(shown)), 0.75 * took * service.FPS, f"{len(set(shown))} frames shown")

    def test_the_toolbar_closes_it(self):
        """Play changes nothing, and the toolbar over its panel said "Finish keeps the changes" (POLISH #168)."""
        from studio.shell import window

        FreeCADGui.Selection.addSelection(self.doc.Name, self.cam.Name)
        FreeCADGui.runCommand("Studio_Play")
        settle(200)
        actions = window.current().tools.actions()
        self.assertEqual([a.text() for a in actions], ["Close"])
        actions[0].trigger()
        settle(100)
        self.assertIsNone(shell.current_panel())

    def test_a_part_that_turns_on_nothing_is_said(self):
        FreeCADGui.Selection.addSelection(self.doc.Name, self.follower.Name)
        FreeCADGui.runCommand("Studio_Play")
        settle(100)
        panel = shell.current_panel()
        self.assertIn("turns on no joint", panel.what.text())
        self.assertFalse(panel.play_button.isEnabled())
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.doc.Name, self.cam.Name)  # the cam clicked with the panel open
        settle(100)
        self.assertIn(self.cam.Label, panel.what.text())
        self.assertTrue(panel.play_button.isEnabled())


if __name__ == "__main__":
    unittest.main()



class MendedInTheApp(test_joints.Mended):
    """In the app a joint whose spot was lost is mended once the part is recomputed (engine batch 10: the tappet's
    Helix deleted)."""

    # Headless only: here the joint is mended as the part is recomputed (batch 11), so its spot is never found lost
    test_a_joint_whose_spot_was_lost_is_named_again_where_it_was = None

    def test_a_feature_deleted_leaves_its_joints_holding(self):
        self.delete_lug()
        settle(100)
        self.assertFalse([s for s in self.joint.Reference2[1] if s.startswith("?")], self.joint.Reference2[1])
        self.assertTrue(self.joint.Placement2.isSame(self.frame, 1e-9))
        self.assertTrue(self.tilted_and_solved(), "held")
