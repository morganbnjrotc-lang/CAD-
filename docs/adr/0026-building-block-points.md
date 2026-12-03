# 0026 — Building block points: found from the shape, placed by hand

- **Status:** proposed (2026-12-03: PLAN 5.8; accepted once the user has tried it)
- **Date:** 2026-12-03

## Context

PLAN 5.8 (the user's building blocks idea, 2026-11-28): a part's points say how it connects (a pin, a hole, a
screw, a threaded hole, a tongue, a groove, gear teeth, a cam's face), with their size and axis; found on their own
from features and placed by hand. Done when holes, pins and slots get points of their own, and a placed point keeps
its place when the part changes. Nothing like it exists in FreeCAD or Fusion.

## Decision

1. **A point** (`studio.services.blocks.Point`): kind, size (a diameter; a thread's nominal size; a slot's width),
   where it is and which way it opens (out of a hole's mouth; from a pin's root toward its tip), depth or length,
   the spot a joint takes (a round point's circle edge), a slot's long way and length, a thread's size name.
2. **Found from the shape, not the feature history**, so any way of making the part works (Pad, Pocket, Hole, a
   STEP file): a round face going all the way round curving inward is a hole, outward a pin; an end of it is open
   when the face beyond its round edge is flat and faces out (a top, a counterbore's floor), a widening cone (a
   countersink), or nothing (clear just past it); a flat face facing back is a bottom, a narrowing cone a drill
   point. A hole has a point at each open end; a pin standing on the part at its root; a loose pin at each end.
   Threads come from the features: Part Design's threaded holes and Studio's Threads (PLAN 3.20), matched by axis
   and size. Two half-round faces of one size facing each other are a slot (inward) or a tongue (outward).
3. **Placed by hand** on a face, edge or corner of one of the part's features, or a sketch's point; kept as hidden
   properties on the part (the element as a link FreeCAD keeps up to date by its element names; a sketch's point
   by its geometry), so it follows the part as it changes; any kind, its size taken from a round element.
4. **Building Block Point** (Assemble): a panel for the picked part listing its points, marking them in the view
   while open (a dot and a short line the way it opens), placing one on a pick, taking a placed one away; OK is
   one undo step.

## Consequences

- Grooves (flat-walled channels), gear teeth and cam faces are placed by hand; found only: holes, pins, threads,
  slots, tongues.
- Tests: 14 headless (each kind found, nothing else, joint spots, placed on a sketch point, a face and a round
  edge, kept in the file, mistakes) and 6 in the app.
