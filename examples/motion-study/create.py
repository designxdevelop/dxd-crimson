"""Create a small, editable motion study in a new Crimson project folder (Python 3 and FFmpeg)."""
import argparse
import json
from pathlib import Path
import subprocess
import time


def keys(prop, *points):
    return [dict(property=prop, time=ms, value=value, easing='easeInOut') for ms, value in points]


def study():
    cream = '#f7f3e9'
    coral = '#ff314c'
    # A turn through 180 degrees loops because the design has rotational symmetry.
    petals = []
    for i in range(12):
        petals.append(dict(type='shape', shape='ellipse', id='arc-' + str(i), x=50, y=50, width=98,
                           height=43, rotation=i * 15, stroke=coral, strokeWidth=1.15, color='#00000000',
                           keyframes=keys('rotation', (0, i * 15), (3000, i * 4 + 125), (6000, i * 15 + 180))))
    ornament = dict(id='ornament', name='Orbit', type='group', x=72, y=50, width=42.75, height=76, layers=petals,
                    keyframes=keys('scale', (0, 95), (2600, 110), (6000, 95)),
                    overrides={'9:16': dict(x=50, y=34, width=88, height=49.5),
                               '1:1': dict(x=50, y=34, width=63, height=63)})
    label = dict(type='text', weight=550, fontSize=2.4, align='left', tracking=5, padding=0, color=cream,
                 width=45, height=7, x=29, y=16, font='Menlo')
    layers = [
        ornament,
        dict(label, id='caption', text='DESIGN X DEVELOP', overrides={'9:16': dict(x=50, y=7, width=90, align='center'),
                                                                     '1:1': dict(x=50, y=8, width=90, align='center')}),
        dict(id='headline', type='text', text='Crimson', width=46, height=25, x=29.5, y=50,
             align='left', padding=0, weight=760, fontSize=19, tracking=-5, color=cream,
             keyframes=keys('y', (0, 50), (2750, 43), (6000, 50)),
             overrides={'9:16': dict(x=50, width=92, fontSize=14, align='center', keyframes=keys('y', (0, 71), (3000, 68), (6000, 71))),
                        '1:1': dict(x=50, width=90, fontSize=18, align='center', keyframes=keys('y', (0, 76), (3000, 74), (6000, 76)))}),
        dict(label, id='index', text='01  /  MOTION STUDY', color=coral, y=84,
             overrides={'9:16': dict(x=50, y=89, width=90, align='center'), '1:1': dict(x=50, y=91, width=90, align='center')}),
    ]
    return dict(id='motion-study', name='Motion Study', format=dict(width=1920, height=1080, fps=30, aspect='16:9'),
                updated_at_ms=int(time.time() * 1000), layers=layers,
                shots=[dict(id='shot-01', name='Background', kind='media', duration_ms=6000, source_ms=6000,
                            video_path='assets/background.mp4', status='ready')],
                presets=[dict(name='4K HDR', width=3840, height=2160, codec='hevc', color='pq'),
                         dict(name='Portrait', width=1080, height=1920), dict(name='Square', width=1080, height=1080)])


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('workspace', type=Path, help='Destination Crimson workspace')
    folder = ap.parse_args().workspace / 'projects' / 'motion-study'
    folder.mkdir(parents=True, exist_ok=False)
    for part in ['assets', 'renders', 'exports', 'logs']:
        (folder / part).mkdir()
    subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-f', 'lavfi', '-i', 'color=0x121213:s=1920x1080:r=30',
                    '-t', '6', '-c:v', 'libx264', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', '-color_primaries', 'bt709',
                    '-colorspace', 'bt709', '-color_trc', 'bt709', str(folder / 'assets/background.mp4')], check=True)
    (folder / 'project.json').write_text(json.dumps(study(), indent=2) + '\n', encoding='utf-8')
    print(folder / 'project.json')
