# SPDX-License-Identifier: LGPL-2.1-or-later
"""Studio's GUI tests that depend on the screen's scaling, run again as on a 125 % screen (the user's, 2026-12-05):
`pixi run python tools/test/run_gui_suites.py TestStudioScaledGui --scale 1.25` (CI runs it so).

Above 100 %, the widgets' pixels and the 3D view's (the screen's own) differ: a slow drag of a part became FreeCAD's
box selection only there. In a FreeCAD session of its own, as TestStudioModelingGui: these load Part Design.
"""

import StudioTests.gui.stacks  # noqa: F401  (where a hung test is stuck: STUDIO_STACKS_FILE)
from StudioTests.gui.test_drag import Clamped as ClampedDrag  # noqa: F401
from StudioTests.gui.test_drag import PartDrag  # noqa: F401
from StudioTests.gui.test_drag import SliderCrank  # noqa: F401
from StudioTests.gui.test_hover import HoverCue  # noqa: F401
