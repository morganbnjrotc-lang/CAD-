# 0020 — Insert a part from another file: link or copy

- **Status:** accepted (2026-11-28: PLAN 5.2, Fusion's way as the user has picked for each tool so far;
  the user tried it: a STEP file and a copy on 2026-11-29, "it works" once a copy no longer brought a
  part twice; their 148-part rifle as IGES on 2026-11-30, "it works")
- **Date:** 2026-11-28

## Context

PLAN 5.2: bring a part from another file into the design, asked whether it stays tied to that file (a
**link**) or becomes the design's own (a **copy**, FreeCAD's clone in the README's words). Fusion inserts a
design as a component that follows it, or breaks the link to make it local; FreeCAD has links to other files
(`App::Link`), an Assembly "Insert Link" that needs the file already open, and copying objects between
documents.

Measured 2026-11-28 (headless): a link to a body in another file follows it, in the session (10 mm → 20 mm)
and after the file was changed elsewhere and the design reopened (30 mm), keeping its own placement; opening
the design opens the linked file with it. FreeCAD refuses a link to another file from a design never saved
("Owner document not saved"): the link is kept relative to the design's file. `Document.copyObject(body,
True)` copies a body with its features, on its own (it stayed 10 mm). A STEP file imports as plain solids:
one at the top for one solid, a container (`App::Part`) holding them for several.

## Decision

1. **Insert Part** (Assemble, and Insert after Import): pick a design (`.FCStd`), a STEP file (`.step`,
   `.stp`) or an IGES file (`.iges`, `.igs`).
2. **A design asks: Link or Copy.**
   - **Link**: an `App::Link` per part of the file: its assembly, linked whole as one part (a sub-assembly),
     or else each of its parts. Its shape follows the file; its place in the design is its own. The design
     must have been saved (FreeCAD keeps the link relative to it), so Studio asks to save it first.
   - **Copy**: each of the file's parts copied in (a body with its features), the design's own from then on.
     They are copied together, in one `copyObject`: a part built on another (a sketch on another body's face,
     as in the user's sunflower) needs that part, so copying them one by one brought it in twice, the second
     loose outside the assembly (found in the user's first try, 2026-11-29).
3. **A STEP file comes in as a copy**, one part named after the file: a container holding its solids, as
   FreeCAD imports them. Modeling on an imported solid (making it a body) can come later.
   **An IGES file too** (added 2026-11-29 at the user's asking, for a 148-part rifle from Fusion), its solids
   straight inside the part. Measured with that file (126 MB): FreeCAD's reader keeps the solids' names (each
   a named subfigure, IGES having no assemblies) but puts every solid in a folder of its own, an `App::Part`
   with its origin, 1498 objects; the solids leave their folders, keeping where they were, for 168. A file of
   bare surfaces, as FreeCAD writes IGES by default and many apps do, comes in as nothing through that
   reader, so its faces are read and sewn: each closed shell a solid, and any surfaces left open come in as
   "Surfaces", so nothing is lost. A big file takes a while (the rifle about 50 s), the wait cursor showing.
4. **It joins the design as 5.1's New Part does**: the first part of an empty design, or, with a part there
   already, the design becomes an assembly (the first part grounded) and the inserted parts join it.
5. **Beside the design's parts**, a gap past them along X, so nothing overlaps until joints (5.4) and dragging
   (5.5) place it; several parts from one file keep their places to each other.
6. **One undo step**, "Insert Part". The design itself, a file with no parts, and a link from an unsaved
   design are refused with a message saying why.

## Consequences

- A part kept in its own file (a bought part, a shared bracket) is used in many designs and stays current: 5.3
  tells when its file changed and keeps the placement on updating.
- A linked file opens (hidden) with the design; moving or renaming it breaks the link (FreeCAD's), which 5.3's
  badge can point out.
- Opening a file hidden makes it FreeCAD's active document, and closing it leaves none: after a link the next
  tools worked on the linked file, after a copy on nothing (Ctrl+Z did nothing: the user's report, 2026-11-29;
  found 2026-11-30). Insert Part makes the design that was active the active one again.
