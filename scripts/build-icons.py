#!/usr/bin/env python3
"""Makes fonts/CrimsonIcons.ttf from the list in src/icons.blood:  scripts/build-icons.py FOLDER_OF_PHOSPHOR_WEB

The folder is the unpacked npm package @phosphor-icons/web (MIT). Needs fontTools. Medium weight, halfway between
Phosphor's regular and bold, does not exist, so small sizes get bold: every icon is there twice, bold ones from U+E100.
"""
import json, re, sys
from pathlib import Path
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import RecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

repo, source = Path(__file__).resolve().parent.parent, Path(sys.argv[1])
names = re.findall(r'^    \("[a-z0-9.]+", "([a-z -]+)"\),$', (repo / 'src/icons.blood').read_text(), re.M)
fonts = {}
for style, file in (('regular', 'Phosphor'), ('bold', 'Phosphor-Bold'), ('fill', 'Phosphor-Fill')):
    codes = {i['properties']['name'].split(',')[0].removesuffix('-bold').removesuffix('-fill'): i['properties']['code']
             for i in json.loads((source / 'src' / style / 'selection.json').read_text())['icons']}
    fonts[style] = TTFont(source / 'src' / style / f'{file}.ttf'), codes

EM = 1000
glyphs, metrics, cmap = {'.notdef': TTGlyphPen(None).glyph()}, {'.notdef': (EM, 0)}, {}
for base, light in ((0xE000, 'regular'), (0xE100, 'bold')):
    for i, name in enumerate(names):
        style = 'fill' if '-fill' in name else light
        font, codes = fonts[style]
        plain = name.removesuffix(' solid').removesuffix(' turned').removesuffix('-fill')
        shape, em = font.getGlyphSet()[font.getBestCmap()[codes[plain]]], font['head'].unitsPerEm
        bounds = BoundsPen(font.getGlyphSet()); shape.draw(bounds)
        # Centered in the em, which reaches from the baseline up: the box around an icon is then the icon's own.
        x0, y0, x1, y1 = bounds.bounds
        k, cx, cy = EM / em, (x0 + x1) / 2, (y0 + y1) / 2
        turn = (0, k, -k, 0, EM / 2 + k * cy, EM / 2 - k * cx) if name.endswith(' turned') else (k, 0, 0, k, EM / 2 - k * cx, EM / 2 - k * cy)
        pen = TTGlyphPen(None)
        drawn = RecordingPen(); shape.draw(drawn)
        # The outline comes first. A solid icon has nothing cut out of it.
        end = next(i for i, (what, _) in enumerate(drawn.value) if what == 'closePath') + 1 if name.endswith(' solid') else len(drawn.value)
        drawn.value = drawn.value[:end]
        drawn.replay(TransformPen(pen, turn))
        key = f'u{base + i:04X}'
        glyphs[key], cmap[base + i] = pen.glyph(), key
        metrics[key] = (EM, 0)

out = FontBuilder(EM, isTTF=True)
out.setupGlyphOrder(list(glyphs)); out.setupCharacterMap(cmap); out.setupGlyf(glyphs)
out.setupHorizontalMetrics({k: (w, out.font['glyf'][k].xMin if hasattr(out.font['glyf'][k], 'xMin') else 0) for k, (w, _) in metrics.items()})
out.setupHorizontalHeader(ascent=EM, descent=0)
out.setupNameTable({'familyName': 'Crimson Icons', 'styleName': 'Regular', 'licenseDescription': 'MIT. Icons by Phosphor Icons, https://phosphoricons.com'})
out.setupOS2(sTypoAscender=EM, sTypoDescender=0, sTypoLineGap=0, usWinAscent=EM, usWinDescent=0, sCapHeight=EM, sxHeight=EM)
out.setupPost()
out.font['head'].created = out.font['head'].modified = 0
out.save(repo / 'fonts/CrimsonIcons.ttf')
print(len(names), 'icons')
