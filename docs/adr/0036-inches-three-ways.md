# 0036 — Inches written three ways

- **Status:** accepted (the user asked for it and picked how thou shows, 2026-12-07); waiting for the user's try
- **Date:** 2026-12-07

## Context

The user, after the engine's batch 1 (2026-12-07): "I have an idea for the input of imperial. Imperial works in 3
inch types: regular decimal, thou, and fractional. The default should be decimal but when you START with a . it
should switch to thou. If you are typing in fractions you should be able to change the fractions by 64ths by
scrolling the mouse wheel."

FreeCAD's size boxes (`Gui::QuantitySpinBox`, in every panel, a sketch's typed sizes and its dimensions) read a
number with an optional unit and show the value in the unit schema's decimal ("2.50 in"). Its parser takes "3/8"
and "1+1/4" but not a mixed fraction ("1 1/4"), and the wheel steps the box's single step (1 in). The box parses and
formats privately; nothing outside it can change either.

## Decision

- A small hook in FreeCAD's box (a core edit the user approved, [CORE_PATCHES](../CORE_PATCHES.md)):
  `QuantitySpinBoxStyle`, set once for the app, asked for the text to read, the text to show and the value a wheel
  notch gives; each answer may be "FreeCAD's own". Without a style FreeCAD is unchanged.
- Studio's style (`src/Mod/Studio/Gui/InchInput.cpp`, installed at startup) applies only to boxes for lengths
  while lengths show in inches. What a box holds sets its style, and the box keeps it while it lives:
  - **decimal** (any other number, the default): FreeCAD's own reading, showing (2.50 in) and step;
  - **thou** (a number starting with a point, ".125", or written in thou): read as inches, shown "125 thou" (the
    user's pick over ".125 in"), the wheel a thou;
  - **fraction** ("1 1/4", "3/8", with or without a unit): read as the decimal it is, shown to the 64th reduced
    ("1 17/64 in"), the wheel a 64th. A value that isn't a 64th shows in decimal rather than rounded.
- The rules are C++ (the box asks on every key), tested through StudioGui's `inch_*` helpers and real boxes.

## Consequences

- One way of writing inches works in every box the same way, the sketch's typed sizes included.
- A sketch's dimension labels in the 3D view still show decimals (they aren't boxes).
- In millimeters nothing changes; "1 1/4" in a millimeter box reads as 1.25 mm.
