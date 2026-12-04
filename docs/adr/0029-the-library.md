# 0029 — The library: Studio's own parts from the standards, and the user's

- **Status:** proposed (2026-12-03: PLAN 5.11; accepted once the user has tried it)
- **Date:** 2026-12-03

## Context

PLAN 5.11: off-the-shelf parts (screws, nuts, washers, pins, bearings, gears; Studio's own, made from the
standards' tables, nothing downloaded) and the user's own parts saved with their building block points; added to an
assembly or a part, snapping to building block points, a part's features or a sketch's points (one per point).
FreeCAD's Fasteners workbench is an add-on (downloaded), so it isn't used.

## Decision

1. **Made, not stored**: each item is built as a Part Design body from a table (`studio.services.library`): socket
   head cap screws (ISO 4762 M3–M12; ASME B18.3 #6–1/2), hex nuts (ISO 4032; ASME B18.2.2), flat washers (ISO 7089;
   SAE), dowel pins (ISO 2338, 2–10 mm), ball bearings (625–6202: plain rings, bore and outside), spur gears
   (FreeCAD's involute gear: module, teeth, a bore). Threads are Studio's cosmetic Threads and Part Design's threaded
   holes, so building block points come from the shape. A part remembers what it is, so it can be made again at
   another size (`resize`). Its name says what it is, the length in its own units ("Socket head screw 1/4 x
   0.75 in"), repeats numbered (2), (3) (FreeCAD's own numbering turned "x 20" into "x 001").
2. **Placed** at each point of a picked sketch (circle centers and points), or at a picked face's spot, pointing
   in, snapped by its root to a point it fits there; with nothing picked, beside the design.
3. **The user's own**: Save to Library keeps the picked part as a design file of its own in the user's library
   folder (with its placed building block points); My Parts inserts a copy (PLAN 5.2's insert).
4. **Library** (Assemble): a panel (part, size, length, teeth, Make its hole, Flush, Insert), one undo step per
   insert.

## Consequences

- Plain shapes: no modeled threads (cosmetic, modeled on export, PLAN 3.9), bearings without balls, no nut chamfers.
- Tests: 10 headless (a screw, an inch screw, repeats numbered, a nut, a washer, a pin and a bearing, a gear, mistakes, at each
  sketch point, at a fitting point, beside, the user's own) and 5 in the app.
