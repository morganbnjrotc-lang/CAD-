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
| 15 | 2026-12-04, the user | Drag (5.5, and 5.10's gears and cam) | "It needs to be way more obvious how to move the object; it's also hard to actuate. One unlabeled corner is not enough. Things need to be intuitive." And with the gears and cam: "even when I know where to click it's still hard." Their rule for every feature: how easy will this be for someone who doesn't know CAD? To work out with the user (5R). | Confuses | built 2026-12-05: over a part it lights up, an open hand, "Drag to turn" ([ADR 0032](adr/0032-hover-cue-and-snap-box.md)); waiting for the user's try |
| 16 | 2026-12-04, the user | Construction Solid (5.7) | The motor envelope kept a "!" on its icon after it was marked, and Ctrl+Z didn't clear it: FreeCAD's recompute mark, set by the mark though nothing about the shape changed, and left by Ctrl+Z on what it put back. | Confuses | fixed 2026-12-04 ([ADR 0031](adr/0031-tidy-after-undo.md)) |
| 17 | 2026-12-04, the user | Snap, a pin let go on a plate (5.9) | The pin dropped through the plate; it should stay flush with the plate unless asked otherwise. After a snap a box should ask whether to offset it or flip it, for the screw and the tongue too. (The screw and the tongue and groove: "magnificent".) | Confuses | built 2026-12-05: in from the side it is on, flush; a box after each snap: Flush or Offset, Flip, Keep or Undo ([ADR 0032](adr/0032-hover-cue-and-snap-box.md)); waiting for the user's try |
| 18 | 2026-12-04, the user | Building blocks (5.8–5.9) | Put a building block's feature on a solid the way Inventor places a hole: drag and drop it at a snap point or on a sketch's points. | Wish | open |
| 19 | 2026-12-04, the user | Library, a screw's hole (5.12) | A screw should offer countersunk or not. PLAN 5.12 says counterbored or countersunk; only counterbored was built (a socket head screw doesn't sit in a countersink: it needs flat head screws too). | Annoys | open |
| 20 | 2026-12-04, the user | Play testing (5R.2) | Try pins and screws going through several solids: two plates held together with screws, a cam between them turning on a pin that goes through both plates. A play-test project, then a golden path (5R.5). | Wish | open |
| 21 | 2026-12-04, the user | Interactions (5.10) | "I like the hammer, can I have a rotating variant": a hammer on a hinge striking the pin. | Wish | open |
| 22 | 2026-12-04, the user | Library, dowel pins (5.11) | Inch dowel pins. Added: 1/16 to 1/2 in (ASME B18.8.2); a screw's or pin's length starts in its size's units (0.75 in for an inch size). | Wish | fixed 2026-12-04 |
| 23 | 2026-12-04, the user | Library, then Ctrl+Z (5.11) | Screws inserted by mistake with clearance holes, Ctrl+Z, then dowel pins at the same points wouldn't go: "FreeCAD has a habit of remembering mistakes." Found: FreeCAD's assembly crashed making the pins' joints on the screws Ctrl+Z had taken away; the crash left the step half made and open; the panel still said the sketch's points after Ctrl+Z had dropped the pick; Ctrl+Z left recompute marks. All four fixed. | Blocks | fixed 2026-12-04 ([ADR 0031](adr/0031-tidy-after-undo.md)) |
| 24 | 2026-12-04, Claude | Code: assembly, blocks, construction, emboss, pipe, 3D spline panels | Their steps roll back only for a refusal (a `ValueError`); anything else part way would leave the step half made and open, as the Library did (#23). | Code | open |
| 25 | 2026-12-04, Claude | Library panel | Inserting with Make its hole drops the pick of the sketch (the holes change the part), so the panel then says "beside the design" and a second insert at the same points needs the sketch picked again. | Annoys | open |
| 7 | 2026-12-02, Claude | Code: emboss, pipe, shaft threads, 3D spline | Each listens for FreeCAD's "file read" signal, which Python's observers never get (found with the grounded pin, 5.4). Harmless, since FreeCAD restores their views itself, but it is code that never runs. | Code | open |
