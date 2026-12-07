# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where FreeCAD's Tasks panel floats (PLAN 3.10).

The panel (a sketch's tools, Extrude's length, a fillet's edges) floats at the right of the 3D view. FreeCAD
makes it as tall as the view under the navigation cube and 352 px wide; the user found that tall and
skinny and asked for "medium, and slightly wider". Studio keeps it under the cube and WIDTH wide. Medium
(about two thirds as tall as the room there, never shorter than MIN_HEIGHT while there is room) cut tasks
off: Extrude's and Shell's fields scrolled out of view, and the user asked (engine batch 1, 2026-12-06) "the
task bar should automatically size so that everything is in view". With a task open the panel is as tall
as the task needs (never shorter than FIT_MIN), up to the room under the cube; with none, medium.

FreeCAD lays its floating panels out from parameters (BaseApp/MainWindow/DockWindows/OverlayRight):
`Width`, and `Offset2`, the room it leaves free below the panel. It lays every panel out again whenever
one of them changes, so `FreeCADTasksPanel` writes them only when they change. The width is Studio's
once; after that it's the user's (FreeCAD saves it when the user drags the panel's edge).

Between tasks the panel is empty. FreeCAD makes it see-through (`Transparent`), and its "Auto task" mode,
the right panel's default, hides it only when it isn't (OverlayTabWidget::checkAutoHide): see-through
needs FreeCAD's stylesheet, which Studio doesn't load (docs/adr/0010), so the empty panel was a box over
the model. `make_solid` turns that off: the panel shows only while a task is open.
"""

import FreeCAD

from studio.services.settings import Setting, Settings

OVERLAY = "User parameter:BaseApp/MainWindow/DockWindows/OverlayRight"
WIDTH = 420  # px, a fifth wider than FreeCAD's 352
SHARE = 0.65  # of the room under the navigation cube
MIN_HEIGHT = 360  # px
FIT_MIN = 160  # px: the shortest panel for a task
CUBE_GAP = 10  # px FreeCAD keeps between the navigation cube and the panel
WIDTH_SET = Setting("Layout/TasksPanelWidthSet", False)


def bottom_gap(area_height: int, cube: int, wanted: int = 0) -> int:
    """The room to leave below the panel in a 3D area `area_height` px tall, the cube `cube` px, for a task
    that wants a panel `wanted` px tall (0: no task open)."""
    room = area_height - (cube + CUBE_GAP)
    panel = max(FIT_MIN, wanted) if wanted > 0 else max(MIN_HEIGHT, round(room * SHARE))
    return max(0, room - panel)


class FreeCADTasksPanel:
    """Writes the panel's size into FreeCAD's parameters for its floating right panel (`overlay`)."""

    def __init__(self, overlay: str = OVERLAY, settings: Settings | None = None):
        self._overlay = overlay
        self._settings = settings or Settings()

    def make_solid(self) -> bool:
        """Turns the panel's see-through off, so FreeCAD hides it while no task is open; True if it changed."""
        group = FreeCAD.ParamGet(self._overlay)
        if not group.GetBool("Transparent", True):  # FreeCAD's default for its right panel: see-through
            return False
        group.SetBool("Transparent", False)
        return True

    def apply(self, area_height: int, cube: int, wanted: int = 0) -> bool:
        """Sizes the panel for the 3D area's height and the open task (`wanted`, as in `bottom_gap`); True if
        a parameter changed."""
        group = FreeCAD.ParamGet(self._overlay)
        changed = False
        if not self._settings.get(WIDTH_SET):
            self._settings.set(WIDTH_SET, True)
            if group.GetInt("Width", 0) != WIDTH:
                group.SetInt("Width", WIDTH)
                changed = True
        gap = bottom_gap(area_height, cube, wanted)
        if group.GetInt("Offset2", 0) != gap:
            group.SetInt("Offset2", gap)
            changed = True
        return changed
