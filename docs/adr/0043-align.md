# ADR 0043: Align moves a whole import by a click on each side, and makes no joint

Date: 2026-12-28. Status: accepted. POLISH #197.

## Context

The user: "I need a good way to align multiple assemblies I have imported in as a reference." There were two ways. Move
(FreeCAD's Transform) takes dragging or typed numbers, one axis at a time. A joint needs the design's own assembly,
keeps a link afterwards, and holds the one piece clicked, not the whole import (a STEP assembly comes in as parts
inside parts).

## Decision

**Align** (Assemble), after Fusion's tool of the same name; `studio.services.align`, `studio.shell.align`:

- Click a spot on what should move, then where it goes. A spot is a flat face's middle, a hole's middle, an edge's end
  or middle, or a corner; a mark shows it before the click.
- **The whole import moves**: the outermost thing the first spot is in and the second is not. Two imports kept in one
  container therefore still move against each other.
- Faces come against each other, and it turns no more than that needs; a half turn keeps things upright. A corner only
  slides it. Flip, Gap and Turn change it live.
- **One more spot on each** settles which way round it sits: sides flush, or points as near as they come. Together
  with the first pair that places a rigid thing fully.
- **Align Another** keeps it and starts on the next, so several references go in one after another.
- A part held in the assembly (grounded or joined) stays, and the other comes to it. Both held: it says so.

## Why not

- *A joint made each time*: a reference isn't a mechanism's part. Joints would slow the solver on 400-part imports, and
  need the import in the design's assembly.
- *Three pairs of points* (as in some CAM tools): exact for scans, but three times the clicks for parts that have flat
  faces and holes.

## Consequences

- Nothing follows later: if the reference is replaced by another version at another place, it is aligned again.
- What is inside a part linked from its own file is moved in that file; Align moves the linked part whole.
