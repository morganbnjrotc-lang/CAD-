# 0034 — Nuts and washers go on a screw, run down tight

- **Status:** accepted (the user's try, 2026-12-06: washers and nuts "amazing, love it", "I love the clamp feature";
  the errors it showed were Studio's joints lacking FreeCAD's view, polish #35)
- **Date:** 2026-12-06

## Context

Trying the Library on 2026-12-06, the user asked: "is it possible to have washers and nuts default to the
appropriate size when going onto a fastener. Also is it possible to have the nuts/bolts clamp down like they would
in real life."

The Library put a nut or washer at a picked spot and snapped it to a building block point it fit there
(ADR 0029, 0027). A nut's threaded hole fits a screw's thread, but the snap seats a screw's thread where it starts
(under its head, as a screw goes into a tapped hole), so a nut snapped onto a screw went up against the head, inside
the plate. Its size was whatever the list showed (M3 first), and a screw through a plain hole kept turning in it
(Revolute) with a nut on it.

## Decision

A hex nut or washer inserted with a screw picked (the screw itself, a face of it, or a picked spot a screw is at,
such as the sketch point it was inserted at) goes on that screw (`studio.services.fasten`):

- **Size:** the panel's Size starts at the picked screw's; each goes on in its own screw's size unless the user
  picks another (a nut must be the screw's thread, a washer's hole must take the screw; otherwise refused).
- **Where:** on the thread, run down from the screw's end until it meets whatever is round the thread, between the
  screw and the nut's (washer's) outside: the part the screw comes out of, a washer or nut already on it, or the
  head. Found as the farthest material down the thread inside that ring (a boolean of a tube with each part near).
- **Held:** a Rigid joint between it and the screw, its frames where they are (nothing moves).
- **Clamped:** every part the screw goes through is then held fast, as a tightened nut holds it: a Studio snap's
  Revolute between the screw and such a part (a screw through a plain hole) is replaced by a Rigid joint at that
  part's hole, and a part the screw goes through with no joint to it (a second plate under the first) gets one.
  Nothing moves: both frames are made where the parts are. Joints the user made by hand are left alone.
- **Too short:** a screw with less thread out than the nut (washer) is thick is refused, saying how much comes out
  and asking for a longer screw; nothing is made.

The panel says "Goes on 3 screws, run down tight" while screws are picked and a nut or washer is chosen.

Asked at the same time: Make its hole now starts at a cut (Threaded for a screw, Yes for a pin), the user's
"the default for dowel pins and screws should be yes to cut".

## Consequences

- No FreeCAD file changed.
- A clamped stack is one rigid body for the solver: plates held by a screw and nut no longer turn about it. Ctrl+Z
  of the insert puts the turning joints back (one undo step); deleting the nut later leaves the parts clamped.
- A clamped part says "Fixed in place" and isn't grabbed by a drag (polish #34: FreeCAD's drag took a clamped arm
  after a swing taken back and solved it 0.2 mm off).
- Washers go on from the screw's end only (under a nut); a washer under the head would need the screw to stand off
  its face and isn't made.
- Tests: headless `test_library.py` `Fastening` (a nut tight under the user's 1/2 in plate in the screw's size, a
  washer then a nut on it, a plate the screw turned in clamped, two plates clamped together, too short refused, the
  screw at a spot); in the app `gui/test_library.py` (nuts on the screws just inserted at a sketch's points, in
  their size, tight under the plate; a screw and a pin start with their hole cut).
