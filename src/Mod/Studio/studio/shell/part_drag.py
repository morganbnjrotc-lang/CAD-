# SPDX-License-Identifier: LGPL-2.1-or-later
"""Parts dragged in the view as their joints allow, with no assembly mode (PLAN 5.5, docs/adr/0023).

Grab a part of an assembly and drag it: it moves as its joints let it, the solver live, as in Fusion. A part on a
revolute joint turns about its axis, on a slider slides along it, on a ball swivels; a part with no joint follows
the pointer across the view; a grounded part stays where it is; the parts joined to the one dragged come along.
Each drag is one undo step. A click still only picks, and nothing is dragged while a tool is open.

FreeCAD's assembly does the dragging (its solver's drag steps), but only in its assembly mode. StudioGui passes it
the mouse outside that mode (StudioGui.drag_parts; FreeCAD's drag patched to run there, moving only the part under
the pointer: docs/CORE_PATCHES.md). This module watches every 3D view: the open ones, and each one a design
opened or made later shows in.
"""

import FreeCADGui
from PySide import QtCore  # FreeCAD's PySide shim

_watch = None


class Watch:
    """FreeCADGui's document observer: a design made, opened or brought to the front gets its views watched."""

    def __init__(self):
        self.watched = 0  # views watched so far

    def watch_views(self):
        import StudioGui  # Studio's C++ helpers

        self.watched += StudioGui.drag_parts()

    def later(self):
        QtCore.QTimer.singleShot(0, self.watch_views)  # its view shows after the design is made

    def slotCreatedDocument(self, gui_document):
        self.later()

    def slotActivateDocument(self, gui_document):
        self.later()


def install_once():
    global _watch
    if _watch is None:
        _watch = Watch()
        FreeCADGui.addDocumentObserver(_watch)
        _watch.watch_views()
    return _watch


def current():
    return _watch
