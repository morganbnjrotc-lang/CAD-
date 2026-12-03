# 0027 — Snap together: the nearest fitting building block points, the joint made

- **Status:** proposed (2026-12-03: PLAN 5.9; accepted once the user has tried it)
- **Date:** 2026-12-03

## Context

PLAN 5.9: a part brought near another snaps where its building block points fit, making the right joint itself.
Done when a pin dropped near a hole of its size snaps in with the right joint, and a screw is fastened, head flush.

## Decision

1. **What fits** (`studio.services.snap.joint_for`): a pin in a hole of its size (within 0.5 mm or a tenth of the
   hole) turns (Revolute); a screw in a threaded hole of its thread size is fastened (Rigid); a screw through a
   plain hole of its size turns; a tongue in a slot or groove of its width slides (Slider, along the slot).
2. **Where**: the pin's (screw's, tongue's) root at the hole's mouth, pointing in. The joint is FreeCAD's, its
   frames set exactly through FreeCAD's joint offsets on the spots' own frames (`snap.join`), so it follows the
   parts as they change. A screw's point is where its thread starts under the head, so it is fastened head flush.
3. **Which pair**: the nearest fitting one, within 20 mm or three times their size. Let go after a drag, a pin's
   tip (what goes in first) is measured to the hole's mouth; put at a spot (the library), its root. At the same
   distance a screw in its thread wins over its head in a counterbore, then a pair already pointing at each other.
   Parts already joined to each other aren't snapped again; a grounded part doesn't move.
4. **When**: a part let go after a drag (PLAN 5.5: StudioGui tells Python of each drag's start, steps and end,
   `studio.shell.part_drag.listen`), its own undo step after the drag's, the status bar saying what snapped; and
   **Snap Together** (Assemble), the picked part to the nearest fitting point however far.

## Consequences

- Only these pairs snap; a pin into a slot, a bearing onto a shaft by its faces, gear teeth are left to Joint and
  Mesh Gears (PLAN 5.10).
- Tests: 9 headless (fits, a pin, a screw head flush, a tongue, too far, joined already, the nearest) and 4 in the
  app (Assemble, a pin let go over a hole with real mouse events, let go far away, Snap Together).
