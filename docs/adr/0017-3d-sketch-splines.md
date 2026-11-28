# 0017 — 3D sketch splines

- **Status:** accepted (2026-11-28: PLAN 4.5, built Fusion's way as the user has picked for each tool so far;
  the user tried it the same day: "thumbs up")
- **Date:** 2026-11-28

## Context

Phase 4 asks for 3D spline sketches: draggable points, the curve extended by adding points, and then a pipe
swept along it for wires, cables and tubing (README; PLAN 4.5, 4.6). FreeCAD's sketches are flat. Draft's
B-spline goes through points in 3D, but its points are edited on Draft's working plane with Draft's own tools,
outside Part Design. Fusion's 3D sketch spline: click points (on the model, or in space), the curve goes
smoothly through them; drag a point to move it; click past the end to go on.

Measured 2026-11-28 (headless): a `Part::Part2DObjectPython` feature can sit in a Part Design body (a body
takes 2D objects, as sketches and Draft's wires are) and hold a curve through 3D points. OCC's interpolation
(`Part.BSplineCurve.interpolate`) gives a cubic B-spline through every point, parameterized by the distances
between them (chord length), and C2: no kinks and no jumps in how sharply it bends. A Part Design pipe
(`PartDesign::AdditivePipe`) along it is a valid solid (a 1 mm circle along 41.65 mm: 130.862 mm³, π r² L) and
follows when a point moves. Saved and reopened, the feature keeps its points.

## Decision

1. **Studio's own 3D Spline**, a `Part::Part2DObjectPython` in the body (named `Spline3D`, labelled
   "3D Spline"), so Part Design's pipe can follow it (4.6). It isn't a solid, so the body's tip stays where it
   was. Its `Points` (a vector list) are in its own coordinates, which are the body's while its placement isn't
   moved, and `Closed` makes a loop.
2. **The curve goes through every point, smoothly.** It is OCC's interpolation as measured: cubic, chord-length
   parameters, C2 (through three points OCC makes one quadratic piece, smooth all along; through two, a
   line). A closed spline is periodic, smooth at the join too. Moving a point bends the curve mostly
   near it. Tangents at the points can't be set yet; Fusion's tangent handles can come if they are needed.
3. **Mistakes are named in messages**, as with Emboss, whose messages the user found helpful: fewer than 2
   points (3 for a loop), or two neighbouring points at the same place ("Points 2 and 3 are at the same
   place"). Studio's edits check first and change nothing; points set some other way (the property editor)
   make the feature report the same message.
4. **In the app** (Create > 3D Spline): a panel, and clicks in the view.
   - **A click places a point**: on the model under the cursor (on its face, edge or corner, where it was
     clicked), or else in space, on the plane through the last point facing you (through the body's origin
     for the first). New points go at the end, or at the start (a switch in the panel).
   - **A click on the curve** puts a point there, between its neighbours.
   - **Each point is a dot. Drag a dot to move it**: over the model, it lands on the model; elsewhere it
     follows the cursor on the plane through it facing you, so orbit the view to move it in depth.
   - **The picked point's X, Y and Z** are in the panel, in the document's units, to type exact values;
     Delete (or Remove) takes it out.
   - Finish keeps it all as one undo step; Cancel takes it back. Double-click it in the model tree to change it.
5. **The interaction logic is Studio's** (`studio/interaction/spline_points.py`): clicks, drags and the
   rules above, against an abstract view (a point's place on the screen, the ray under a pixel, the model's
   point under a pixel, whether the curve is under it), tested headless with synthetic events. The shell
   implements the view over FreeCAD's 3D view (its event callbacks, `getObjectInfo`) and draws the dots with
   Coin.

## Consequences

- A cable or tube is routed by clicking the points it passes through, on the part and in the air between;
  Part Design's pipe can follow it now, and 4.6 makes that one step.
- Moving a point in depth takes an orbit, then a drag. Arrows along X, Y and Z on the picked point (FreeCAD's
  own drag handles) are the next step if that is too slow.
- Its points don't follow the model: a point placed on a face stays where it was if the face moves.
