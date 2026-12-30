# ADR 0045: Drawings are TechDraw's, laid out by Studio

Date: 2026-12-30. Status: accepted. PLAN 7.

## Context

FreeCAD's TechDraw has pages, linked views, dimensions and PDF export. What a newcomer meets is a blank page to fill:
pick a template, insert views, choose a scale, move them apart, then add each dimension by hand.

## Decision

- **One click makes the whole sheet.** `studio.services.drawing.make` puts a TechDraw page in the design with a
  projection group (front, top, right side) and a picture of the part, overall sizes, and a filled-in title block.
- **Layout is plain arithmetic** (`studio.services.drawing_layout`, no FreeCAD): the largest standard scale (ASME's in
  inches, ISO 5455's in millimeters) at which everything fits with room for the sizes. The group's own automatic
  distribution is off. Letter to D are third angle, A4 to A1 first angle.
- **Sheets of our own** (`Resources/sheets`, written by `tools/studio/generate_sheets.py`): a border and one strip of
  title block, so the area for views is a plain rectangle. FreeCAD's come filled with "1234 Main St".
- **Overall sizes are TechDraw's extent dimensions of a whole view**: they name no edge, so they follow the part
  however it changes.
- **Thorough sizes are read from the part, not from the drawing** (`studio.services.drawing_sizes`): its round and flat
  faces say what a shop needs (holes, places from one corner, steps, radii), each once, in the view that shows it best.
  The number of rows is known before the views are laid out, so they get the room. Only then is each tied to the corners
  and circles TechDraw drew. FreeCAD's own dimensions are used, so they follow the part.
- **A flat pattern gets a drawing of its own** (`studio.services.flat_drawing`), not a corner of the folded part's: it is
  what goes to the laser and the brake. Its bend lines are edges just inside the metal, so TechDraw draws them dashed as
  lines out of sight and sizes can be taken to their ends; cosmetic lines would have stayed behind when the part changed.
  What is said of each bend is a TechDraw symbol that writes itself again with the part.
- A right side that would be a plain rectangle is left out: it says nothing the other two views don't.

## Consequences

- Everything on the sheet is an ordinary TechDraw object: it can be moved, dimensioned and exported with its tools.
- A drawing doesn't lay itself out again when the part grows: Lay Out Again does, so views the user moved stay.
- What a thorough size says besides its number ("2×", "equally spaced", a thread's name) is words: a hole added later
  is counted, and gets its place, when Lay Out Again is pressed, which makes these sizes again.
- In the app TechDraw finds hidden lines in the background, and dropped a change made meanwhile: views stayed as they
  were with wrong sizes, marked up to date. Fixed in TechDraw (docs/CORE_PATCHES.md, 2026-12-30).
