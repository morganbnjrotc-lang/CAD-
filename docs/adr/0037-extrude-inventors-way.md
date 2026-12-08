# 0037 — Extrude Inventor's way

- **Status:** accepted (the user picked the panel and a toolbar in the view, 2026-12-07); waiting for the user's try
- **Date:** 2026-12-07

## Context

The user, after the engine's batch 1 (2026-12-07): "Pad is still showing up on the extrude menu. Take some
inspiration from Inventor's extrude toolbar for how this one should look and work." And a hiccup: on the deck plate
"it wasn't showing what was to be extruded". FreeCAD's Pad panel is titled "Pad Parameters" and lists Start,
Direction (One sided, Two sided, Symmetric), Type (Dimension, To last…), Length, Taper angle, Reversed and a
direction group with x, y, z: taller than the room under the navigation cube on a laptop screen. The deck plate,
extruded down into the open crankcase with Reversed, overlaps the rim, so Studio's rule from PLAN 3.5 (an extrude
pointing into the part becomes a cut, Fusion's way) turned it into a cut of the rim with no way to say otherwise.

Inventor's Extrude has a properties panel (Behavior: direction, distance, extents; Output: Join, Cut, Intersect,
New solid) and a mini toolbar in the graphics window with the same essentials and OK and Cancel.

## Decision

- **FreeCAD's panel keeps doing the work.** Studio (`src/Mod/Studio/Gui/ExtrudeTools.cpp`) reorganizes it when it
  opens and adds buttons that set FreeCAD's own fields, as a click there would, and follow them. Its preview, drag
  arrow, OK and Cancel stay FreeCAD's; what Studio's buttons replace is kept, hidden.
- **The panel**, titled Extrude or Cut (every feature panel is titled with its tool's name): Direction (one way,
  flipped, symmetric, two distances), Extents (Inventor's names), Distance; FreeCAD's other rows as needed; Output
  (Join, Cut, Intersect: a Pad, a Pocket, a Pocket's Common); More, closed (start, taper, a direction of its own,
  Recompute on change).
- **The toolbar in the 3D view**, at the bottom, in the middle of what the Tasks panel leaves: the distance (tied
  to the panel's both ways, hidden when the extents need none), the four directions, the three outputs, OK, Cancel.
- **An output the user picks is theirs.** The other feature takes this one's place (OK, undo, the other tool, as
  PLAN 3.5 already switches) with its distances, its sides and the way it points (a Pad and a Pocket point
  opposite ways when not reversed). From then on that extrude is never switched by the way it points. Cut and
  Intersect are the same feature: switched in place. New solid isn't offered: Part Design keeps one solid per part.
- Fusion's rule stays for the rest: dragged or flipped into the part, an extrude becomes a cut, and the Output shows
  it.

## Consequences

- The panel fits the room on a laptop screen (the x, y, z boxes are under More).
- The deck plate is "Flipped, Join": it stays a plate.
- Existing features edited: Join can't become Cut (the feature would be replaced); Cut and Intersect can.
