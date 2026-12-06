# 0035 — Screws and pins through several parts

- **Status:** accepted (the user's play test, 2026-12-06: "Amazing, you did that beautifully")
- **Date:** 2026-12-06

## Context

The user's play-test wish (#20, 2026-12-04): "pins and screws going through several solids: two plates held
together with screws, a cam between them turning on a pin that goes through both plates". Working the steps out
in the app showed the Library's **Make its hole** cut a hole in the part that was picked only: a screw put on a
top plate ran on into the plate under it with no hole there, and a pin through two plates and a cam had nowhere to
go. Along the way:

- an inch screw in its clearance hole (1/32 in bigger) was never joined: the snap's fit (half a millimeter or a
  tenth) missed it, as it missed M12's 13.5 mm; 1/4 in clearance screws had only been held by their head in its
  counterbore;
- Ctrl+Z of a later hole in plates held by screws said "Broken link" in red for the screws' joints: a later
  feature renews an element's inner (mapped) name in the joints naming it, and when the name reads the same
  ("Edge10") FreeCAD's Ctrl+Z doesn't put the inner one back; the part as it was can't find it.

## Decision

A screw or pin from the Library put on a part's face cuts its hole in every other part its shank then goes through
(`holes_for.make`: the shank, a hair thinner, against each part; other screws and pins in its way aren't cut):

- **Threaded:** it threads into the last part it reaches; the others get a clearance hole (the head's counterbore
  or countersink in the part it was put on) and are **clamped** by its head (held fast to it, as fasten does
  under a nut).
- **Clearance:** each part gets a clearance hole and turns on it (Revolute) until a nut clamps them all.
- **Pin:** each part gets a hole of its size; the pin is **pressed into the parts at its ends** (Rigid) and the
  parts between turn on it (Revolute): a cam between two plates says "Drag to turn". (Turning in every part, the
  cam had two turning joints on its way to the ground and said "Drag to move".)

The seat in the part it was put on is made first and only with that part (`snap.snap(..., among=[body])`): a pin's
far end at another part's mouth fit as well. The holes a part goes through are as deep as it reaches from where it
goes in, and follow it when it is made again at another size or length.

A screw goes through any plain hole from its own size to a coarse clearance (a quarter more and half a
millimeter); a pin's fit stays close.

After Ctrl+Z or redo the design's joints are named again from their elements (`joints.relink`, set to something
else first: the same names again are taken as no change), so the part as it is now is found. The Library also
recomputes inside its undo step.

## Consequences

- No FreeCAD file changed (the undo gap is FreeCAD's: worth reporting upstream).
- A clamped stack is one rigid body for the solver; four screws holding a plate are more than it needs, and it
  drops the extra constraints quietly (a Log line).
- Tests: headless `test_library.py` `Through` (clearance through both plates, then a nut clamps them; threaded
  into the base, the top plate clamped; a pin through two plates and a cam between, the cam turning; one part as
  before; Ctrl+Z of a later hole leaves the joints whole) and an inch clearance screw turning in its hole; in the
  app `gui/test_library.py` (screws through two plates, a pin through both, Ctrl+Z: nothing said). The play-test
  steps in the real app: 16 of 16.
