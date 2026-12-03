# 0024 — Exploded views: auto-explode along the joints, kept as FreeCAD's

- **Status:** proposed (2026-12-03: PLAN 5.6; accepted once the user has tried it)
- **Date:** 2026-12-03

## Context

PLAN 5.6: one click spreads the parts, a slider sets how far, its steps adjustable, saved with the file (played as
an animation in Phase 9). Done when auto-explode moves parts apart along their joints and back together at zero.

Fusion's auto explode (in its Animation workspace) moves each component away along how it is assembled, with a
scale slider. FreeCAD's assembly has exploded views: an object in the assembly's Exploded Views group holding steps
(each moves some parts by a placement, applied in order), made by hand in its panel by picking parts and dragging a
gizmo, shown while that panel is open or while the view is picked in the tree, and read by its drawings. It has no
auto explode; its "radial" step spreads picked parts out from the middle, not along joints. Its code can't load
without the GUI (a panel class at the module's top needs Qt).

## Decision

1. **Explode** (Assemble) spreads the parts at once and opens a panel; the exploded view is made the first time.
2. **Along the joints** (Studio's, `studio.services.explode`): starting from the grounded parts, each part moves
   along the axis of the joint holding it to the part nearer the ground, away from that part (back out of its
   spot, which faces the other part; else along the joint frame's axis, away from the other part's middle), far
   enough to clear that part and then its own size more (at least 15% of the design's size), carrying the parts
   joined beyond it. A part held by no joint, and the first part of a group held to no grounded one, moves out from
   the design's middle.
3. **How far** is a slider, 0% (together) to 200%, times every part's distance; each part's distance is a field
   in the panel. **Explode Again** works directions and distances out afresh.
4. **Kept as FreeCAD's exploded view**: one FreeCAD step per part, moving it and what it carries by its direction
   times its distance times the spread, so FreeCAD's own exploded view code (its drawings, its panel, picking the
   view in the tree) shows the same thing. Studio's numbers ride along as hidden properties on it (the spread on the
   view, the part, direction and distance on each step). Without the GUI the view and steps get FreeCAD's
   properties and a plain stand-in for its code.
5. **Shown only while the panel is open**, FreeCAD's way: the parts' places set without a recompute or a solve, put
   back when the panel closes and for a save made meanwhile. OK is one undo step ("Exploded view"); Cancel leaves
   the design as it was.

## Consequences

- An exploded view is one per design (Fusion's storyboards, several views, come with Phase 9's animation).
- The parts aren't shown spread outside the panel (FreeCAD shows its view while it is picked in the tree).
- Double-clicking the view in the tree opens FreeCAD's own exploded view panel (as a joint opens FreeCAD's joint
  panel: docs/POLISH.md).
- Tests: 13 headless (directions, carrying, clearing, a part with no joint, zero, the spread, a distance, nothing
  changed by working it out, shown and back, made afresh, saved and opened, a design of one part) and 9 in the app
  (Assemble, one click, the slider, a distance field, OK and undo, Cancel, Explode Again, a save with the panel
  open, FreeCAD's own code agreeing).
