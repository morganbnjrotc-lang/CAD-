# The engine project (PLAN 5R.7)

The user, 2026-12-06: "The last thing in the polish should be a small project, making a single cylinder engine. I'll
follow the plans that you make for it. Throughout it should utilize all of the sketch features, as many of the
modeling features and as many of the assembly features as possible in order to test everything in a more thorough
manner. We will hammer things out 5 steps at a time." And: "make it in inches".

Each batch of 5 steps is first built by Claude in the app (the same tools, a script driving them), with a picture of
each step; the user then builds it by hand from the instructions page. What goes wrong goes into the
[polish log](POLISH.md) and is fixed before the next 5.

## The engine

A small single-cylinder four-stroke, the kind on a model or a garden tool, simplified: no oil, no ignition wiring.
Every size in inches (the bearings are metric, as real ones in inch machines often are).

| | |
|---|---|
| Bore and stroke | 1.5 in and 1.5 in (the crank throw 0.75 in) |
| Connecting rod | 3 in between its holes |
| Crankshaft axis | the Y axis (front to back), through the origin |
| Cylinder axis | the Z axis, straight up |
| Crankcase | 3.5 in wide, 2.5 in deep, its deck 1.25 in above the crankshaft, its bottom a 1.75 in round |

Parts (each a part of the design), in the order they are built:

1. **Crankcase** (grounded): a sketched side profile extruded both ways, shelled to 3/16 in walls with its top open,
   a deck plate with a hole for the piston, bearing bosses front and back with seats for two 6001 ball bearings
   (12 mm shaft, 28 mm outside), mounting feet with holes, an oval inspection cover opening, its name embossed.
2. **Cylinder**: a flange, the barrel with its 1.5 in bore, cooling fins (one revolved, then patterned), held down
   with screws through the flange into the deck (threaded there).
3. **Cylinder head**: a rounded square with a domed combustion chamber, a hex spark plug boss with a threaded hole
   (M14 x 1.25, a spark plug's), fins, screws through it into the cylinder.
4. **Crankshaft**: journals revolved from a profile, two crank webs with counterweights, the crank pin, a keyway and a
   threaded end for the flywheel nut.
5. **Connecting rod**: two round ends joined by tangent sides, a lightening pocket each side, a hole at each end.
6. **Piston**: revolved, a domed crown (a parabola), ring grooves, a hollow skirt, the wrist pin hole.
7. **Wrist pin**: a library dowel pin through the piston and the rod (held by the piston, the rod turning on it).
8. **Flywheel**: revolved, spoked with curved (spline) cut-outs patterned round, keyed and nutted onto the crankshaft.
9. **Intake and exhaust**: a carburetor body with a venturi (a hyperbola revolved), an intake runner lofted from round
   to oval, an exhaust pipe swept along a 3D spline.
10. **Valve train** (the bonus round): a crank gear meshed 2:1 with a cam gear, a cam on the camshaft, a tappet that
    follows it, a valve spring (a helix).

Then: the assembly moves (drag the flywheel: the piston goes up and down, the cam lifts the tappet), an exploded
view, a section through the middle, its weight, and a STEP and an STL out.

## Batches

| Batch | Steps | What gets built | Tools it uses (new ones in bold) |
|---|---|---|---|
| 1 | 1–5 | Crankcase: profile, extrude, shell, deck plate, bearing bosses | **New Part, Sketch, Line, Arc, Circle, Rectangle, Construction, typed positions and sizes, Coincident, Tangent, Vertical, Horizontal, Symmetric, Dimension (radius, distance, diameter), Show Unconstrained, Project, Extrude (symmetric, reversed), Shell, Mirror (pattern)** |
| 2 | 6–10 | Crankcase: bearing seats, feet and their holes, inspection opening, name, rounded edges | **Hole (counterbored, through), Point, Point Pattern, Rectangular Pattern, Ellipse, Cut, Text, Emboss, Fillet, Chamfer, Equal, Vertical Distance, Look at Sketch** |
| 3 | 11–15 | Cylinder: flange, barrel and bore, fins, held down | **Sketch fillet, Carbon Copy, Revolve, Multi-Transform, Draft, Library (screws through several parts), Lock Position** |
| 4 | 16–20 | Cylinder head: body, chamber, spark plug boss, fins, screws | **Polygon, Slot, Offset, Revolve Cut, Hole (threaded), Chamfer Hole, Shape Binder, Plane, sketch Pattern (move/array), Fully Constrain** |
| 5 | 21–25 | Crankshaft | **Trim, Extend, Split, Join, Perpendicular, Parallel, Angle, Revolve about an axis, Thread, Fix** |
| 6 | 26–30 | Connecting rod and piston | **Parabola, Mirror (sketch), Rotate, Scale, Copy, Move (sketch), Groove ring grooves (Revolve Cut), Shell (skirt), Driving or Reference** |
| 7 | 31–35 | Putting it together: bearings, crankshaft, rod, wrist pin, piston; it moves | **Ground, Insert Part, Library bearings, Snap Together, Joint (Revolute, Slider, Cylindrical, Rigid), Building Block Point, drag** |
| 8 | 36–40 | Flywheel, its key and nut; intake and exhaust | **Spline, Hyperbola, Circular Pattern, Loft, Sweep, 3D Spline, Pipe, Intersect, library nut on the thread** |
| 9 | 41–45 | Valve train | **Involute Gear or library gears, Mesh Gears, Follow Cam, Helix, Clone, Turn Constraints On or Off** |
| 10 | 46–50 | Finishing | **Spreadsheet (bore, stroke and rod length driving the sizes), Construction Solid (the crank's swing, to check room), Section, Measure, Mass Properties, Appearance, Material, Explode, Save to Library, Export (STEP, STL)** |

Sketch tools not in a batch above are worked in where they fit (Chamfer in a sketch, Validate, Section View in a
sketch, Remove Axes Alignment, Delete All); the coverage is checked again before batch 10.

## Batch 1: the crankcase's shape (steps 1–5)

1. **New design, the Crankcase part, its side profile.** Home › New Part; name the part Crankcase. Sketch on the
   front plane (XZ), drawn by typing where things go and how big (the user, after batch 1's first try: "being able to
   type the location of where I want to start ... like in AutoCAD and Fusion 360"; polish #46). Arc: its center typed
   on the origin (0, Tab, 0, Enter), its radius and where it starts (1.75, Tab, 180, Enter), half a turn round
   underneath (180, Enter). Line from the round's left end, up 1.25 (1.25, Tab, 90, Enter); on from its top, across
   3.5 (3.5, Tab, 0, Enter); from the top's right end, a click on the round's right end. X, then a line from the
   origin up to the top's middle: the cylinder's axis, dashed (construction). The constraints come as it is drawn
   (Coincident, Radius, the half turn, Tangent, Vertical, Horizontal, the lengths, Symmetric for the axis's top):
   fully constrained, nothing redundant. Checked with these keys in the app (an order that types every corner
   instead has one condition too many: FreeCAD drops a joint and the round comes loose).
2. **Extrude it both ways**: Symmetric, 2.5 in deep.
3. **Shell it**: pick the top face, 3/16 in walls: a hollow case, open on top.
4. **The deck plate**: a sketch on the top rim; Project two opposite outer corners of the rim; a Rectangle from one to
   the other; a Circle 1.625 in across, its center made Symmetric between those two corners (the middle); Extrude
   1/4 in down into the case (Reversed).
5. **Bearing bosses**: a sketch on the front face; Project the bottom round's edge (its center is the crankshaft's);
   a Circle 1.5 in across, its center on the projected round's; Extrude 1/4 in out. Then Mirror (pattern) the boss
   across the front plane (XZ, through the middle) for the back one.
