# SPDX-License-Identifier: LGPL-2.1-or-later
"""Studio's task panels and the names FreeCAD calls on them.

FreeCAD calls `clicked(button)` on a task panel that has one, for every button pressed. Flange's and Fold's took a click
in the view under that name, so each OK put an error in the user's journal (2026-12-30)."""

import ast
import os
import unittest

import studio

SHELL = os.path.join(os.path.dirname(studio.__file__), "shell")
TAKES = {"clicked": 1, "open": 0, "accept": 0, "reject": 0, "getStandardButtons": 0, "helpRequested": 0,
         "isAllowedAlterDocument": 0, "isAllowedAlterView": 0, "isAllowedAlterSelection": 0, "needsFullSpace": 0,
         "autoClosedOnTransactionChange": 0, "autoClosedOnDeletedDocument": 0}


class NamesFreeCADCalls(unittest.TestCase):
    def test_they_take_what_it_gives(self):
        panels = 0
        for name in sorted(os.listdir(SHELL)):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(SHELL, name), encoding="utf8") as file:
                tree = ast.parse(file.read())
            for cls in (n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)):
                methods = {m.name: m for m in cls.body if isinstance(m, ast.FunctionDef)}
                if "getStandardButtons" not in methods:
                    continue
                panels += 1
                for called in TAKES.keys() & methods.keys():
                    args = methods[called].args
                    needed = len(args.args) - 1 - len(args.defaults)
                    with self.subTest(panel=f"{name}: {cls.name}.{called}"):
                        self.assertLessEqual(needed, TAKES[called])
                        self.assertTrue(args.vararg or len(args.args) - 1 >= TAKES[called])
        self.assertGreater(panels, 5)
