# SPDX-License-Identifier: LGPL-2.1-or-later
"""What FreeCAD leaves loose after Ctrl+Z, redo and deleting, tidied (docs/adr/0031).

- FreeCAD's assembly remembers where each part was before its last solve, so a joint being changed can put them
  back (AssemblyObject::undoSolve, which FreeCAD runs as each joint is made). It remembers them by address, so a
  part taken away since (Ctrl+Z, redo, Delete) is gone from under it, and the next joint made crashed ("Illegal
  storage access"; the user's dowel pins, 2026-12-04). `forget_solve` clears what it remembers, and `Watch` does
  it as parts go.
- Ctrl+Z puts things back but leaves them marked to recompute (the mark on their icons), as if the design were
  out of date. `catch_up` recomputes what is marked. The app runs it right after each Ctrl+Z and redo: FreeCAD
  ignores a recompute asked for during one.

Installed when FreeCAD starts (Init.py), with or without its window.
"""

import FreeCAD

ASSEMBLY = "Assembly::AssemblyObject"


def forget_solve(doc):
    """`doc`'s assemblies forget where their parts were before their last solve."""
    for made in doc.findObjects(ASSEMBLY):
        made.clearUndo()


def catch_up(doc):
    """What is marked to recompute in `doc`, recomputed; whether anything was."""
    if not doc.isTouched():
        return False
    doc.recompute()
    return True


class Watch:
    """A document observer: assemblies forget their last solve as parts go (deleted, or taken away by Ctrl+Z or
    redo); `after`, when set, hears each document just undone or redone."""

    def __init__(self):
        self.after = None

    def slotDeletedObject(self, obj):
        doc = getattr(obj, "Document", None)
        if doc is not None:
            forget_solve(doc)

    def slotUndoDocument(self, doc):
        self._undone(doc)

    def slotRedoDocument(self, doc):
        self._undone(doc)

    def _undone(self, doc):
        forget_solve(doc)
        if self.after is not None:
            self.after(doc)


_watch = None


def install_once():
    """Starts watching every document (once)."""
    global _watch
    if _watch is None:
        _watch = Watch()
        FreeCAD.addDocumentObserver(_watch)
    return _watch


def installed():
    return _watch is not None


def watch():
    return _watch
