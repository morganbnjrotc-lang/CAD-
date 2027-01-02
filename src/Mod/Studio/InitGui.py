# SPDX-License-Identifier: LGPL-2.1-or-later
"""Studio module, GUI initialization."""

import os

import FreeCAD
import FreeCADGui


class StudioWorkbench(FreeCADGui.Workbench):
    """The single environment the app runs in. Starts empty; Phase 2 fills in the shell."""

    MenuText = "Studio"
    ToolTip = "Unified modeling environment"
    Icon = os.path.join(
        FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "Studio.svg"
    )

    def Initialize(self):
        # Layout A (docs/adr/0009): Studio's own top bar and toolbar replace FreeCAD's toolbars,
        # and one ☰ menu shows FreeCAD's File, Edit, View and Help menus.
        for name in self.listToolbars():
            self.removeToolbar(name)
        for name in self.listMenus():
            if name not in ("&File", "&Edit", "&View", "&Help"):
                self.removeMenu(name)

    def Activated(self):
        from studio.shell import (after_undo, appearance, assembly, construction, display, emboss, environment,
                                  export_threads, extrude_direction, extrude_regions, feature_panels, field_defaults,
                                  flange, flat_pattern, fold, grounded, home, hover, interactions, joints, linked_files, new_features, part_drag,
                                  pick_first, pipe, repeat, shaft_threads, shortcuts, sketching, snap, spline3d,
                                  tasks_panel, thread_fit, tool_groups, units, warmup, window)
        from studio.shell import journal
        from studio.services import materials

        # One environment (docs/adr/0009): editing a sketch no longer switches workbench.
        environment.install_once()
        # Keyboard shortcuts by context (docs/adr/0008); the keymap is read on the first key press.
        shortcuts.install_once()
        # Top bar, toolbar that follows the selection, status-bar hint (docs/adr/0009).
        window.install_once()
        # A journal of what is done, kept on this computer, for finding what went wrong; F9 marks a problem.
        journal.install_once()
        # Every tool in Fusion's groups on the top bar (Create, Modify…); right-click one to pin it (PLAN 3.17).
        tool_groups.install_once()
        # Enter starts the tool used last again, as in AutoCAD (engine batch 3).
        repeat.install_once()
        # A tool started with nothing picked asks for it in the view: a face to sketch on, a sketch to extrude (5R).
        pick_first.install_once()
        # Studio's look: Fusion, its light or dark palette, 3D colors; follows Windows (docs/adr/0010).
        appearance.install_once()
        # The top bar's Display menu: how the 3D view draws the model, perspective or not (PLAN 3.8).
        display.install_once()
        # Inches or millimeters, everywhere; follows Windows' region unless the user picks (PLAN 3.1).
        units.install_once()
        # Features made now get Studio's names (Extrude…); a new hole starts in the units' threads (PLAN 3.18).
        new_features.install_once()
        # Sketching like Fusion: typing into a size box replaces it, unit included (PLAN 3.2).
        sketching.install_once()
        # Modify › Material and Appearance show their list of materials from the start (engine batch 11).
        materials.open_list()
        # Fillet and Chamfer open ready to pick more edges (PLAN 3.11).
        feature_panels.install_once()
        # Extrude dragged into the part cuts; a cut dragged out of it extrudes (PLAN 3.5).
        extrude_direction.install_once()
        # The sketch stays shown while Extrude is open; a click on a region adds it or takes it out (PLAN 3.16).
        extrude_regions.install_once()
        # Right-click a tool's size box → Make Default (PLAN 3.6).
        field_defaults.install_once()
        # Exported files get the threads modeled; the model keeps them cosmetic (PLAN 3.9).
        export_threads.install_once()
        # Threads on a shaft's round face, cosmetic ones drawn with FreeCAD's thread texture (PLAN 3.20).
        shaft_threads.install_once()
        # Emboss on a round face: its features get their icon and panel back when a file opens (PLAN 4.3).
        emboss.install_once()
        # 3D splines and pipes: theirs too (PLAN 4.5, 4.6).
        spline3d.install_once()
        pipe.install_once()
        # Flanges, folds and flat patterns: theirs too (PLAN 6).
        flange.install_once()
        fold.install_once()
        flat_pattern.install_once()
        # A modeling tool started on another part's geometry works in that part (PLAN 5.1).
        assembly.install_once()
        # Back in the app, linked parts whose file was saved elsewhere get a badge and the Update bar (PLAN 5.3).
        linked_files.install_once()
        # Every joint drawn as FreeCAD's own: Studio's had no view, and FreeCAD's joint said so in red (polish #35).
        joints.install_once()
        # Grounded parts get a pin on their tree icon, as Fusion shows them (PLAN 5.4).
        grounded.install_once()
        # A part grabbed in the view is dragged as its joints allow, the solver live, no assembly mode (PLAN 5.5).
        part_drag.install_once()
        # Over a part, the view says what a drag does: lit, an open hand, "Drag to turn" (PLAN 5R).
        hover.install_once()
        # Construction solids: never combined, left out of exports and mass (PLAN 5.7).
        construction.install_once()
        # A part let go near a fitting building block point snaps there (PLAN 5.9).
        snap.install_once()
        # A dragged part stops where it touches another (PLAN 5.10).
        interactions.install_once()
        # Ctrl+Z and redo leave the design up to date, not marked to recompute (docs/adr/0031).
        after_undo.install_once()
        # A threaded hole picked: the toolbar's Fit box loosens or tightens it (PLAN 3.9).
        thread_fit.install_once()
        # The Tasks panel medium-sized at the right of the 3D view, following the window (PLAN 3.10).
        tasks_panel.install_once()
        # The Home page replaces FreeCAD's Start page while no document is open (PLAN 2.8).
        home.install_once()
        # Load the cheap workbenches in the background once startup is done (docs/adr/0007).
        warmup.start_once()

    def Deactivated(self):
        from studio.shell import environment, window

        if window.current() is not None:
            window.current().hide()
        # Something switched to another workbench (a macro, FreeCAD's Start page): come back.
        environment.schedule_return()

    def GetClassName(self):
        return "Gui::PythonWorkbench"


class _CommandPalette:
    """Search every tool by name and run it (PLAN 2.5). Bound to S and Ctrl+K (docs/adr/0008).

    FreeCAD runs InitGui.py with separate globals and locals, so methods here can't see this file's
    other top-level names (StudioWorkbench, os, FreeCAD): they import what they need.
    """

    def GetResources(self):
        import os

        import FreeCAD

        return {
            "MenuText": "Command Palette",
            "ToolTip": "Search every tool by name and run it",
            "Pixmap": os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "Studio.svg"),
        }

    def IsActive(self):
        return True

    def Activated(self):
        from studio.shell import palette

        palette.open_palette()


FreeCADGui.addCommand("Studio_CommandPalette", _CommandPalette())


class _FullyConstrain:
    """Adds what the sketch being edited is missing so it is fully defined, without moving anything
    (PLAN 3.4, like Fusion's AutoConstrain). One undo step."""

    def GetResources(self):
        import os

        import FreeCAD

        return {
            "MenuText": "Fully Constrain",
            "ToolTip": "Adds the dimensions and constraints the sketch is missing, without moving anything",
            "Pixmap": os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line",
                                   "fully-constrain.svg"),
        }

    def IsActive(self):
        from studio.shell import sketching

        return sketching.sketch_in_edit() is not None

    def Activated(self):
        from studio.shell import sketching

        sketching.fully_constrain()


FreeCADGui.addCommand("Studio_FullyConstrain", _FullyConstrain())


class _MarkProblem:
    """Marks a problem in the journal: a note, a picture of the window and a copy of the design, next to the
    journal (F9; studio.shell.journal)."""

    def GetResources(self):
        return {
            "MenuText": "Mark a Problem",
            "ToolTip": "Puts your note, a picture of the window and a copy of the design in the journal, for finding "
                       "what went wrong",
        }

    def IsActive(self):
        return True

    def Activated(self):
        from studio.shell import journal

        journal.mark_problem()


FreeCADGui.addCommand("Studio_MarkProblem", _MarkProblem())


class _Repeat:
    """Starts the tool used last again, as AutoCAD's Enter does (studio.shell.repeat; the user, engine batch 3)."""

    def GetResources(self):
        return {
            "MenuText": "Repeat Last Tool",
            "ToolTip": "Starts the tool you used last again: in a sketch the last sketch tool, else the last modeling "
                       "tool",
        }

    def IsActive(self):
        from studio.shell import repeat

        return repeat.what() is not None

    def Activated(self):
        from studio.shell import repeat

        repeat.repeat()


FreeCADGui.addCommand("Studio_Repeat", _Repeat())


class _PanelButton:
    """The open task panel's OK or Cancel, on Studio's toolbar while the panel is open (PLAN 3.5).
    Presses the panel's own button, so the panel does what it does when the user clicks it."""

    def __init__(self, accept):
        self.accept = accept

    def GetResources(self):
        import os

        import FreeCAD

        name, icon, tip = (("Finish", "finish", "Closes the panel and keeps the changes") if self.accept
                           else ("Cancel", "cancel", "Closes the panel and takes the changes back"))
        return {"MenuText": name, "ToolTip": tip,
                "Pixmap": os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line",
                                       f"{icon}.svg")}

    def IsActive(self):
        import FreeCADGui

        return bool(FreeCADGui.Control.activeDialog())

    def Activated(self):
        import FreeCADGui

        dialog = FreeCADGui.Control.activeTaskDialog()
        if dialog is None:
            return
        if self.accept:
            import StudioGui

            # A size typed and not yet taken (FreeCAD's boxes take it as they lose the keyboard, which a
            # click on the panel's OK does and Finish doesn't: Shell's 1/8 was left at 0.05, engine batch 6)
            StudioGui.commit_typing()
            dialog.accept()
        else:
            dialog.reject()


class _Section:
    """Cuts the 3D view with a plane to see inside the model, an arrow to drag it (PLAN 3.7)."""

    def GetResources(self):
        import os

        import FreeCAD

        return {
            "MenuText": "Section",
            "ToolTip": "Cuts the view of the model to see inside: on the face picked, or through the middle. "
                       "Drag the arrow to move the cut; click again to end it",
            "Pixmap": os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line",
                                   "section.svg"),
        }

    def IsActive(self):
        import FreeCADGui

        document = FreeCADGui.ActiveDocument
        if document is None or not hasattr(document.ActiveView, "getViewDirection"):
            return False
        editing = document.getInEdit()
        return getattr(getattr(editing, "Object", None), "TypeId", "") != "Sketcher::SketchObject"

    def Activated(self):
        from studio.shell import section

        section.toggle()


FreeCADGui.addCommand("Studio_Section", _Section())


class _HoleChamfer:
    """Chamfers the openings of the hole picked in the model tree, in one click (PLAN 3.9)."""

    def GetResources(self):
        import os

        import FreeCAD

        return {
            "MenuText": "Chamfer Hole",
            "ToolTip": "Bevels the openings of the selected hole, sized for the hole; adjust it in the panel",
            "Pixmap": os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line",
                                   "hole-chamfer.svg"),
        }

    def IsActive(self):
        from studio.shell import holes

        return holes.selected_hole() is not None

    def Activated(self):
        from studio.shell import holes

        holes.chamfer_selected()


FreeCADGui.addCommand("Studio_HoleChamfer", _HoleChamfer())


class _Thread:
    """Threads the picked round face, like Fusion's Thread (PLAN 3.20, docs/adr/0014)."""

    def GetResources(self):
        import os

        import FreeCAD

        return {
            "MenuText": "Thread",
            "ToolTip": "Threads the picked round face (a shaft, a stud), sized from it: cosmetic, or modeled",
            "Pixmap": os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line",
                                   "thread.svg"),
        }

    def IsActive(self):
        from studio.shell import shaft_threads

        return shaft_threads.selected_round_face() is not None

    def Activated(self):
        from studio.shell import shaft_threads

        shaft_threads.start()


FreeCADGui.addCommand("Studio_Thread", _Thread())


class _Text:
    """Text in a sketch, like Fusion's (PLAN 4.1, docs/adr/0015): a new text, or the picked one edited."""

    def GetResources(self):
        import os

        import FreeCAD

        return {
            "MenuText": "Text",
            "ToolTip": "Text in the sketch, in any installed font: type it, size it, align it, drag it into place. "
                       "With a text picked, changes it",
            "Pixmap": os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line",
                                   "text-box.svg"),
        }

    def IsActive(self):
        from studio.shell import sketching

        return sketching.sketch_in_edit() is not None

    def Activated(self):
        from studio.shell import sketch_text

        sketch_text.start()


FreeCADGui.addCommand("Studio_Text", _Text())


class _Emboss:
    """A sketch wrapped around a round face or projected onto any other, raised or cut, like Fusion's Emboss
    (PLAN 4.3, 4.4, docs/adr/0016)."""

    def GetResources(self):
        import os

        import FreeCAD

        return {
            "MenuText": "Emboss",
            "ToolTip": "Wraps the picked sketch (text, shapes) around a round face, or projects it onto any other, "
                       "and raises it from the face or cuts it in. Pick the sketch, then the face",
            "Pixmap": os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line",
                                   "emboss.svg"),
        }

    def IsActive(self):
        from studio.shell import emboss

        return emboss.current_panel() is None and emboss.picked() is not None

    def Activated(self):
        from studio.shell import emboss

        emboss.start()


FreeCADGui.addCommand("Studio_Emboss", _Emboss())


class _Spline3D:
    """A curve through points placed anywhere in space, for wires, cables and tubing, like Fusion's 3D sketch
    spline (PLAN 4.5, docs/adr/0017)."""

    def GetResources(self):
        import os

        import FreeCAD

        return {
            "MenuText": "3D Spline",
            "ToolTip": "A smooth curve through points you click: on the model or in space. Drag a point's dot to "
                       "move it; click the curve to add a point between two",
            "Pixmap": os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line",
                                   "spline-3d.svg"),
        }

    def IsActive(self):
        from studio.shell import spline3d

        return spline3d.can_start()

    def Activated(self):
        from studio.shell import spline3d

        spline3d.start()


FreeCADGui.addCommand("Studio_Spline3D", _Spline3D())


class _Pipe:
    """Wires, cables and tubing: a round, square or triangular section swept along a path, solid or hollow,
    added or cut, like Fusion's Pipe (PLAN 4.6, docs/adr/0018)."""

    def GetResources(self):
        import os

        import FreeCAD

        return {
            "MenuText": "Pipe",
            "ToolTip": "A pipe, wire or tube along a path: a 3D spline, a sketch or a model's edge. Round, square "
                       "or triangular, solid or hollow, added to the part or cut into it",
            "Pixmap": os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line", "pipe.svg"),
        }

    def IsActive(self):
        from studio.shell import pipe

        return pipe.can_start()

    def Activated(self):
        from studio.shell import pipe

        pipe.start()


FreeCADGui.addCommand("Studio_Pipe", _Pipe())


class _NewPart:
    """A new part in the design; the second makes it an assembly, quietly (PLAN 5.1, docs/adr/0019)."""

    def GetResources(self):
        import os

        import FreeCAD

        return {
            "MenuText": "New Part",
            "ToolTip": "A new part in the design, to model in. With a second part the design becomes an assembly: "
                       "its parts can then be joined and moved; the first one is held still (Ground)",
            "Pixmap": os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line",
                                   "new-part.svg"),
        }

    def IsActive(self):
        from studio.shell import assembly

        return assembly.can_add_part()

    def Activated(self):
        from studio.shell import assembly

        assembly.new_part()


class _Ground:
    """Holds the picked parts still in their assembly, or frees them (PLAN 5.1)."""

    def GetResources(self):
        import os

        import FreeCAD

        return {
            "MenuText": "Ground",
            "ToolTip": "Holds the picked part still, so the others move against it; again to free it",
            "Pixmap": os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line",
                                   "ground.svg"),
        }

    def IsActive(self):
        from studio.shell import assembly

        return assembly.can_ground()

    def Activated(self):
        from studio.shell import assembly

        assembly.toggle_ground()


class _PutBack:
    """Parts moved on their joints (dragged) back where they were when joined, like Fusion's Revert (engine batch 8)."""

    def GetResources(self):
        import os

        import FreeCAD

        return {
            "MenuText": "Put Back",
            "ToolTip": "Puts the parts you dragged back where they were when you joined them",
            "Pixmap": os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line",
                                   "put-back.svg"),
        }

    def IsActive(self):
        from studio.shell import assembly

        return assembly.can_put_back()

    def Activated(self):
        from studio.shell import assembly

        assembly.put_back()


class _ActivatePart:
    """The picked part becomes the one new sketches and features go into (PLAN 5.1)."""

    def GetResources(self):
        import os

        import FreeCAD

        return {
            "MenuText": "Work on This Part",
            "ToolTip": "New sketches and features go into the picked part from now on (its name is highlighted in "
                       "the model tree). Starting a tool on a part's face does it too",
            "Pixmap": os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line",
                                   "part-active.svg"),
        }

    def IsActive(self):
        from studio.shell import assembly

        return assembly.can_activate()

    def Activated(self):
        from studio.shell import assembly

        assembly.activate_picked()


class _Joint:
    """A joint like Fusion's between two parts: rigid, revolute, slider, cylindrical, ball or screw (PLAN 5.4,
    docs/adr/0022)."""

    def GetResources(self):
        import os

        import FreeCAD

        return {
            "MenuText": "Joint",
            "ToolTip": "Holds a part to another at a spot on each (a face, an edge, a hole's center) and lets it "
                       "move only as you choose: rigid, turning, sliding, both, any way about a ball, or as a screw",
            "Pixmap": os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line",
                                   "joint.svg"),
        }

    def IsActive(self):
        from studio.shell import joints

        return joints.can_join()

    def Activated(self):
        from studio.shell import joints

        joints.start()


class _InsertPart:
    """A part from another file, linked or copied (PLAN 5.2, docs/adr/0020)."""

    def GetResources(self):
        import os

        import FreeCAD

        return {
            "MenuText": "Insert Part",
            "ToolTip": "A part from another design (linked, so it follows the file, or copied, to be yours) or a "
                       "STEP or IGES file, next to this design's parts",
            "Pixmap": os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line",
                                   "insert-part.svg"),
        }

    def IsActive(self):
        from studio.shell import assembly

        return assembly.can_insert()

    def Activated(self):
        from studio.shell import assembly

        assembly.start_insert()


class _Explode:
    """The design's parts spread along their joints, a slider for how far (PLAN 5.6, docs/adr/0024)."""

    def GetResources(self):
        from studio.shell import explode

        return {
            "MenuText": "Explode",
            "ToolTip": "Spreads the parts apart along their joints to show how they go together; a slider sets how "
                       "far. Kept with the design as its exploded view",
            "Pixmap": explode.icon_path(),
        }

    def IsActive(self):
        from studio.shell import explode

        return explode.can_explode()

    def Activated(self):
        from studio.shell import explode

        explode.start()


class _ConstructionSolid:
    """The picked parts as construction solids, for reference only, or real again (PLAN 5.7, docs/adr/0025)."""

    def GetResources(self):
        from studio.shell import construction

        return {
            "MenuText": "Construction Solid",
            "ToolTip": "Makes the picked parts reference only (a motor's envelope, a stand-in for a bought part): "
                       "shown see-through, never combined, left out of exports and mass. Again to make them real",
            "Pixmap": construction.icon_path(),
        }

    def IsActive(self):
        from studio.shell import construction

        return construction.can_mark()

    def Activated(self):
        from studio.shell import construction

        construction.toggle()


class _BlockPoint:
    """A part's building block points: listed, marked, placed by hand (PLAN 5.8, docs/adr/0026)."""

    def GetResources(self):
        from studio.shell import blocks

        return {
            "MenuText": "Building Block Point",
            "ToolTip": "Shows how the picked part connects (its holes, pins, threads and slots, found on their own) "
                       "and places more by hand: a groove, gear teeth, a cam's face, on a face, edge or point",
            "Pixmap": blocks.icon_path(),
        }

    def IsActive(self):
        from studio.shell import blocks

        return blocks.can_open()

    def Activated(self):
        from studio.shell import blocks

        blocks.start()


class _SnapTogether:
    """The picked part snapped where its building block points fit another's (PLAN 5.9, docs/adr/0027)."""

    def GetResources(self):
        from studio.shell import snap

        return {
            "MenuText": "Snap Together",
            "ToolTip": "Snaps the picked part where it fits another: a pin into a hole of its size, a screw into "
                       "its threaded hole, a tongue into its slot, with the joint made. Dragging a part near one "
                       "snaps it too",
            "Pixmap": snap.icon_path(),
        }

    def IsActive(self):
        from studio.shell import snap

        return snap.can_snap()

    def Activated(self):
        from studio.shell import snap

        snap.snap_picked()


class _Flange:
    """A wall folded up from a thin plate's edge (PLAN 6, docs/adr/0044)."""

    def GetResources(self):
        from studio.services import icons

        return {
            "MenuText": "Flange",
            "ToolTip": "Folds a wall up from the picked edge of a thin plate, with a bend, as sheet metal is made. "
                       "Any plate will do: Extrude a sketch as thin as the metal",
            "Pixmap": icons.icon_path("flange"),
        }

    def IsActive(self):
        from studio.shell import flange

        return flange.can_start()

    def Activated(self):
        from studio.shell import flange

        flange.start()


class _Drawing:
    """A drawing in one click (PLAN 7, docs/adr/0045)."""

    def GetResources(self):
        from studio.services import icons

        return {
            "MenuText": "Drawing",
            "ToolTip": "A drawing of the part picked, or of everything in view: a sheet with its views laid out to "
                       "scale, its overall sizes and its title block, to print or save as a PDF",
            "Pixmap": icons.icon_path("drawing"),
        }

    def IsActive(self):
        from studio.shell import drawing

        return drawing.can_start()

    def Activated(self):
        from studio.shell import drawing

        drawing.start()


class _UpdateDrawing:
    """The drawing in front brought up to date with its part (PLAN 7.7)."""

    def GetResources(self):
        from studio.services import icons

        return {
            "MenuText": "Update Drawing",
            "ToolTip": "Measures the part again and fits the drawing's views, sizes and notes to the sheet, after the part "
                       "has changed or views were moved. Sizes you added yourself stay",
            "Pixmap": icons.icon_path("drawing-update"),
        }

    def IsActive(self):
        from studio.shell import front

        return front.drawing() is not None and not FreeCADGui.Control.activeDialog()

    def Activated(self):
        from studio.shell import drawing

        drawing.update()


class _Metal:
    """The metal a sheet metal part is made of (PLAN 6.5, docs/adr/0044)."""

    def GetResources(self):
        from studio.services import icons

        return {
            "MenuText": "Metal",
            "ToolTip": "What a sheet metal part is made of: pick the metal and its thickness from a list, and the part, "
                       "its bends and its flat pattern go by it",
            "Pixmap": icons.icon_path("metal"),
        }

    def IsActive(self):
        from studio.shell import metal

        return metal.can_start()

    def Activated(self):
        from studio.shell import metal

        metal.start()


class _Fold:
    """A sheet folded along a sketched line (PLAN 6.4, docs/adr/0044)."""

    def GetResources(self):
        from studio.services import icons

        return {
            "MenuText": "Fold",
            "ToolTip": "Folds a sheet along a line sketched across it. Drag the line later and the fold moves with it",
            "Pixmap": icons.icon_path("fold"),
        }

    def IsActive(self):
        from studio.shell import fold

        return fold.can_start()

    def Activated(self):
        from studio.shell import fold

        fold.start()


class _FlatPattern:
    """A sheet metal part opened out flat (PLAN 6, docs/adr/0044)."""

    def GetResources(self):
        from studio.services import icons

        return {
            "MenuText": "Flat Pattern",
            "ToolTip": "Opens a sheet metal part out flat: how big a piece of metal it takes, where to bend it, and "
                       "the DXF a laser shop cuts from",
            "Pixmap": icons.icon_path("flat-pattern"),
        }

    def IsActive(self):
        from studio.shell import flat_pattern

        return flat_pattern.can_start()

    def Activated(self):
        from studio.shell import flat_pattern

        flat_pattern.start()


class _Align:
    """A part, or a whole imported assembly, brought to another by a click on each (POLISH #197, ADR 0043)."""

    def GetResources(self):
        from studio.shell import align

        return {
            "MenuText": "Align",
            "ToolTip": "Moves a part, or a whole imported assembly, to another: click a spot on it, then where it goes "
                       "(faces, holes, edges, corners). It only moves it: no joint is made",
            "Pixmap": align.icon_path(),
        }

    def IsActive(self):
        from studio.shell import align

        return align.can_align()

    def Activated(self):
        from studio.shell import align

        align.start()


class _Play:
    """The design's motion worked out first, then played smoothly, its springs squashing (PLAN 5R.7, POLISH #157)."""

    def GetResources(self):
        from studio.shell import play

        return {
            "MenuText": "Play",
            "ToolTip": "Turns the picked part (a crank, a flywheel) and plays the motion, worked out first so it runs "
                       "smoothly; springs squash. Everything goes back when the panel closes",
            "Pixmap": play.icon_path(),
        }

    def IsActive(self):
        from studio.shell import play

        return play.can_play()

    def Activated(self):
        from studio.shell import play

        play.start()


class _MeshGears:
    """Mesh Gears (PLAN 5.10, 5.11)."""

    def GetResources(self):
        from studio.shell import interactions

        return {
            "MenuText": "Mesh Gears",
            "ToolTip": "The two picked gears turn together by their tooth ratio (gears from the library, or parts with a gear teeth point). Each needs to turn on its own axle (a revolute joint)",
            "Pixmap": interactions.icon_path("gears"),
        }

    def IsActive(self):
        from studio.shell import interactions

        return interactions.can_mesh()

    def Activated(self):
        from studio.shell import interactions

        interactions.mesh_picked()


class _FollowCam:
    """Follow Cam (PLAN 5.10, 5.11)."""

    def GetResources(self):
        from studio.shell import interactions

        return {
            "MenuText": "Follow Cam",
            "ToolTip": "Pick the follower (a click anywhere on it) and the cam's round face: the follower's face toward the cam stays against it as it turns",
            "Pixmap": interactions.icon_path("cam"),
        }

    def IsActive(self):
        from studio.shell import interactions

        return interactions.can_follow()

    def Activated(self):
        from studio.shell import interactions

        interactions.follow_picked()


class _Clone:
    """Clone: another of the picked part (engine batch 9; studio.shell.assembly.clone_picked)."""

    def GetResources(self):
        from studio.shell import interactions

        return {
            "MenuText": "Clone",
            "ToolTip": "Another of the picked part. In a design of parts: the same part again, beside the design, to join where it goes (it changes when the part does); in a single part, a new part starting from its shape",
            "Pixmap": interactions.icon_path("clone"),
        }

    def IsActive(self):
        from studio.shell import assembly

        return assembly.can_clone()

    def Activated(self):
        from studio.shell import assembly

        assembly.clone_picked()


class _Library:
    """Library (PLAN 5.10, 5.11)."""

    def GetResources(self):
        from studio.shell import library

        return {
            "MenuText": "Library",
            "ToolTip": "Screws, nuts, washers, pins, bearings and gears from the standards (and your own parts): at each point of a picked sketch or on a picked face, snapped where they fit, a screw or pin cutting its own hole if you like",
            "Pixmap": library.icon_path(),
        }

    def IsActive(self):
        from studio.shell import library

        return library.can_open()

    def Activated(self):
        from studio.shell import library

        library.start()


class _SaveToLibrary:
    """Save to Library (PLAN 5.10, 5.11)."""

    def GetResources(self):
        from studio.shell import library

        return {
            "MenuText": "Save to Library",
            "ToolTip": "Keeps the picked part in your library (My Parts), with its building block points",
            "Pixmap": library.icon_path("library-save"),
        }

    def IsActive(self):
        from studio.shell import library

        return library.can_save()

    def Activated(self):
        from studio.shell import library

        library.save_picked()


FreeCADGui.addCommand("Studio_NewPart", _NewPart())
FreeCADGui.addCommand("Studio_InsertPart", _InsertPart())
FreeCADGui.addCommand("Studio_Joint", _Joint())
FreeCADGui.addCommand("Studio_Explode", _Explode())
FreeCADGui.addCommand("Studio_PutBack", _PutBack())
FreeCADGui.addCommand("Studio_ActivatePart", _ActivatePart())
FreeCADGui.addCommand("Studio_Ground", _Ground())
FreeCADGui.addCommand("Studio_ConstructionSolid", _ConstructionSolid())
FreeCADGui.addCommand("Studio_BlockPoint", _BlockPoint())
FreeCADGui.addCommand("Studio_SnapTogether", _SnapTogether())
FreeCADGui.addCommand("Studio_MeshGears", _MeshGears())
FreeCADGui.addCommand("Studio_FollowCam", _FollowCam())
FreeCADGui.addCommand("Studio_Play", _Play())
FreeCADGui.addCommand("Studio_Align", _Align())
FreeCADGui.addCommand("Studio_Flange", _Flange())
FreeCADGui.addCommand("Studio_Drawing", _Drawing())
FreeCADGui.addCommand("Studio_UpdateDrawing", _UpdateDrawing())
FreeCADGui.addCommand("Studio_Metal", _Metal())
FreeCADGui.addCommand("Studio_Fold", _Fold())
FreeCADGui.addCommand("Studio_FlatPattern", _FlatPattern())
FreeCADGui.addCommand("Studio_Clone", _Clone())
FreeCADGui.addCommand("Studio_Library", _Library())
FreeCADGui.addCommand("Studio_SaveToLibrary", _SaveToLibrary())
FreeCADGui.addCommand("Studio_Finish", _PanelButton(accept=True))
FreeCADGui.addCommand("Studio_Cancel", _PanelButton(accept=False))

# Studio's C++ commands: Construction (PLAN 3.13) hears from FreeCAD when construction goes on or off,
# which Python can't.
try:
    import StudioGui as _studio_gui

    _studio_gui.add_commands()
except Exception as exc:
    FreeCAD.Console.PrintWarning(f"Studio: could not add its C++ commands: {exc}\n")

# Studio's line icons under FreeCAD's icon names (docs/adr/0010), before FreeCAD builds its menus and
# model tree with them.
try:
    from studio.shell import icons as _studio_icons

    _studio_icons.register_once()
except Exception as exc:  # never stop FreeCAD from starting over the look
    FreeCAD.Console.PrintWarning(f"Studio: could not add its icons: {exc}\n")
FreeCADGui.addWorkbench(StudioWorkbench())

FreeCAD.__unit_test__ += ["TestStudioGui", "TestStudioModelingGui", "TestStudioScaledGui"]
