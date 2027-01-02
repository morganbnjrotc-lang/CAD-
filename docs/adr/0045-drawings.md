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
- **A drawing in inches is ASME's, one in millimeters ISO's** (PLAN 7.5). The rules followed, from published summaries
  (the standards' own text is sold, and wasn't read):
  - numbers: no zero before the point, three decimals, as many as the title block's .XXX tolerance; read from the bottom
    of the sheet, in their lines; the first row 10.5 mm out (12 beside a view), the next 7 mm across or 10.5 mm beside
    it, where numbers are moved along their lines until none is on another (`drawing_layout.numbers`);
  - **a hole is read whole, mouth to bottom** (`drawing_sizes.Hole`), and said in one note (`hole_notes`): 2X ⌀.266 THRU,
    ⌴⌀.438 ↧.250. Its floors then get no sizes of their own. A hole no note has words for (stepped twice, bored from both
    sides) keeps a diameter for each width and a size for each floor;
  - a class of thread is said only if someone picked one: FreeCAD's first in the list (1B, 4G) is what every hole has;
  - center lines are **our own symbol over each view** (`center_lines`), drawn from the part. TechDraw's hang on the
    numbers of a view's lines: after one more hole, one was across another hole;
  - the title block has the general tolerances, drawing number, revision, sheet size and projection symbol. What the user
    changes of the tolerances and their name is on their next drawing too.
- **A sheet keeps its units**: its title block says inches or millimeters, so its numbers are in them whatever the app is
  switched to later (`%.3n` and `%.2m`, docs/CORE_PATCHES.md). FreeCAD's own numbers follow the app.
- **How numbers are written is the drawing's own choice** (PLAN 7.7, `drawing_numbers`): three decimals in inches, which
  every new drawing starts with; two, as many classes ask, under the title block's looser .XX tolerance; or the best fit,
  three and a second measure in brackets where there is one.
  - **Close to** is a thousandth of an inch at most, the nearer of a fraction to 64ths and a whole or half millimeter.
    Even so one size in five would get one by chance, and a shop might make it: past 14 mm, where drills no longer go by
    64ths and half millimeters, those have to be within a third of that (.807 is no 20.5 mm, .844 is 27/32). A round
    number of inches (1.300) gets no metric one: 33 mm is chance. A whole inch says it itself.
  - **Brackets cost nothing else.** They never leave a size out, nor make a drawing smaller that isn't larger than the
    part. The layout is worked out with three decimals alone first; where the brackets need more than that has, the sizes
    that say where things are go without (`Plain` on the page), then the widths, then the notes, and the panel says so. On
    the user's first try one more hole on a Letter sheet took the scale from 1:2 to 1:4 and a size off it.
  - Brackets are what ASME Y14.5 has for the other unit; the title block says they are for reference. A sheet in
    millimeters has only inches in them, and says that.
  - TechDraw writes a size's (`%.3n [%b]`), so that it follows the part, Studio a note's. Beside a view it is on a second
    line, where a wide number would be in the next row; rows are as far apart as their numbers need.
- **Sizes and notes go where drafting classes teach** (PLAN 7.6): widths between the front and the top, heights between
  the front and the right side, so the two views they belong to are read together; the top's depth on its left. All the
  sizes are placed first, then the notes: outside the views (`drawing_layout.float_note`), on a leader aimed at the
  circle's middle, 45 degrees if it can be, 30 to 60 if not, up rather than down. It may cross a line out to a size, at a
  cost; never a size's own line, another leader or words. `Ground` is what is on the sheet so far. A note that finds no
  way out past the others goes first, and they go round it (`float_notes`): one by one in a fixed order, a twelfth of
  random parts had a note on the part. Numbers in their rows do the same (`drawing_layout.place_numbers`), those up a view
  before those across it if that is the way all fit, off the numbers of the views placed before. Where a leader has no way out at all, the note goes to the clearest spot near its
  hole rather than being left out.
- **Each thing is sized in the view that shows it** (`drawing_ways`). `drawing_sizes` says what needs a size and in which
  views it could go; only the finished views know which lines are in sight, so the sheet is laid out as if all were, looked
  at, and laid out again where that was wrong. A size never goes to a dashed line, its line crosses no line out to
  another, and a place along an edge is given once. A round boss, a step of a shaft, a slot: across where it looks like a
  rectangle, its center located where it is round. Where no view shows a pocket's floor its depth is a note (↧), and a
  chamfer, a 45 degree slope no larger than half the part, is a note too (.125 X 45°), once for all of a kind. Those
  notes are TechDraw balloons without a bubble, tied to a face of the part like a hole's.
- **What is round is sized once**, across its rectangular view with a ⌀, and not across its circle again.
- **A hole's note is read from the part again each time it changes**: a stale depth would be made wrong. One object in the
  design (`HoleNotes`) links to a face of each hole, which FreeCAD follows through changes, and the sizes take their words
  from it by an expression. An assembly's holes have no such faces: their words are made again by Update Drawing.
- **A sheet that no longer says all of its part says so**, in red above its frame, on paper and PDF too, until it is laid
  out again. Of three holes with one note, one drilled wider had no size left, and nothing told anyone. Laying it out by
  itself would throw away numbers the user has moved. `HoleNotes` keeps which sizes the part needed and which holes share
  them, and compares. Not watched: assemblies and parts without FreeCAD's face names, as above.
- **The app never says a drawing complies.** The title block says what to read it by, which is the drafter's to keep or
  take out; tolerances and GD&T are theirs to decide.
- A right side that would be a plain rectangle is left out: it says nothing the other two views don't.

## Consequences

- Everything on the sheet is an ordinary TechDraw object: it can be moved, dimensioned and exported with its tools.
- A drawing doesn't lay itself out again when the part grows: Update Drawing does, so views the user moved stay. That is one click
  on the toolbar, which has a drawing's own tools while its sheet is the window in front, and in the Drawing panel.
- A hole added later is counted in its note at once, and gets its place when Update Drawing is clicked, which makes these
  sizes again. A hole's note typed over by hand goes back to the part's at the next change, as its words come from an
  expression: that is taken off in the size's properties first.
- In the app TechDraw finds hidden lines in the background, and dropped a change made meanwhile: views stayed as they
  were with wrong sizes, marked up to date. Fixed in TechDraw (docs/CORE_PATCHES.md, 2026-12-30).
