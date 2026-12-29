# SPDX-License-Identifier: LGPL-2.1-or-later
"""Exploded views (PLAN 5.6, docs/adr/0024).

One click spreads a design's parts apart along their joints, as Fusion's auto explode does: each part moves along
the axis of the joint holding it to the part nearer the grounded one, away from that part, far enough to clear it
and every part placed before it, and a little more, carrying the parts joined beyond it; a part held by no joint
moves out from the design's middle. No part ends in another (engine batch 11, 2026-12-28): each is placed clear of
those before it, the nearer the holding part first. Screws, nuts, washers and pins hold no part here: what they
hold together comes apart along them, and they come out after the last of it.
A spread (the slider: 1 as worked out, 0 together, 2 twice as far) sets how far, and each part's distance can be
changed.

Kept in the file as FreeCAD's exploded view (in the assembly's Exploded Views group, one step per part moving it
and what it carries), so FreeCAD's own exploded views and its drawings read it; Studio's numbers ride along on it
(the spread, each step's part, direction and distance). Working the spread out changes nothing: the parts only
move while shown (`show`), without touching the design (FreeCAD's way: no recompute, no solve).
"""

import FreeCAD

from studio.services import assembly
from studio.services import fasten
from studio.services import joints
from studio.services import library

V = FreeCAD.Vector
LABEL = "Exploded view"
SPREAD = "StudioSpread"  # on the view: the slider
PART = "StudioPart"  # on each step: the part it moves out (and what it carries)
DIRECTION = "StudioDirection"
DISTANCE = "StudioDistance"
GAP = 0.04  # of the design's size: the room left between a part and what it was with, at least
ROOM = 0.25  # of the part's own size, the way it goes: the room left, if more
FASTENERS = ("Socket head screw", "Countersunk screw", "Hex nut", "Washer", "Dowel pin")  # the library's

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
    links = _links(made, parts)
    fasteners = [p for p in parts if _is_fastener(p) and not assembly.is_grounded(p)]
    held_by = {f.Name: _held_by(f, links) for f in fasteners}
    fasteners = [f for f in fasteners if held_by[f.Name]]  # one on its own is a part like any other
    loose = {f.Name for f in fasteners}
    links = [link for link in links if not {link.holder.Name, link.held.Name} & loose]
    for fastener in fasteners:  # what it holds together comes apart along it
        axis = _axis_of(fastener)
        for holder in held_by[fastener.Name]:
            links += [_Link(holder, held, None, None, axis) for held in held_by[fastener.Name] if held != holder]

    plan = _Plan(parts)
    waiting = list(fasteners)

    def place_fasteners():
        """Those whose parts all are placed."""
        ready = [f for f in waiting if all(plan.is_placed(p) for p in held_by[f.Name])]
        waiting[:] = [f for f in waiting if f not in ready]
        for out in plan.groups([_fastener_out(plan, f, held_by[f.Name]) for f in ready]):
            plan.place(out)

    def place(groups):
        for group in groups:  # the nearest first
            plan.place(group)
            place_fasteners()

    def reach(holders):
        queue = list(holders)
        while queue:
            here = queue.pop(0)
            held, seen = [], set()
            for link in links:
                if link.holder == here and not plan.is_placed(link.held) and link.held.Name not in seen:
                    seen.add(link.held.Name)
                    held.append((link.held, here, plan.way(link)))
            place(plan.groups(held))
            queue += [part for part, _, _ in held]

    grounded = [p for p in parts if assembly.is_grounded(p)]
    for part in grounded:
        plan.stay(part)
    place_fasteners()
    reach(grounded)
    for part in parts:  # held to no grounded part: out from the middle, what it holds along their joints
        if not plan.is_placed(part) and part not in waiting:
            place([[(part, None, plan.outward(part))]])
            reach([part])
    return plan.steps()


class _Link:
    """`held` joined to `holder`: by a joint (its `spot` and `frame` on `held`), or along `axis` by a fastener."""

    def __init__(self, holder, held, spot, frame, axis=None):
        self.holder, self.held, self.spot, self.frame, self.axis = holder, held, spot, frame, axis


def _links(made, parts):
    """The parts' joints, each both ways."""
    import UtilsAssembly  # FreeCAD's Assembly

    names = {p.Name for p in parts}
    links = []
    for joint in assembly.joint_group(made).Group:
        if not hasattr(joint, "JointType") or getattr(joint, "Suppressed", False):
            continue
        if not joint.Reference1 or not joint.Reference2:
            continue
        first = UtilsAssembly.getMovingPart(joint.Reference1)
        second = UtilsAssembly.getMovingPart(joint.Reference2)
        if first is None or second is None or first == second or not {first.Name, second.Name} <= names:
            continue
        links.append(_Link(first, second, joint.Reference2, joint.Placement2))
        links.append(_Link(second, first, joint.Reference1, joint.Placement1))
    return links


def _is_fastener(part):
    return library.is_library_part(part) and getattr(part, library.ITEM) in FASTENERS


def _held_by(fastener, links):
    """The parts `fastener` holds, itself or through the fasteners on it (a nut on a screw), in the joints' order."""
    found, seen, queue = [], {fastener.Name}, [fastener]
    while queue:
        here = queue.pop(0)
        for link in links:
            if link.holder != here or link.held.Name in seen:
                continue
            seen.add(link.held.Name)
            if _is_fastener(link.held):
                queue.append(link.held)
            else:
                found.append(link.held)
    return found


def _axis_of(fastener):
    """The library's screws, nuts, washers and pins are made along their own z: a screw's head at its start."""
    return fastener.getGlobalPlacement().Rotation.multVec(V(0, 0, 1)).normalize()


def _fastener_out(plan, fastener, held):
    """(fastener, the part it moves with, which way): a screw out by its head, with the part placed last of those it
    holds; a nut, a washer or a pin the shorter way out."""
    ordered = sorted(held, key=plan.order)
    axis = _axis_of(fastener)
    if getattr(fastener, library.ITEM) in fasten.SCREWS:
        return fastener, ordered[-1], axis * -1
    choices = [(ordered[-1], axis), (ordered[-1], axis * -1), (ordered[0], axis), (ordered[0], axis * -1)]
    holder, direction = min(choices, key=lambda c: plan.clear([(fastener, c[0], c[1])]))
    return fastener, holder, direction


class _Plan:
    """Where the parts end, one group at a time, each clear of those placed before it. The parts as boxes: a part
    inside a hollow one ends outside it."""

    def __init__(self, parts):
        import Part

        self.boxes = {p.Name: Part.getShape(p).BoundBox for p in parts}
        self.whole = FreeCAD.BoundBox()
        for box in self.boxes.values():
            self.whole.add(box)
        self.gap = GAP * self.whole.DiagonalLength
        self._moved = {}  # a placed part's name: how far it is from where it was, its holders' moves counted
        self._ends = []  # the placed parts' boxes, where they end
        self._steps = []  # (part, holder, direction, distance)

    def is_placed(self, part):
        return part.Name in self._moved

    def order(self, part):
        return list(self._moved).index(part.Name)

    def stay(self, part):
        self._moved[part.Name] = V()
        self._ends.append(self.boxes[part.Name])

    def place(self, group):
        """A group, [(part, holder, direction)], moved out as far as all of it needs."""
        distance = self.clear(group)
        for part, holder, direction in group:
            self._moved[part.Name] = self._carried_by(holder) + direction * distance
            self._ends.append(self._at(self.boxes[part.Name], self._moved[part.Name]))
            self._steps.append((part, holder, direction, distance))

    def clear(self, group):
        """How far the group moves for each of its parts to be past its holder and out of every placed part."""
        distance, blocked = 0.0, []  # the stretches (from, to) of the way out where a part is in another
        for part, holder, direction in group:
            box = self._at(self.boxes[part.Name], self._carried_by(holder))
            room = max(self.gap, ROOM * _size(box, direction))
            if holder is None:
                distance = max(distance, room)
            else:
                end = self._at(self.boxes[holder.Name], self._moved[holder.Name])
                nearest = -_reach(box, direction * -1)  # the part's near side, along the way out
                distance = max(distance, _reach(end, direction) - nearest + room, room)
            blocked += [s for s in (_stretch(box, direction, other, self.gap / 2) for other in self._ends) if s]
        for start, end in sorted(blocked):
            if start < distance < end:
                distance = end
        return distance

    def groups(self, moves):
        """The moves [(part, holder, direction)] in groups going out together: with the same holder the same way, the
        same size and from as far (screws side by side), unless they are in each other (two gears meshed); the nearest
        first, so what is inside comes out before what is over it."""
        found = {}
        for part, holder, direction in moves:
            box = self.boxes[part.Name]
            key = (holder.Name if holder is not None else "", tuple(round(c, 4) + 0.0 for c in direction),
                   round(_size(box, direction), 3), round(_reach(box, direction), 3))
            alike = found.setdefault(key, [])
            group = next((g for g in alike if not any(_overlap(box, self.boxes[p.Name]) for p, _, _ in g)), None)
            if group is None:
                alike.append([(part, holder, direction)])
            else:
                group.append((part, holder, direction))
        return sorted((g for alike in found.values() for g in alike), key=lambda g: self.boxes[g[0][0].Name].Center.dot(g[0][2]))

    def way(self, link):
        """Which way a link's part leaves the part holding it."""
        box, holder_box = self.boxes[link.held.Name], self.boxes[link.holder.Name]
        if link.axis is None:
            return _away(link.spot, link.frame, box, holder_box)
        ways = (link.axis, link.axis * -1)
        apart = box.Center - holder_box.Center
        return min(ways, key=lambda w: (round(self.clear([(link.held, link.holder, w)]), 6), -w.dot(apart)))

    def outward(self, part):
        direction = self.boxes[part.Name].Center - self.whole.Center
        return V(0, 0, 1) if direction.Length < 1e-9 else direction.normalize()

    def steps(self):
        held = {}
        for part, holder, _, _ in self._steps:
            if holder is not None:
                held.setdefault(holder.Name, []).append(part)

        def carried(part):
            found = [part]
            for one in held.get(part.Name, []):
                found += carried(one)
            return found

        return [(part, direction, distance, carried(part)) for part, _, direction, distance in self._steps]

    def _carried_by(self, holder):
        return V() if holder is None else self._moved[holder.Name]

    @staticmethod
    def _at(box, move):
        there = FreeCAD.BoundBox(box)
        there.move(move)
        return there


def _size(box, direction):
    return abs(direction.x) * box.XLength + abs(direction.y) * box.YLength + abs(direction.z) * box.ZLength


def _overlap(box, other):
    if not box.intersect(other):
        return False
    common = box.intersected(other)
    return min(common.XLength, common.YLength, common.ZLength) > 1e-6


def _stretch(box, direction, other, margin):
    """The stretch (from, to) of `box`'s way along `direction` where it is in `other` (or within `margin` of it), or
    None."""
    start, end = float("-inf"), float("inf")
    for low, high, other_low, other_high, way in (
            (box.XMin, box.XMax, other.XMin, other.XMax, direction.x),
            (box.YMin, box.YMax, other.YMin, other.YMax, direction.y),
            (box.ZMin, box.ZMax, other.ZMin, other.ZMax, direction.z)):
        if abs(way) < 1e-9:  # beside it all the way: touching isn't in it
            if high <= other_low + 1e-6 or low >= other_high - 1e-6:
                return None
            continue
        enters, leaves = sorted(((other_low - margin - high) / way, (other_high + margin - low) / way))
        start, end = max(start, enters), min(end, leaves)
    return (start, end) if start < end else None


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
