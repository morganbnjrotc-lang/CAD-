# SPDX-License-Identifier: LGPL-2.1-or-later
"""How a part moves when dragged (PLAN 5R, polish #15): in a word, and in words for the pointer.

The user, 2026-12-04: "it needs to be way more obvious how to move the object... things need to be intuitive". Over
a part that can move, the app says what a drag does (studio.shell.hover); this works it out from the joints:

- grounded, or held rigidly to a grounded part: "fixed";
- one joint between it and the ground (a part held rigidly to another moves as that one does): "turn" (revolute),
  "slide" (slider), "turn or slide" (cylindrical), "swivel" (ball), "screw" (screw);
- no way to the ground (a loose part, or a loose group), or more than one joint on the way: "move".

Joints that couple motions rather than hold a part (gears, a cam's follower) don't count as a way to the ground.
"""

from studio.services import assembly, joints

HOLDING = {  # FreeCAD's joint types that hold a part: what a part on one does
    "Fixed": None,
    "Revolute": "turn",
    "Slider": "slide",
    "Cylindrical": "turn or slide",
    "Ball": "swivel",
    "Screw": "screw",
}
WORDS = {
    "fixed": "Fixed in place",
    "turn": "Drag to turn",
    "slide": "Drag to slide",
    "turn or slide": "Drag to turn or slide",
    "swivel": "Drag to swivel",
    "screw": "Drag to screw in or out",
    "move": "Drag to move",
}


def how(part):
    """How `part` moves when dragged: "fixed", "turn", "slide", "turn or slide", "swivel", "screw" or "move"."""
    if assembly.is_grounded(part):
        return "fixed"
    ways = _ways(part)
    if not ways:
        return "move"
    way = min(ways, key=len)
    if not way:
        return "fixed"
    return way[0] if len(way) == 1 else "move"


def is_held(part):
    """Whether `part` is grounded or joined, through joints that hold it, to a grounded part: it moves only as they
    let it (dragged, it isn't snapped into anything when let go: the engine's crankshaft, turned in its bearings,
    was snapped into the back one and the crankcase's holes, POLISH #115)."""
    return assembly.is_grounded(part) or bool(_ways(part))


def _ways(part):
    """What each way from `part` to a grounded part lets it do, a joint at a time (rigid ones left out)."""
    made = assembly.assembly_of(part.Document)
    if made is None:
        return []
    links = {}  # part: [(the other part, what the joint lets it do)]
    for joint in assembly.joint_group(made).Group:
        kind = getattr(joint, "JointType", None)
        if kind not in HOLDING or getattr(joint, "Suppressed", False):
            continue
        pair = list(joints._joins(joint))
        if len(pair) != 2:
            continue
        a, b = pair
        links.setdefault(a, []).append((b, HOLDING[kind]))
        links.setdefault(b, []).append((a, HOLDING[kind]))
    # the fewest joints that let it move, on the way to a grounded part (rigid ones cost nothing)
    best = {part: ()}
    frontier = [part]
    while frontier:
        nearest = min(frontier, key=lambda p: len(best[p]))
        frontier.remove(nearest)
        for other, does in links.get(nearest, []):
            way = best[nearest] + ((does,) if does else ())
            if other not in best or len(way) < len(best[other]):
                best[other] = way
                frontier.append(other)
    return [way for p, way in best.items() if p != part and assembly.is_grounded(p)]


def cue(part):
    """What the pointer says over `part`: "Drag to turn", "Fixed in place"…"""
    return WORDS[how(part)]
