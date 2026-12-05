# SPDX-License-Identifier: LGPL-2.1-or-later
"""Construction solids (PLAN 5.7, docs/adr/0025).

A part marked as a construction solid is there for reference only: a motor's envelope, a stand-in for a bought
part, a clearance to keep free. It stays a part of the design (joined, moved, modeled on, measured from), but:

- it is never combined with real solids: Combine (Part Design's Boolean) takes it out, whether it was added to
  another part or another part was added to it (`keep_out`, and `Watch` as it happens), and a part already
  combined isn't marked;
- it is left out of exports, drawings, the parts list and mass (`real`, `real_parts`).

The mark is a hidden property on the part, saved with the design; a feature of the part is construction with it.
No GUI here: the app shows it see-through (studio.shell.construction).
"""

from studio.services import assembly

MARK = "StudioConstruction"
BOOLEANS = ("PartDesign::Boolean",)


def is_construction(obj):
    """Whether `obj` (a part, or anything in one) is a construction solid's."""
    part = assembly.part_of(obj)
    return bool(getattr(obj if part is None else part, MARK, False))


def set_construction(obj, on=True):
    """Marks `obj`'s part as a construction solid (or a real one again); whether that changed anything. Raises
    ValueError for something that isn't in a part, and for a part combined with another (Combine)."""
    part = assembly.part_of(obj)
    if part is None:
        raise ValueError(f"{obj.Label} isn't a part: only a part (a solid) can be a construction solid")
    if bool(getattr(part, MARK, False)) == bool(on):
        return False
    if on:
        combines = combined_in(part)
        if combines:
            names = ", ".join(sorted({c.Label for c in combines}))
            raise ValueError(f"{part.Label} is combined with another part ({names}, Combine): a construction solid "
                             "is never combined. Take it out of the combine first.")
    if not hasattr(part, MARK):
        part.addProperty("App::PropertyBool", MARK, "Studio", "For reference only: never combined with real solids, "
                         "left out of exports, drawings, the parts list and mass")
        part.setEditorMode(MARK, 2)  # not in the property editor
    quiet(part, MARK)
    setattr(part, MARK, bool(on))
    return True


def quiet(obj, name):
    """`obj`'s property `name` changes without marking `obj` to recompute: nothing about its shape depends on it
    (the user, 2026-12-04, saw FreeCAD's recompute mark stay on a part just marked). Set each time, so a part
    marked before this was done is quiet too."""
    obj.setPropertyStatus(name, "Output")


def combined_in(part):
    """The combines (Part Design's Booleans) `part` takes part in: as one added, or as the part added to."""
    found = []
    for obj in part.Document.Objects:
        if obj.TypeId not in BOOLEANS:
            continue
        if part in obj.Group or (assembly.part_of(obj) == part and obj.Group):
            found.append(obj)
    return found


def keep_out(boolean):
    """Takes construction solids out of `boolean` (Part Design's Combine): ones added to it, or every part added
    when it is in a construction solid. Returns the parts taken out."""
    tools = list(boolean.Group)
    if is_construction(boolean):
        taken = tools
    else:
        taken = [t for t in tools if is_construction(t)]
    if taken:
        for part in taken:
            boolean.removeObject(part)
        for part in taken:
            if hasattr(part, "Visibility"):
                part.Visibility = True  # Combine hides what it takes in
    return taken


class Watch:
    """A document observer keeping construction solids out of combines as parts are added to them; `tell` hears
    a sentence for the user each time."""

    def __init__(self, tell):
        self.tell = tell
        self._busy = False

    def slotChangedObject(self, obj, prop):
        if self._busy or prop != "Group" or obj.TypeId not in BOOLEANS:
            return
        if not any(is_construction(t) for t in obj.Group) and not (obj.Group and is_construction(obj)):
            return
        self._busy = True
        try:
            taken = keep_out(obj)
        finally:
            self._busy = False
        if taken:
            names = ", ".join(p.Label for p in taken)
            into = assembly.part_of(obj)
            if is_construction(obj):
                self.tell(f"{into.Label} is a construction solid, so nothing is combined into it: {names} left out.")
            else:
                self.tell(f"{names} {'is a construction solid' if len(taken) == 1 else 'are construction solids'}, "
                          f"so {'it is' if len(taken) == 1 else 'they are'} never combined: left out of "
                          f"{obj.Label}.")


def real_parts(doc):
    """The design's parts that are real solids (for mass, the parts list)."""
    return [p for p in assembly.parts(doc) if not is_construction(p)]


def real(objects):
    """`objects` without construction solids (for exports and drawings): a construction part dropped, and an
    assembly holding one given as its real parts instead."""
    found = []
    for obj in objects:
        if is_construction(obj):
            continue
        if obj.TypeId == assembly.ASSEMBLY:
            inside = [o for o in obj.Group if assembly._is_part(o)]
            if any(is_construction(p) for p in inside):
                found.extend(p for p in inside if not is_construction(p))
                continue
        found.append(obj)
    return found

