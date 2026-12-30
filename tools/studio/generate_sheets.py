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
# (field, caption, share of the row's width, text height)
ROWS = ((("Title", "TITLE", 0.6, 5.0), ("Material", "MATERIAL", 0.4, 3.6)),
        (("DrawnBy", "DRAWN BY", 0.3, 3.6), ("Date", "DATE", 0.17, 3.6), ("Scale", "SCALE", 0.13, 3.6),
         ("Units", "SIZES IN", 0.25, 3.6), ("Sheet", "SHEET", 0.15, 3.6)))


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
    words, boxes = [], []
    for n, fields in enumerate(ROWS):
        x, y = left, top + n * row
        for name, caption, share, tall in fields:
            boxes.append(f'<rect x="{x:g}" y="{y:g}" width="{share * wide:g}" height="{row:g}"/>')
            words.append(f'<text x="{x + 1.5:g}" y="{y + 3.4:g}" font-size="2.2" fill="#555555">{caption}</text>')
            words.append(f'<text x="{x + 1.5:g}" y="{y + row - 2.4:g}" font-size="{tall:g}" fill="#000000" '
                         f'freecad:editable="{name}"><tspan x="{x + 1.5:g}" y="{y + row - 2.4:g}"> </tspan></text>')
            x += share * wide
    lines += ['</g>', '<g fill="none" stroke="#000000" stroke-width="0.25">', *boxes, '</g>',
              '<g font-family="sans-serif">', *words, '</g>', '</svg>', '']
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
