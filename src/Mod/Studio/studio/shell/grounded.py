# SPDX-License-Identifier: LGPL-2.1-or-later
"""Grounded parts shown in the model tree: a pin on their icon, as Fusion shows them (PLAN 5.4). FreeCAD's red
lock for a grounded part, drawn at its middle in the view, shows only while the part does: hidden (Space) to see
inside, the crankcase's lock stayed, over the cylinder in front of it, which looked held (engine batch 7, POLISH #109).

The user's try (2026-12-01): a design's first part is grounded by itself (the solver needs one part held still)
and nothing said so; they grounded a second part, and joining the two couldn't move either. The pin follows
Ground (both ways), a new assembly, undo and redo, and designs opened. It checks once a design is recomputed
(every command that grounds or frees a part recomputes), opened, undone or redone, not on every change. FreeCAD
tells Python's observers nothing once a design has been read, so a design made or opened is looked at when FreeCAD
is back to its events, once it is read.
"""

import os

import FreeCAD
from PySide import QtCore  # FreeCAD's PySide shim

from studio.services import assembly
from studio.shell import badges

KIND = "grounded"
PIN = os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "badges", "grounded.svg")
TOOLTIP = "Grounded: held still, the other parts joined to it. Ground frees it."
WAIT_MS = 100  # between looks at a design still being read

_watch = None


class Watch:
    """FreeCAD's document observer: a design's grounded parts get the pin, freed ones lose it."""

    def __init__(self):
        self._pinned = {}  # document name -> names of the parts with the pin

    def refresh(self, doc):
        before = self._pinned.pop(doc.Name, set())
        now = {part.Name for part in assembly.parts(doc) if assembly.is_grounded(part)}
        for name in before - now:
            badges.put((doc.Name, name), KIND, "")
        for name in now:  # again too: undo and redo can make a part's icon anew
            badges.put((doc.Name, name), KIND, PIN, TOOLTIP)
        if now:
            self._pinned[doc.Name] = now
        for part in assembly.parts(doc):  # a part grounded while hidden, a design opened
            _lock_follows(part)

    def pinned(self, doc):
        return set(self._pinned.get(doc.Name, ()))

    def later(self, name, wait=0):
        """The design named `name` looked at once FreeCAD is back to its events and has read it (opening shows
        progress, which runs events while it reads)."""
        QtCore.QTimer.singleShot(wait, lambda: self._read(name))

    def _read(self, name):
        doc = FreeCAD.listDocuments().get(name)
        if doc is None:  # closed meanwhile
            return
        if FreeCAD.isRestoring() or doc.Restoring:
            self.later(name, WAIT_MS)
            return
        self.refresh(doc)

    # FreeCAD's document observer
    def slotCreatedDocument(self, doc):
        self.later(doc.Name)  # made, or being opened: FreeCAD has yet to read it

    def slotRecomputedDocument(self, doc):
        self.refresh(doc)

    def slotUndoDocument(self, doc):
        self.refresh(doc)

    def slotRedoDocument(self, doc):
        self.refresh(doc)

    def slotDeletedDocument(self, doc):
        self._pinned.pop(doc.Name, None)
        badges.forget(doc.Name)

    def slotChangedObject(self, obj, prop):
        if prop == "Visibility" and getattr(obj, "TypeId", "") != "App::FeaturePython":  # not a joint's own
            names = obj.Document.Name, obj.Name
            QtCore.QTimer.singleShot(0, lambda: _lock_follows_named(*names))  # not inside FreeCAD's change


def _lock_follows_named(doc_name, name):
    doc = FreeCAD.listDocuments().get(doc_name)
    part = doc.getObject(name) if doc is not None else None
    if part is not None:
        _lock_follows(part)


def _lock_follows(part):
    """The part's red lock in the view shown as the part is."""
    for joint in assembly.grounding(part):
        if joint.Visibility != part.Visibility:
            joint.Visibility = part.Visibility


def install_once():
    global _watch
    if _watch is None:
        _watch = Watch()
        FreeCAD.addDocumentObserver(_watch)
    return _watch


def current():
    return _watch
