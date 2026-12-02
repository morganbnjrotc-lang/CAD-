# 0022 — Joints like Fusion's

- **Status:** accepted (2026-12-02: PLAN 5.4, Fusion's way as the user has picked for each tool so far; the
  screw between two parts the user's pick, which needs a small core patch; tried by the user over three
  rounds of fixes, then: "it appears to work")
- **Date:** 2026-11-30

## Context

PLAN 5.4: a joint between two parts at a spot on each (a face, an edge, a hole's center), its kind (rigid,
revolute, slider, cylindrical, ball, screw…), a short preview of the motion, limits; done when each kind moves
as it should, by the solver's results. Fusion's Joint picks a snap point on each component, brings them
together, offers its motion types in a row (Rigid, Revolute, Slider, Cylindrical, Pin-slot, Planar, Ball) and
animates the chosen motion.

FreeCAD's Assembly has most of it: a joint panel (`JointObject.TaskAssemblyCreateJoint`) where the pointer shows
the spot's frame as it moves over a face, edge or vertex and a pick takes it (the face's middle, a circle's
center, or the nearest corner, by where the click is); thirteen joint types; offsets; limits for revolute,
cylindrical and slider; and a solver (Ondsel). But its joint tools work only in its assembly mode (the assembly
"in edit"), a mode Studio has none of.

Measured 2026-11-30:

- In the app, the assembly put in edit by Studio is invisible to Studio's toolbar (it looks at the object in
  edit, and the assembly's view provider has no `Object`); FreeCAD's joint commands become active; a sketch
  started meanwhile takes the edit and gives it back when closed.
- Headless, a block grounded and a pin joined to it, the pin nudged in the joint's frame (turned, slid along,
  moved across, tilted) and the assembly solved: Fixed holds it; Revolute keeps the turn only; Slider the slide
  only; Cylindrical both; Ball any turn about the spot. FreeCAD's Screw held nothing: it is a coupling that
  needs a separate slider (a lead screw driving a carriage) and is dropped without one.
- The solver's screw constraint ties the slide to the turn by the pitch from where the parts are when a solve
  starts, so nudging and solving can't show it; driving the joint can. FreeCAD's simulation (a motion on a
  joint, `generateSimulation`, `updateForFrame`) worked out frame by frame: a revolute turned 90° without
  sliding, a slider slid 5 mm without turning, and (patched) a screw of 2 mm pitch turned 90° and slid 0.5 mm.
  Frame 0 puts the parts back.
- 2026-12-01, the user's try: a pin joined to a block went into it. FreeCAD lines the two spots' frames up the
  way they already point (`preSolve`: "matched or flipped", whichever is closer), and a flat face's frame
  points along its plane's axis, which is the face's outside or its inside depending on how the face was made
  (a cylinder's two ends: both +Z). So a pin joined by its top face sank into the block; by its bottom face, it
  stood on it. Turning the moving part round (FreeCAD's Reverse, `flipOnePart`) and solving keeps it turned,
  for every kind.
- 2026-12-01, the user's next try: a second joint moved the grounded part. A copy of their practice design,
  every kind for two joints and six pairs of picks (432 runs): 41 of 216 moved it, every one where the free
  part was picked before the grounded one, or before a part joined to it. Studio's assembly wasn't marked as
  FreeCAD's New Assembly marks one (`Type = "Assembly"`), and FreeCAD's joint code treats an unmarked one as
  no assembly: it moves the part picked second, doesn't swap the grounded part first, doesn't solve. Marked,
  5 were left, all with screws in a chain (Screw then Screw, Screw then Ball, Ball then Screw): FreeCAD's
  solver itself returned the grounded part turned (1 to 72 degrees), and `solve()` applied it; its drag
  step already refused such a result. One run hung, in the unmarked design; none once marked.
- Then the user grounded the pin as well as the base (grounded by itself as the first part: nothing showed it),
  joined the wheel to the pin, and tried to join the base to the pin: neither could move. Each try kept its
  joint (FreeCAD's panel keeps whatever OK is pressed on), five in all, among them a slider fighting a rigid
  joint between the same parts: the design couldn't be solved any more, even with the pin freed (freeing
  re-solves: Ground recomputes). With only the two joints meant, it solved.

## Decision

1. **Joint** (Assemble, after Insert Part) opens FreeCAD's joint panel; Studio puts the assembly in edit for it
   and takes it out once the panel has closed and FreeCAD has finished its undo step (leaving earlier ended the
   step: a cancelled joint stayed). No mode for the user.
2. **Fusion's kinds, in Fusion's order** (`studio.services.joints.KINDS`): Rigid (FreeCAD's Fixed), Revolute,
   Slider, Cylindrical, Ball, Screw, as a row of drawings at the top of the panel, with a sentence saying how
   the part moves. FreeCAD's list stays below with its other kinds (distance, angle, parallel, gears…), Fixed
   named Rigid. Fusion's Pin-slot and Planar have no FreeCAD joint; not offered. The joint is named by its kind.
3. **Screw between two parts** (the user's pick, 2026-11-30): a small core patch in
   `AssemblyObject.cpp`. A screw with no slider to drive holds its two parts itself: a cylindrical joint on
   its spots plus the screw constraint, counted as connecting them. FreeCAD's lead screw (a slider found) is
   unchanged. Studio brings a screw's parts together as FreeCAD does for its other kinds (`preSolve`). The
   pitch is the panel's Thread pitch.
4. **The spots against each other** (the user's ask, 2026-12-01; `joints.face_each_other`): once FreeCAD has
   brought the spots together, if they face out the same way the moving part is turned round, as Fusion puts
   them: side by side, not one inside the other. A spot's outside is a flat face's outward normal, or for a
   circle the flat face it lies on (a hole's or a pin's end); a corner, a straight edge or a round face has no
   one way out and is left as FreeCAD puts it. Done once, when the second spot is picked, so Reverse after it
   stays the user's choice.
5. **The grounded part never moves** (the user's report, 2026-12-01): Studio marks its assembly as FreeCAD's
   New Assembly does (`assembly.mark`: when New Part or Insert Part makes it, and when a joint is made in a
   design made before), and FreeCAD's `solve()` refuses a result that moved a grounded part (a core patch,
   the user's pick; `docs/CORE_PATCHES.md`). A refused solve leaves the parts where FreeCAD brought them.
6. **A joint that can't be met isn't kept by itself** (the user's pick, 2026-12-01; `joints.problem`): once
   both spots are picked the panel says why in plain words, in red: both parts grounded (neither can move:
   unground one), the two parts already joined by another joint (it would fight or repeat it), or, solved,
   it isn't met (`joints.is_met`: its spots together, on the axis for a slider, cylindrical or screw, their
   axes lined up but a ball's; FreeCAD's solve can return no error and leave a joint unmet). OK then asks
   *Remove it* (the default, and Esc) or *Keep it*. No motion is shown for such a joint.
7. **Grounded parts show a pin** on their tree icon, as Fusion shows them (the user's pick;
   `studio.shell.grounded`, a badge through `studio.shell.badges`, which shows an out-of-date badge first: one
   badge per icon). It follows Ground both ways, a new assembly, undo and redo, and designs opened, checking
   once a design is recomputed, opened, undone or redone, not on every change.
8. **The motion shown** (`joints.Drive`): FreeCAD's simulation on the joint, there and back over two seconds
   (a turn of 45° each way, a slide of a quarter of the part's size, a screw one turn), played once by itself
   when both spots are picked or the kind changes, and again with Show motion. Its objects (a simulation, its
   motions) are made for it and removed after; the part ends where it was. Rigid has nothing to show; Ball turns
   any way, so it shows by dragging (5.5).
9. **Limits** are FreeCAD's, in its panel (revolute, cylindrical, slider).
10. **Tests:** each kind's motion by the solver's results, headless (`StudioTests.test_joints`): nudged and solved
   for the kinds that hold positions, driven for the screw; the tool in the app (`StudioTests.gui.test_joints`).

## Consequences

- FreeCAD's joint panel, its spot picking and its limits come for free and follow upstream; Studio's row sits
  on top of it (FreeCAD's panel is made to be subclassed) and names Fixed Rigid in its list.
- The assembly is in edit only while the tool is open: dragging a part with the solver live (5.5) will need it
  in edit at other times too, or the same move done by Studio.
- With screws in a chain FreeCAD's solver can fail to find where the parts go (its result refused): the
  joint is kept, the parts stay where they were brought. Worth a look with dragging (5.5), which solves
  over and over.
- `CommandCreateSimulation` can't be imported without the GUI (its classes use Qt at import), so `Drive` makes
  the simulation's objects itself, with the properties FreeCAD's solver reads.
