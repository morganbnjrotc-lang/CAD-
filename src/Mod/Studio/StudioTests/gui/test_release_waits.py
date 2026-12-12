# SPDX-License-Identifier: LGPL-2.1-or-later
"""Studio's call after the mouse is let go waits while FreeCAD is busy (StudioGui.watch_mouse_release; found by the
engine's batch 4 steps in the app, 2026-12-12).

Extrude flipped on the cylinder (fins, holes): the click on Flipped recomputed the extrude, long enough for FreeCAD's
progress bar, which handles events in the middle of the work. Studio's call after the click's release came then, and
it works out shapes too (the extrude's tool against the part, studio.services.extrude): a second OpenCASCADE boolean
inside the first, which waited for the first one's threads, which waited for it: the app froze with no CPU in use.
The call now waits until no progress bar or recompute is running, then comes. A progress bar is started from Python
here, as OpenCASCADE's long operations do, so the moment is the same every run.
"""

import unittest
import uuid

import FreeCAD

import StudioGui
from StudioTests.gui.sketch_input import settle


class ReleaseDuringProgress(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("ReleaseWaits" + uuid.uuid4().hex[:8])  # a 3D view to let go in
        self.addCleanup(lambda: FreeCAD.closeDocument(self.doc.Name))
        settle(300)
        self.calls = []
        self.watch = StudioGui.watch_mouse_release(lambda: self.calls.append("let go"))
        self.addCleanup(StudioGui.unwatch_mouse_release, self.watch)
        self.progress = None
        self.addCleanup(self.stop)

    def stop(self):
        if self.progress is not None:
            self.progress.stop()
            self.progress = None

    def let_go(self):
        width, height = StudioGui.view_size()
        StudioGui.view_mouse("click", width // 2, height // 2)

    def test_called_after_a_release(self):
        self.let_go()
        settle(300)
        self.assertEqual(self.calls, ["let go"])

    def test_it_waits_for_the_progress_bar_and_then_comes(self):
        self.let_go()  # the click on Flipped: its release, then the recompute it starts, with a progress bar
        self.progress = FreeCAD.Base.ProgressIndicator()
        self.progress.start("A long boolean", 10)
        settle(400)
        self.assertEqual(self.calls, [], "called while FreeCAD's progress bar handled events")
        self.stop()
        settle(400)
        self.assertEqual(self.calls, ["let go"], "not called once the progress bar was done")
