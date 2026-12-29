# SPDX-License-Identifier: LGPL-2.1-or-later
"""The metal a sheet metal part is made of (PLAN 6.5, docs/adr/0044): picked once, it gives the part its thickness, its
bends their inside radius and its flat pattern the K factor.

The list: steels by gauge (each kind of steel has its own chart), aluminum, copper and brass by the thickness they are
sold in, all in round millimeters for who works in those. The radius is what the metal is commonly bent to without
cracking, as a multiple of its thickness, and the K factor the usual one for air bending at that radius: numbers to
start from. A shop's own, typed in, can be remembered for that metal and thickness (`remember`), or a thickness added.

The part keeps what was picked on itself (the Body's properties), so the design is whole without the list. Bends follow
it unless their radius was typed for them alone (`OwnRadius`).
"""

import json
from dataclasses import dataclass

import FreeCAD

from studio.services import flat_pattern, unfold
from studio.services.flange import FlangeFeature
from studio.services.fold import FoldFeature
from studio.services.settings import Setting, Settings

INCH = 25.4
GROUP = "Sheet Metal"
SAME = 1e-4  # mm: one thickness and another
OWN = Setting("SheetMetal/Own", "")  # {metal: [[name, thickness, radius, k], …]}
LAST = Setting("SheetMetal/Metal", "Mild steel")

_STEEL = {24: .0239, 22: .0299, 20: .0359, 18: .0478, 16: .0598, 14: .0747, 12: .1046, 11: .1196, 10: .1345, 7: .1793}
_GALVANIZED = {24: .0276, 22: .0336, 20: .0396, 18: .0516, 16: .0635, 14: .0785, 12: .1084, 11: .1233, 10: .1382}
_STAINLESS = {24: .025, 22: .03125, 20: .0375, 18: .05, 16: .0625, 14: .0781, 12: .1094, 11: .125, 10: .1406}
_ALUMINUM = (.025, .032, .04, .05, .063, .08, .09, .1, .125, .19, .25)
_COPPER = (.0216, .027, .032, .04, .05, .064, .08, .093, .125)
_METRIC = (0.5, 0.8, 1.0, 1.2, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0)
# its sizes in inches, its bend radius in thicknesses, its K factor
_LIST = {
    "Mild steel": (_STEEL, 1.0, 0.43),
    "Galvanized steel": (_GALVANIZED, 1.0, 0.43),
    "Stainless steel": (_STAINLESS, 1.0, 0.45),
    "Aluminum 5052": (_ALUMINUM, 1.5, 0.40),
    "Aluminum 3003": (_ALUMINUM, 1.0, 0.40),
    "Aluminum 6061-T6": (_ALUMINUM, 4.0, 0.50),
    "Copper": (_COPPER, 1.0, 0.40),
    "Brass": (_COPPER, 1.0, 0.40),
}
METALS = tuple(_LIST)


@dataclass(frozen=True)
class Size:
    """A metal at a thickness: "16 gauge", its inside bend `radius` (mm) and K factor; `own`: numbers typed in."""

    metal: str
    name: str
    thickness: float
    radius: float
    k: float
    own: bool = False


def _usual(metal, inches):
    sizes, times, k = _LIST[metal]
    if not inches:
        named = [(f"{t:g} mm", t) for t in _METRIC]
    elif isinstance(sizes, dict):
        named = [(f"{gauge} gauge", t * INCH) for gauge, t in sizes.items()]
    else:
        named = [(f"{t:g} in", t * INCH) for t in sizes]
    return [Size(metal, name, t, times * t, k) for name, t in named]


def _own(settings):
    """{metal: [Size]} of the numbers typed in; what can't be read is passed over."""
    try:
        kept = json.loads((settings or Settings()).get(OWN) or "{}")
        kept = kept.items()
    except (ValueError, AttributeError):
        return {}
    found = {}
    for metal, sizes in kept:
        for size in sizes if isinstance(sizes, list) else ():
            try:
                name, thickness, radius, k = size
                found.setdefault(metal, []).append(Size(metal, str(name), float(thickness), float(radius), float(k), True))
            except (TypeError, ValueError):
                continue
    return found


def _keep(own, settings):
    text = json.dumps({m: [[s.name, s.thickness, s.radius, s.k] for s in sizes] for m, sizes in own.items() if sizes})
    (settings or Settings()).set(OWN, text)


def sizes(metal, inches=True, settings=None):
    """The thicknesses `metal` comes in, thinnest first, with the user's own numbers in place of the usual."""
    own = _own(settings).get(metal, [])
    usual = [s for s in _usual(metal, inches) if not any(abs(s.thickness - o.thickness) < SAME for o in own)]
    return sorted(usual + own, key=lambda s: s.thickness)


def nearest(metal, thickness, inches=True, settings=None):
    return min(sizes(metal, inches, settings), key=lambda s: abs(s.thickness - thickness))


def remember(size, settings=None):
    """`size`'s radius and K factor from now on for that metal at that thickness."""
    own = _own(settings)
    others = [s for s in own.get(size.metal, []) if abs(s.thickness - size.thickness) >= SAME]
    own[size.metal] = others + [size]
    _keep(own, settings)


def forget(size, settings=None):
    """The usual numbers again."""
    own = _own(settings)
    own[size.metal] = [s for s in own.get(size.metal, []) if abs(s.thickness - size.thickness) >= SAME]
    _keep(own, settings)


# -- a part's -------------------------------------------------------------------------------------------------
@dataclass
class Picked:
    """What picking a metal changed: whether the part took its thickness, how many bends its radius, and how many `kept`
    the radius typed for them."""

    thickness_set: bool
    bends: int = 0
    kept: int = 0


def of(body):
    """The metal `body` is made of (a Size), or None."""
    if not getattr(body, "Metal", ""):
        return None
    return Size(body.Metal, body.MetalSize, body.MetalThickness.Value, body.BendRadius.Value, body.KFactor)


def k_for(source):
    """The K factor to lay `source` flat with."""
    metal = of(source)
    return metal.k if metal is not None else unfold.K_FACTOR


def _plate(body):
    """The part's first solid, the sheet everything else is made from."""
    for obj in body.Group:
        if obj.isDerivedFrom("PartDesign::Feature") and obj.Shape.Solids:
            return obj
    raise ValueError("There is no sheet yet: Extrude a sketch as thin as the metal first.")


def thickness_of(body):
    """How thick `body`'s sheet is."""
    return unfold.Sheet(_plate(body).Shape).thickness


def _sets_thickness(feature, thickness):
    """The property of `feature` that is its thickness and can be set, or None."""
    if feature.TypeId == "PartDesign::Pad":
        names = ("Length",) if feature.Type == "Length" else ()
    elif feature.TypeId == "PartDesign::AdditiveBox":
        names = ("Length", "Width", "Height")
    else:
        names = ()
    formulas = {path.lstrip(".") for path, _ in feature.ExpressionEngine}
    return next((n for n in names if n not in formulas and abs(getattr(feature, n).Value - thickness) < SAME), None)


def _is_bend(obj):
    return isinstance(getattr(obj, "Proxy", None), (FlangeFeature, FoldFeature))


def pick(body, size):
    """Makes `body` of `size`: Picked. Its sheet takes the thickness where that is a plain number, its bends the radius."""
    plate = _plate(body)
    name = _sets_thickness(plate, unfold.Sheet(plate.Shape).thickness)
    for kind, prop, doc in (("App::PropertyString", "Metal", "The metal the part is made of"),
                            ("App::PropertyString", "MetalSize", "Its thickness as it is sold"),
                            ("App::PropertyLength", "MetalThickness", "How thick the metal is"),
                            ("App::PropertyLength", "BendRadius", "The inside radius it is bent to"),
                            ("App::PropertyFloat", "KFactor", "Where in the metal the line is that doesn't stretch in a "
                                                              "bend, from the inside (0 to 1)")):
        if not hasattr(body, prop):
            body.addProperty(kind, prop, GROUP, doc)
    body.Metal, body.MetalSize, body.MetalThickness = size.metal, size.name, size.thickness
    body.BendRadius, body.KFactor = size.radius, size.k
    if name is not None:
        setattr(plate, name, size.thickness)
    picked = Picked(name is not None or abs(unfold.Sheet(plate.Shape).thickness - size.thickness) < SAME)
    for obj in body.Group:
        if not _is_bend(obj):
            continue
        if hasattr(obj, "KFactor"):
            obj.KFactor = size.k
        if obj.OwnRadius:
            picked.kept += 1
        else:
            obj.Radius = size.radius
            picked.bends += 1
    for obj in body.Document.Objects:
        if flat_pattern.is_flat_pattern(obj) and obj.Source == body:
            obj.KFactor = size.k
    return picked
