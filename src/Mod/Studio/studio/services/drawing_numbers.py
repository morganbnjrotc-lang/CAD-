# SPDX-License-Identifier: LGPL-2.1-or-later
"""How a drawing writes its numbers (PLAN 7.7, docs/adr/0045). Plain arithmetic: no FreeCAD.

Usual: three decimals in inches (.125), up to two in millimeters (12.7). Two decimals, as drafting classes have inches
(.12). Best fit: the usual, and in brackets after it the fraction of an inch or the metric size it is close to, if there
is one: .125 [1/8], .315 [8 mm].

A size's number is written by TechDraw, from its FormatSpec, so that it follows the part (docs/CORE_PATCHES.md: %n, %m and
[%b]); the words of a hole's note are Studio's (`Numbers.said`). Both say the same.
"""

import math
from dataclasses import dataclass

INCH = 25.4
USUAL, TWO, BEST = "Usual", "Two", "BestFit"
KINDS = (USUAL, TWO, BEST)
CLOSE = INCH / 1000  # mm: a thousandth of an inch
MEANT, DRILLS = 0.3 * CLOSE, 14.0  # mm: past the sizes of small drills, how near to 64ths and half millimeters


def number(value, inches, places=3):
    """A size in words. Inches: no zero before the point, as many decimals as its tolerance has (ASME Y14.5); an exact half
    goes to the even digit, as TechDraw's %n has it: .062, .188. Millimeters: the zero, and none at the end."""
    if inches:
        text = f"{round(value / INCH, 7):.{places}f}"
        return text[1:] if text.startswith("0.") else text
    return f"{value:.2f}".rstrip("0").rstrip(".")


def close_to(value, inches):
    """What `value` is close to: a fraction of an inch, to 64ths, or whole and half millimeters, the nearer of the two; ""
    if its number, on a sheet in `inches` or in millimeters, says it itself. It is `CLOSE` off at most; `MEANT` from what is
    finer than 16ths and whole millimeters, past `DRILLS`: one in five sizes is so near some 64th or half by chance."""
    parts, halves = math.floor(value / INCH * 64 + 0.5), math.floor(value * 2 + 0.5)
    off_inches, off_metric = abs(value - parts * INCH / 64), abs(value - halves / 2)
    small = value <= DRILLS + CLOSE
    is_inches = off_inches <= (CLOSE if small or parts % 4 == 0 else MEANT) + 1e-7
    is_metric = off_metric <= (CLOSE if small or halves % 2 == 0 else MEANT) + 1e-7
    if is_inches and (not is_metric or off_inches <= off_metric + 1e-7):
        if parts == 0 or inches and parts % 64 == 0:
            return ""
        whole, rest = divmod(parts, 64)
        shared = math.gcd(rest, 64)
        said = " ".join([str(whole)] * (whole > 0) + [f"{rest // shared}/{64 // shared}"] * (rest > 0))
        return said  # on a sheet in millimeters too: its title block says what the brackets are
    twentieths = value / INCH * 20  # 1.3 in is a round number itself, and a hair from 33 mm by chance
    if not inches or not is_metric or halves == 0 or abs(twentieths - round(twentieths)) < 1e-5:
        return ""
    return f"{halves / 2:g} mm"


@dataclass(frozen=True)
class Numbers:
    """A sheet's: in inches or in millimeters, and which of KINDS."""

    inches: bool
    kind: str = USUAL

    @classmethod
    def of(cls, obj):
        """Those of a drawing, or of what writes its words; one from before there was a choice has the usual."""
        return cls(obj.Inches, getattr(obj, "Numbers", USUAL))

    def spec(self, under=False):
        """What stands for the number in a TechDraw size's FormatSpec; `under`: what it is close to on a line of its own."""
        plain = f"%.{2 if self.kind == TWO else 3}n" if self.inches else "%.2m"
        return f"{plain}{self._gap(under)}[%b]" if self.kind == BEST else plain

    def said(self, value, under=False):
        """The same as it is read."""
        plain = number(value, self.inches, 2 if self.kind == TWO else 3)
        beside = close_to(value, self.inches) if self.kind == BEST else ""
        return f"{plain}{self._gap(under)}[{beside}]" if beside else plain

    @staticmethod
    def _gap(under):
        return "\n" if under else " "
