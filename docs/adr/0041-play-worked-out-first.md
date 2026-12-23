# ADR 0041: Play works the motion out first; springs squash in the drawing only

Date: 2026-12-22. Status: accepted. PLAN 5R.7 (engine batch 10), POLISH #157.

## Context

The user's try of engine batch 9: dragging the flywheel round stuttered ("even on a good computer there will be
stutters, maybe we should have some sort of sim mode that does all the calculation and then gives you an animation"),
and "will the springs be springy?". A drag solves the whole design at each step, then checks contact; however quick
that gets (#153–#155), a busy design on a slow computer still stutters. A spring was a Helix inside the tappet: a
solid that went up and down with it.

## Decision

- **Play** (Assemble): the picked part (or the part it is held rigidly to: the flywheel's crankshaft) is turned on its
  joint by FreeCAD's own simulation (`generateSimulation`, as the joint preview's motion already is,
  `studio.services.joints.Drive`): every frame is worked out before anything is shown (1.3–1.9 s for two turns of the
  engine, 122 frames), then each frame only puts the parts where they are (3–5 ms). Turns, Seconds a turn, Play/Pause,
  a slider to any moment, Loop. Close puts every part back; the run is one transaction, aborted, so it leaves no step
  to undo and no objects.
- **Springs** come from the Library (Compression spring: its size the outside diameter, its length its free length). Put
  on a face, a spring stands out of it round the middle of the round face it was put on, squeezed into the room up to
  the part across from it (the guide's arm), held to the part it sits on (Rigid). Play finds the part across from its
  top and, each frame, draws the spring as long as the room (no longer than its free length, no shorter than coil on
  coil): a scale along its axis in its drawing (a Coin transform after its placement), not a change to its solid. A drag
  doesn't stop at a spring (it squashes).
- No contact check while playing: the motion is the joints'.

## Why not

- *Frames from repeated solves* (as a drag): correct in more cases but 50 ms a frame on the engine (6 s for two
  turns). FreeCAD's simulation was right once the tappets' joints were whole (a tilting tappet was a joint FreeCAD had
  left out of the solve, its spot lost when the Helix was deleted: POLISH #159, mended by Studio).
- *A spring rebuilt each frame* at its length: a Helix recompute per frame is far too slow, and the design would change
  while playing.
- *Physics (forces, a spring's stiffness)*: the engine is a mechanism, its motion set by its joints; a spring here only
  shows how it is squeezed.

## Consequences

- A spring's solid stays as built: measuring or exporting it gives its built length, and a drag shows it unsquashed.
- Play needs a part on a turning joint (Revolute or Cylindrical); a slider can't drive yet.
