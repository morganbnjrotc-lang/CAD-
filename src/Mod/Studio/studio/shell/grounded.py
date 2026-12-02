# SPDX-License-Identifier: LGPL-2.1-or-later
"""Grounded parts shown in the model tree: a pin on their icon, as Fusion shows them (PLAN 5.4).

The user's try (2026-12-01): a design's first part is grounded by itself (the solver needs one part held still)
and nothing said so; they grounded a second part, and joining the two couldn't move either. The pin follows
Ground (both ways), a new assembly, undo and redo, and designs opened. It checks once a design is recomputed
(every command that grounds or frees a part recomputes), opened, undone or redone, not on every change.
"""

import os

import FreeCAD

from studio.services import assembly
from studio.shell import badges

KIND = "grounded"
PIN = os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "badges", "grounded.svg")
TOOLTIP = "Grounded: held still, the other parts joined to it. Ground frees it."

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

    def pinned(self, doc):
        return set(self._pinned.get(doc.Name, ()))

    # FreeCAD's document observer
    def slotRecomputedDocument(self, doc):
        self.refresh(doc)

    def slotFinishRestoreDocument(self, doc):
        self.refresh(doc)

    def slotUndoDocument(self, doc):
        self.refresh(doc)

    def slotRedoDocument(self, doc):
        self.refresh(doc)

    def slotDeletedDocument(self, doc):
        self._pinned.pop(doc.Name, None)
        badges.forget(doc.Name)


def install_once():
    global _watch
    if _watch is None:
        _watch = Watch()
        FreeCAD.addDocumentObserver(_watch)
    return _watch


def current():
    return _watch
