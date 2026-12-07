# SPDX-License-Identifier: LGPL-2.1-or-later
"""Keeps FreeCAD's Tasks panel at the right of the 3D view as tall as its task needs (PLAN 3.10, engine batch 1).

The size comes from studio.services.tasks_panel; here it follows the room in the main area and the task:
once Studio is active, shortly after the window stops changing size (FreeCAD lays its floating panels out
again each time one of their settings changes, so not on every step of a drag), when documents open or
close (the documents' tab bar, which FreeCAD's layout counts, appears with the first one), and as soon as a
task opens, ends or changes what it shows (StudioGui.follow_tasks calls back; StudioGui.tasks_fit
measures), once its panel shows. FreeCAD answers a written setting by taking its panels out and putting them
back, which took the keys from the task's field: StudioGui.hold_task_focus gives them back. The panel is made
solid once, so it hides between tasks instead of being an empty box over the model.
"""

import FreeCADGui
from PySide import QtCore  # FreeCAD's PySide shim

from studio.services.tasks_panel import FreeCADTasksPanel

SETTLE_MS = 250  # after the last resize
TASK_MS = 30  # after the task last changed: soon, so the panel doesn't visibly jump


class _Follow(QtCore.QObject):
    """Watches the main window's size (the main window is the one FreeCAD widget Python may hold)."""

    def __init__(self, main, panel):
        super().__init__(main)
        self._main, self._panel = main, panel
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(SETTLE_MS)
        self._timer.timeout.connect(self.apply)
        self._task_timer = QtCore.QTimer(self)
        self._task_timer.setSingleShot(True)
        self._task_timer.setInterval(TASK_MS)
        self._task_timer.timeout.connect(self.fit_task)
        main.installEventFilter(self)

    def task_changed(self):
        """StudioGui.follow_tasks: a task opened, ended or changed what it shows."""
        self._task_timer.start()

    def eventFilter(self, watched, event):
        if watched is self._main and event.type() == QtCore.QEvent.Resize:
            self._timer.start()
        return False

    # FreeCADGui document observer
    def slotCreatedDocument(self, document):
        self._timer.start()

    def slotDeletedDocument(self, document):
        self._timer.start()

    def slotActivateDocument(self, document):
        self._timer.start()

    def fit_task(self):
        """The task changed: sized to it while one is open (when it ends the panel hides as it is)."""
        import StudioGui

        if StudioGui.tasks_fit() is not None:
            self.apply()

    def apply(self):
        import StudioGui  # Studio's C++ helpers

        area_height, cube = StudioGui.tasks_room()
        if area_height <= 0:
            return
        fit = StudioGui.tasks_fit()
        if fit is not None and StudioGui.tasks_panel_rect() is None:
            return  # a task, but its panel not shown yet: measured once it shows (StudioGui tells)
        if self._panel.apply(area_height, cube, fit[0] if fit else 0):
            # FreeCAD takes its panels out and puts them back for a written setting: the field with the keys
            # (Extrude's length) gets them back
            StudioGui.hold_task_focus()


_follow = None


def install_once():
    global _follow
    if _follow is None:
        import StudioGui  # Studio's C++ helpers

        panel = FreeCADTasksPanel()
        panel.make_solid()
        _follow = _Follow(FreeCADGui.getMainWindow(), panel)
        StudioGui.follow_tasks(_follow.task_changed)  # the panel hides once its task has ended
        FreeCADGui.addDocumentObserver(_follow)
        QtCore.QTimer.singleShot(0, _follow.apply)
