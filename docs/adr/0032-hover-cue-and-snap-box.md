# 0032 — Over a part the view says how it moves; a box after each snap

- **Status:** accepted: the snap box (the user's try, 2026-12-05: "I liked it, good job"); the hover cue, changed
  after the same try (5 below), on the user's next (2026-12-06: "Perfect, I love it")
- **Date:** 2026-12-05

## Context

The user tried 5.5–5.12 on 2026-12-04. Dragging a part works, but "it needs to be way more obvious how to move the
object. It's also hard to actuate… things need to be intuitive. Whenever you make a feature think how easy this
will be for a user unfamiliar with CAD." With the gears and cam: "even when I know where to click it's still hard."
Of the ways offered, the user chose: "when the pointer is over a part that can move, it lights up, the pointer
changes, and a small label says what it does ('Drag to turn', 'Drag to slide', 'Fixed in place')."

Snapping: "the pin dropped through the plate. It should remain flush with the plate unless stated otherwise. A
dialog box should appear asking if I want an offset or if the orientation should be flipped. The dialog box should
appear for the other two as well" (the screw, the tongue), and it "should pop up after" each snap.

## Decision

1. **How a part moves, in words** (`studio.services.motion`): from the joints, the fewest that let it move on the
   way to a grounded part (rigid ones cost nothing): "fixed" (grounded or held rigidly to what is), one joint's
   kind ("turn", "slide", "turn or slide", "swivel", "screw"), or "move" (no way to the ground, or more than one
   joint on it). Joints that couple motions (gears, a cam's follower) don't hold a part. Words: "Drag to turn",
   "Fixed in place"…
2. **The hover cue** (`studio.shell.hover`, drawn by `StudioGui.on_hover`): each time FreeCAD's preselection (what
   is under the pointer) changes, Python says the words and whether the part moves, or nothing (no assembly, a
   tool or an edit open: where dragging does nothing). A part that moves lights up whole (FreeCAD's highlight
   action on the part's path, put on after FreeCAD has lit the face under the pointer, so the two don't fight) and
   the pointer becomes an open hand (a closed hand while dragging); a label by the pointer follows it. A fixed part
   keeps the arrow and says "Fixed in place".
3. **A part goes in from the side it is on** (`snap._side`), its end flush with that face: the mouth facing the
   part's middle wins before distance. The 5.9 rule "nearest end to nearest mouth" sent a long pin standing on the
   floor beside the plate in from below (the user's "dropped through the plate").
4. **The box after a snap** (`studio.shell.snap.SnapBox`), by the part, after every snap (dragged or Snap
   Together): Flush (as snapped) or Offset (mm out of the face; less than 0 deeper in), Flip (in from the other side
   of a hole or slot that goes through; off when there is one way in), Keep (Enter) or Undo (Esc). The snap's undo
   step stays open while it is up, as a tool's panel keeps one (FreeCAD's way): Keep closes it as one step, Undo
   drops it (the part back where it was let go); a drag, a tool or Ctrl+Z started meanwhile keeps it first (or
   undoes it). Snap Together snaps after its command returns: FreeCAD closes a command's undo step as it returns.
   The joint remembers what it was snapped from (hidden properties), so Offset moves the frame on the part snapped
   to along the hole (out of a slot for a tongue), and Flip makes the joint again at the hole's other mouth.
5. **A drag starts where the user means it to** (after their try, 2026-12-05: "I love the highlighting but it's still
   hard to drag or rotate… instead of moving the object it goes into box select mode if I don't click, hold and move
   just right. The selectable area to actuate the move needs to increase"):
   - The drag starts once the pointer has gone Qt's drag distance in the view's own pixels, the same measure
     FreeCAD's box selection uses, which hears of each move after Studio: the drag always starts first. Studio had
     scaled the distance to the screen, so on the user's 125 % screen a slow drag, and most turns and slides, crossed
     FreeCAD's mark first and became a box.
   - A part that moves reaches 12 pixels past its edge: with nothing that moves under the pointer, rays at 6 and 12
     pixels around it look for one (FreeCAD's own pick reaches past lines and points, not faces); its cue shows (lit,
     open hand, its words), even over a part fixed in place, and a press there takes it. A fixed part's own cue
     still needs the pointer on it.

## Consequences

- No FreeCAD file changed: the cue is in StudioGui (Studio's C++), through FreeCAD's selection observer and
  highlight action.
- Snaps made by the library (a part seated in the hole it cut) show no box: the Library panel is the place for
  that choice.
- Still open (polish log): a part that can't be dragged right now (a tool open) says nothing; dragging a cam still
  lags the pointer (#14).
- Tests: `test_motion.py` (9), `test_snap.py` (the side rule; offset, flip, a blind hole's one way in, a screw, a
  tongue), `gui/test_hover.py` (the real mouse among them; beside a part that moves, over the fixed base),
  `gui/test_snap.py` (the box after a drag and after Snap Together; Offset, Flip, Keep, Undo, Enter and Esc, Ctrl+Z
  and another tool meanwhile), `gui/test_drag.py` (a slow drag; a press beside a part).
- The drag and hover tests run a second time as on a 125 % screen (`TestStudioScaledGui`, `run_gui_suites.py
  --scale 1.25`, in CI): at 125 % the old start failed the slow drag and also the turn, slide and undo tests, which
  pass at 100 %.
- Off a part that moves, each move of the pointer casts up to 16 rays (a ray per pick, as FreeCAD's preselection
  casts one): cheap for the designs tried; to watch on large assemblies.
