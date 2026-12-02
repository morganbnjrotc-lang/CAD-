# 0019 — One design, many parts

- **Status:** accepted (2026-11-28: PLAN 5.1, Fusion's way, as the user has picked for each tool so far;
  the user tried it the same day on a wheel and its holder: "it seems to be working fine", and after §7
  "its good")
- **Date:** 2026-11-28

## Context

Phase 5 drops the split between parts and assemblies (README; PLAN 5.1): in Fusion a design holds components,
and adding one is all it takes to assemble them. FreeCAD's Assembly workbench keeps them apart: an assembly is
its own container (`Assembly::AssemblyObject`, with a `Joints` group), its tools work only while it is in its
own edit mode, and its New Part wraps a new body in an `App::Part`, links it in (`App::Link`) and asks for
the document to be saved first.

Measured 2026-11-28 (headless): an assembly can hold Part Design bodies directly; FreeCAD loads the Assembly
module when one is made; its joints and grounding (`JointObject`) work without the GUI, and its solver
(`AssemblyObject.solve()`) places a second body by a fixed joint against a grounded first.

## Decision

1. **A part is a body** (Part Design's), as the user's designs already are. **New Part** makes one: in an
   empty design it is just the first body; once the design has a part, the next one makes the design an
   **assembly**, quietly: Studio adds FreeCAD's assembly (labelled "Assembly", with its Joints group), puts the
   design's parts into it (its top-level bodies, `App::Part`s and links), grounds the first and adds the new
   part, all as one undo step. Later parts go into the same assembly. The parts stay where they were.
2. **Bodies go in directly**, not wrapped in an `App::Part` and linked as FreeCAD's New Part does: fewer
   objects, and Part Design works in them as ever. Inserting from another file (a link, PLAN 5.2) is the
   case for links.
3. **The first part is grounded**: FreeCAD's solver needs one part held still for the others to move against,
   and the part one started with is the one to keep. **Ground** (Assemble menu) fixes or frees any part.
4. **New parts are named "Part 2", "Part 3"…** by their place among the design's parts, made the active body
   (new sketches go into it), at the origin as in Fusion.
5. **The top bar gets Fusion's Assemble group**, after Modify: New Part and Ground now, the rest of Phase 5's
   tools as they come. New Part replaces Part Design's New Body there and on the toolbar for nothing picked.
6. Nothing changes on opening a file: a design with several bodies and no assembly stays so until a part is
   added.
7. **The part one works in** (added 2026-11-28, after the user asked how to go back to the first part): new
   sketches and features go into the active part (FreeCAD's active body, highlighted in the model tree; a
   double-click on a part's name there makes it so, FreeCAD's way). **Work on This Part** (the toolbar for a
   part picked in the tree, a new "part" kind, and Assemble) does it with a button; and a modeling tool
   started on another part's geometry (a face of it picked, then New Sketch, Extrude, Emboss…) makes that part
   the active one first, as in Fusion. Studio's command service runs a hook just before every tool; view,
   measure and assembly tools leave the active part alone.

Amended 2026-12-01: the assembly is marked as FreeCAD's New Assembly marks one (`Type = "Assembly"`); left
unmarked, FreeCAD's joint code treated it as no assembly and moved the part picked second, even a grounded one
(ADR 0022, decision 5).

## Consequences

- Making a second part is one click, and the design is ready for joints (5.4) and dragging (5.5).
- FreeCAD's own assembly tools still need its edit mode (a double-click on the assembly); Studio's tools in
  the coming steps work without it.
- References between parts (a sketch on another part's face) are kept, as the parts stay in one document;
  joints moving such parts may fight those references, a case to watch in 5.4.
