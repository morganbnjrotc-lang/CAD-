# SPDX-License-Identifier: LGPL-2.1-or-later
"""A part's flat pattern kept in the design (PLAN 6, docs/adr/0044): a solid laid flat beside the part, following it.

Drawings and the DXF come from it (or straight from the part). It goes by the part's shape (`Source`) and the K factor;
where it lies is the user's: moved, it stays there as the part changes.
"""

import FreeCAD

from studio.services import unfold

V = FreeCAD.Vector
GROUP = "Flat Pattern"
GAP = 10.0  # mm from the part


def sheet(source, k=unfold.K_FACTOR):
    """`source`'s sheet (studio.services.unfold.Sheet), in its own coordinates."""
    shape = source.Shape
    if len(shape.Solids) != 1:
        raise ValueError(f"{source.Label} isn't one solid, so it can't be laid flat.")
    return unfold.Sheet(shape.Solids[0], k=k)


class FlatPattern:
    """The proxy of a flat pattern (Part::FeaturePython)."""

    def __init__(self, obj):
        obj.Proxy = self
        self.add_properties(obj)

    @staticmethod
    def add_properties(obj):
        if not hasattr(obj, "Source"):
            obj.addProperty("App::PropertyLinkGlobal", "Source", GROUP, "The folded part")
        if not hasattr(obj, "KFactor"):
            obj.addProperty("App::PropertyFloatConstraint", "KFactor", GROUP,
                            "How far through the metal its neutral line is at a bend, from the inside: 0 to 1")
            obj.KFactor = (unfold.K_FACTOR, 0.0, 1.0, 0.01)

    def execute(self, obj):
        if obj.Source is None:
            raise ValueError("The part this was laid flat from is gone.")
        obj.Shape = sheet(obj.Source, obj.KFactor).flat().solid()

    def onDocumentRestored(self, obj):
        self.add_properties(obj)

    def dumps(self):
        return None

    def loads(self, state):
        return None


def is_flat_pattern(obj):
    return isinstance(getattr(obj, "Proxy", None), FlatPattern)


def make(source, k=unfold.K_FACTOR):
    """`source`'s flat pattern, beside it."""
    flat = sheet(source, k).flat()  # says what is wrong before anything is made
    made = source.Document.addObject("Part::FeaturePython", "FlatPattern")
    FlatPattern(made)
    made.Label = f"{source.Label}, flat"
    made.Source, made.KFactor = source, k
    place = source.getGlobalPlacement() if hasattr(source, "getGlobalPlacement") else source.Placement
    shape = source.Shape.copy()
    shape.Placement = place
    box, own = shape.BoundBox, flat.face.BoundBox
    made.Placement = FreeCAD.Placement(V(box.XMax + GAP - own.XMin, box.YMin - own.YMin, box.ZMin + flat.thickness),
                                       FreeCAD.Rotation())
    return made
