# SPDX-License-Identifier: LGPL-2.1-or-later
"""Writes Studio's drawing sheets (src/Mod/Studio/Resources/sheets/*.svg; docs/adr/0045) from the sizes in
studio.services.drawing_layout: a border and a title block along the bottom, its fields TechDraw's editable texts.

    pixi run python tools/studio/generate_sheets.py [--check]
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src/Mod/Studio"))
from studio.services import drawing_layout as layout  # noqa: E402

FOLDER = ROOT / "src/Mod/Studio/Resources/sheets"
WIDE = 259.4  # the title block's width, or as wide as the sheet has
NOTES = 76.0  # of it, on the left: what goes for every size on the sheet
# each line's field and its text height; the first is the sheet's own words
NOTE_LINES = ((None, "UNLESS OTHERWISE SPECIFIED:", 2.6), ("Units", "", 3.0), ("Tolerances", "", 3.0), ("Angles", "", 3.0),
              ("Standard", "", 3.0))
# (field, caption, share of the row's width, text height); SIZE and the angle are the sheet's own
ROWS = ((("Title", "TITLE", 0.6, 5.0), ("Material", "MATERIAL", 0.4, 3.6)),
        (("DrawingNo", "DRAWING NO.", 0.42, 5.0), ("Rev", "REV", 0.1, 5.0), ("", "SIZE", 0.1, 5.0),
         ("Scale", "SCALE", 0.16, 3.6), ("Sheet", "SHEET", 0.22, 3.6)),
        (("DrawnBy", "DRAWN BY", 0.29, 3.6), ("Date", "DATE", 0.19, 3.6), ("Checked", "CHECKED BY", 0.24, 3.6),
         ("", "ANGLE", 0.28, 0)))


def angle_symbol(x, y, high, third):
    """The cut-off cone and how it looks from its small end (ASME Y14.3, ISO 5456-2), its left middle at (x, y): that view
    is on the side it is seen from in third angle, past the cone in first."""
    long = high * 1.15
    circles, cone = (x + high / 2, x + high + 2.5) if third else (x + long + 2.5 + high / 2, x)
    wide = (x, x + high + 2.5 + long)
    return [f'<circle cx="{circles:g}" cy="{y:g}" r="{high / 2:g}"/>', f'<circle cx="{circles:g}" cy="{y:g}" r="{high / 4:g}"/>',
            f'<path d="M {cone:g} {y - high / 4:g} L {cone + long:g} {y - high / 2:g} L {cone + long:g} {y + high / 2:g} '
            f'L {cone:g} {y + high / 4:g} Z"/>',
            f'<path d="M {wide[0] - 1:g} {y:g} L {wide[1] + 1:g} {y:g}" stroke-width="0.13" stroke-dasharray="3 0.7 1 0.7"/>']


def drawn(sheet):
    width, height, margin = sheet.width, sheet.height, layout.MARGIN
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:freecad="https://www.freecad.org/wiki/index.php?title='
             f'Svg_Namespace" width="{width:g}mm" height="{height:g}mm" viewBox="0 0 {width:g} {height:g}">',
             '<g fill="none" stroke="#000000" stroke-width="0.5">',
             f'<rect x="{margin:g}" y="{margin:g}" width="{width - 2 * margin:g}" height="{height - 2 * margin:g}"/>']
    wide = min(WIDE, width - 2 * margin)
    left, top, row = width - margin - wide, height - margin - layout.TITLE, layout.TITLE / len(ROWS)
    if width - 2 * margin - wide < 5:
        left, wide = margin, width - 2 * margin
    lines.append(f'<rect x="{left:g}" y="{top:g}" width="{wide:g}" height="{layout.TITLE:g}"/>')
    words, boxes = [], [f'<rect x="{left:g}" y="{top:g}" width="{NOTES:g}" height="{layout.TITLE:g}"/>']

    def word(x, y, tall, field="", text=" ", color="#000000"):
        editable = f' freecad:editable="{field}"' if field else ""
        words.append(f'<text x="{x:g}" y="{y:g}" font-size="{tall:g}" fill="{color}"{editable}>'
                     f'<tspan x="{x:g}" y="{y:g}">{text}</tspan></text>' if field else
                     f'<text x="{x:g}" y="{y:g}" font-size="{tall:g}" fill="{color}">{text}</text>')

    for n, (field, text, tall) in enumerate(NOTE_LINES):
        word(left + 2, top + 5.2 + n * 5.4, tall, field or "", text or " ")
    left, wide = left + NOTES, wide - NOTES
    for n, fields in enumerate(ROWS):
        x, y = left, top + n * row
        for name, caption, share, tall in fields:
            boxes.append(f'<rect x="{x:g}" y="{y:g}" width="{share * wide:g}" height="{row:g}"/>')
            if caption == "ANGLE":
                angle = "THIRD ANGLE" if sheet.third_angle else "FIRST ANGLE"
                word(x + 1.5, y + 3.4, 2.2, text=angle, color="#555555")
                word(x + 1.5, y + 6.4, 2.2, text="PROJECTION", color="#555555")
                boxes += angle_symbol(x + share * wide - 20.5, y + row / 2, 7.0, sheet.third_angle)
            else:
                word(x + 1.5, y + 3.4, 2.2, text=caption, color="#555555")
                word(x + 1.5, y + row - 1.8, tall, name, " " if name else sheet.size)
            x += share * wide
    lines += ['</g>', '<g fill="none" stroke="#000000" stroke-width="0.25">', *boxes, '</g>',
              '<g font-family="osifont, sans-serif">', *words, '</g>', '</svg>', '']
    return "\n".join(lines)


def main():
    old = []
    for sheet in layout.SHEETS.values():
        path = FOLDER / sheet.file
        text = drawn(sheet)
        if "--check" in sys.argv:
            if not path.exists() or path.read_text(encoding="utf8") != text:
                old.append(sheet.file)
        else:
            path.write_text(text, encoding="utf8", newline="\n")
    if old:
        sys.exit(f"FAIL: drawing sheets out of date: {', '.join(old)}. Run tools/studio/generate_sheets.py")


if __name__ == "__main__":
    main()
