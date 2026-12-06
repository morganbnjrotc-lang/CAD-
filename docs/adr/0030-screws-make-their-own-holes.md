# 0030 — Screws and pins make their own holes

- **Status:** accepted (screws with their holes tried by the user 2026-12-05 and -06, "amazing, love it");
  countersunk added 2026-12-06
- **Date:** 2026-12-03

## Context

PLAN 5.12: screws and pins make their own holes, if wanted, as the Hole feature does: clearance, threaded or blind,
counterbored or countersunk so the head is flush unless set otherwise, following the screw when it changes.

## Decision

1. The hole **is a Part Design Hole** in the part the screw goes into (`studio.services.holes_for.make`), on a sketch
   placed at the spot, facing out of the face: a **threaded** hole (the screw's thread, as deep as the screw is long
   below its head), a **clearance** hole (ISO 273 normal fit, through all), or a pin's hole (its size, as deep as it
   is long, flat-bottomed). A screw's is **counterbored** (1 mm wider than its head, as deep as the head is high) so
   the head is flush, unless Flush is off.
2. The screw or pin is put in it (a flush head down in its counterbore) and snapped there (ADR 0027).
3. The hole remembers what it was made for (hidden properties) and **follows it**: a screw made again at another size
   or length (library.resize) gets its hole made again to match and is seated again.
4. In the app: the Library panel's **Make its hole** (Threaded or Clearance for a screw, Yes for a pin) with Flush,
   for each spot picked.

## Consequences

- Countersunk (added 2026-12-06, polish #19, the user's ask): the Library's **Countersunk screw** (ISO 10642's 90°
  head; ASME B18.3's 82° flat head for inch sizes; its length overall, as those standards give it) cuts a
  **Countersink** in its hole, the head's own diameter and angle, so it is always flush; joined where it sits (a
  countersunk bore's top isn't a building block mouth: the countersink's cone opens it). A socket head stays
  counterbored or not.
- The hole follows a resize made with `library.resize` (no panel for it yet: insert again at the new size).
- Tests: 5 headless (threaded and flush, clearance, a pin's, following an M6 x 12 made M8 x 14, mistakes) and 1 in
  the app.
