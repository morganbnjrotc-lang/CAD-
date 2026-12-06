# 0031 — Ctrl+Z, redo and deleting leave nothing loose

- **Status:** accepted (the user's try, 2026-12-05: no mark left on the construction solid, "Beautiful, thank you";
  the library's Ctrl+Z no longer crashed or left a step half made. What else that try found is ADR 0033, polish
  #25–#28)
- **Date:** 2026-12-04

## Context

Trying 5.11 on 2026-12-04, the user inserted screws with the wrong hole, pressed Ctrl+Z, then inserted dowel pins at
the same points: "this broke a lot and wouldn't let me redo it with the dowel pins even after I Ctrl+Z'd it. FreeCAD
has a habit of remembering mistakes." Repeating their steps in the app found three things:

1. **A crash in FreeCAD's assembly code.** At each solve, the assembly remembers where every part was, by its
   address, so a joint being changed can put them back (`AssemblyObject::savePlacementsForUndo` / `undoSolve`).
   FreeCAD runs `undoSolve` as each new joint is made (`JointObject.setJointConnectors(joint, [])`). A part taken
   away since the last solve (Ctrl+Z, redo, Delete) is gone from under it, and the next joint made failed with
   "Illegal storage access" / "Access violation": the pins' snap joints.
2. **A half-made step.** The Library panel rolled a step back only for a refusal (a `ValueError`), so this crash
   left the pin and its hole made and the undo step open. Ctrl+Z then couldn't put things right.
3. **Marks left by Ctrl+Z.** FreeCAD's undo puts things back but leaves them marked to recompute: the recompute mark
   on their icons stays (the user read one on the motor envelope as a "!"; marking a construction solid also set
   it, though nothing about the shape changed). FreeCAD leaves that to its Recompute button, which Studio doesn't
   show, and ignores a recompute asked for during the undo itself.

## Decision

1. **Studio tidies after FreeCAD** (`studio.services.tidy`, installed by `Init.py`, so with or without the window):
   a document observer makes every assembly in the document forget its remembered positions (`clearUndo`) when an
   object is deleted and after each Ctrl+Z and redo. Nothing is lost by it: Studio never relies on FreeCAD putting
   parts back that way, and FreeCAD's own joint panel clears it when it closes.
2. **Right after each Ctrl+Z and redo, the app recomputes what was left marked** (`studio.shell.after_undo`, on the
   next pass of the event loop, with the wait cursor), so the design is shown up to date with nothing marked. Redo
   stays possible.
3. **Every Studio step that drives FreeCAD's assembly code rolls back whatever goes wrong part way** (Library, Mesh
   Gears, Follow Cam; Snap already did): a refusal says why as before, anything else says what failed and that
   nothing was changed, and the traceback goes to the report view for us.
4. **A property that doesn't shape the part changes without marking it** (`construction.quiet`: FreeCAD's Output
   status): the construction mark and the transparency it keeps, set each time so parts marked before this are
   quiet too.

The crash is FreeCAD's (raw object pointers kept past their objects). Studio works around it through FreeCAD's
document observers, an extension point, so no FreeCAD file is changed. Fixing it in FreeCAD (remembering parts by
name, or clearing on deletion) is the proper cure, worth offering upstream with the user's say.

## Consequences

- Ctrl+Z and redo cost a recompute of what they changed; the wait cursor shows when it takes a while.
- The remaining Studio steps that roll back only on a refusal are on the polish log for Phase 5R's errors batch.
- Tests: `StudioTests/test_tidy.py` (the user's steps headless; the crash after a delete reproduced headless,
  "Illegal storage access"), `gui/test_tidy.py` (no marks after Ctrl+Z and redo), `gui/test_library.py` (the
  user's steps through the panel: the crash reproduced in the app before the fix; a failure part way rolled back),
  `gui/test_interactions.py`, `test_construction.py` and `gui/test_construction_solid.py`.
