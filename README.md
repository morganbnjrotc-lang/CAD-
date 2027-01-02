# CAD (working title)

A fast, fully local, lightweight CAD/CAM application built on top of [FreeCAD](https://github.com/FreeCAD/FreeCAD) — with a radically cleaner interface.

> **Status:** Phases 1 (foundation) and 2 (the clean, unified shell) are done: one environment with a
> toolbar that follows the selection, keyboard shortcuts by context, a command palette, a Home page
> with recent files and its own look (light and dark following Windows, line icons), checked against
> reviewed screenshots in CI, and a 1.41 s startup. Phase 3 (modeling UX: sketching and modeling like Fusion) is closed. Phase 4 (advanced sketching: text like Fusion's, Emboss, 3D sketch splines, a pipe along a path) is closed. Phase 5 (parts and assemblies in one environment, then the user's building blocks: parts that snap together where they connect) is built and tried by the user: 5.1–5.7 and 5.9's snap box accepted. Phase 5R (the user's play testing and a polish pass over everything built so far, before anything new) is under way: their notes from each try go on the polish log and are fixed in batches; the library's screws, washers and nuts and the clamp are accepted (2026-12-06); countersunk screws and screws and pins through several parts (the user's play test) too; next, the engine project (5R.7). Phase 6 (sheet metal) has started beside it: Flange, Fold, Flat Pattern and a list of metals are built and accepted. Phase 7 (drawings) is under way: one-click drawings with overall sizes. See [docs/PLAN.md](docs/PLAN.md).
> Nothing below is implemented yet unless marked ✅.

## Principles

1. **The UI gets out of your way.** Sparse by default, tools appear when relevant. No wall of toolbars.
2. **One environment.** No switching "workbenches" to go from modeling → assembly → drawings → CAM. Parts and assemblies live in the same document; CAM is a mode you toggle on a body.
3. **Fully local.** No accounts, no cloud, no telemetry. The only network call is an explicit "check for updates" (and optional, user-triggered part downloads).
4. **Fast and lightweight.** Instant startup, quick file loads, runs well on a laptop.
5. **Laptop friendly.** Works well on a laptop screen with a mouse. Trackpad navigation (pinch zoom, two-finger orbit) is deferred and may come back later as a backup.
6. **Sensible defaults, deep preferences.** Right-click any field → "Make default".

## Feature roadmap

**How we build it — phases, architecture and TDD workflow: [docs/PLAN.md](docs/PLAN.md).**

Inspiration: the feature set shown in [this FizCAD demo](https://www.youtube.com/watch?v=YKVOVaaIY48). Legend for the FreeCAD column: **Has** = exists in FreeCAD core, **Partial** = exists but clunky/limited or addon-only, **Missing** = needs to be built.

### Core modeling

| Feature | FreeCAD today | What we need to do |
|---|---|---|
| Sketching like Fusion: sizes typed while drawing, automatic constraints, one-click Fully Constrain, construction on and off with X | Partial — sizes typed while drawing and most automatic constraints exist; construction is a toggle on G, N with no sign that it's on; no one-click way to fully define a sketch | Fusion-like defaults and look; new Fully Constrain tool; a lit Construction switch on X (Phase 3) |
| Several ways to draw each shape (center or 3-point rectangle, 2-tangent circle, overall slot…), as in Fusion, Inventor and AutoCAD | Partial — most exist, hidden in each tool's panel or the M key; no 2-point or tangent circles, tangent arc, circumscribed or edge polygons, overall, center-point or three-point arc slots ([comparison](docs/SKETCH_TOOLS.md)) | A drop-down of ways under each sketch tool ✅; added to FreeCAD's sketch tools ✅: center-point line, 2-point and tangent circles, tangent arc, circumscribed and edge polygons, overall, center-point and three-point arc slots |
| Patterns (rectangular, circular, mirror) in sketches and in the model | Has — Part Design patterns and the sketcher's Move/Rotate copies, but spread over workbench toolbars; the sketch ones need a selection first and start as plain moves | One Pattern button in both ✅ |
| Snaps while sketching: ends, middles, centers, quadrants, intersections | Partial — ends, centers, along curves; middles only very near them | Intersections, quadrants, centers found from hovering the edge, easier middles ✅ |
| Sketch → extrude, single-key shortcuts (`E` extrude) | Partial — Sketcher + PartDesign Pad, but multi-step, workbench-bound; Pad and Pocket are separate tools | `E` extrudes the selected sketch with a typed or dragged length ✅; dragged into the part it cuts, dragged out it extrudes, like Fusion ✅; Finish and Cancel on the toolbar ✅; the sketch stays shown while extruding, a click adds or removes a region ✅ |
| Section view | Has — Std ClippingPlane / Part Section, through a dialog of X, Y and Z planes and offsets | One Section button with an arrow to drag the plane ✅; filled cut faces later |
| Sketch on curved surfaces (wraps around) | Missing — sketches are planar; wrap only via Curves addon | New: surface-mapped sketches |
| Rich text tool (box / area / centered area, system fonts) | Partial — Draft ShapeString (single line, font file path) | Word-processor-style text editor in sketches |
| Fonts embedded in the file | Missing — ShapeString references a font path | Embed font data in the document |
| Text on curved surfaces + extrude in/out | Missing | Falls out of surface sketches + text tool |
| 3D sketches / wire routing with draggable nodes, extend by adding points | Partial — Draft BSpline/Wire + Part Sweep; Cables addon | Native 3D spline sketch with node handles + auto sweep (wires, cables, tubing) |
| Threads: cosmetic or modeled, toggle anytime, "model all threads on export" | Partial — PartDesign Hole can model threads, per feature | Cosmetic by default (FreeCAD's) and modeled in every export ✅ |
| Thread allowance/clearance scrubber (3D printing fits) | Partial — Hole has custom thread clearance, for modeled threads only | Fit box on the toolbar for a picked threaded hole: scroll to loosen or tighten, works on cosmetic + modeled ✅; threads on a shaft (Thread on a round face, cosmetic or modeled, with the fit) ✅ |
| Auto hole chamfer | Partial — Hole countersink/countersink-ish options | One-click hole chamfer ✅ |
| Sheet metal: unfold animation, movable fold lines, auto seam relief cutouts | Partial — SheetMetal is an external addon | Flange (closed corners, relief notches by itself) and an unfold you can play, Fold along a sketched line that can be dragged, a list of metals ✅ (PLAN 6) |

### Assemblies

| Feature | FreeCAD today | What we need to do |
|---|---|---|
| Joints (revolute, spherical/ball, etc.), drag to move | Has — Assembly workbench (1.0+) | Merge into the single environment; direct drag manipulation |
| No part-vs-assembly distinction | Partial — Std Part / App::Link exist but the UX separates them | One document type; a body becomes an assembly when you add parts |
| Import as clone or link; "file out of sync — reimport?" keeping local adjustments | Partial — App::Link to external files | Explicit clone/link prompt + change detection with reimport |
| Exploded views + animation | Partial — Assembly exploded views; animation is addon-only | Built-in |
| **Building blocks:** parts that know how they connect (pin into hole, tongue into groove, screw into its hole) snap together, the right joint made for you | Missing — every joint is set by hand | New: building block points on parts, found from features or placed by hand; snapping |
| Interactions: gears by their teeth, cams and followers, a part pushing another (hammer and pin) | Partial — gear and belt joints; no cams or contact | Cams, followers and contact on top of the joints |
| Library of off-the-shelf parts and sub-assemblies (yours too), snapped to building block points, features or sketch points | Missing in core — Fasteners is an external addon | Built in, from the standards' tables, no download |
| Screws and pins that cut their own holes, heads flush unless told otherwise | Missing | New, like the Hole feature |
| Construction (reference-only) solids: never combined, left out of drawings and exports | Missing | New |

### CAM

| Feature | FreeCAD today | What we need to do |
|---|---|---|
| CAM toggled on a body (icon on body, no environment switch) | Missing — separate CAM workbench + Job setup | CAM as a mode/badge on a body |
| One-click "Add vise" (auto placement, jaw width/opening, parallel height) | Missing | New fixture system |
| Automatic stock generation (auto, explicit size, or from a solid body) | Has — Job stock (box/cylinder/from base) | Simplify, make "auto" the default |
| Probing cycles (all sides, pick feature/bore, collision-aware, draggable points; Tormach first) | Partial — basic Probe op exists | Real probing wizard with collision checks |
| Adaptive 2D/3D, bores, chamfers, scallop | Has — Adaptive, Helix, Deburr, Surface/Waterline | Mostly UX; evaluate scallop quality |
| Fast full-job simulation; "accuracy" view (unmachined stock highlighted); realistic aluminum view | Partial — new CAM simulator exists, slower and fewer views | Faster sim, accuracy + realistic material modes |
| Multi-setup with "flip part this way" animation; sim result overlaid on next setup | Missing | New |

### Drawings

| Feature | FreeCAD today | What we need to do |
|---|---|---|
| Live-linked 2D drawings | Has — TechDraw | Insert › Drawing: one button, one small panel ✅ (PLAN 7) |
| Auto views + auto scale-to-fit on "Create drawing" | Partial — projection groups, manual layout/scale | One-click drawing with auto layout ✅ |
| Auto dimensioning (None / Basic / Thorough) | Missing (only manual / limited) | A new drawing has its sizes on: none, overall, or everything to make it ✅ |
| Decimals, fractions and dual sizes on drawings | Partial — a format code per dimension | Three decimals, two, or best fit: .125 [1/8], .315 [8 mm] ✅ |
| Bring a drawing up to date after the part changes | Partial — views and sizes follow, new features get none | Update Drawing on the toolbar while a drawing is in front: one click measures it all again ✅ |
| ASME style for inch drawings | Partial — ASME text placement only | .250, whole hole notes with their symbols, center lines, tolerances in the title block ✅ ([ADR 0045](docs/adr/0045-drawings.md)) |
| Flat pattern view for sheet metal | Partial — via SheetMetal addon + TechDraw | Built-in, with a DXF for the shop ✅ |

### Visualization

| Feature | FreeCAD today | What we need to do |
|---|---|---|
| Display modes: "pretty" w/ shadows, gray box, realistic, hidden line | Partial — draw styles; no shadows in this FreeCAD | Display menu: shaded with edges, shaded, hidden line, wireframe ✅; Pretty (shadows on a floor), Gray Box, Realistic ✅ ([ADR 0012](docs/adr/0012-display-looks.md)) |
| Perspective / orthographic toggle | Has | On the Display menu ✅ |
| Animation studio (play, auto-explode) | Missing (addon) | New |
| Ray-traced render engine with studio environments | Partial — Render addon (external renderers) | Built-in path tracer |

### Navigation, files, and app

| Feature | FreeCAD today | What we need to do |
|---|---|---|
| Instant startup, fast loads | Partial — notably slow startup (Python workbench init) | Lazy-load modules, profile startup |
| Trackpad: pinch zoom, two-finger orbit; `F` focus selection, `Shift+F` fit all | Partial — Touchpad/Gesture nav styles; fit-selection is `V,S` | New default nav style + Blender-like hotkeys |
| Recent files browser (remove/hide entries) ✅ | Partial — Start page recents | Cleaner browser with management |
| Import STEP/IGES/STL/etc. as solids | Has | — |
| Import feature history from other CAD | Missing | Long-term |
| Fully offline, no telemetry | Has | Keep it that way |
| Parts library download (McMaster-style) with auto material detection | Missing (Parts Library addon is offline files) | Optional, user-triggered; legal review needed for third-party catalogs |
| Right-click any field → "Make default" | Missing — size boxes keep a list of recent values ("Save Value"), but new features always start at FreeCAD's fixed sizes | Make Default and Forget Default on the size boxes of Part Design's tools ✅ |
| Every tool easy to reach without a crowded screen | Has every tool, on a wall of toolbars and menus per workbench | A toolbar that follows the selection ✅; Fusion's groups (Create, Modify, Construct, Inspect, Insert) as menus on the top bar holding every tool ✅; pin a tool to the toolbar for a kind of selection ✅ |

### Our additions

_Add features here that go beyond the demo._

## Building

This currently builds exactly like upstream FreeCAD — see FreeCAD's build docs in [`README.FreeCAD.md`](README.FreeCAD.md) and the [developer guide](https://freecad.github.io/DevelopersHandbook/).

## License

This project is a fork of FreeCAD and is licensed under the **GNU LGPL v2.1 or later** — see [`LICENSE`](LICENSE). FreeCAD is © its contributors. Upstream is tracked as the `upstream` git remote so we can pull in fixes.
