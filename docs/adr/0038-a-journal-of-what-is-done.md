# 0038 — A journal of what is done

- **Status:** accepted (the user asked for it and picked its parts, 2026-12-09); waiting for the user's try
- **Date:** 2026-12-09

## Context

The user, 2026-12-09: "Is there any way that you can log what I do in the CAD software so if something goes wrong
you can better help fix it." Until now a problem was told from memory ("it wasn't showing what was to be
extruded"), and Claude rebuilt the steps in a probe to guess what happened. FreeCAD keeps no record: its report view
and notification area lose their warnings when the app closes; only a crash leaves a report (CrashReports). Its
macro recorder writes what is done as Python, but keeps it in memory until the recording ends (a crash loses it),
allows one recording at a time, and catching its lines as they come would need a FreeCAD core edit.

## Decision

- **A journal**, one plain text file per session in FreeCAD's user data folder (`Studio/Journal`, named by when the
  session started), written by Studio (`studio.services.journal`, `studio.shell.journal`). Each line is on disk as
  soon as written, so a crash loses nothing before it. It holds:
  - what the app is (build, units, screen size and scale), and whether the session before ended with the app
    closing (if not, where FreeCAD's crash reports are);
  - each undo step with what it made, deleted and changed: the user's values in the user's units, exact (the boxes
    round to two decimals); what FreeCAD works out for itself (a shape, a body's list, element-map versions, a new
    part's origin) is left out; a step cancelled; undo and redo;
  - panels (and sketches) opening and closing; files begun, opened, saved and closed;
  - features that fail and are fixed;
  - FreeCAD's warnings and errors, Python tracebacks included (a C++ console listener, `StudioGui.on_console`;
    a traceback's pieces are one entry, the same message again is counted).
  - how long the app didn't answer, when it was a second or more ("busy 1.6 s, from 15:13:37", after the lines
    of what ran; a timer every 0.1 s that came that late; added 2026-12-23, POLISH #170, when "some things were
    slow" couldn't be followed back).
- **Mark a problem** (F9, ☰ › Journal; the user's pick): a picture of the window as it was, the user's note, and a
  copy of the open design, named by the time, next to the journal. Esc marks nothing.
- **Kept 30 days** (the user's pick); older files are deleted at startup. ☰ › Journal › Keep a journal turns it off.
- **Nothing leaves the computer** (no telemetry: AGENTS.md). Claude reads the files on the user's computer when
  asked to help.
- No FreeCAD core edit: document observers, a view-provider observer and a console observer are FreeCAD's own
  extension points. Not recorded: mouse movement, clicks, selection, the view.

## Consequences

- A problem report can be followed in the journal: what was done, with which values, what FreeCAD said, and with
  F9 a picture and the design itself.
- The journal names features by their inner names (Pad001) with Studio's tool names for panels ("Extrude (Pad001)").
- Each undo step costs a little bookkeeping while it is open (the properties it touched); values are read once, when
  the step ends.
