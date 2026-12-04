# Polish log

Rough edges waiting for [Phase 5R](PLAN.md#phase-5r--refine-play-testing-and-polish-after-phase-5-planned-2026-12-02)
(play testing and polish), so they aren't lost while Phase 5 is finished. Anything that blocks the step being
built is fixed then instead, not logged.

How to add one: say it in chat in your own words ("the fillet panel…", "I couldn't find…"). It is written down
here with where it happened. Claude's own finds are marked as such.

**Kinds** (given in 5R.3 triage, with the user): **Blocks** (can't finish, a wrong result, lost work),
**Confuses** (didn't know what to do or what happened), **Annoys** (works, but takes extra steps), **Looks**
(looks off), **Wish** (something new: goes to a later phase), **Code** (nothing a user sees: cleanup).

| # | Seen | Where | What happened | Kind | Status |
|---|---|---|---|---|---|
| 1 | 2026-12-01, the user | Joint, an assembly that can't be solved | FreeCAD's solver message, "over-constrained", was the only sign; it didn't say which joints fight or what to do. Joint now explains a joint that can't be met before it is kept (5.4), but FreeCAD's message is still what an already broken design shows. | Confuses | open |
| 2 | 2026-12-02, Claude | Joint panel | Studio's row of Fusion's kinds sits on top of FreeCAD's own panel, which repeats the kinds in a list and adds its own words (Reverse, offsets, limits, "Joint Connector"). | Confuses | open |
| 3 | 2026-12-02, Claude | Model tree, an assembly | FreeCAD's inner objects show by FreeCAD's names: the Joints group, "GroundedJoint" (the pin on the part's icon already says it is grounded). | Confuses | open |
| 4 | 2026-12-02, Claude | Model tree and Assemble | The assembly's icons (the assembly, its Joints group, the joints) and the Assemble tools' icons are FreeCAD's colored ones, not Studio's line drawings (3.19 left them for their phase). | Looks | open |
| 5 | 2026-11-17, Claude (3.2) | Sketch dimensions | Dimension labels show up to 6 significant digits: "2 in", but "0.23622 in" for a 6 mm size. | Looks | open |
| 6 | 2026-11-21, Claude (3.8) | Display › Pretty, Gray Box, Realistic | Shadow edges are a little stepped (Coin's smoothing is off). | Looks | open |
| 8 | 2026-12-03, Claude | Model tree, a joint double-clicked | Opens FreeCAD's own joint panel (no Fusion kinds row, FreeCAD's words), and after OK the design stays in FreeCAD's assembly mode: dragging then moves the picked parts FreeCAD's way until Esc is pressed in the view. Studio has no way of its own to change a joint yet. | Confuses | open |
| 9 | 2026-12-03, Claude | Drag, a part with no joint | It moves flat to the screen, so seen at an angle it rises or sinks (in the try, half an inch into the floor); from the top it slides along the floor. Fusion behaves the same way, but a floor-following drag may be friendlier. | Annoys | open |
| 10 | 2026-12-03, Claude | Model tree, Exploded Views | Double-clicking the exploded view opens FreeCAD's own exploded view panel (gizmos, FreeCAD's words), not Explode's; the group and its steps show FreeCAD's names and icons. | Confuses | open |
| 11 | 2026-12-03, Claude | Drag, a part hit | A dragged part stops where it touches another (5.10), but the one it hits isn't pushed along its own joint (a hammer driving a pin). | Wish | open |
| 12 | 2026-12-03, Claude | Library | A screw can be made again at another size only from code (`library.resize`); there's no panel to change a part from the library once it is in. | Annoys | open |
| 13 | 2026-12-03, Claude | Library parts | Plain shapes: bearings without balls, nuts without chamfers, threads cosmetic (modeled on export). | Looks | open |
| 14 | 2026-12-03, Claude | Drag, a cam with a follower | Dragging the cam round turns it only about a third as far as the pointer goes (FreeCAD's drag with the follower's distance joint): the follower does ride on it. | Annoys | open |
| 7 | 2026-12-02, Claude | Code: emboss, pipe, shaft threads, 3D spline | Each listens for FreeCAD's "file read" signal, which Python's observers never get (found with the grounded pin, 5.4). Harmless, since FreeCAD restores their views itself, but it is code that never runs. | Code | open |
