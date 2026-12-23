# 0028 — Interactions: gears, a cam and its follower, parts stopped where they touch

- **Status:** proposed (2026-12-03: PLAN 5.10; accepted once the user has tried it)
- **Date:** 2026-12-03

## Context

PLAN 5.10: gears turning by their tooth ratio, a cam pushing its follower, a part pushed by another (a hammer and a
pin), never passing through it. FreeCAD's solver has a gear joint (two parts' turning coupled by two radii) and a
distance joint that can hold a flat face against a round one (its line kept in a plane at the radius); it has no
contact between parts.

## Decision

1. **Mesh Gears** (Assemble): two picked gears (from the library: teeth and module; or a part with a gear teeth
   point, its size the pitch diameter) get FreeCAD's gear joint with their pitch radii, at their bores; each turns
   on its own axle (a revolute joint). Axles whose distance doesn't match the pitch circles (within 0.5 mm) are
   refused with the reason.
2. **Follow Cam** (Assemble): a picked flat face of the follower held against a picked round face of the cam
   (FreeCAD's distance joint at 0, the flat face's frame turned to face out of the follower so the cam stays
   outside). Turning the cam pushes the follower along its slider and lets it back.
3. **Stopped at contact**: while a part is dragged (PLAN 5.5), after each step the parts it moved are checked
   against the others along the way they went (samples a fraction of their size apart, then halved down to where
   they first touch: more than 0.001 mm³ in common); where one would go into another it stops where they touch.
   Parts joined to each other may overlap (a pin pressed in its hole). Only a part on a joint (a mechanism's: a
   hammer on its guide) is stopped: a loose part is being put somewhere, and passes over others on its way to snap
   where it fits (2026-12-03: stopping it too kept a pin from being dragged over a plate to its hole).

   **2026-12-22 (POLISH #154):** in the app the check tries the parts' meshes, not one solid cut with the other
   (`StudioGui.contact_hit`, Studio's C++: some milliseconds where a cut took 0.4 s a gear, and the user's engine
   took 14 s a step). Each part is meshed once (a copy of its shape, under 0.02 mm from it), its triangles in a box
   tree; the moving part's mesh is shrunk 0.05 mm inward, so faces that only touch (a shaft in a bore it just fits)
   don't count, and an overlap counts once it is deeper than that. Headless, the service still cuts the solids
   (`overlaps`, the default of `stop_at_contact`'s `touches`): Studio's C++ is a Gui module. Each part's way is
   measured at its box's corners, its turn the short way round.

## Consequences

- A part that is hit isn't pushed along: the one dragged stops (the PLAN's "never passes through" holds; pushing
  the other part as its joints allow is left for Phase 5R).
- Cams are round (an eccentric disc): FreeCAD's distance joint holds a face against a cylinder, not any curve.
- Contact is checked only while dragging, not when the solver moves parts (a driven joint, an explode).
- Tests: 8 headless (a loose part not stopped, a part on a joint stopped, a 20:40 pair turning half as fast the other way, axles too far, a follower on an eccentric cam
  through half a turn, a part stopped at contact, a move that touches nothing, joined parts) and 4 in the app (a
  hammer on its guide dragged into a pin with real mouse events, a loose part passing, Mesh Gears, Follow Cam).
