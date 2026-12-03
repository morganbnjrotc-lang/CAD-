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

Others hear of each drag (`listen`): snapping together when a part is let go (PLAN 5.9), parts stopped where they
touch (5.10). Each listener gets (kind, document, assembly, sub): "start" before anything moves, "step" after each
move, "end"; one that fails is reported and the drag goes on.
"""

import FreeCAD
import FreeCADGui
from PySide import QtCore  # FreeCAD's PySide shim

_watch = None
_listeners = []


def listen(listener):
    """`listener(kind, document, assembly, sub)` hears of every drag from now on."""
    if listener not in _listeners:
        _listeners.append(listener)


def heard(kind, document, made, sub):
    for listener in list(_listeners):
        try:
            listener(kind, document, made, sub)
        except Exception as e:  # noqa: BLE001 (a listener never stops a drag)
            FreeCAD.Console.PrintError(f"Studio: a drag's {kind}: {e}\n")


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
        try:
            import StudioGui

            StudioGui.on_drag(heard)
        except Exception as e:  # noqa: BLE001 (an older StudioGui: no one hears of drags)
            FreeCAD.Console.PrintWarning(f"Studio: nothing hears of drags: {e}\n")
    return _watch


def current():
    return _watch
