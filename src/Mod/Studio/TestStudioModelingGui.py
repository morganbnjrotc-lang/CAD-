# SPDX-License-Identifier: LGPL-2.1-or-later
"""Studio's GUI tests that load Part Design (PLAN 3.5 on): run in a FreeCAD session of their own.

TestStudioGui checks that workbenches' commands load without switching to them, which needs those
workbenches not loaded yet; these tests extrude with Part Design, which loads it. Run with
`pixi run python tools/test/run_gui_suites.py TestStudioModelingGui` (CI runs both suites).
"""

import StudioTests.gui.stacks  # noqa: F401  (where a hung test is stuck: STUDIO_STACKS_FILE)
from StudioTests.gui.test_project_from import ExtrudeUpToAnotherPart, ProjectFromAnotherPart  # noqa: F401
from StudioTests.gui.test_drawing import DrawingTool  # noqa: F401
from StudioTests.gui.test_sheet_metal import FlangeTool, FoldTool, MetalTool, FlatPatternTool  # noqa: F401
from StudioTests.gui.test_context_menu import RightClick  # noqa: F401
from StudioTests.gui.test_extrude import FinishOrCancel, StaysInStudio, TypedLength  # noqa: F401
from StudioTests.gui.test_extrude_direction import LettingGo, Typing  # noqa: F401
from StudioTests.gui.test_extrude_regions import PickingRegions  # noqa: F401
from StudioTests.gui.test_preview_waits import PreviewDuringProgress  # noqa: F401
from StudioTests.gui.test_release_waits import ReleaseDuringProgress  # noqa: F401
from StudioTests.gui.test_new_features import NewFeatures  # noqa: F401
from StudioTests.gui.test_shaft_threads import ThreadTool  # noqa: F401
from StudioTests.gui.test_field_defaults import MakeDefault  # noqa: F401
from StudioTests.gui.test_panel_titles import PanelTitles  # noqa: F401
from StudioTests.gui.test_face_edges import SketchOnAFace  # noqa: F401
from StudioTests.gui.test_extrude_tools import InventorPanel, Output, ViewToolbar  # noqa: F401
from StudioTests.gui.test_journal import JournalInTheApp  # noqa: F401
from StudioTests.gui.test_revolve_tools import RevolveOutput, RevolvePanel, RevolveStart  # noqa: F401
from StudioTests.gui.test_hole_chamfer import ChamferHole  # noqa: F401
from StudioTests.gui.test_export_threads import AThreadNotModeled, ExportedThreads  # noqa: F401
from StudioTests.gui.test_thread_fit import ThreadFit  # noqa: F401
from StudioTests.gui.test_feature_panels import PicksEdges  # noqa: F401
from StudioTests.gui.test_model_patterns import ModelPatterns  # noqa: F401
from StudioTests.gui.test_tasks_panel import TasksPanelSize  # noqa: F401
from StudioTests.gui.test_emboss import EmbossTool  # noqa: F401
from StudioTests.gui.test_spline3d import SplineTool  # noqa: F401
from StudioTests.gui.test_pipe import PipeTool  # noqa: F401
from StudioTests.gui.test_assembly import Parts as AssemblyParts  # noqa: F401
from StudioTests.gui.test_insert import InsertPart  # noqa: F401
from StudioTests.gui.test_linked_files import OutOfDate as LinkedOutOfDate  # noqa: F401
from StudioTests.gui.test_joints import JointTool  # noqa: F401
from StudioTests.gui.test_joints import JointViews  # noqa: F401
from StudioTests.gui.test_explode import ExplodeTool  # noqa: F401
from StudioTests.gui.test_construction_solid import ConstructionSolid  # noqa: F401
from StudioTests.gui.test_blocks import BlockPoints  # noqa: F401
from StudioTests.gui.test_thread_drawing import ThreadDrawn  # noqa: F401
from StudioTests.gui.test_snap import SnapInTheApp  # noqa: F401
from StudioTests.gui.test_interactions import InTheApp as InteractionsInTheApp  # noqa: F401
from StudioTests.gui.test_library import LibraryPanel  # noqa: F401
from StudioTests.gui.test_names import RenamedInTheTree  # noqa: F401
from StudioTests.gui.test_grounded import GroundedBadge  # noqa: F401
from StudioTests.gui.test_drag import Clamped as ClampedDrag  # noqa: F401
from StudioTests.gui.test_drag import PartDrag  # noqa: F401
from StudioTests.gui.test_drag import SliderCrank  # noqa: F401
from StudioTests.gui.test_play import MendedInTheApp, PlayPanel  # noqa: F401
from StudioTests.gui.test_tidy import AfterCtrlZ  # noqa: F401
from StudioTests.gui.test_hover import HoverCue  # noqa: F401
from StudioTests.gui.test_pick_first import PickFirst  # noqa: F401
from StudioTests.gui.test_pattern_tools import (  # noqa: F401
    CircularPatternPanel, DraftPanel, MultiTransformPanel, PlanePanel, RectangularPatternPanel)
