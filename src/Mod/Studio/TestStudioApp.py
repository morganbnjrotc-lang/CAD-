# SPDX-License-Identifier: LGPL-2.1-or-later
"""Headless Studio test suite. Run: FreeCADCmd -t TestStudioApp"""

from StudioTests.test_architecture import (  # noqa: F401
    ImportCheckerTest,
    LayerDependencyTest,
)
from StudioTests.test_local_only import (  # noqa: F401
    NoNetworkGuardTest,
    StudioIsLocalOnlyTest,
)
from StudioTests.test_badges import Badges  # noqa: F401
from StudioTests.test_branding import BrandingTest  # noqa: F401
from StudioTests.test_commands import (  # noqa: F401
    Catalog,
    Service,
    ShippedCatalog,
)
from StudioTests.test_keymap import (  # noqa: F401
    Conflicts,
    Defaults,
    Matching,
    Normalize,
    UserBindings,
)
from StudioTests.test_keymap import ShippedCatalog as KeymapShippedCatalog  # noqa: F401
from StudioTests.test_context_toolbar import Buttons, Kinds, Names, Switches, Ways  # noqa: F401
from StudioTests.test_home import Cards, ListSize, RecentFilesStore, Thumbnails  # noqa: F401
from StudioTests.test_icons import Drawings  # noqa: F401
from StudioTests.test_icons import Names as IconNames  # noqa: F401
from StudioTests.test_theme import Colors, FreeCADColorSettings, Mode, Palettes, QtStyle  # noqa: F401
from StudioTests.test_palette import Items, Ranking, Recent  # noqa: F401
from StudioTests.test_units import Choice, FreeCADUnitSettings, Schemas  # noqa: F401
from StudioTests.test_tasks_panel import FitsItsTask, FreeCADPanelSettings, Size  # noqa: F401
from StudioTests.test_task_panels import NamesFreeCADCalls  # noqa: F401
from StudioTests.test_auto_constrain import Keeping, Limits, Report, Shapes  # noqa: F401
from StudioTests.test_extrude_direction import CutPicked, Switching, WhenToSwitch  # noqa: F401
from StudioTests.test_align import Aligned, InTheAssembly as AlignInTheAssembly, Spots as AlignSpots, WhatMoves  # noqa: F401
from StudioTests.test_unfold import Unfolded, Unfolding  # noqa: F401
from StudioTests.test_flange import Corners as FlangeCorners, Folded, Refused as FlangeRefused  # noqa: F401
from StudioTests.test_fold import AlongALine, Ready as FoldReady, Refused as FoldRefused  # noqa: F401
from StudioTests.test_metals import ForAPart as MetalForAPart, TheList as MetalList  # noqa: F401
from StudioTests.test_drawing_layout import Laid as DrawingLaid  # noqa: F401
from StudioTests.test_flat_drawing import OnADrawing as FlatOnADrawing  # noqa: F401
from StudioTests.test_drawing import OneClick as DrawingOneClick, Sizes as DrawingSizes, ThoroughSizes  # noqa: F401
from StudioTests.test_drawing_asme import CenterLines, HoleNotes, Numbers as DrawingNumbers, Rows as DrawingRows, TitleBlock, PartChanged  # noqa: F401
from StudioTests.test_drawing_rules import ClassRules, FeatureSizes  # noqa: F401
from StudioTests.test_drawing_numbers import CloseTo, OnAFlatPattern, OnASheet  # noqa: F401
from StudioTests.test_flat_dxf import Dxf  # noqa: F401
from StudioTests.test_flat_pattern import Kept, Overlapping  # noqa: F401
from StudioTests.test_project_from import AnotherPart, InADesign, UpToAnotherPart  # noqa: F401
from StudioTests.test_trim import PastTheEnd as TrimPastTheEnd  # noqa: F401
from StudioTests.test_profile_regions import Regions as ProfileRegions  # noqa: F401
from StudioTests.test_new_features import HoleStart, Names as NewFeatureNames  # noqa: F401
from StudioTests.test_revolve_axis import MadeRevolve, StartAxis as RevolveStartAxis  # noqa: F401
from StudioTests.test_shaft_threads import (  # noqa: F401
    EverySize, FromTheFreeEnd, OnAPlacedShaft, OnAShaft, Sizes as ThreadSizes)
from StudioTests.test_tool_groups import Groups as ToolGroupsTest, Pins as ToolPins  # noqa: F401
from StudioTests.test_repeat import Remembered as RepeatRemembered  # noqa: F401
from StudioTests.test_field_defaults import Defaults as FieldDefaultsTest  # noqa: F401
from StudioTests.test_field_defaults import InchStarts  # noqa: F401
from StudioTests.test_panel_titles import Titles as PanelTitles  # noqa: F401
from StudioTests.test_face_edges import OnABlocksTop, OnAFaceWithAHole  # noqa: F401
from StudioTests.test_journal import Busy as JournalBusy  # noqa: F401
from StudioTests.test_journal import Pruning as JournalPruning, Recording as JournalRecording  # noqa: F401
from StudioTests.test_journal import TheFile as JournalFile, Values as JournalValues  # noqa: F401
from StudioTests.test_feature_layouts import (  # noqa: F401
    BatchThreesOthers as FeatureLayoutsBatch3,
    Layouts as FeatureLayouts,
)
from StudioTests.test_section import StartingPlane  # noqa: F401
from StudioTests.test_display import Presets  # noqa: F401
from StudioTests.test_holes import Holes  # noqa: F401
from StudioTests.test_thread_fit import FitBoxRules  # noqa: F401
from StudioTests.test_threads import Fit, Threads  # noqa: F401
from StudioTests.test_palette import ShippedCatalog as PaletteShippedCatalog  # noqa: F401
from StudioTests.test_warmup import WarmUpPlan  # noqa: F401
from StudioTests.test_fonts import InstalledFonts, ReadingAFont, WindowsFonts  # noqa: F401
from StudioTests.test_sketch_text import Centered as TextCentered  # noqa: F401
from StudioTests.test_sketch_text import KeptFonts, SketchText  # noqa: F401
from StudioTests.test_sketch_text import Validated as TextValidated  # noqa: F401
from StudioTests.test_sketch_typing import LineChain, PositionBoxes, SectionView as SketchSectionView  # noqa: F401
from StudioTests.test_materials import MaterialList  # noqa: F401
from StudioTests.test_sketch_faces import FaceBeside  # noqa: F401
from StudioTests.test_feature_pick import FeatureOfAFace  # noqa: F401
from StudioTests.test_draft_plane import NeutralFace  # noqa: F401
from StudioTests.test_text_panel import Panel as TextPanelTest  # noqa: F401
from StudioTests.test_emboss import OnACone, OnACylinder, OnAnyFace  # noqa: F401
from StudioTests.test_spline3d import Edits as SplineEdits  # noqa: F401
from StudioTests.test_spline3d import Kept as SplineKept  # noqa: F401
from StudioTests.test_spline3d import Mistakes as SplineMistakes  # noqa: F401
from StudioTests.test_spline3d import ThroughThePoints  # noqa: F401
from StudioTests.test_spline_points import Changing as SplinePointsChanging  # noqa: F401
from StudioTests.test_spline_points import Dragging as SplinePointsDragging  # noqa: F401
from StudioTests.test_spline_points import PerspectiveDragging as SplinePointsPerspective  # noqa: F401
from StudioTests.test_spline_points import Placing as SplinePointsPlacing  # noqa: F401
from StudioTests.test_pipe import AlongASpline as PipeAlongASpline  # noqa: F401
from StudioTests.test_pipe import Kept as PipeKept  # noqa: F401
from StudioTests.test_pipe import Mistakes as PipeMistakes  # noqa: F401
from StudioTests.test_pipe import Sections as PipeSections  # noqa: F401
from StudioTests.test_pipe import WithThePart as PipeWithThePart  # noqa: F401
from StudioTests.test_assembly import ActivePart as AssemblyActivePart  # noqa: F401
from StudioTests.test_assembly import Ground as AssemblyGround  # noqa: F401
from StudioTests.test_assembly import Kept as AssemblyKept  # noqa: F401
from StudioTests.test_assembly import NewPart as AssemblyNewPart  # noqa: F401
from StudioTests.test_insert import Copy as InsertCopy  # noqa: F401
from StudioTests.test_blocks import Found as BlocksFound  # noqa: F401
from StudioTests.test_blocks import OnOneAxis as BlocksOnOneAxis  # noqa: F401
from StudioTests.test_library import Fastening as LibraryFastening  # noqa: F401
from StudioTests.test_library import Holes as LibraryHoles  # noqa: F401
from StudioTests.test_library import Parts as LibraryParts  # noqa: F401
from StudioTests.test_library import Placing as LibraryPlacing  # noqa: F401
from StudioTests.test_library import Through as LibraryThrough  # noqa: F401
from StudioTests.test_names import TheHook as NamesTheHook  # noqa: F401
from StudioTests.test_names import TheRule as NamesTheRule  # noqa: F401
from StudioTests.test_names import TheUsersName as NamesTheUsersName  # noqa: F401
from StudioTests.test_interactions import Cam as InteractionCam  # noqa: F401
from StudioTests.test_interactions import Contact as InteractionContact  # noqa: F401
from StudioTests.test_interactions import Gears as InteractionGears  # noqa: F401
from StudioTests.test_play import Play as PlayMotion  # noqa: F401
from StudioTests.test_snap import AfterASnap as SnapAfterASnap  # noqa: F401
from StudioTests.test_snap import Centered as SnapCentered  # noqa: F401
from StudioTests.test_snap import Fits as SnapFits  # noqa: F401
from StudioTests.test_motion import HowItMoves as MotionHowItMoves  # noqa: F401
from StudioTests.test_snap import Snapping as SnapSnapping  # noqa: F401
from StudioTests.test_snap import Seats as SnapSeats  # noqa: F401
from StudioTests.test_blocks import Placed as BlocksPlaced  # noqa: F401
from StudioTests.test_blocks import ThreadedCopies as BlocksThreadedCopies  # noqa: F401
from StudioTests.test_construction import LeftOut as ConstructionLeftOut  # noqa: F401
from StudioTests.test_construction import Marking as ConstructionMarking  # noqa: F401
from StudioTests.test_construction import NeverCombined as ConstructionNeverCombined  # noqa: F401
from StudioTests.test_tidy import AfterUndo as TidyAfterUndo  # noqa: F401
from StudioTests.test_tidy import CatchUp as TidyCatchUp  # noqa: F401
from StudioTests.test_explode import Kept as ExplodeKept  # noqa: F401
from StudioTests.test_explode import Mistakes as ExplodeMistakes  # noqa: F401
from StudioTests.test_explode import NothingInside as ExplodeNothingInside  # noqa: F401
from StudioTests.test_explode import Spread as ExplodeSpread  # noqa: F401
from StudioTests.test_joints import AsBuilt as JointAsBuilt  # noqa: F401
from StudioTests.test_joints import FaceToFace as JointFaceToFace  # noqa: F401
from StudioTests.test_joints import Grounded as JointGrounded  # noqa: F401
from StudioTests.test_joints import HeldTogether as JointHeldTogether  # noqa: F401
from StudioTests.test_joints import Kinds as JointKinds  # noqa: F401
from StudioTests.test_joints import Mended as JointMended  # noqa: F401
from StudioTests.test_joints import Mistakes as JointMistakes  # noqa: F401
from StudioTests.test_joints import Motion as JointMotion  # noqa: F401
from StudioTests.test_joints import LinkedFromItsFile as JointLinkedFromItsFile  # noqa: F401
from StudioTests.test_joints import OnAHolesEnd as JointOnAHolesEnd  # noqa: F401
from StudioTests.test_joints import Preview as JointPreview  # noqa: F401
from StudioTests.test_joints import Problems as JointProblems  # noqa: F401
from StudioTests.test_insert import Iges as InsertIges  # noqa: F401
from StudioTests.test_insert import Link as InsertLink  # noqa: F401
from StudioTests.test_insert import Mistakes as InsertMistakes  # noqa: F401
from StudioTests.test_insert import Placing as InsertPlacing  # noqa: F401
from StudioTests.test_insert import Step as InsertStep  # noqa: F401
from StudioTests.test_linked_files import OutOfDate, SavedDate, Updating  # noqa: F401
from StudioTests.test_settings import (  # noqa: F401
    Choices,
    DefaultsAndOverrides,
    Keys,
    Listing,
    Types,
)
