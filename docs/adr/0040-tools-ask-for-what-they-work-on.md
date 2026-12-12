# 0040 — Tools ask for what they work on, and Enter repeats the last

- **Status:** proposed (from the user's notes on the engine's batch 3, 2026-12-11); waiting for the user's try
- **Date:** 2026-12-12

## Context

The user's notes on batch 3, read with the journal:

- "Selecting the brim ... should be easier": the cylinder's brim is a ring a third of an inch wide, and a click by its
  edge takes the edge. FreeCAD starts no sketch on an edge, and with nothing picked opens its Attachment panel, which
  a newcomer can't read (polish #42).
- "When I was trying to select the same sketch for a different revolve I couldn't select the sketch in the model space
  and had to select it in the tree": Part Design hides a sketch once a feature uses it.
- Picking the brim, or a fin, "as a feature" for a pattern: a face clicked in the view belongs to the part's last
  feature (its shape holds the whole part), so a pattern copied that one, whatever was clicked.
- "I like AutoCAD's thing of reopening the previously used tool by pressing Enter."

Inventor starts these tools and then asks: "Select a profile", "Select a plane", "Select features", picking only what
fits. FreeCAD's picking already looks past whatever a selection gate refuses (`SoFCUnifiedSelection`'s pick policy).

## Decision

- **Pick first** (`studio.shell.pick_first`, the command service's new `instead` hooks): Sketch, Extrude, Cut, Revolve,
  Revolve Cut, Rectangular and Circular Pattern, Mirror and Multi-Transform started with nothing picked put a
  selection gate on and say in the status bar what to pick (Esc cancels):
  - Sketch: flat faces and planes (the part's origin planes shown meanwhile); a click by a face's edge takes the face.
  - Extrude and the others with a profile: the part's sketches, shown meanwhile, inside the part too. With one sketch
    not used yet, FreeCAD takes it, as before.
  - Patterns: the part's features; a face clicked stands for the feature that made it.
  The pick starts the tool. Another tool, another design or Escape puts things back.
- **A face stands for its feature** (`studio.services.feature_pick`): for the patterns, a face or an edge picked becomes
  the feature that made it, followed back through FreeCAD's element history (its topological naming); a patterned
  copy's face gives the feature patterned.
- **Sketch on an edge** (`studio.services.sketch_faces`): the flat face beside it facing the viewer.
- **Enter repeats** (`studio.viewmodels.repeat`, `studio.shell.repeat`, `Studio_Repeat` on Return and the number pad's
  Enter): the last tool started from Studio's toolbar, top bar, keys or search, one while sketching and one while
  modeling, the way it drew. Enter stays the size box's, the panel's and a running tool's (a Sketcher function says
  when one is on, CORE_PATCHES.md); the status bar says what Enter would start.

## Consequences

- With nothing picked, these tools no longer make something at once: FreeCAD's whole-part pattern now needs Pattern
  the whole part under More, and its Attachment panel is gone from Sketch.
- The status bar's hint is where the asking shows; whether a newcomer sees it there is for the user's try.
