# ADR 0044: Sheet metal is built here, not taken from the SheetMetal add-on

Date: 2026-12-28. Status: accepted. PLAN 6.

## Context

Phase 6 starts with a license check: port FreeCAD's SheetMetal add-on or rebuild. The add-on is published as LGPL
2.1-or-later, as FreeCAD and this fork are, but not all of its files say so. `SheetMetalCmd.py` (its bends and flanges,
the largest part) and `SheetMetalFromSolid.py` carry the GNU **General** Public License's notice (version 2 or later);
the unfolders carry the Lesser one. Code under the GPL in our app would put the whole app under it. (Checked
2026-12-28, by reading the notices at the top of 8 of its files.)

## Decision

- **Rebuilt**, from the geometry up, as Studio services with their tests first. None of the add-on's code is used, nor
  was it read past the license notices.
- **A sheet is any thin plate.** There is no special first feature: Extrude a sketch as thin as the metal is, and
  Flange, Unfold and Flat Pattern work on it, on a file's shape too. The thickness is read from the shape.
- `studio.services.unfold`: `Sheet` walks one side of the sheet from a flat face over every edge it goes on smoothly
  across, and unrolls each bend about its neutral line (K factor 0.44 to begin with). `flat()` is the exact outline on
  the XY plane with the bend lines; `skin(part)` is the surface partway, as triangles, for the animation: every bend
  opens evenly and keeps its neutral length, so nothing stretches on the way.
- `studio.services.flange`: Flange folds a wall up from straight edges along the rim. Its length is what a rule reads
  on the folded part, from the outside. Where the wall stops short of the edge's end, a notch is cut beside the bend
  by itself (relief), as wide as the metal is thick and as deep as the bend.

## Why not

- *Ask the add-on's authors to clear the two files*: it may well be an oversight, but it is theirs to settle, and we
  don't contact FreeCAD projects from here.
- *Only its LGPL unfolder*: it leans on the rest of the add-on, and a walk of planes and cylinders is short.

## Consequences

- Only flat pieces joined by plain round bends lay flat. Cones, dimples and formed shapes are refused in words.
- A new flange takes its bend out of the sheet, so the part keeps the outside size it was drawn at; it can be added past
  the edge instead. Edges picked together that meet at a corner are cut to a miter on the plane halfway between them.
  Walls made one flange at a time don't close: neither knows of the other.
- Two walls can't meet at an inside corner (both need the same metal): refused in words.
- `studio.services.fold` (2026-12-29): Fold bends a sheet along sketched lines, each the middle of its bend, and takes
  the bend's length out of the sheet on both sides, so laid flat it is the sheet it was. The strip under a bend is
  wrapped with its holes and slanted sides. Which piece stays still is kept as a point far from the lines, so dragging
  a line doesn't swap the sides. The lines of one Fold share an angle and a way to fold; a line on a piece another Fold
  has moved is sketched on that piece. Fold and Flat Pattern both start at the metal's K, or 0.44;
  a sheet folded with one and laid flat
  with another comes out a little longer or shorter.
- `studio.services.metals` (2026-12-29): a list of metals. Picked once for a part, it sets the thickness of the sheet
  (the Extrude's length, where that is a plain number), the radius of its bends and the K factor of its folds and flat
  patterns. It is kept in plain properties on the Body, not as formulas: the features stay editable as they were, and a
  Body can't be linked to by its own features. A bend whose radius was typed (`OwnRadius`) keeps it. Steel, galvanized
  and stainless gauges are from the usual US charts (two published ones, Metal Supermarkets' and CNCCookbook's, agree);
  aluminum, copper and brass go by decimal thickness. The K factors are the common air-bending table's (0.40 soft,
  0.43 steel, 0.45 stainless); the radii are rules of thumb on which sources differ (5052 1 to 1.5 times the thickness,
  6061-T6 3 to 8). They are where to start, and a shop's own numbers can be remembered over them.
