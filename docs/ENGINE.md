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
| 2 | 6–10 | Crankcase: bearing seats, a foot plate and its holes, inspection opening, rounded corners | **Hole (counterbored, through; a bolt's clearance hole), Point, Mirror of a hole, Ellipse, Extrude's Output (Cut), the view's toolbar, Fillet, Chamfer, Look at Sketch; inches as fractions and thou, the wheel** |
| 3 | 11–15 | Cylinder: barrel and bore, square flange, fins, held down | **Revolve, sketch Fillet, Equal, Vertical and Horizontal Distance, Rectangular Pattern, Library (screws through several parts)** |
| 4 | 16–20 | Cylinder head: the cylinder's top flange, body, chamber, spark plug boss, fins, screws | **Carbon Copy (the top flange from the bottom one's sketch), Plane, sketch Fillet typed, Polygon (circumscribed), Slot, Revolve Cut, Hole (threaded, metric), Chamfer Hole, Multi-Transform, Draft; Line going on, Enter, picking in the view** |
| 5 | 21–25 | Crankshaft: webs and counterweights, the journal, the crank pin, the flywheel's seat | **Lock Position and its dimensions double-clicked, Tangent (a line on a circle), Angle, Extend, Trim, Revolve about the sketch's axis, Thread (a Length), Cut Symmetric (a keyway); millimeters typed in an inch design** |
| 6 | 26–30 | Connecting rod and piston | **Copy, Scale, Mirror (sketch), Parabola, Driving or Reference, the sketch's Rectangular Pattern (Elements typed), Make Vertical (two points), Revolve Cut ring grooves, Shell (the skirt), Mirror (a feature)** |
| 7 | 31–35 | Putting it together: bearings, crankshaft, rod, wrist pin, piston; it moves | **Ground, Insert Part, Library bearings, Snap Together, Joint (Revolute, Slider, Cylindrical, Rigid), Building Block Point, drag** |
| 8 | 36–40 | Flywheel, its key and nut; intake and exhaust | **Spline, Hyperbola, Circular Pattern, Loft, Sweep, 3D Spline, Pipe, Intersect, library nut on the thread, Rotate (sketch), Fix, Put Back** |
| 9 | 41–45 | Valve train: gears, cams, a tappet guide, tappets and springs | **Library gears (FreeCAD's Involute Gear), Mesh Gears, Follow Cam, Helix, Clone, Turn Constraints On or Off, Perpendicular, Parallel, Split, Move (sketch)** |
| 10 | 46–50 | Springs, Play, the oil pump's gears in inches | **Library springs (squeezed into their room), Play (the motion worked out first, springs squashing), Library inch gears (DP); Delete (a feature), Save and open again** |
| 11 | 51–55 | Finishing | **Text and Emboss (the crankcase's name, moved from batch 2), Join (sketch, moved from batch 9), Spreadsheet (bore, stroke and rod length driving the sizes), Construction Solid (the crank's swing, to check room), Section, Measure, Mass Properties, Appearance, Material, Explode, Save to Library, Export (STEP, STL)** |

Sketch tools not in a batch above are worked in where they fit (Chamfer in a sketch, Validate, Section View in a
sketch, Remove Axes Alignment, Delete All); the coverage is checked again before batch 11.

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

**The user's notes (2026-12-07), fixed before batch 2** ([POLISH](POLISH.md) #48–#53): the top line didn't snap
square (now within 5°); new features start at inch sizes (Extrude 1 in); "Pad" is gone from the panels; Extrude
works Inventor's way (Direction, Extents, Distance, Output, More, and a toolbar in the view); a sketch on a face
opens with the face's edges projected, so steps 4 and 5 need no Project; the deck plate's hiccup was Studio turning
the reversed plate into a cut (now: Flipped, then Join, and it stays a plate); inches typed three ways (2.5, .125 as
thou, 1 1/4 with the wheel by 64ths). "Everything else worked great."

## Batch 2: seats, feet, holes, a window, rounded corners (steps 6–10)

Each step done in the app with these clicks and keys first (14 checks; a script builds batch 1 as the user did).

6. **Bearing seats**: a sketch on the front boss's flat face (its edge comes projected), a Point on the projected
   circle's center; Hole: Standard None, 1/2 in (typed as a fraction), Through all, Counterbore 28 mm across, 8 mm
   deep (a 6001 ball bearing; the boxes take millimeters and show inches). Mirror the hole across XZ for the back.
7. **The foot plate**: a sketch on XZ, a Rectangle typed: corner -2.25, -2; 4.5 by 3/8. Extrude: Symmetric (the
   Direction buttons), 2 1/2 typed in the view's toolbar, Enter. Its top (z -1 5/8) stays under the case's inside
   bottom (-1 9/16): it doesn't poke into the hollow.
8. **Foot holes**: a sketch on XY, two Points typed (2, 7/8 and 2, -7/8); Hole: a 1/4 in bolt's clearance hole
   (Studio's inch start, UNC 1/4, 0.28 in), Through all (from the XY plane down: only the plate is under them).
   Mirror across YZ: four. (A Mirror of a Rectangular Pattern came out invalid in FreeCAD: the pattern waits for
   batch 3's fins.)
9. **Inspection window**: a sketch on YZ, an Ellipse typed: center 0, 1/2; 3/4 level; 3/8. Extrude, Output: Cut
   (carried over pointing the same way, +X), 2 in: a window in the right wall only.
10. **Rounded corners**: the foot plate's four upright corners, Fillet 1/16 typed and the wheel up 4 to 1/8 (the
    case's own upright corners can't be rounded: they run into its round bottom and OpenCASCADE refuses); the
    deck's hole, Chamfer .03 (shows 30 thou), the wheel up one: 31 thou.

**The user's notes (2026-12-10)** ([POLISH](POLISH.md) #55–#59): "I loved it over all." Output: Cut at step 9
finished the extrude at 1 in instead of switching (the journal showed it: past FreeCAD's 20 undo steps Studio's
count-based check failed; fixed). "Let's make all of the toolbars more Inventor inspired": every tool's panel like
Extrude's, batch 3's tools first ([ADR 0039](adr/0039-every-panel-inventors-way.md)).

## Batch 3: the cylinder (steps 11–15)

Each step done in the app with these clicks and keys first (13 checks), on batch 2's engine.

11. **The Cylinder part and its barrel**: New Part, named Cylinder (the active part). A sketch on its XZ plane, the
    barrel's half section typed with Line: its start typed (3/4, 1 1/4: at the bore, on the deck's top), then from
    each end its length and angle: 1/2 at 0°, 1/4 at 90°, 5/16 at 180°, 2 3/4 at 90°, 3/16 at 180°, and a click
    on the start. Fully constrained, nothing redundant. Revolve (Inventor's panel): Axis, the vertical sketch axis
    (Z); 360°: a 1.5 in bore, 3/16 in walls, 3 in tall, on a round flange 2.5 in across sitting on the deck.
12. **The square flange**: a sketch on the round flange's top (its edges come projected); a Rectangle typed (corner
    -1.25, -1.25; 2.5 by 2.5); sketch Fillet, a click on each corner; Equal on the four rounds and a Dimension of
    1/4 on one (typed as a fraction in FreeCAD's dialog); a Circle on the origin 1 7/8 across (the barrel's
    outside). Extrude: Flipped (Studio makes it a Cut: it points into the part), then Join, 1/4: the flange, its
    corners past the round one.
13. **The first fin**: a sketch on XZ, a Rectangle's corner clicked about where it goes, its size typed (5/16 by
    1/16), put in place with Vertical Distance from the origin (1 3/4) and Horizontal Distance (15/16). Revolve
    (Join).
14. **The fins**: Rectangular Pattern of the fin (FreeCAD's panel): the vertical sketch axis, Spacing 1/4, 10.
15. **Held down**: a sketch on the flange's top, a Point clicked on each corner round's center (it snaps); Library:
    Socket head screw #8, 1/2 in, Make its hole: Threaded, Head flush off. Four screws, each with a clearance hole
    through the flange and a threaded hole in the deck (through several parts).

Moved: Carbon Copy, Draft and Multi-Transform to batch 4 (the head's base copies the flange's sketch; Draft and
Multi-Transform come with Inventor-style panels there), Lock Position to batch 5 (with Fix). Found while checking:
a sketch fillet starts at a fifth of the shorter side, so on short sides it is tiny and hard to click for its
Dimension (the barrel's section has none); a Point typed exactly onto a spot that snaps (a round's center) gets the
snap's Coincident and the typed distances, redundant (FreeCAD's Point tool doesn't check, its Line tool does):
step 15 clicks those spots.

### Batch 3's notes (2026-12-11)

The user's try, read with the journal: "over all this went well". Fixed before batch 4 (POLISH #60–#66):

- Line goes on from where the last line ended, until one ends on a point already there or Escape (step 11's
  half section no longer needs each end clicked again).
- Enter starts the tool used last again, as in AutoCAD; the status bar says which.
- The brim was hard to pick for its sketch (a click by its edge takes the edge): Sketch with nothing picked asks for a
  flat face or a plane and only those can be picked; Sketch with an edge picked goes on the face beside it.
- A used sketch couldn't be picked in the view for a second Revolve: Extrude, Cut, Revolve and Revolve Cut with
  nothing picked show the part's sketches and ask for one.
- Constrain › Vertical (making points level) was taken for the vertical dimension: Horizontal Dimension and Vertical
  Dimension now sit next to Dimension; the others read Make Horizontal, Make Vertical.
- From the checks: a typed Point on a snap is held once; Fillet takes its radius typed and dimensions its rounds (the
  first, the rest Equal to it), so no tiny arc needs clicking.

The user's standing OK: whatever is hard to click is fixed without asking, and each batch is checked for such spots.

## Batch 4: the cylinder head (steps 16–20)

Each step done in the app with these clicks and keys first (22 checks), on batch 3's engine. Moved: Shape Binder, Offset,
Point Pattern and the sketch Pattern to later batches (they didn't fit the head without forcing it); Fully Constrain is
used where a sketch isn't (the chamber's came out fully constrained from what was typed and snapped).

16. **The cylinder's top flange**: Work on This Part (Cylinder); Sketch with nothing picked asks for a flat face: a click
    on the barrel's thin top ring takes it. Carbon Copy of the bottom flange's sketch (picked in the tree): its square,
    rounds and circle, fully constrained, its sizes following the original's. Extrude: Join first, then Flipped (a Join
    picked stays a Join), 1/4.
17. **The head**: New Part, Head; Plane on its XY plane, Offset 4 1/4 (the Plane's panel Inventor's way); a sketch on it:
    Rectangle typed, Fillet with 1/4 typed and the four corners clicked (one Radius, three Equal); Extrude 1.
18. **The chamber**: a sketch on the head's XZ plane, opening sliced there; Line typed from the bore's edge to the middle
    and up it (going on from each end); Arc clicked on their ends; Revolve Cut, 360°: a 3/4 in dome.
19. **The spark plug's boss**: Polygon, Circumscribed, center 0, 0 and 13/32 to a side's middle typed (13/16 across the
    flats), Extrude 3/8; a Point in its middle and a Hole, threaded, ISO metric fine M14x1.25, through into the dome;
    Chamfer Hole; Draft 3° on the six sides (hinging where they meet the head).
20. **Fins and screws**: a Slot typed (1.4 in, 1/8 wide), Cut 3/16; Multi-Transform: Rectangular Pattern (3, 1/4 apart),
    then Mirror (Horizontal sketch axis): three fins each side. Four Points on the head's corner rounds' centers;
    Library: #8 socket head, 1 1/4 in, threaded into the cylinder's top flange (through the head and into the flange).

Found while checking, and fixed before the user got it (POLISH #67, #70–#72): Extrude's Flipped froze the app on the busy
cylinder (Studio's call after a release ran a boolean inside FreeCAD's); Draft with no neutral plane broke the part;
the chamber's sketch was hidden inside the head (sketches now open sliced); Sketch in a design just opened asked
FreeCAD's "which part"; a polygon typed at the origin printed "Please report!". Then, with the user's OK (POLISH #68,
#69): typed angles are kept exactly (they were rounded in radians: the chamber's arc typed by its sweep came out a hair
off level, and Part Design's Revolve Cut gave an invalid solid; the step still draws it by clicks), and FreeCAD's filter
of a snap's constraints drops the snaps repeating a typed one instead of giving up with "Please report!" (seen once in
step 17's typed Rectangle).

### Batch 4's notes (2026-12-12)

The user's try, read with the journal: "this went well". Fixed before batch 5 (POLISH #74–#78):

- Step 19's threaded hole came out plain: the Hole panel opened with Size and Hole type hidden, and Hole type sat
  below the depth diagram. Both show at once now, Hole type right after Size.
- Library failed on the head's dome: the point at the dome's top is an edge with no curve, and Studio read every
  edge's curve. Such an edge is passed over.
- A mirrored threaded hole's copies were drawn plain (FreeCAD draws the thread only on the hole's own points):
  Mirror's and the patterns' copies are drawn threaded, and threads are drawn as a file opens.
- The head, named Head, showed as Head004: each Library screw has a feature called Head. With the user's pick ("My
  name wins", a core edit), the name typed is kept and the library part's feature takes the next number.
- From the checks: a Thread whose design closes right after a change no longer prints an error (#78).

## Batch 5: the crankshaft (steps 21–25)

Each step done in the app with these clicks and keys first (22 checks), on the user's engine from batch 4. The
crankshaft is built in place, its own part on the crankcase's bearing axis, and checked to turn a full circle inside
the crankcase without touching it: the closest spot is the shaft in the walls' 1/2 in holes, 0.014 in.

21. **The web's outline**: New Part, F2, Crankshaft. A sketch on its XZ plane: a Circle typed at 0, -5/16, 1 1/4
    across (the counterweight); a Circle clicked anywhere above it, 3/4 typed (the pin boss), put in place with Lock
    Position (a click on its center: two dimensions, where it is) and its dimensions double-clicked: 0 across, 3/4
    up. Two cheeks: a Line from the boss's side down toward the counterweight; Tangent (the line, the boss); Angle
    (the line, the up-and-down axis), 10; Extend (a click near its bottom end, a click on the counterweight). Trim:
    a click on the counterweight's top and on the boss's bottom, inside the outline. Fully constrained.
22. **The web and the journal**: Extrude, Symmetric, 1: the web block. A sketch on YZ, a Rectangle typed: corner
    -1 9/16, 0; 3 1/8 by 6 mm (a 6001 bearing's 12 mm bore, typed in millimeters). Revolve about the sketch's
    horizontal axis (the crankshaft's): a 12 mm journal through both bearings and the web.
23. **The gap and the crank pin**: a sketch on XY, a Rectangle typed (corner -1, -1/4; 2 by 1/2); Extrude, Output
    Cut, Symmetric, 2 1/2: two webs 1/4 in thick, room for the rod. A sketch on XZ, a Circle typed at 0, 3/4, 1/2
    across; Extrude, Symmetric, 1: the pin across the gap and through both webs.
24. **The flywheel's end**: Sketch with nothing picked, a click on the journal's front end (1/16 in proud of the
    crankcase); a Circle on its projected center, 3/8; Extrude 15/16: the seat. Thread on its round face: UNF,
    3/8-24, Full length off, 3/8 long: at the tip.
25. **The keyway, and a look inside**: a sketch on YZ, a Rectangle typed (corner -2 1/8, 1/8; 7/16 by 1/8);
    Extrude, Output Cut, Symmetric, 3/32: the keyway in the seat's top. Chamfer the tip 1/32 (Enter finishes it).
    Space on the Crankcase in the tree: the crankshaft in place.

Moved: Perpendicular, Parallel and Fix to batch 6 (the rod's and piston's sketches), Split and Join to batch 8 (the
flywheel's spokes): the crank's outline had no honest place for them.

Found while checking, and fixed before the user got it: the Enter that ends a name typed in the Model tree also
started the tool used last (#80; a first fix held back every key typed in a box, and with it the letters a sketch's
size boxes pass on, X among them: only Enter is held back now); a thread with a Length started at whichever end the
round face listed last, here the seat's end at the journal: it starts at the shaft's free end now, From the other end
at the shoulder's (#81).

### Batch 5's notes (2026-12-13)

The user's try, read with the journal: "other than that it worked well". Fixed before batch 6 (POLISH #82–#86):

- Step 21's Extend wasn't Inventor's: FreeCAD's took a second click for where the line ends, so the end had to be
  dragged onto the counterweight. One click near a line's or an arc's end now runs it on to the next curve it meets
  and keeps it there; the edge under the pointer shows how far it goes first (a core edit).
- The crank web's sketch was lost to its Cancel, clicked by mistake: FreeCAD's Cancel put the sketch back as it was
  when it opened, without asking. With the user's pick ("Ask first", a core edit), Cancel asks when something was
  drawn, Keep sketching the default.
- Step 22's Revolve opened on an error: FreeCAD starts on the sketch's up-and-down axis, across the journal's
  rectangle. It starts on an axis that works: the up-and-down one when it does, else a construction line in the
  sketch, else the sideways axis.
- From the journal, step 24: a sketch started on the crankcase's face by mistake and cancelled stayed picked, and the
  next Sketch opened FreeCAD's Attachment panel, whose Cancel ended in an access violation. Sketch with nothing
  picked that a sketch can go on asks for a face, as with nothing picked.
- Also in the journal: FreeCAD's "Recursive calling of recompute" when Output Cut was picked (steps 23 and 25),
  harmless and not reproduced since (#86, open).

## Batch 6: the connecting rod and the piston (steps 26–30)

Each step done in the app with these clicks and keys first (32 checks), on the user's engine from batch 5. Both
parts are built in place at the top of the stroke (the crank pin straight up, as batch 5 left it), and checked through a
full turn of the crank in the user's engine: nothing touches; the closest spots are the piston in the bore (0.005 in)
and the rod under the deck at 320° (0.025 in).

26. **The rod's ends**: Space on the Cylinder and the Head (hidden: the rod goes inside them). New Part, F2,
    Connecting Rod; a sketch on its XZ plane. The big end: a Circle typed at 0, 3/4, 1 across; its hole, a Circle
    clicked on its center, 1/2. Both picked, Copy, a click about 3 in straight up: the copies, held to the end of a
    dashed line from the big end's center (its length and angle dimensioned); the length double-clicked, 3. The copies
    picked, Scale: a click on their center, a click on the bigger one's edge, 0.5: the small end, 1/2 across, its hole
    1/4. Fully Constrain holds the small end's center to the line's end again.
27. **The beam**: a Line from the big end's circle up to the small end's (its ends on them, upright: it snaps); Mirror
    about the vertical axis; Horizontal Dimension 3/8 between the two bottom ends. Trim the big end's top and the small
    end's bottom between the lines (zoomed in), a click each side of Copy's dashed line (it cuts them too): one
    outline, two holes, fully constrained. Extrude, Symmetric, 3/8.
28. **The lightening pockets**: Sketch with nothing picked, a click on the beam's front face (its edges come
    projected). A construction Line through the two holes' centers; a Line inside the beam's right side (upright),
    Distance 1/16 from it; Mirror about the middle line; an Arc on each hole's center joining the two lines' ends,
    Radius 9/16 and 5/16. Extrude, Output Cut, 1/16; Mirror (Pattern) of the cut across the rod's XZ plane: the same
    pocket at the back.
29. **The piston**: New Part, F2, Piston; a sketch on its XZ plane: Line typed from 0, 3 1/8 (0.745 at 0°, 1 1/16 at
    90°), a Line up the axis (1 7/16 at 90°). Parabolic Arc: its focus clicked on the axis, its vertex on the axis's
    top, its start just below, its end on the side's top. Driving or Reference, Vertical Dimension from the side's top
    to the axis's top: the dome's height shown, 3/8. Revolve. Space on the crankcase, the crankshaft and the rod; the
    view orbited to look up at the piston; Shell on the bottom face, 1/8 typed, Finish.
30. **Ring grooves and the wrist pin's hole**: a sketch on XZ, a Rectangle typed (corner 11/16, 4 1/16; 1/8 by
    1/16); its four sides picked, Rectangular Pattern, Elements 2: a click on its corner, 1/8 at -90° typed. Make
    Vertical on the two top left corners, Vertical Dimension 1/8: fully constrained. Revolve Cut: two grooves. A
    sketch on XZ, a Circle typed at 0, 3 3/4, 1/4 across; Extrude, Output Cut, Symmetric, 1 1/2: the wrist pin's hole
    through both sides, in line with the rod's. Space on the Cylinder and the Head: back.

Moved: Rotate and Move (sketch) to batch 8 (the flywheel's spokes), Fix to batch 8 (holding a spline's ends),
Perpendicular and Parallel to batch 9 (the valve train's rocker and tappet guide): the rod's beam was to narrow
toward the small end, but a lean under 5° snaps upright (#89), so it is straight and needs neither.

Found while checking, and fixed before the user got it: Finish right after a size typed into a panel's box used the
old size (the Shell came out FreeCAD's 0.05 in; #87); Scale on circles just made by Copy failed with FreeCAD's
"Illegal storage access" (its Scale read past the end of the constraints when one held a scaled curve to one not
scaled; #88, a core edit); Trim between a line and its mirror left a redundant Coincident, and the sketch kept its old
shape (#91); Trim's pick was snapped onto a crossing and took away the wrong piece (#92); a constraint's icon over a curve
took Trim's click (#93); an Arc from a line's end to its mirror's end left a redundant Coincident too, so the Radius
didn't go in (#94; FreeCAD checks a tool's snaps at the shape as drawn, a pixel off the mirror's symmetry). #91–#94 are
core edits. Output Cut on an extrude from a face's sketch kept the extrude's way, out of the face, and cut nothing
(#95; batch 5's cuts were all Symmetric). Logged for later: FreeCAD's "Reference" box when a sketch's face click lands on another part (#90).

The user's try (2026-12-16): "Everything worked", no notes.

## Batch 7: putting it together (steps 31–35)

Each step done in the app with these clicks and keys first (24 checks), on the user's engine from batch 6. The
parts were built in place, so joints between parts already on one axis leave them there; a drag on the crankshaft then
moves the rod and the piston through the full 1 1/2 in stroke.

31. **The bearings**: Library, Ball bearing, 6001 (the journal's 12 mm bore); a click on the front seat's floor,
    Insert: into the seat, held there (Rigid). A click on the background (nothing picked), Insert: a second one
    beside the design; Close. Joint, Rigid: a click on the back seat's floor (seen from the back), a click on the
    bearing's flat face: into the seat. OK.
32. **The crankshaft turns**: Space on the Crankcase. Joint, Revolute: the front bearing's face, the crankshaft's
    journal behind it: nothing moves (built on the bearing's axis), it turns there. OK. Ground on the crankshaft holds
    it (the red lock); Ground again frees it. Building Block Point on it: its points listed.
33. **The rod on the crank pin**: Space on the Cylinder. Joint, Cylindrical: the crank web's round face around the
    pin, the rod's big end: nothing moves. OK.
34. **The piston and its wrist pin**: Joint, Slider, seen from below: the cylinder's underside, the piston skirt's
    bottom: nothing moves. OK. Library: Dowel pin, 1/4 in, Length 1.375, Insert: beside the design; Close. Space on
    the Cylinder; the pin dragged over (from the top), then up beside the piston's hole (from the front): it snaps in.
    Centered: through both sides of the skirt, its ends just inside the piston's round side. Keep. Space on the Piston
    and the Head; Joint, Revolute: the rod's small end, the pin: nothing moves. OK. All four shown again.
35. **The spark plug, and it moves**: Insert Part, Spark Plug.FCStd, Link: beside the design. A click on it, Snap
    Together: into the head's threaded hole, its seat on the boss, fastened. Keep. Space on the Crankcase and the
    Cylinder; the crankshaft dragged half round by its web (seen from the front): the piston 1 1/2 in down; on round:
    back at the top.

Found while checking, and fixed before the user got it (POLISH #96–#116):

- Joints between parts built in place: Revolute, Cylindrical and Slider between parts already lined up on one axis
  leave them where they are (#100; FreeCAD put the two picked spots together, and the crankshaft moved 5/16 in). A
  click near a round face's rim joined at the rim's one vertex (#110, a core edit), a click nearer a screw hole than
  the bore on the screw hole's axis (#112): both now join on the axis the parts are on.
- Building block points: two seats (two journals) on one axis were one point (#96); a chamfered end, a chamfered or
  countersunk hole, and a hole through a round wall (the piston's pin hole) had none (#97, #101, #103).
- The Library: a bearing put on its seat's floor went half into the metal, not into the seat (#98); with nothing
  picked a part went inside the design at the origin, not beside it (#107).
- Snap Together: a bearing's outside is pressed in, Rigid, not Revolute (#99); Centered for a pin through both sides
  of a hole (#102); a linked part couldn't snap or be picked for Ground and Building Block Point (#104, #108); the plug
  went into a filled hole, a looser hole, and up from the combustion chamber (#105, #111, #106); a pin centered or
  flipped went back at the next joint's first pick (#113: FreeCAD's joint panel undoes the assembly's last solve).
- The view: a hidden grounded part's red lock stayed in the view, over the parts in front (#109).
- The Joint panel: FreeCAD's "Over-constrained" in red over every one, on an engine with nothing wrong: each
  library screw holds its two parts, so the cylinder and the head are held four times over, every hold met. A
  hold one too many that's met is no conflict now; one that isn't is still "Over-constrained" (#116, a core edit).
- The drag: the crankshaft dragged round didn't turn: FreeCAD's solver weighs a dragged part's place, not its turn,
  and turned it back at each step; held where the pointer puts it now, the rod and the piston follow (#114, a core
  edit); let go, it was snapped into the back bearing and the crankcase's holes, two more joints that locked it: only
  a loose part snaps when let go (#115).

### Batch 7's notes (2026-12-19)

The user's try: "it worked". Read with the journal, three things it showed, fixed before batch 8 (POLISH #117–#119):

- Each Joint panel printed "Generation of simulation failed" in red and its preview showed nothing: the cylinder and
  the head held by four screws each, each screw held to both parts, left FreeCAD's solver unable to work out the
  motion. The preview takes parts held rigidly together as one, as a drag does (a core edit, the user's OK).
- The connecting rod, dragged, came off its joints, the head tipped 2.6° for a step, and FreeCAD said "Ignoring bad
  solve" twice: #114 held any dragged part right under the pointer, and a rod can't go wherever the pointer goes. Only a
  part put where it was dragged but not turned as it was (the crankshaft) is held now; the rod drags the crank and the
  piston along (a core edit, the user's OK).
- Snapping the spark plug, a Link to its own file, printed FreeCAD's "hasher mismatch" 1564 times: its building block
  points read each face with its name from the other file. They're found by the faces and their numbers now.
- The Joint panels' "2 Degrees of Freedom" at the end, not the mechanism's 1: the wrist pin turns in the piston and the
  rod turns on the pin, so the pin can spin on its own axis. A real freedom, nothing wrong.

## Batch 8: the flywheel, its key and nut; intake and exhaust (steps 36–40)

Each step done in the app with these clicks and keys first (44 checks), on the user's engine from batch 7 (its
crankshaft left turned by the drag). Everything is built in place, at top dead center, in inches.

36. **Put back, and the flywheel**: Assemble › Put Back: the crankshaft turned back, the piston at the top. New Part,
    F2, Flywheel. A sketch on its XY plane, its half outline typed (Line going on: the hub 1 across from the journal's
    end to the thread, a web 1/4 thick, a rim 3 1/2 across, the dish in front); Revolve, about the sketch's up-and-down
    axis (the crankshaft's). The keyway: a sketch on its YZ plane, a Rectangle typed (corner -2 1/8, 1/8; 7/16 by
    3/32), Extrude, Output Cut, Symmetric, 3/32.
37. **The spoke windows**: a click on the dish, New Sketch (its center on the crankshaft's axis). Two Circles on the
    center typed, 1 1/4 and 2 3/4 across. Spline: a click on the small circle, one between, one on the big circle, a
    right-click ends it; Fix, a click on it. Rotate: the Spline picked, Elements 2, a click on the center, one beside
    it, -40 typed: the window's other side. Trim: each circle outside the window; Fully Constrain. Extrude, Output Cut,
    1/4. The window picked in the Model tree, Pattern › Circular Pattern, a click in Count, 5: five spokes.
38. **The key and the nut**: New Part, F2, Key; a sketch on its YZ plane, a Rectangle typed (corner -2 1/8, 1/8; 7/16
    by 3/32), Extrude, Symmetric, 3/32. Space on Flywheel; Joint, Rigid: the key's top, the crankshaft's seat: it stays
    (they touch). Space on Flywheel; Joint, Rigid: the hub's front, the crankshaft's end: it stays. Library: Hex nut, a
    click on the crankshaft's end ("Goes on Crankshaft's thread"), Insert: 3/8-24, run down tight against the hub. The
    flywheel's rim dragged half round: the crankshaft turns, the piston goes 1 1/2 in down; Put Back.
39. **The intake**: New Part, F2, Carburetor; a sketch on its XZ plane: Line, X (construction), typed along its axis
    (from -3 1/4, 4 3/4: 1 at 0); its outline typed (from -3 1/4, 5 1/16: 3/16 at 90, 1 at 0, 3/16 at -90); Hyperbola:
    a click on the axis line a little off its middle dot, 3/16 at 90 typed, a click on each end of the outline: the
    throat. Revolve (about the axis line): a venturi, 3/8 at its throat. New Part, F2, Intake; its YZ plane, Plane,
    Offset -1 1/4; a sketch on it, an Ellipse typed (center 0, 4 3/4; 1/2 at 0; 5/16); the YZ plane again, Plane,
    Offset -2 1/4; a sketch on it, a Circle typed (center 0, 4 3/4; 3/4 across); both sketches picked, Loft. Space on
    the head and the carburetor; Shell: a click on each end, 1/16: a tube. Joint, Rigid: the runner and the head, the
    carburetor and the runner: they stay.
40. **The exhaust and a breather**: New Part, F2, Exhaust. 3D Spline: a click on the head by its right side, then a
    click in X and 1 1/4, Tab, 0, Tab, 4 3/4 typed; four more points the same way, out and down beside the cylinder
    (1 3/4, 0, 4 3/4; 2 1/2, -1/4, 4 1/2; 3, -3/4, 3 1/4; 3, -1 1/4, 1 1/2); OK. Its YZ plane, Plane, Offset 1 1/4; a
    sketch on it; Intersect, a click on the spline: a dot where it leaves the head. Circle, a click on the dot, 1/2;
    again, 3/8. The sketch and the spline picked, Sweep: the exhaust pipe. Joint, Rigid: the pipe's side, the head's
    side: it stays. The breather: a click on the crankcase's deck right of the cylinder, 3D Spline (it goes in the
    Crankcase), a click there and three more, each typed; OK. A click on it, Pipe, Hollow, OK: a 1/4 in tube, 1/32 wall.

Moved: Split, Join and Move (sketch) to batch 9; the flywheel's spokes needed only Rotate.

Found while checking, and fixed before the user got it (POLISH #120–#131):

- Joints between parts built touching: Rigid keeps them where they are, as Fusion's As-built Joint (#120); a lofted
  part joined by its curved side flipped a quarter turn (#129: FreeCAD frames a spot on such a face square to the
  design). Put Back, under Assemble, puts the parts dragged on their joints back where they were joined (#121).
- The Library puts a nut on a part's own Thread, its fine thread and size (#122).
- Trim stopped short of a Spline at its control points' little circles, and then held the Spline's end twice
  (#123, #124; core edits, the user's OK).
- Circular Pattern's panel restyled as Rectangular Pattern's, Count on its toolbar (#125); a click into a number box
  selects its number, so what is typed replaces it (#126: Count 2, a click, 5 typed made 25 windows; a spline point's
  X clicked, -30 typed, went to -787 mm).
- Revolve takes a sketch's construction line as its axis first (#127); Shell takes more faces straight away (#128).
- Intersect lifts a sketch's slice while it is on: the exhaust's spline, in front of the sketch, was hidden by it
  (#130). A Plane is hidden once its new sketch closes: the intake's far plane took the Shell's click (#131).

Logged for later: a Hyperbola centered on a line's middle dot, its ends on points symmetric about it, keeps 1 degree
of freedom (#132); the step clicks off the middle.

### Batch 8's notes (2026-12-20)

The user's try: "you have done a great job" (step 40 marked not tried, though the journal shows its exhaust and
breather built). Read with the journal, two things, fixed before batch 9 (POLISH #133, #134):

- "One thing in the circular pattern was in the wrong style": an icon in FreeCAD's old colors. The panel's flip
  button and Space by's icons (Rectangular Pattern's too) and the Preview heading under every feature's panel get
  Studio's line drawings.
- The breather's Wall, 1/32 typed, went through 1 in and 1/3 in on the way, and each keystroke put the pipe in error.
  The panel says what is wrong in its red line and leaves the pipe alone until the numbers make one.

## Batch 9: the valve train (steps 41–45)

Each step done in the app with these clicks and keys first (39 checks), on the user's engine from batch 8, at top
dead center, in inches; the gears are metric (module 1, from the library), and the millimeters are typed as such.

41. **The crank gear**: a click on the crankshaft's back end, New Sketch (its edge comes projected). Circle: a click
    on its center, 4 mm typed. Extrude 5/16: a stub. Library: Spur gear, module 1, a click in Teeth, 16; a click on
    the stub's end, Insert: the gear on the stub, keyed to the crankshaft (Rigid: it turns with it).
42. **The cam gear**: a click on the crankcase's back face, New Sketch; Circle, its center typed 0, Tab, 24 mm (right
    above the crankshaft by the two gears' pitch radii, 8 and 16 mm), 3/8 typed; Extrude 5/16: a boss. A click on the
    boss's end, New Sketch; Circle, a click on its center, 5 mm; Extrude 5/16: the axle. Library: Spur gear, Teeth
    32; a click on the axle's end, Insert: on the axle, turning on it (Revolute). A click on the crank gear,
    Ctrl+click on the cam gear, Assemble › Mesh Gears: the cam gear turns a little, its teeth into the crank gear's
    gaps, and they turn together, the cam gear half as fast the other way.
43. **The cams**: a click on the cam gear's back face, New Sketch. Circle, 0, Tab, 0 typed (the sketch's origin, on
    the gear's axis), 3/4. The circle picked, Modify › Move, one click 1/8 above: it springs back, its center held on
    the axes. In the Constraints list, a click on the Point on Object that holds it on the sideways axis; Constrain ›
    Turn Constraints On or Off: it stays in the list, greyed, holding nothing. Move again: it goes up. Its center
    picked, Constrain › Vertical Distance, 3/32: the intake cam's circle, 3/32 off the axis. Extrude 3/8. A click on
    the cam's back face, New Sketch: Line, X (construction), a click on the origin and one on the cam's projected
    center, Esc; again from the origin out to the side, Esc (zoomed in: the lines are 3/32 long); both picked,
    Perpendicular; both, Equal. Circle: a click on the
    second line's end, 3/4. Extrude 3/8: the exhaust cam, a quarter turn round from the intake's.
44. **The tappet guide**: the Cylinder picked in the Model tree, Work on This Part; a sketch on its YZ plane.
    Rectangle typed (corner 7/8, 1 3/4; 1 7/8 by 1 1/4). Modify › Split: a click on its right side 1/4 up; Dimension,
    a click on the lower piece, 1/4 (the split lands where the click does). The top
    line and the right side's upper piece picked, Delete. Line from the split point, 7/8 at 180, then a click on the
    top left corner: the slanted edge. A window: Line, three clicks round (1 1/16, 2; 1 9/16, 2; 1 1/16, 2 1/2) and back
    to the first; its slanted side and the outline's picked, Parallel. Fully Constrain. Extrude, Symmetric, 1/2. A
    click on the top of the guide's arm, New Sketch; Point typed 0, 2 1/16 and 0, 2 7/16 (over the cams' middles). The sketch
    picked, Hole: no thread, 1/8, Through all.
45. **Tappets and springs**: New Part, F2, Tappet; a sketch on its YZ plane, the half outline typed from 2 1/16, 2 1/4
    (1/8 at 0, 1/16 at 90, 1/16 at 180, 15/16 at 90, 1/16 at 180, a click on the start), a construction Line clicked
    up its inner side; Revolve (round the line): a tappet over the intake hole. A sketch on YZ: a construction Line
    typed up the axis (2 1/16, 2 5/16; 1/4 at 90), a Circle typed at 2 3/16, 2 5/16, 1/32 across; Helix, pitch 1/16,
    height 3/16: the spring, round the line. Joint, Slider: the stem, the intake guide hole. A click on the tappet,
    Ctrl+click on the intake cam's round face, Assemble › Follow Cam: its foot down on the cam. The Tappet picked,
    Construct › Clone: another of it beside the design (a link: it changes when the Tappet does), F2, Exhaust Tappet; Slider into the other hole; Follow Cam on the exhaust cam. The flywheel's rim dragged half
    round: the cam gear turns a quarter turn the other way, the tappets rise and fall. Put Back.

Moved: Join (sketch) to batch 10's pass over what's left; Involute Gear is the library's spur gear (FreeCAD's
Involute Gear, sized by module and teeth).

Found while checking, and fixed before the user got it (POLISH #135–#142, #147, #149–#152):

- Gears: a Library gear on a pin of a part that turns is keyed to it, Rigid; on one that stays put, Revolute (#136).
  Mesh Gears turns the free gear until its teeth sit in the other's gaps (#137), and turns the two opposite ways
  however each was put on (#135); Put Back keeps them meshed (#150: the cam gear went back through the crank
  gear's teeth, the piston 0.008 in off the top), and leaves a follower to its cam (#151: put where its slider
  was made, the exhaust tappet came down through its cam). A part the Library can't fit at the spot picked is said: Not
  joined (#141).
- A joint made after a part was turned no longer puts it back (#138: FreeCAD undid the last panel's preview first).
- Follow Cam takes a click anywhere on the follower, either pick first (#139), and a cam whose middle is off to the
  side of the follower's line (#149: the exhaust cam, a quarter turn round); the cam stays put while the follower
  comes to it (#152: it turned the crankshaft a degree).
- Helix winds round a construction line drawn in its sketch, as Revolve does (#140).
- Clone, in a design of parts, makes another of the picked part beside the design: a link that changes with it
  (#142). Picks, drags, the pointer's cue and joints on it are its own, not the original's (#147).

Logged for later: Sketch Move gives no hint (#143), a library gear's tooth tips 0.02 mm off its center catch a
click there (#144), a gear's face projects all 257 of its edges (#145), Split splits where clicked (#146), the
Library on a clone's face (#148).

### Batch 9's notes (2026-12-22)

The user's try: "I liked it all" (steps 42 and 44), the building "works well". Three notes, all taken up (POLISH
#153–#157):

- "On this computer the animation is shuddery" (steps 43 and 45): each step of the flywheel's drag took 1.5 to 3 s,
  14 s on the user's engine. The solve takes parts held rigidly together (the screws' loops of holds) as one body
  each step (#153, a core edit), and whether moving parts run into each other is tried on their meshes, in
  StudioGui, not by cutting solids (#154, #155).
- "Some imperial sized spur gears would be nice" (step 41): the Library's spur gear in 48, 32, 24 and 20 DP, bores in
  32nds (#156); the oil pump's gears in step 48.
- "Will the springs be springy? … maybe we should have some sort of sim mode that does all the calculation and then
  gives you an animation" (step 45): Play ([ADR 0041](adr/0041-play-worked-out-first.md), #157) and the Library's
  compression spring, squashing in Play; steps 46–47.

## Batch 10: springs, Play, the oil pump's gears in inches (steps 46–50)

Each step done in the app with these clicks and keys first (18 checks), on the user's engine from batch 9, at
top dead center, in inches.

46. **The springs**: the Tappet's Helix picked in the Model tree, Delete (the exhaust tappet, its clone, loses its
    too). Library: Compression spring, 1/4 in (Length 3/4 as it starts); a click on the intake tappet's foot (its top,
    under the guide's arm), Ctrl+click on the exhaust tappet's; Insert: a spring round each stem, from the foot up to
    the arm (squeezed into the room there, its free length kept in its name), held to its tappet (Rigid).
47. **Play**: the flywheel's rim clicked, Assemble › Play: Turns 2, Seconds a turn 2 (as it starts); Play: the motion
    worked out first (a note says how long), then played smoothly, the tappets rising and falling 3/16, their springs
    squashing. Pause; a click on the slider, Home: the start, End: the end. Loop off, Play: to the end, and it stops.
    Close: all back where it was.
48. **The oil pump's gears**: a click on the crankcase's flat left side (above its round bottom), New Sketch; Circle
    typed at 0, 5/8, 1/8; another at −1/2, 5/8 (1/2 along); Extrude 1/2: two axles. Library: Spur gear, 24 DP, a click in
    Teeth, 12; a click on the first axle's end, Ctrl+click on the second's; Insert: a gear on each against the
    crankcase, turning on it (Revolute). Both gears' outer faces picked, Assemble › Mesh Gears.
49. **Play the pump**: a click on the first pump gear, Assemble › Play; Seconds a turn 1 typed; Play: the two gears
    turn opposite ways, as fast as each other. Close: back where they were.
50. **Save and open again**: Ctrl+S; the design closed and opened again; the flywheel's rim clicked, Play: the tappets
    rise and fall, the springs squash, as before. Close.

Moved: Join (sketch) to batch 11 with the finishing tools.

Found while checking, and fixed before the user got it (POLISH #148, #159–#161, #163–#168):

- Deleting the Tappet's Helix left both tappets' sliders naming an edge that had gone; FreeCAD leaves such a joint
  out of the solve and the tappets swung 24 degrees round on their cams. After each recompute a joint whose spot was
  lost is named again by the face (or circle) of its part that is where it was (#159).
- A spring put where the view says (a hair off the face) stood off the foot, off its middle, joined to nothing and
  not squeezed: it is put on the face, round the middle of the round face it's on (#160). A drag doesn't count a
  spring as run into (#161). Squeezed, a spring's top seat failed and it wasn't drawn: the coils go half a
  wire into each seat and run inside its sides (#167).
- The Library took a face clicked on a clone as the original part's: the exhaust tappet's spring was held to the
  intake tappet (#148, for a part put there; a screw's hole in a clone still to check).
- A face picked with no point (as the checking first added the second foot to the picks) comes from FreeCAD with the
  point (0, 0, 0): the second spring and the second pump gear went to the design's origin. A picked point off the
  face is taken as none: the part goes at the face's middle (#163).
- Mesh Gears read a gear's module from its size's name, and "24 DP" has none: the pump's gears didn't mesh (#164).
- Play showed 21 frames a second, its 2 second turns taking 2.9: Qt's usual timer on Windows ticks in 15.6 ms steps.
  A precise timer, and the frame shown is the one the clock says (#165).
- Home on Play's slider went to Studio's keymap (Home view), not the slider: a slider, a list or a tree keeps the keys
  it moves by while it has the keyboard (#166, in StudioGui). The toolbar over Play's panel said "Finish keeps
  the changes": a panel whose only button is Close gets Close there (#168).

Logged for later: a drag draws a spring as built, not squashed as Play does (#162).

### Batch 10's notes (2026-12-23)

The user's try: the springs "amazing", Play "I love it, I was showing it off", the pump's Play "works well", saved
and opened again "this is amazing". One note, taken up (POLISH #169, #170):

- "Some things were slow but it worked well" (step 48). The journal said what was done but not how long it took; on
  a copy of the user's engine (565 objects, 41 joints) each change to a part took 1.5 s, the joint solve 0.65 s of
  it, the file 9 s to open. Every solve takes parts held rigidly together as one body where each hold is met (#169, a
  core edit: the engine's solve 0.70 s to 0.045 s, a change to the crankcase 1.55 s to 0.45 s); the journal writes how
  long the app didn't answer when it was a second or more (#170).

## Batch 11: finishing (steps 51–55)

Each step done in the app with these clicks and keys first, on the probe's engine from batch 10, in inches.

51. **The nameplate**: a click on the crankcase's back face, low; New Sketch (it opens sliced, the gears hidden);
    Display › Section View: they're back; again: hidden. Rectangle typed, corner −7/8, −1 3/8, 1 3/4 by 1/2. Chamfer,
    1/16 typed, a click on each corner. Text › Text Box, A&B typed, Finish: the name in the plate's middle; Fully
    Constrain. Close Sketch; the sketch picked, Inspect › Validate Sketch, Find (missing coincidences): none. Emboss
    1/32 on the back face: the plate stands out, the name cut through it.
52. **The fuel tank**: New Part, F2, Tank; a sketch on its YZ plane. A Rectangle typed (a first try); Modify › Delete
    All, Yes: empty. Line going on: the front 3/4 down, the bottom 2 along, the back 3/4 up; two Splines over the top,
    meeting in the middle; the point where they meet, Modify › Join: one curve; Constrain › Fix, a click on it; Fully
    Constrain (the two points the curves went through slide along it). Extrude, Symmetric, 2. A click on its right
    side, New Sketch; Text › Along a Line: Text in its box typed over, FUEL; two clicks; the line under it picked,
    Modify › Remove Axes Alignment; Constrain › Angle, 10. Close Sketch; Emboss 1/32 on the side.
53. **The sizes in a spreadsheet**: Insert › Spreadsheet (it opens in its own tab). Bore, Stroke, Rod typed down
    column A; 1.5 in, 1.5 in, 3 in down column B; each B cell picked and its name typed in the Alias box. Back to
    the engine's tab; the cylinder's bore sketch opened, a double-click on its radius, = (the formula box),
    Spreadsheet.Bore / 2, Enter, Enter; the piston's (Spreadsheet.Bore / 2 - 0.005 in), the crank pin's offset
    (Spreadsheet.Stroke / 2) and the rod's length (Spreadsheet.Rod) the same way. Bore 1 5/8 in the sheet: the
    cylinder and the piston grow; 1 1/2 again.
54. **Room for the crank**: New Part, F2, Swing; a sketch on its XZ plane; Circle at the middle, 2 1/4 typed;
    Extrude, Symmetric, 1 (the crank pin's top goes round 1 1/8 from the axis, the webs are 1 wide). The swing
    picked, Assemble › Construction Solid: see-through, left out of the weight and the files. View from the right,
    Section: the near half taken off, the swing inside the crankcase. Measure: the swing's round face, the
    crankcase's left wall: 7/16 of room; Close; Section again: off. Modify › Material: the crankcase System › Standard ›
    Metal › Aluminum › Aluminum-6061-T6, the crankshaft … › Steel › Steel-1C45 (a carbon steel, like 1045);
    Appearance, Aluminum. Inspect › Mass Properties, nothing picked: the engine's weight, the swing not in it.
55. **Show and share**: Assemble › Explode, OK: the parts spread along their joints. The piston picked, Assemble ›
    Save to Library: kept in My Parts. File › Export: the design as STEP, the piston as STL; the threads modeled in
    the files.

Found while checking, and fixed before the user got it (POLISH #171–#183):

- A sketch Chamfer typed 1/16 left each corner free: its setback is dimensioned now, as Fillet's rounds are (#171,
  a core edit). A new text went to the middle of the whole view, half under the Tasks panel: it goes to the middle
  of what shows (#172). Validate Sketch was always grey (FreeCAD validates a sketch picked, not one being edited):
  it's under the model's Inspect (#173). Fully Constrain stopped on any sketch holding a text (#174). Esc in a new
  sketch's Text panel deleted the sketch (#175).
- Join at the point where two splines meet was grey for the point the spline tool leaves there, and the joined
  curve left the second spline's through-point held by nothing (#176, core edits).
- Emboss of FreeCAD's own text, turned on a side face, failed without saying why: a flat face's letters are pushed
  straight out (#177).
- Text typed over in Text › Along a Line before the pointer was over the view lost its first letters to the view's
  size box ("Text" became "Tex") (#178, a core edit).
- A spreadsheet's cell typed into ran Studio's one-letter keys (S opened the search, E would extrude, Return
  repeated the last tool), also through the zoomable view the spreadsheet holds its cells in (#179).
- An STL of the piston modeled every thread of the engine and warned of two it couldn't: only the threads of what
  is written are modeled, and a thread whose chamfered edge broke the chamfer is cut from the finished part instead
  (#180).
- Save to Library on the saved engine's piston kept nothing and said nothing: the library's file is saved once
  before the part is copied in (#182).
- Material's list of materials started folded away under a single line: it opens the first time (#183).
- Measure showed an angle (0.00 deg) for a round face and a wall its axis runs along: a line and a plane get the
  angle only when the line crosses the plane (#181, a core edit, asked first).

### Batch 11's notes (2026-12-28)

The user tried steps 51–54; step 55 not on their engine. Step 54 "looks good".

- Step 51: Section View wasn't under Display, where the page said: it is now (#184). The text was hard to center: a new
  one starts in the middle of the closed shape there and grows about its middle, and Center in Shape (#185). Validate
  Sketch counted a text's letters as 75 mistakes: left out now (#186, core).
- Step 52: drawing in line with a point, as Fusion's: rest the pointer on it, move away level or plumb (#187, core).
  Join refused where a construction line ends too: it is left out now (#188, core).
- Step 53: "it worked but some errors popped up": three joints in error at the new bore, put right now as they are
  recomputed (#189). On this engine a 1 5/8 in barrel reaches the cylinder's screw holes.
- Step 55: exploded, "some of the parts are inside each other": 14 pairs, none now (#192). The spark plug goes up out
  of its hole, not sideways (#194).
