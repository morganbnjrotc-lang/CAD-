# SPDX-License-Identifier: LGPL-2.1-or-later
"""Badges on parts' tree icons from several sources, the most urgent shown (studio.shell.badges; PLAN 5.3, 5.4).

An icon holds one badge: a linked part out of date and grounded shows out of date, then grounded once updated.
"""

import unittest

from studio.shell import badges


class Badges(unittest.TestCase):
    def setUp(self):
        self.shown = {}
        applied, badges._apply = badges._apply, self.apply
        self.addCleanup(setattr, badges, "_apply", applied)
        self.addCleanup(badges.forget, "Design")

    def apply(self, part, pixmap, tooltip):
        self.shown[part] = (pixmap, tooltip)
        return True

    def test_a_badge_put_and_taken_off(self):
        part = ("Design", "Body")
        badges.put(part, "grounded", "pin.svg", "Grounded")
        self.assertEqual(self.shown[part], ("pin.svg", "Grounded"))
        badges.put(part, "grounded", "")
        self.assertEqual(self.shown[part], ("", ""))

    def test_the_most_urgent_badge_shown(self):
        part = ("Design", "Link")
        badges.put(part, "grounded", "pin.svg", "Grounded")
        badges.put(part, "out-of-date", "late.svg", "Saved elsewhere")
        self.assertEqual(self.shown[part][0], "late.svg", "out of date before grounded")
        badges.put(part, "grounded", "pin.svg", "Grounded")
        self.assertEqual(self.shown[part][0], "late.svg", "still, whichever came last")
        badges.put(part, "out-of-date", "")
        self.assertEqual(self.shown[part][0], "pin.svg", "updated: grounded again")

    def test_parts_apart(self):
        badges.put(("Design", "A"), "grounded", "pin.svg")
        badges.put(("Design", "B"), "out-of-date", "late.svg")
        self.assertEqual((self.shown[("Design", "A")][0], self.shown[("Design", "B")][0]), ("pin.svg", "late.svg"))
