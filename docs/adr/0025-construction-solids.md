# 0025 — Construction solids: a part marked for reference only

- **Status:** proposed (2026-12-03: PLAN 5.7; accepted once the user has tried it)
- **Date:** 2026-12-03

## Context

PLAN 5.7: a solid marked for reference only (a motor's envelope, a stand-in for a bought part): shown see-through,
never combined with real solids, left out of drawings, exports, mass and the parts list. Done when a construction
solid is never fused or cut, and is left out of exports, drawings and mass.

Fusion has no construction solids (it has "exclude from the parts list" and light bulbs); SolidWorks' "envelope"
components are the closest: an assembly's component shown see-through, left out of the parts list and of mass.
FreeCAD has nothing alike. In Studio a solid is a part (a Part Design body, ADR 0019); Part Design's Combine (its
Boolean) is the one tool that fuses or cuts parts together; File > Export ends in the exporting modules Studio
already wraps (threads, PLAN 3.9); FreeCAD's mass tool (Measure's Mass Properties) measures what is picked.
Studio has no drawings or parts list of its own yet (Phase 7).

## Decision

1. **A part is marked**, not a feature: Construction Solid (Assemble) marks the picked parts, or makes them real
   again if all were marked; one undo step. The mark is a hidden property on the part, saved with it; the part's
   features are construction with it. It stays a part: joined, moved, modeled on, measured from.
2. **Shown see-through** (70% transparent, the part's own transparency restored when it is made real again).
3. **Never combined**: a document observer takes a construction solid out of a Combine as it is added (and every
   part added to a Combine inside a construction solid), saying why in a box that stops nothing; a part already
   combined isn't marked (the reason said). Only Part Design's Combine is watched: Studio offers no other boolean.
4. **Left out of exports**: Studio's export wrapper drops construction solids from what is exported; the design
   picked whole is exported as its real parts when it has a construction solid (flattened: the file has the parts
   without the assembly around them, only then).
5. **Left out of mass**: before the mass tool runs from Studio's top bar or palette, the picks are narrowed to
   real parts (the design picked whole, or nothing picked: every real part).
6. **Drawings and the parts list** take `studio.services.construction.real` / `real_parts` when they are built
   (Phase 7): nothing reads them yet.

## Consequences

- The mass tool started some other way (FreeCAD's own menus) and picking a construction solid in its panel
  afterwards measure it: Studio narrows the picks only as the tool starts.
- An export of the design with a construction solid loses the assembly level in STEP (the parts come out side by
  side, in place).
- Tests: 9 headless (marked and back, a feature marking its part, kept in the file, a combined part refused, taken
  out of a combine either way and as it is added, real parts, what is exported, a STEP file written and read back)
  and 6 in the app (Assemble, see-through and back with one undo step each, refused and said, Combine leaving it
  out and saying why, File > Export's STEP writer, the mass tool's picks).
