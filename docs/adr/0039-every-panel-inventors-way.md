# 0039 — Every tool's panel Inventor's way

- **Status:** accepted (the user's picks, 2026-12-10); in progress: Revolve done, the rest tool by tool
- **Date:** 2026-12-10

## Context

After trying Extrude's Inventor-style panel and toolbar ([ADR 0037](0037-extrude-inventors-way.md)) in the engine's
batch 2, the user: "I loved it over all. Let's make all of the toolbars more Inventor inspired." Asked which: every
tool like Extrude, batch 3's tools first (Revolve, Rectangular Pattern, Draft, Multi-Transform), then Hole, Fillet,
Chamfer, Shell, Mirror. Extrude's reorganizing was written for Extrude alone (its field names in the C++); doing
each tool that way would repeat it a dozen times and let them drift apart.

## Decision

- **A layout per tool**, data in Python (`studio.viewmodels.feature_layouts.Layout`): FreeCAD's rows that go on top
  under Studio's names, FreeCAD's labels and list items renamed, what Studio's rows stand for (kept hidden), what goes
  under More (closed), the main size the toolbar in the view mirrors, and whether the tool has Extrude's Direction
  (one way, flipped, symmetric, two ways) and Output (Join, Cut, Intersect) rows. Names are FreeCAD's widget names.
- **One C++ engine** (`src/Mod/Studio/Gui/ExtrudeTools.cpp`, `StudioGui.restyle_extrude(output, can_switch, icons,
  layout)`) applies a layout: FreeCAD's panel keeps doing the work, Studio's controls set its fields and follow them.
- **Revolve and Revolve Cut** use Extrude's rows as they are: their FreeCAD panel has the same sides list, Reversed,
  Type list and Operation, with an angle and an axis. Join, Cut and Intersect switch between Revolve and Revolve
  Cut (and its Common), carrying the angle, the sides and the axis. Studio's "an extrude pointing into the part
  becomes a cut" stays Extrude's.
- The other tools get layouts of their own as they come; the engine grows only what they need (rows without
  Direction or Output, a second mirrored size).

## Consequences

- A tool's panel is changed in one place, as data, and the tools stay alike.
- FreeCAD renaming a widget in a merge breaks that row silently: each layout has tests in the app that its rows show.
