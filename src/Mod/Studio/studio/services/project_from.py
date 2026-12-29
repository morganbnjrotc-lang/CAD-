# SPDX-License-Identifier: LGPL-2.1-or-later
"""Project another part's geometry onto a sketch (POLISH #196, docs/adr/0042).

FreeCAD's sketch projects only its own part's geometry, and refuses the rest ("This object belongs to another part,
can't link"). In a design of many parts that is most of what is on screen: the part next to it, an imported
reference, a part linked from its own file.

`project(sketch, root, sub)` takes the edge, corner or face picked (`root` and `sub` as FreeCAD's selection gives
them, unresolved). A hidden object in the sketch's own part, the reference (`Reference`), holds the other part's shape
where it stood when it was projected, and the sketch projects from that. What is drawn from it follows the other
part's size and shape, but not where it is moved: a piston sliding on its joint, or Play, doesn't reshape the part
drawn from it, and no part can push itself round in a circle through its joints. Projected again after a move, it
comes from where the part is then. One reference serves every edge taken from the same thing at the same place.

The other part may not be made from this sketch already: `project` raises ValueError, with the words to show.
"""

import re

import FreeCAD
import Part

GROUP = "Projected"
KIND = "PartDesign::SubShapeBinderPython"  # what a Part Design part may hold that isn't a step of its shape
LINK = "App::Link"
_ELEMENT = re.compile(r"(?:^|\.)((?:Edge|Vertex|Face)\d+)$")
CIRCLE = "That part is made from this one, so it can't shape this one too."


class Reference:
    """The proxy of a reference: `Source`'s shape, `Frame` (the frame `Source` is in) from this part's."""

    def __init__(self, obj):
        obj.Proxy = self
        obj.addProperty("App::PropertyXLinkSub", "Source", GROUP, "What the shape is taken from")
        obj.addProperty("App::PropertyPlacement", "Frame", GROUP, "Where it stood when it was projected")

    def execute(self, obj):
        shape = _shape(obj.Source)
        if shape is not None:  # what it was taken from is gone, or broken now: the last good shape stays
            # its place first: FreeCAD puts a shape set while recomputing where the object is
            obj.Placement = shape.Placement = obj.Frame.multiply(shape.Placement)
            obj.Shape = shape
        return True  # not FreeCAD's own binder

    def dumps(self):
        return None

    def loads(self, state):
        return None


def _shape(source):
    if not source or source[0] is None:
        return None
    obj, subs = source
    shape = Part.getShape(obj, subs[0] if subs else "", needSubElement=False, transform=True)
    if shape.isNull():
        return None
    if obj.TypeId == LINK:  # the names its own file gave its edges mean nothing in this one
        shape = shape.copy()
        shape.ElementMap, shape.Hasher = {}, None
    return shape


def _split(root, sub):
    """(objects along `sub`, their names, "Edge5") of a pick."""
    found = _ELEMENT.search(sub)
    element = found.group(1) if found else ""
    path = root.getSubObjectList(sub)
    names = sub.split(".")[: len(path) - 1]
    return path, names, element


def from_outside(sketch, root, sub):
    """Whether a pick is an edge, corner or face of something not in the sketch's own part."""
    path, _, element = _split(root, sub)
    if not element or not path or getattr(path[-1], "Shape", None) is None:
        return False
    if any(obj.TypeId == LINK for obj in path) or path[-1].Document != sketch.Document:
        return True
    return path[-1].getParentGeoFeatureGroup() != sketch.getParentGeoFeatureGroup()


def _source(path, names):
    """(object, the rest of the path) that stands for a pick in the design's own document: the part linked from its
    own file rather than what is in that file, else the feature itself, which needs less than its whole part does."""
    at = next((i for i, obj in enumerate(path) if obj.TypeId == LINK), len(path) - 1)
    return at, "".join(name + "." for name in names[at:])


def _frame(root, names, at, source):
    """The frame `source` is placed in, in the design's."""
    prefix = "".join(name + "." for name in names[:at])
    whole = root.getSubObject(prefix, retType=3) if prefix else root.Placement
    return whole.multiply(source.Placement.inverse())


def _placement(group):
    if group is None:
        return FreeCAD.Placement()
    return group.getGlobalPlacement()


def _references(doc):
    return [obj for obj in doc.Objects if isinstance(getattr(obj, "Proxy", None), Reference)]


def _reference(sketch, source, rest, frame, name):
    """The part's reference to `source` as it stands now, made if there is none yet."""
    doc, group = sketch.Document, sketch.getParentGeoFeatureGroup()
    for obj in _references(doc):
        if (obj.getParentGeoFeatureGroup() == group and obj.Source and obj.Source[0] == source
                and "".join(obj.Source[1]) == rest and obj.Frame.isSame(frame, 1e-7)):
            return obj
    made = doc.addObject(KIND, "Projected")
    Reference(made)
    if group is not None:
        group.addObject(made)
    made.Label = f"Projected from {name}"
    made.Source = (source, [rest])
    made.Frame = frame
    made.Visibility = False
    made.recompute()
    return made


def _has(sketch, reference, element):
    return any(obj == reference and any(sub.endswith(element) and not sub[: -len(element)][-1:].isalnum()
                                        for sub in subs)
               for obj, subs in sketch.ExternalGeometry)


def bring(feature, root, sub):
    """(the reference in `feature`'s own part to what was picked, the element's name)."""
    path, names, element = _split(root, sub)
    if not element or not path:
        raise ValueError("Pick an edge, a corner or a face.")
    at, rest = _source(path, names)
    source = path[at]
    needs = source.OutListRecursive
    group = feature.getParentGeoFeatureGroup()
    if source == feature or feature in needs or (group is not None and group in needs):
        raise ValueError(CIRCLE)
    frame = _placement(group).inverse().multiply(_frame(root, names, at, source))
    owner = next((obj for obj in path if obj.TypeId in (LINK, "App::Part", "PartDesign::Body")), path[-1])
    return _reference(feature, source, rest, frame, owner.Label), element


def stand_in(feature, root, sub):
    """What a panel's reference (Extrude's Up To Face) is given for a pick on another part, (object, element); None
    for one in the feature's own part. FreeCAD's features read another part's face in that part's own frame, so
    extruding up to a part moved elsewhere ended at the wrong place (POLISH #200)."""
    return bring(feature, root, sub) if from_outside(feature, root, sub) else None


def project(sketch, root, sub, defining=False, intersection=False):
    """Projects (or with `intersection`, cuts with the sketch's plane) the edge, corner or face picked onto `sketch`;
    how many lines and points that added. The caller recomputes."""
    reference, element = bring(sketch, root, sub)
    if _has(sketch, reference, element):
        return 0
    before = len(sketch.ExternalGeo)
    sketch.addExternal(reference.Name, element, defining, intersection)
    return len(sketch.ExternalGeo) - before
