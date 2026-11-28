# 0018 — Pipe along a path, like Fusion's

- **Status:** accepted (2026-11-28: PLAN 4.6, built Fusion's way as the user has picked for each tool so far;
  the user tried it the same day: "magnificent")
- **Date:** 2026-11-28

## Context

Phase 4 ends with wires, cables and tubing swept along a 3D spline or edges, following the path when it
changes (README; PLAN 4.6). Part Design's Sweep (`AdditivePipe`) does the sweep, but needs a section sketch
made, placed square to the path's start and kept there by hand. Fusion's Pipe: pick a path, pick a section
(circular, square, triangular) and its size, hollow or solid (a wall thickness), join or cut; the section is
always square to the path.

Measured 2026-11-28 (headless): OCC's sweep (`Wire.makePipeShell`, the section square to the path at its
start, corrected Frenet frame) gives valid single solids whose volume is the section's area times the path's
length (Pappus): exact along a line and a line with a tangent arc, within 3e-6 along a 4-point 3D spline
(circular, square and hollow sections, before and after a point moves). Along a 5-point spline OCC's volume
was off by 4.7e-4 and around a closed loop by 3.6e-4, yet the tube itself was right: its surface within
3.4e-6 mm of the radius all along (OCC's sweep tolerance is 1e-4 mm), its side's area within 4.6e-6 of 2πrL.
What is off is OCC's integration of a swept B-spline surface's volume, so the tests check tubes along splines
by their area and their distance from the path. `Edge.curvatureAt` gives the path's tightest bend.

## Decision

1. **Studio's own Pipe**, a Part Design feature in the path's body: **Pipe**
   (`PartDesign::FeatureAdditivePython`, adds) or **Pipe Cut** (`…SubtractivePython`, cuts, as a channel along
   the path), swapped in place like Emboss and Deboss. The path (`Path`) is a 3D Spline, a sketch (its edges
   joined) or a feature's edges, in the same body; it follows the path, so a node edit updates the pipe.
2. **Section**: Circle (its diameter), Square or Triangle (its side), made square to the path at its start and
   kept square along it, centered on it. **Hollow** takes a wall thickness: the same section, smaller by the
   wall, swept and cut out (a tube; a square tube's wall even all round).
3. **Mistakes are named**, as elsewhere: a path whose edges don't join up, a path outside the body, a size of
   nothing, a wall as thick as the pipe ("nothing is left inside"), and a pipe thicker than its path's
   tightest bend (it would cut through itself), with that bend's radius in the message.
4. **In the app**: Create > Pipe, and the toolbar's first tool when a 3D spline is picked. A panel: the path
   (a pick on a 3D spline or a sketch takes all of it; on a model's edge, that edge), section, size, hollow and
   wall, add or cut, shown straight away; OK is one undo step and hides a 3D spline or sketch path, as Extrude
   hides its sketch; Cancel takes it away; double-click edits it. Sizes start at 1/4 in (wall 1/32 in) when
   the document is in inches, 6 mm (wall 1 mm) in millimeters.
5. The tube's body may hold separate solids (FreeCAD's `AllowCompound`, on by default): a cable needn't touch
   the part it runs past.

## Consequences

- Wires, cables and tubing are one feature along a path the user can keep dragging (4.5's dots).
- Ends are flat, square to the path; no bend tighter than the pipe. Fusion's partial pipe (a distance along the
  path) can come if wanted.
- A cable in its own body (a new part) needs the path linked into that body (a binder): not done yet.
