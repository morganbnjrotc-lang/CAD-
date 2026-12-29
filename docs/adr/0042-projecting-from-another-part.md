# ADR 0042: Projecting another part's edges goes through a reference in the sketch's own part

Date: 2026-12-28. Status: accepted. POLISH #196.

## Context

The user: "I can't project another object's geometry onto a sketch." FreeCAD's sketch takes external geometry only from
its own body (or its own `App::Part`); a click on anything else showed the "not allowed" pointer, whether that was
another part of the design, an imported reference or a part linked from its own file. FreeCAD's way round it is to make
a SubShapeBinder first, then project from that: a tool a newcomer doesn't know, and one that hides the part in the way.

## Decision

- Project (and Intersect, and the Defining kinds) take a click on **any part in the view**. FreeCAD's tool hands a pick
  outside the sketch's part to a projector (`SketcherGui.setOutsideProjector`, a new extension point); Studio's is
  `studio.services.project_from`.
- It makes a hidden **"Projected from X"** in the sketch's own part: a `PartDesign::SubShapeBinderPython` holding the
  other part's shape, placed where that part stood seen from the sketch's part. The sketch projects from that. One
  reference serves every edge taken from the same part at the same place.
- The lines follow the other part's **size and shape**. They don't follow it when it is **moved** later: a part would
  change shape when dragged or played on its joints, and a part shaped by what it is joined to could go round in a
  circle. Projecting again after a move makes a reference at the new place.
- **Extrude's Up To Face and Up To Shape**, and the other references a Part Design panel takes, go through the same
  reference (`PartDesignGui.setOutsideReference`, `project_from.stand_in`). FreeCAD read another part's face in that
  part's own frame: 40 mm up to a part moved there came out 50 mm (POLISH #200).
- The reference is to the feature clicked, not the whole part, so two parts can take from each other in turn. A true
  circle is refused in words: "That part is made from this one, so it can't shape this one too."

## Why not

- *FreeCAD's own SubShapeBinder*: it follows the other part's moves (Relative), or leaves its place out altogether.
- *Allowing out-of-part external geometry in the sketch itself*: FreeCAD would work out its place from the wrong frame
  ("links are out of scope"), and the sketch would break when either part moves.

## Consequences

- A hidden item is added to the part for each other part projected from. It goes when it is deleted; FreeCAD's sketch
  loses those lines then, as for any external geometry.
- Element names of a linked file's shape aren't tracked in this design: after a large change to that file, a projected
  edge may need to be projected again.
