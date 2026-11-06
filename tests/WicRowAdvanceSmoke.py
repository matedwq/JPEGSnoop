"""WIC strip loops advance by actual rows, including UINT_MAX final height.

Native WIC stays in the Windows regression suite. This portable check verifies
its guarded source branch and the boundary arithmetic without decoding a huge
image or allocating pixel storage.
"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
MASK = (1 << 32) - 1

for name, step in [('TiffDngRecovery.cpp', 'count'),
                   ('CameraRawRecovery.cpp', 'take'),
                   ('HeifAvifRecovery.cpp', 'take')]:
    source = (ROOT / 'source' / name).read_text(encoding='utf-8-sig')
    verify = source[source.index('std::string VerifyImage('):]
    loop = re.search(r'for\s*\(UINT y = 0; y < h;\)\s*\{(.*?)\n\s*\}',
                     verify, re.S)
    assert loop, (name, 'WIC row loop must have no fixed-step increment')
    body = loop.group(1)
    assert 'std::min(rows, h - y)' in body, name
    assert body.index('CopyPixels(') < body.index('y += ' + step + ';'), name
    assert 'y += rows' not in body, name

# Check only the last iteration: the former fixed increment could wrap to zero.
for height in (1, 17, MASK - 1, MASK):
    for rows in (1, 2, 3, 7, 8192, 1 << 23):
        last_y = ((height - 1) // rows) * rows
        actual_rows = min(rows, height - last_y)
        assert 1 <= actual_rows <= rows
        assert last_y + actual_rows == height <= MASK
        assert ((last_y + actual_rows) & MASK) == height

last_y = MASK - 1
assert ((last_y + 2) & MASK) == 0       # Old loop repeats from row zero.
assert last_y + min(2, MASK - last_y) == MASK  # New loop reaches h and exits.
print('WIC strip advance: three Windows loops and UINT_MAX last-step arithmetic passed')
