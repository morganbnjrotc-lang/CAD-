# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a feature made in the app starts as (PLAN 3.18; studio.services.new_features decides).

A feature made now gets Studio's name in the model tree (Extrude, Cut…) when it still has FreeCAD's own, as
it is made, inside its tool's undo step. Objects read from a file, or brought back by an undo, aren't new:
they keep their names.

A hole made with the Hole tool starts in the user's units' thread standard when its panel opens (the panel
follows the change). A hole a script makes keeps FreeCAD's start: with a standard, the size comes from it,
not from the script's Diameter.

A Revolve or Revolve Cut starts on an axis that works (studio.services.revolve_axis, POLISH #84): FreeCAD gives it the
sketch's up-and-down axis as the tool makes it, and when that runs through the sketch it is moved there and then,
before FreeCAD first works the feature out, so the panel opens on it with no error.
"""

import FreeCAD

from studio.services import new_features, revolve_axis

HOLE = "PartDesign::Hole"


class _Made:
    """FreeCAD document observer: objects made. (FreeCADGui's observers get a slotCreatedObject too, with view
    providers: a separate one, `_Opened`, watches the panels.)"""

    def __init__(self):
        self.hole = None  # (document, name) of the hole made last, until its panel opens or another is made
        self.revolve = None  # (document, name) of a revolve just made, until FreeCAD gives it its axis

    def slotCreatedObject(self, obj):
        doc = obj.Document
        if doc.Restoring or doc.Transacting:  # read from a file, or back from an undo: not made now
            return
        try:
            new_features.rename(obj)
        except Exception as exc:  # never in the way of making the feature
            FreeCAD.Console.PrintWarning(f"Studio: {obj.Name} keeps FreeCAD's name: {exc}\n")
        self.hole = (doc.Name, obj.Name) if obj.TypeId == HOLE else None
        self.revolve = (doc.Name, obj.Name) if obj.TypeId in revolve_axis.REVOLVES else None

    def slotChangedObject(self, obj, prop):
        if prop != "ReferenceAxis" or self.revolve is None or self.revolve != (obj.Document.Name, obj.Name):
            return
        self.revolve = None  # FreeCAD's start only: an axis the user picks later stays
        try:
            revolve_axis.start(obj)
        except Exception as exc:  # never in the way of making the feature
            FreeCAD.Console.PrintWarning(f"Studio: {obj.Name} keeps FreeCAD's axis: {exc}\n")


class _Opened:
    """FreeCADGui document observer: a panel opening for the hole just made."""

    def __init__(self, made):
        self._made = made

    def slotInEdit(self, view_provider):
        hole = getattr(view_provider, "Object", None)
        made, self._made.hole = self._made.hole, None
        if getattr(hole, "TypeId", "") != HOLE or made != (hole.Document.Name, hole.Name):
            return
        from studio.shell import units

        current = units.current()
        try:
            if current is not None and current.units and new_features.start_hole(hole, current.units):
                hole.recompute()
        except Exception as exc:
            FreeCAD.Console.PrintWarning(f"Studio: {hole.Name} keeps FreeCAD's thread standard: {exc}\n")


_made = None


def install_once():
    global _made
    if _made is None:
        import FreeCADGui

        _made = _Made()
        FreeCAD.addDocumentObserver(_made)
        FreeCADGui.addDocumentObserver(_Opened(_made))
    return _made
