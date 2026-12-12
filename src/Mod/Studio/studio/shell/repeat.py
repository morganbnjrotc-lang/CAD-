# SPDX-License-Identifier: LGPL-2.1-or-later
"""Enter starts the tool used last again (studio.viewmodels.repeat; the user, engine batch 3): Studio_Repeat, on Return
in Studio's keymap. What Studio's toolbar, top bar, keys and search start is remembered (the command service's
`before_run`, and the window for the way a tool draws).

Enter is left alone (the command is inactive, so Studio's keys let it through) while a sketch tool is on (its size
boxes take Return), while a panel is open (Return is its OK), and in fields and dialogs (Studio's keys never take
those). The status bar's hint says what Enter would start.
"""

import FreeCAD
import FreeCADGui

_last = None


def last_tool():
    """The session's LastTool, or None before the window's tool groups exist."""
    global _last
    if _last is None:
        from studio.shell import window
        from studio.viewmodels.repeat import LastTool

        studio_window = window.current()
        groups = studio_window.tool_groups() if studio_window is not None else None
        if groups is None:
            return None
        _last = LastTool(groups)
    return _last


def sketching() -> bool:
    from studio.shell import sketching as sketch_shell

    return sketch_shell.sketch_in_edit() is not None


def record(command, method=0, settings=(), index=-1):
    last = last_tool()
    if last is not None:
        last.record(sketching(), command, method, settings, index)


def _tool_is_on(in_sketch) -> bool:
    if in_sketch:
        try:
            import SketcherGui

            return bool(SketcherGui.isSketchToolActive())
        except (ImportError, AttributeError):
            return False
    return bool(FreeCADGui.Control.activeDialog())


def what() -> object:
    """The tool Enter would start now, or None."""
    last = last_tool()
    if last is None:
        return None
    in_sketch = sketching()
    use = last.last(in_sketch)
    if use is None or _tool_is_on(in_sketch):
        return None
    live = FreeCADGui.Command.get(use.command)
    try:
        return use if live is None or live.isActive() else None
    except Exception:
        return None


def hint() -> str:
    use = what()
    return f"Enter: {use.label} again" if use is not None else ""


def repeat():
    use = what()
    if use is None:
        return
    from studio.shell import window

    studio_window = window.current()
    if studio_window is not None:
        studio_window.run_tool(use.command, use.method, use.settings, use.index)


_installed = False


def install_once():
    """Remembers what the session's command service runs (keys, search, the window's buttons)."""
    global _installed
    if _installed:
        return
    _installed = True
    from studio.shell import app

    def remember(name):
        try:
            record(name)
        except Exception as exc:  # never in the way of the tool
            FreeCAD.Console.PrintWarning(f"Studio: the last tool wasn't remembered: {exc}\n")

    app.command_service().before_run.append(remember)
