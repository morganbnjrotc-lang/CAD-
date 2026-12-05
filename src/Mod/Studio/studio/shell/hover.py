# SPDX-License-Identifier: LGPL-2.1-or-later
"""Over a part, the view says what a drag does (PLAN 5R, polish #15; studio.services.motion).

The user, 2026-12-04: "it needs to be way more obvious how to move the object... things need to be intuitive". With
the pointer over a part of the design, a label by it says what a drag does: "Drag to turn", "Drag to slide", "Drag
to move", "Fixed in place". A part that moves also lights up whole and the pointer becomes an open hand (StudioGui
draws them: `StudioGui.on_hover`). Nothing is said while a tool or an edit is open, when dragging does nothing
(PLAN 5.5's drag works the same way).
"""

import FreeCAD
import FreeCADGui

from studio.services import assembly, motion


def told(doc_name, object_name, sub):
    """What the pointer over `sub` of `object_name` says: (words, whether the part moves), or None."""
    if FreeCADGui.Control.activeDialog():
        return None
    doc = FreeCAD.listDocuments().get(doc_name)
    made = doc.getObject(object_name) if doc is not None else None
    if made is None or made.TypeId != assembly.ASSEMBLY or not sub:
        return None
    gui = FreeCADGui.getDocument(doc_name)
    if gui is None or gui.getInEdit() is not None:
        return None
    leaf = made.getSubObject(sub, retType=1)
    part = assembly.part_of(leaf) if leaf is not None else None
    if part is None:
        return None
    how = motion.how(part)
    return motion.WORDS[how], how != "fixed"


def _told(doc_name, object_name, sub):
    try:
        return told(doc_name, object_name, sub)
    except Exception as e:  # noqa: BLE001 (a hover never stops anything)
        FreeCAD.Console.PrintError(f"Studio: hover: {e}\n")
        return None


_installed = False


def install_once():
    global _installed
    if not _installed:
        import StudioGui

        StudioGui.on_hover(_told)
        _installed = True
