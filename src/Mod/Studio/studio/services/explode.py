# SPDX-License-Identifier: LGPL-2.1-or-later
"""Exploded views (PLAN 5.6, docs/adr/0024).

One click spreads a design's parts apart along their joints, as Fusion's auto explode does: each part moves along
the axis of the joint holding it to the part nearer the grounded one, away from that part, far enough to clear it
and a little more, carrying the parts joined beyond it; a part held by no joint moves out from the design's middle.
A spread (the slider: 1 as worked out, 0 together, 2 twice as far) sets how far, and each part's distance can be
changed.

Kept in the file as FreeCAD's exploded view (in the assembly's Exploded Views group, one step per part moving it
and what it carries), so FreeCAD's own exploded views and its drawings read it; Studio's numbers ride along on it
(the spread, each step's part, direction and distance). Working the spread out changes nothing: the parts only
move while shown (`show`), without touching the design (FreeCAD's way: no recompute, no solve).
"""

import FreeCAD

from studio.services import assembly
from studio.services import joints

V = FreeCAD.Vector
LABEL = "Exploded view"
SPREAD = "StudioSpread"  # on the view: the slider
PART = "StudioPart"  # on each step: the part it moves out (and what it carries)
DIRECTION = "StudioDirection"
DISTANCE = "StudioDistance"
GAP = 0.15  # of the design's size: the least a part moves out past what held it

_shown = {}  # a design's name: its parts' places together, while it is shown spread


def view_of(doc):
    """The design's exploded view (Studio's), or None."""
    made = assembly.assembly_of(doc)
    if made is None:
        return None
    for group in made.OutList:
        if group.TypeId == "Assembly::ViewGroup":
            for view in group.Group:
                if hasattr(view, SPREAD):
                    return view
    return None


def make(doc):
    """The design's parts spread along their joints, worked out afresh: its exploded view, made or remade, at
    the spread it had (1 when new). Raises ValueError for a design that isn't an assembly."""
    made = assembly.assembly_of(doc)
    parts = assembly.parts(doc) if made is not None else []
    if made is None or len(parts) < 2:
        raise ValueError("Explode spreads an assembly's parts apart: the design needs two parts (New Part, Insert "
                         "Part)")
    import UtilsAssembly  # FreeCAD's Assembly

    freecad = _freecads()
    view = view_of(doc)
    if view is None:
        view = UtilsAssembly.getViewGroup(made).newObject("App::FeaturePython", "ExplodedView")
        if freecad is not None:
            freecad.ExplodedView(view)
        else:
            view.addExtension("App::GroupExtensionPython")
            view.Proxy = Plain()
        view.Label = LABEL
        _hidden(view, "App::PropertyFloat", SPREAD, "How far the parts are spread: 1 as worked out, 0 together")
        setattr(view, SPREAD, 1.0)
        if freecad is not None:
            freecad.ViewProviderExplodedView(view.ViewObject)
    else:
        old = list(view.Group)
        view.Group = []
        for step in old:
            doc.removeObject(step.Name)
    steps = []
    for part, direction, distance, carried in _work_out(made, parts):
        step = made.newObject("App::FeaturePython", "Move")  # as FreeCAD's exploded view panel makes them
        if freecad is not None:
            freecad.ExplodedViewStep(step, 0)
        else:
            _plain_step(step)
        step.Label = part.Label
        _hidden(step, "App::PropertyLinkHidden", PART, "The part this step moves out")
        _hidden(step, "App::PropertyVector", DIRECTION, "Which way it moves")
        _hidden(step, "App::PropertyDistance", DISTANCE, "How far it moves at a spread of 1")
        setattr(step, PART, part)
        setattr(step, DIRECTION, direction)
        setattr(step, DISTANCE, distance)
        step.References = [made, [f"{p.Name}." for p in carried]]
        if freecad is not None:
            freecad.ViewProviderExplodedViewStep(step.ViewObject)
            step.Visibility = False  # FreeCAD's lines show only while it is shown
        steps.append(step)
    view.Group = steps
    _update(view)
    return view


def spread(view):
    return float(getattr(view, SPREAD))


def set_spread(view, value):
    setattr(view, SPREAD, max(0.0, float(value)))
    _update(view)


def steps(view):
    """[(part, direction, distance at a spread of 1)], in the order they are applied."""
    return [(getattr(s, PART), V(getattr(s, DIRECTION)), getattr(s, DISTANCE).Value) for s in view.Group
            if getattr(s, PART, None) is not None]


def distance(view, part):
    """How far `part` moves out at a spread of 1 (mm), or None if this view doesn't move it."""
    step = _step(view, part)
    return None if step is None else getattr(step, DISTANCE).Value


def set_distance(view, part, mm):
    step = _step(view, part)
    if step is None:
        raise ValueError(f"{part.Label} isn't spread by this exploded view")
    setattr(step, DISTANCE, max(0.0, float(mm)))
    _update(view)


def placements(view, spread_=None):
    """{part name: placement}: where the design's parts are at `spread_` (the view's spread when None), from
    where they are together. Changes nothing."""
    doc = view.Document
    together = _shown.get(doc.Name) or {p.Name: FreeCAD.Placement(p.Placement) for p in assembly.parts(doc)}
    amount = spread(view) if spread_ is None else max(0.0, float(spread_))
    at = {name: FreeCAD.Placement(placement) for name, placement in together.items()}
    for step in view.Group:
        if getattr(step, PART, None) is None:
            continue
        move = FreeCAD.Placement(V(getattr(step, DIRECTION)) * (getattr(step, DISTANCE).Value * amount),
                                 FreeCAD.Rotation())
        for name in _carried(step):
            if name in at:
                at[name] = move.multiply(at[name])
    return at


def show(view, spread_=None):
    """The parts moved to where they are at `spread_` (the view's spread when None); at 0 they are back together
    and the design is as it was. FreeCAD's way: the parts' places set without a recompute or a solve."""
    doc = view.Document
    if doc.Name not in _shown:
        _shown[doc.Name] = {p.Name: FreeCAD.Placement(p.Placement) for p in assembly.parts(doc)}
    amount = spread(view) if spread_ is None else max(0.0, float(spread_))
    at = placements(view, amount)
    for part in assembly.parts(doc):
        if part.Name in at and not part.Placement.isSame(at[part.Name], 1e-12):
            part.Placement = at[part.Name]
            part.purgeTouched()
    if amount == 0:
        _shown.pop(doc.Name, None)


def is_shown(doc):
    """Whether the design's parts are spread (shown) now."""
    return doc.Name in _shown


def together(doc):
    """The parts back together, if they were shown spread (before saving, closing the panel)."""
    places = _shown.pop(doc.Name, None)
    if places is None:
        return
    for part in assembly.parts(doc):
        if part.Name in places and not part.Placement.isSame(places[part.Name], 1e-12):
            part.Placement = places[part.Name]
            part.purgeTouched()


def forget(doc_name):
    _shown.pop(doc_name, None)


# -- working it out ------------------------------------------------------------------------------------------------


def _work_out(made, parts):
    """[(part, direction, distance, the parts it carries)], parents before what they carry."""
    import Part
    import UtilsAssembly  # FreeCAD's Assembly

    names = {p.Name for p in parts}
    links = []  # (joint, part, its spot, its frame, the other part)
    for joint in assembly.joint_group(made).Group:
        if not hasattr(joint, "JointType") or getattr(joint, "Suppressed", False):
            continue
        if not joint.Reference1 or not joint.Reference2:
            continue
        first = UtilsAssembly.getMovingPart(joint.Reference1)
        second = UtilsAssembly.getMovingPart(joint.Reference2)
        if first is None or second is None or first == second or not {first.Name, second.Name} <= names:
            continue
        links.append((first, second, joint.Reference2, joint.Placement2))
        links.append((second, first, joint.Reference1, joint.Placement1))

    parent = {}  # a part's name: (the part holding it, its spot, its spot's frame)
    order = []
    seen = set()

    def reach(start):
        queue = list(start)
        while queue:
            here = queue.pop(0)
            for holder, held, spot, frame in links:
                if holder == here and held.Name not in seen:
                    seen.add(held.Name)
                    parent[held.Name] = (here, spot, frame)
                    order.append(held)
                    queue.append(held)

    grounded = [p for p in parts if assembly.is_grounded(p)]
    seen.update(p.Name for p in grounded)
    reach(grounded)
    for part in parts:  # held to no grounded part: out from the middle, what it holds along their joints
        if part.Name not in seen:
            seen.add(part.Name)
            order.append(part)
            reach([part])

    boxes = {p.Name: Part.getShape(p).BoundBox for p in parts}
    whole = FreeCAD.BoundBox()
    for box in boxes.values():
        whole.add(box)
    gap = GAP * whole.DiagonalLength

    children = {}
    for name, (holder, _, _) in parent.items():
        children.setdefault(holder.Name, []).append(name)

    def carried(part):
        found, queue = [part], [part.Name]
        while queue:
            for name in children.get(queue.pop(0), []):
                found.append(made.Document.getObject(name))
                queue.append(name)
        return found

    plan = []
    for part in order:
        box = boxes[part.Name]
        if part.Name in parent:
            holder, spot, frame = parent[part.Name]
            direction = _away(spot, frame, box, boxes[holder.Name])
            lowest = -_reach(box, direction * -1)  # the part's near side, along the way out
            clear = _reach(boxes[holder.Name], direction) - lowest
        else:
            direction = box.Center - whole.Center
            direction = V(0, 0, 1) if direction.Length < 1e-9 else direction.normalize()
            clear = 0.0
        size = abs(direction.x) * box.XLength + abs(direction.y) * box.YLength + abs(direction.z) * box.ZLength
        plan.append((part, direction, max(clear, 0.0) + max(size, gap), carried(part)))
    return plan


def _away(spot, frame, box, holder_box):
    """Which way a part leaves the part holding it: back out of its spot (a flat face or a circle on one faces the
    other part), else along the joint's axis, away from the other part's middle."""
    import UtilsAssembly  # FreeCAD's Assembly

    out = joints.outside(spot)
    if out is not None and out.Length > 1e-9:
        return (out * -1).normalize()
    axis = UtilsAssembly.getJcsGlobalPlc(frame, spot).Rotation.multVec(V(0, 0, 1))
    if axis.dot(box.Center - holder_box.Center) < 0:
        axis = axis * -1
    return axis.normalize()


def _reach(box, direction):
    """How far `box` reaches along `direction` (its farthest corner's distance)."""
    return max(direction.dot(box.getPoint(i)) for i in range(8))


def _carried(step):
    names = []
    refs = step.References
    if refs and len(refs) == 2:
        for sub in refs[1]:
            names.append(sub.split(".")[0])
    return names


def _step(view, part):
    for step in view.Group:
        if getattr(step, PART, None) == part:
            return step
    return None


def _update(view):
    """FreeCAD's steps (their moves) from Studio's numbers, so FreeCAD's exploded view agrees."""
    amount = spread(view)
    for step in view.Group:
        if getattr(step, PART, None) is None:
            continue
        step.MovementTransform = FreeCAD.Placement(V(getattr(step, DIRECTION)) * (getattr(step, DISTANCE).Value
                                                                                   * amount), FreeCAD.Rotation())


def _freecads():
    """FreeCAD's exploded view code, or None without the GUI (its module makes a Qt panel class as it loads)."""
    if not FreeCAD.GuiUp:
        return None
    import CommandCreateView  # FreeCAD's Assembly

    return CommandCreateView


class Plain:
    """Without the GUI (tests, scripts): FreeCAD's exploded view and steps hold only their properties, which is
    all Studio reads. The app gives them FreeCAD's own code."""

    def dumps(self):
        return None

    def loads(self, state):
        return None

    def execute(self, obj):
        pass


def _plain_step(step):
    """A step with FreeCAD's exploded view step's properties (CommandCreateView.ExplodedViewStep)."""
    step.addProperty("App::PropertyXLinkSubHidden", "References", "Exploded Move", "The objects moved by the move")
    step.addProperty("App::PropertyPlacement", "MovementTransform", "Exploded Move", "The movement of the move")
    step.addProperty("App::PropertyEnumeration", "MoveType", "Exploded Move", "The type of the move")
    step.MoveType = ["Normal", "Radial"]
    step.MoveType = "Normal"
    step.Proxy = Plain()


def _hidden(obj, kind, name, doc):
    obj.addProperty(kind, name, "Studio", doc)
    obj.setEditorMode(name, 2)  # not in the property editor
