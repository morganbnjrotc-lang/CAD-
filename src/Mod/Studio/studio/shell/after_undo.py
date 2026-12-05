# SPDX-License-Identifier: LGPL-2.1-or-later
"""The design up to date after Ctrl+Z and redo (studio.services.tidy; docs/adr/0031).

FreeCAD's Ctrl+Z puts things back but leaves them marked to recompute (the mark on their icons): the user,
2026-12-04, saw it stay on a part after Ctrl+Z, "FreeCAD has a habit of remembering mistakes". Right after each
Ctrl+Z and redo, what it marked is recomputed (FreeCAD ignores a recompute asked for during one, so it waits for
the event loop), with the wait cursor while it takes.
"""

import FreeCAD
from PySide import QtCore, QtWidgets  # FreeCAD's PySide shim

from studio.services import tidy


def _catch_up(name):
    doc = FreeCAD.listDocuments().get(name)
    if doc is None or not doc.isTouched():
        return
    QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
    try:
        tidy.catch_up(doc)
    finally:
        QtWidgets.QApplication.restoreOverrideCursor()


def heard(doc):
    """`doc` was just undone or redone: caught up once the undo is over."""
    name = doc.Name
    QtCore.QTimer.singleShot(0, lambda: _catch_up(name))


def install_once():
    tidy.install_once().after = heard
