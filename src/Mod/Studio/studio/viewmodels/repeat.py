# SPDX-License-Identifier: LGPL-2.1-or-later
"""Enter starts the tool used last again (the user, engine batch 3, 2026-12-11: "I like AutoCAD's thing of reopening
the previously used tool by pressing Enter. Does FreeCAD have this feature, if not it should be implemented. It doesn't
have to be the Enter key if it's already taken"). FreeCAD has no such thing, and Return is none of its keys.

One tool is remembered while sketching and one while modeling: Enter in a sketch draws with Line again, outside it
extrudes again. Only the tools of the top bar's groups count (not the view, files, undo, or what Inspect holds), and a
tool started one way (a 3-point rectangle) starts that way again. No Qt here; studio.shell.repeat runs it.
"""

from dataclasses import dataclass

from studio.viewmodels.tool_groups import SubMenu

NOT_REPEATED_GROUPS = frozenset({"Inspect"})


@dataclass(frozen=True)
class Use:
    command: str
    method: int = 0  # the way it draws (context_toolbar.Way.method)
    settings: tuple = ()
    index: int = -1  # the item of a command making several things
    label: str = ""  # its name, as the groups say it


class LastTool:
    def __init__(self, groups):
        """`groups`: the session's ToolGroups (studio.viewmodels.tool_groups)."""
        self._groups = groups
        self._names = {}  # sketching -> {(command, method, index): label}
        self._last = {True: None, False: None}

    def _tools(self, sketching: bool) -> dict:
        if sketching not in self._names:
            names = {}
            for group in self._groups.groups(sketching):
                if group.label in NOT_REPEATED_GROUPS:
                    continue
                for entry in group.items:
                    for item in entry.items if isinstance(entry, SubMenu) else (entry,):
                        if item is not None and not item.command.startswith("Std_"):
                            names.setdefault((item.command, item.method, item.index), item.label)
            self._names[sketching] = names
        return self._names[sketching]

    def record(self, sketching: bool, command: str, method: int = 0, settings=(), index: int = -1) -> bool:
        """Remembers a tool just started; False (and nothing remembered) for anything else."""
        names = self._tools(sketching)
        label = names.get((command, method, index)) or names.get((command, 0, index))
        if label is None:
            return False
        self._last[sketching] = Use(command, method, tuple(settings), index, label)
        return True

    def last(self, sketching: bool):
        return self._last[sketching]

    def hint(self, sketching: bool) -> str:
        use = self._last[sketching]
        return f"Enter: {use.label} again" if use is not None else ""
