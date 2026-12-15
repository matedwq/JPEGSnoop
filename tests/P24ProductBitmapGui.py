"""Actual product Bitmap integration evidence, with independent Linux replay.

run(exe, out, root) uses root as the owned fixture directory for sequential
reference/candidate runs. It imports P122 GUI primitives and actual export
actions, never the historical product/source inventory gate. All input is
addressed to verified windows of the launched process; no global input.
"""
from __future__ import annotations

import argparse
import ctypes as C
import hashlib
import json
import os
import shutil
import struct
import subprocess
import time
import traceback
from pathlib import Path, PurePosixPath


SOURCE = Path(__file__).resolve().parents[1]
REPORT = 'bitmap-gui.json'
SCHEMA = 'jpeg-snoop-p24-product-bitmap-v1'
SCOPE = ('Actual product EXE through addressed WM_COMMAND and common-dialog notifications; '
         'exact image-pane RGB, frozen TIFF output and PSD merged-image pixels. '
         'Physical keyboard/mouse routes and general decoder compatibility are outside this gate.')
CHANNELS = (('rgb', 'RGB\tAlt+1'), ('ycc', 'YCC\tAlt+2'), ('r', 'R\tAlt+3'),
            ('g', 'G\tAlt+4'), ('b', 'B\tAlt+5'), ('y', 'Y (grayscale)\tAlt+6'),
            ('cb', 'Cb\tAlt+7'), ('cr', 'Cr\tAlt+8'))
ZOOMS = (('0125', '12.5 %', 0.125), ('025', '25 %', 0.25), ('050', '50 %', 0.5),
         ('100', '100 %', 1.0), ('150', '150 %', 1.5), ('200', '200 %', 2.0),
         ('300', '300 %', 3.0), ('400', '400 %', 4.0), ('800', '800 %', 8.0))
GRID = 'MCU Grid\tCtrl+G'
SCAN = ('Decode Image', 'Full IDCT (AC+DC - slow)', 'No IDCT (DC only - fast)',
        'Histogram RGB', 'Histogram Y')
SCAN_DEFAULT = dict(zip(SCAN, (True, False, True, False, False)))
CAPTURES = (tuple('jpeg-channel-' + tag for tag, _ in CHANNELS)
            + tuple('jpeg-zoom-' + tag for tag, _, _ in ZOOMS)
            + ('jpeg-grid-on', 'jpeg-grid-off', 'jpeg-histograms', 'jpeg-full-idct',
               'jpeg-dc-restored', 'psd-raw', 'psd-packbits', 'jpeg-reopened'))
JPEG_SHA = '19bcaa9c56b61f56caff21f19bb216e3bb0bf09db2459e8449968353f917461b'
RGB_SHA = '6bdb833fc7e838f6bd73790f2bca502963116a6f3c775df95b2022c00de25491'
YCC_SHA = 'deb29aa1b3be264fdaa9ef59587a7ae587a3b3472af0941d20e2aa0930a26f56'
LIBTIFF_RGB_SHA = 'a1108e4807e3f87468395c4d7653ebc1f1e4476112a4ce49451b384f23bec93e'
DB_SHA = '473a63a798a476691dba4bb64f2c72b3b1f772c150c4e65b9cb5452c6d6c938c'
EXPORTS = {
    'manual-jpeg-ok.jpg': JPEG_SHA,
    'manual-jpeg-cancel-settings.jpg': JPEG_SHA,
    'manual-rgb8.tif': '7f22c9177a7918ebb6fa6a226cd3f9878af3850eab98a681767b6580f47965f3',
    'manual-rgb16.tif': 'a9682a1e1409f13443e226a41ed64556db34f4ec29fac08c5dd325bb6a9d6159',
    'manual-ycbcr8.tif': '07af4c1afd0a7e604bb23c37e0d2f8262d2da5250a91aa0cb4995f89c325da2b',
    'manual-tiff-cancel-format.tif': '7f22c9177a7918ebb6fa6a226cd3f9878af3850eab98a681767b6580f47965f3',
}
PSD_SIZE = (17, 13)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def file_info(path):
    raw = Path(path).read_bytes()
    return {'bytes': len(raw), 'sha256': sha(raw)}


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=True) + '\n', encoding='utf-8')


def inventory(root, exclude=()):
    root = Path(root)
    result = {}
    for path in sorted(root.rglob('*')):
        assert not path.is_symlink(), ('symlink in evidence', path)
        if path.is_file():
            name = path.relative_to(root).as_posix()
            if name not in exclude:
                result[name] = file_info(path)
    return result


def safe_file(root, name):
    rel = PurePosixPath(name)
    assert rel.parts and not rel.is_absolute() and '..' not in rel.parts and '.' not in rel.parts
    path = Path(root).joinpath(*rel.parts)
    assert path.is_file() and not path.is_symlink(), ('missing evidence file', name)
    return path


def machine(raw):
    assert len(raw) >= 64 and raw[:2] == b'MZ'
    at = struct.unpack_from('<I', raw, 60)[0]
    assert 64 <= at <= len(raw) - 24 and raw[at:at + 4] == b'PE\0\0'
    result = struct.unpack_from('<H', raw, at + 4)[0]
    assert result in (0x8664, 0xAA64)
    return result


def psd_rgb():
    width, height = PSD_SIZE
    result = bytearray()
    for y in range(height):
        for x in range(width):
            result.extend(((17 + y * 13) & 255 if x < 5 else (x * 29 + y * 7 + 31) & 255,
                           (73 + y * 17) & 255 if x < 3 else (x * 11 + y * 41 + 7) & 255,
                           (113 + y * 9) & 255 if 8 <= x < 13 else (x * 53 + y * 19 + 23) & 255))
    return bytes(result)


def packbits(row):
    result = bytearray()
    pos = 0
    while pos < len(row):
        end = pos + 1
        while end < len(row) and end - pos < 128 and row[end] == row[pos]:
            end += 1
        if end - pos >= 3:
            result.extend((257 - (end - pos), row[pos]))
            pos = end
            continue
        start = pos
        pos = end
        while pos < len(row) and pos - start < 128:
            end = pos + 1
            while end < len(row) and end - pos < 128 and row[end] == row[pos]:
                end += 1
            if end - pos >= 3:
                break
            pos = min(end, start + 128)
        result.append(pos - start - 1)
        result.extend(row[start:pos])
    return bytes(result)


def psd_bytes(compressed):
    width, height = PSD_SIZE
    rgb = psd_rgb()
    header = b'8BPS' + struct.pack('>H', 1) + b'\0' * 6
    header += struct.pack('>HIIHH', 3, height, width, 8, 3) + b'\0' * 12
    rows = [bytes(rgb[(y * width + x) * 3 + c] for x in range(width))
            for c in range(3) for y in range(height)]
    if not compressed:
        return header + b'\0\0' + b''.join(rows)
    encoded = [packbits(row) for row in rows]
    return (header + b'\0\1' + b''.join(struct.pack('>H', len(row)) for row in encoded)
            + b''.join(encoded))


def crop(raw, width, height, box):
    x, y, w, h = box
    assert all(type(v) is int for v in box) and 0 <= x < width and 0 <= y < height
    assert w > 0 and h > 0 and x + w <= width and y + h <= height
    assert len(raw) == width * height * 3
    return b''.join(raw[((y + row) * width + x) * 3:((y + row) * width + x + w) * 3]
                    for row in range(h))


def tiff_strip(raw, bits, photometric):
    """Strict bounded parser for the frozen big-endian single-strip TIFFs."""
    assert raw[:8] == b'MM\x00\x2a\x00\x00\x00\x08' and len(raw) >= 14
    count = struct.unpack_from('>H', raw, 8)[0]
    end = 10 + 12 * count + 4
    assert 1 <= count <= 32 and end <= len(raw)
    assert struct.unpack_from('>I', raw, end - 4)[0] == 0
    tags = {}
    regions = []
    sizes = {3: 2, 4: 4, 5: 8}
    for i in range(count):
        pos = 10 + 12 * i
        tag, kind, n = struct.unpack_from('>HHI', raw, pos)
        assert tag not in tags and kind in sizes and 0 < n <= 64
        size = sizes[kind] * n
        at = pos + 8 if size <= 4 else struct.unpack_from('>I', raw, pos + 8)[0]
        assert at + size <= len(raw)
        if size > 4:
            assert at >= end
            regions.append((at, at + size))
        if kind == 5:
            values = [list(struct.unpack_from('>II', raw, at + j * 8)) for j in range(n)]
            assert all(v[1] > 0 for v in values)
        else:
            values = list(struct.unpack_from('>' + ('H' if kind == 3 else 'I') * n, raw, at))
        tags[tag] = values
    for tag, value in {256: [64], 257: [48], 258: [bits] * 3, 259: [1], 262: [photometric],
                       274: [1], 277: [3], 278: [48], 284: [1]}.items():
        assert tags.get(tag) == value, ('TIFF tag', tag, tags.get(tag), value)
    assert len(tags[273]) == len(tags[279]) == 1
    at, length = tags[273][0], tags[279][0]
    assert length == 64 * 48 * 3 * (bits // 8) and at >= end and at + length == len(raw)
    for i, (a, b) in enumerate(regions):
        assert b <= at
        for c, d in regions[i + 1:]:
            assert b <= c or d <= a, 'overlapping TIFF values'
    if photometric == 6:
        assert tags[530] == [1, 1] and tags[531] == [1]
        assert tags[529] == [[299, 1000], [587, 1000], [114, 1000]]
        assert tags[532] == [[0, 1], [255, 1], [0, 1], [255, 1], [0, 1], [255, 1]]
    return raw[at:at + length]


def expected_capture_state(name):
    state = {'channel': CHANNELS[0][1], 'zoom': '100 %', 'grid': False, 'scan': SCAN_DEFAULT.copy()}
    for tag, label in CHANNELS:
        if name == 'jpeg-channel-' + tag:
            state['channel'] = label
    for tag, label, _ in ZOOMS:
        if name == 'jpeg-zoom-' + tag:
            state['zoom'] = label
    if name == 'jpeg-grid-on':
        state['grid'] = True
    if name == 'jpeg-histograms':
        state['scan']['Histogram RGB'] = state['scan']['Histogram Y'] = True
    if name == 'jpeg-full-idct':
        state['scan'][SCAN[1]], state['scan'][SCAN[2]] = True, False
    return state


def verify(out):
    """Recompute the complete saved evidence, without Windows or trusted PASS rows."""
    from PIL import Image

    out = Path(out)
    report = json.loads((out / REPORT).read_text(encoding='utf-8'))
    assert report['schema'] == SCHEMA and report['scope'] == SCOPE and report['status'] == 'PASS'
    assert report['files'] == inventory(out, (REPORT,)), 'artifact inventory differs'
    assert len(report['files']) < 250 and sum(v['bytes'] for v in report['files'].values()) < 512 * 1024 * 1024
    exe = safe_file(out, 'product.exe').read_bytes()
    assert report['executable'] == {**file_info(out / 'product.exe'), 'machine': machine(exe)}
    assert report['process_exit'] == 0
    assert report['cleanup'] == {'owned_profile_removed': True, 'owned_fixture_removed': True}
    assert report['settings_before'] == report['settings_after']
    assert report['settings_before']['channel'] == CHANNELS[0][1]
    assert report['settings_before']['zoom'] in [label for _, label, _ in ZOOMS]
    assert report['settings_before']['grid'] is False
    assert report['settings_before']['scan'] == SCAN_DEFAULT
    setup = report['geometry_setup']
    assert setup['method'] == 'addressed_splitter_drag' and setup['target_image_height'] == 480
    for phase in ('before', 'after'):
        observed = setup[phase]
        assert set(observed) == {'frame', 'splitter', 'splitter_client', 'upper', 'image', 'image_client'}
        for coordinates in observed.values():
            assert len(coordinates) == 4 and all(type(v) is int for v in coordinates)
            assert coordinates[2] > coordinates[0] and coordinates[3] > coordinates[1]
        assert observed['splitter_client'][:2] == observed['image_client'][:2] == [0, 0]
    for point in (setup['drag_start'], setup['drag_end']):
        assert len(point) == 2 and all(type(v) is int and 0 <= v < 32768 for v in point)
    assert setup['after']['image_client'][2] >= 620 and setup['after']['image_client'][3] >= 430
    expected_inputs = {
        'p122-fixture.jpg': JPEG_SHA, 'merged-raw.psd': sha(psd_bytes(False)),
        'merged-packbits.psd': sha(psd_bytes(True)), 'db/JPEGsnoop_db.dat': DB_SHA,
    }
    assert report['inputs_before'] == report['inputs_after']
    assert set(report['inputs_before']) == set(expected_inputs)
    for name, expected in expected_inputs.items():
        path = safe_file(out, 'inputs/' + name)
        assert sha(path.read_bytes()) == expected
        assert report['inputs_before'][name] == file_info(path)
    assert (out / 'inputs/merged-raw.psd').read_bytes() == psd_bytes(False)
    assert (out / 'inputs/merged-packbits.psd').read_bytes() == psd_bytes(True)
    for name, expected in EXPORTS.items():
        assert sha(safe_file(out, name).read_bytes()) == expected, ('frozen product export', name)
    rgb = tiff_strip((out / 'manual-rgb8.tif').read_bytes(), 8, 2)
    rgb16 = tiff_strip((out / 'manual-rgb16.tif').read_bytes(), 16, 2)
    ycc = tiff_strip((out / 'manual-ycbcr8.tif').read_bytes(), 8, 6)
    canceled = tiff_strip((out / 'manual-tiff-cancel-format.tif').read_bytes(), 8, 2)
    assert sha(rgb) == RGB_SHA and sha(ycc) == YCC_SHA
    assert rgb16[::2] == rgb and not any(rgb16[1::2]) and canceled == rgb
    assert (out / 'manual-tiff-cancel-format.tif').read_bytes() == (out / 'manual-rgb8.tif').read_bytes()
    assert report['exports'] == {name: file_info(out / name) for name in EXPORTS}
    with Image.open(out / 'manual-rgb8.tif') as im:
        im.load()
        assert im.size == (64, 48) and im.convert('RGB').tobytes() == rgb
    with Image.open(out / 'tiff-ycbcr-libtiff.png') as im:
        im.load()
        assert im.size == (64, 48) and sha(im.convert('RGB').tobytes()) == LIBTIFF_RGB_SHA
    decoder = json.loads((out / 'tiff-ycbcr-decode.json').read_text(encoding='utf-8'))
    assert decoder['payload_sha256'] == YCC_SHA
    assert decoder['actual_libtiff']['status'] == 'PASS'
    assert decoder['actual_libtiff']['rgb_sha256'] == LIBTIFF_RGB_SHA
    assert report['ycbcr_default_decoder'] == decoder['actual_raw']['status']
    if decoder['actual_raw']['status'] == 'FAIL':
        assert decoder['control_raw']['status'] == 'FAIL'
        assert decoder['actual_raw']['error'] == decoder['control_raw']['error'] == 'image file is truncated (0 bytes not processed)'
    else:
        assert decoder['actual_raw']['status'] == 'PASS'
        assert decoder['actual_raw']['rgb_sha256'] == LIBTIFF_RGB_SHA

    assert list(report['captures']) == list(CAPTURES), 'missing, extra or reordered capture'
    pixels = {}
    regions = {}
    for name, observation in report['captures'].items():
        assert observation['state'] == expected_capture_state(name), ('capture menu state', name)
        geometry = observation['geometry']
        assert set(geometry) == {'client', 'window', 'dpi', 'scroll', 'control_id'}
        assert geometry['control_id'] == 0xE910 and geometry['scroll'] == [0, 0]
        width, height = geometry['client'][2:]
        assert geometry['client'][:2] == [0, 0] and 620 <= width <= 4096 and 430 <= height <= 4096
        assert 48 <= geometry['dpi'] <= 768
        assert len(geometry['window']) == 4 and geometry['window'][2] > geometry['window'][0]
        assert geometry['window'][3] > geometry['window'][1]
        assert geometry['client'] == setup['after']['image_client']
        assert geometry['window'] == setup['after']['image']
        raw = safe_file(out, 'captures/' + name + '.rgb').read_bytes()
        repeat = safe_file(out, 'captures/' + name + '.repeat.rgb').read_bytes()
        assert len(raw) == width * height * 3 and raw == repeat, ('unstable pixels', name)
        assert observation['rgb'] == file_info(out / ('captures/' + name + '.rgb'))
        assert observation['repeat_rgb'] == file_info(out / ('captures/' + name + '.repeat.rgb'))
        assert observation['stable_samples'] == 2 and 2 <= observation['capture_attempts'] <= 16
        with Image.open(out / ('captures/' + name + '.png')) as im:
            im.load()
            assert im.mode == 'RGB' and im.size == (width, height) and im.tobytes() == raw
        pixels[name] = raw
        regions[name] = {}
        expected_regions = {'image'} | ({'histogram-rgb', 'histogram-y'} if name == 'jpeg-histograms' else set())
        assert set(observation['regions']) == expected_regions
        for region_name, region in observation['regions'].items():
            region_raw = crop(raw, width, height, region['box'])
            path = out / ('captures/' + name + '.' + region_name + '.rgb')
            assert path.read_bytes() == region_raw and region['rgb'] == file_info(path)
            regions[name][region_name] = region_raw
        dimensions = PSD_SIZE if name.startswith('psd-') else (64, 48)
        scale = next(value for _, label, value in ZOOMS if label == observation['state']['zoom'])
        assert observation['regions']['image']['box'] == [10, 30, int(dimensions[0] * scale), int(dimensions[1] * scale)]
        if name.startswith('psd-'):
            assert regions[name]['image'] == psd_rgb(), ('known PSD pixels', name)
        elif observation['state']['channel'] == CHANNELS[0][1] and scale == 1 and not observation['state']['grid'] and not observation['state']['scan'][SCAN[1]]:
            assert regions[name]['image'] == rgb, ('known JPEG DC RGB pixels', name)
    assert regions['jpeg-full-idct']['image'] != rgb, 'Full IDCT did not change the DC-only fixture'
    assert regions['jpeg-grid-on']['image'] != regions['jpeg-grid-off']['image'], 'MCU grid was not rendered'
    histogram = report['captures']['jpeg-histograms']['regions']
    assert histogram['histogram-rgb']['box'] == [10, 108, 128, 90]
    assert histogram['histogram-y']['box'] == [10, 228, 512, 30]
    colors = lambda data: set(zip(data[::3], data[1::3], data[2::3]))
    assert colors(regions['jpeg-histograms']['histogram-rgb']) == {(0, 0, 0), (255, 0, 0), (0, 255, 0), (0, 0, 255)}
    assert colors(regions['jpeg-histograms']['histogram-y']) == {(0, 0, 0), (255, 255, 0)}
    required_analysis = ('jpeg-opened', 'jpeg-histograms', 'jpeg-full-idct', 'jpeg-dc-restored',
                         'psd-raw', 'psd-packbits', 'jpeg-reopened')
    assert list(report['analysis']) == list(required_analysis)
    for name in required_analysis:
        text = (out / ('analysis/' + name + '.txt')).read_text(encoding='utf-8')
        assert report['analysis'][name] == file_info(out / ('analysis/' + name + '.txt'))
        if name.startswith('psd-'):
            assert '*** Photoshop PSD File Decoding ***' in text and 'Image data decode complete:' in text
            assert 'ERROR: There was a problem during decode.' not in text
        else:
            assert all(v in text for v in ('Marker: SOI', 'Marker: SOF0', 'Marker: EOI', 'Image Size = 64 x 48'))
    assert report['commands'] and all(set(row) == {'path', 'label', 'id'} and type(row['id']) is int and row['id'] > 0 for row in report['commands'])
    return {'status': 'PASS', 'captures': len(CAPTURES), 'stable_raw_images': 2 * len(CAPTURES),
            'jpeg_channels': len(CHANNELS), 'jpeg_zooms': len(ZOOMS), 'histograms': 2,
            'psd_inputs': 2, 'product_exports': len(EXPORTS), 'rgb8_strip_sha256': sha(rgb),
            'psd_rgb_sha256': sha(psd_rgb()), 'ycbcr_default_decoder': report['ycbcr_default_decoder']}


def compare(reference, candidate):
    """Require exact same-host evidence; no image masks or pixel tolerances."""
    left, right = Path(reference), Path(candidate)
    a = verify(left)
    b = verify(right)
    assert a == b, ('functional replay differs', a, b)
    ar = json.loads((left / REPORT).read_text(encoding='utf-8'))
    br = json.loads((right / REPORT).read_text(encoding='utf-8'))
    assert ar['executable']['machine'] == br['executable']['machine']
    for field in ('fixture_path', 'inputs_before', 'inputs_after', 'settings_before', 'settings_after',
                  'geometry_setup', 'commands', 'process_exit', 'cleanup', 'exports'):
        assert ar[field] == br[field], ('functional field differs', field)
    for name in CAPTURES:
        # Sampling attempts describe settling time, not the captured view.
        # Both independently saved final samples must be byte-identical.
        for field in ('state', 'geometry', 'rgb', 'repeat_rgb', 'stable_samples', 'regions'):
            assert ar['captures'][name][field] == br['captures'][name][field], ('capture metadata differs', name, field)
        for suffix in ('.rgb', '.repeat.rgb', '.png'):
            assert (left / ('captures/' + name + suffix)).read_bytes() == (right / ('captures/' + name + suffix)).read_bytes(), ('exact capture differs', name, suffix)
        for region in ar['captures'][name]['regions']:
            filename = 'captures/' + name + '.' + region + '.rgb'
            assert (left / filename).read_bytes() == (right / filename).read_bytes(), ('region pixels differ', name, region)
    for name in EXPORTS:
        assert (left / name).read_bytes() == (right / name).read_bytes(), ('export bytes differ', name)
    return {**a, 'comparison': 'EXACT', 'policy': 'Complete image-client geometry and all RGB bytes; no masks or tolerance.'}


def run(exe, out, root):
    assert os.name == 'nt' and os.environ.get('GITHUB_ACTIONS') == 'true'
    assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    import winreg
    from ctypes import wintypes as W
    from PIL import Image
    import P122RuntimeBaseline as g

    exe, out, root = (Path(p).resolve() for p in (exe, out, root))
    assert exe.is_file() and not out.exists() and not root.exists(), 'fresh owned fixture/report paths required'
    assert root != out and root not in out.parents and out not in root.parents
    out.mkdir(parents=True)
    for name in ('inputs', 'captures', 'analysis'):
        (out / name).mkdir()
    shutil.copyfile(exe, out / 'product.exe')
    exe_raw = (out / 'product.exe').read_bytes()
    exe_machine = machine(exe_raw)
    assert os.environ.get('RUNNER_ARCH') == {0x8664: 'X64', 0xAA64: 'ARM64'}[exe_machine]
    report = {'schema': SCHEMA, 'scope': SCOPE, 'status': 'RUNNING', 'fixture_path': str(root),
              'executable': {**file_info(out / 'product.exe'), 'machine': exe_machine},
              'captures': {}, 'analysis': {}, 'commands': []}
    legacy = {'states': {}, 'actions': []}
    proc = None
    frame = None
    created_profile = False
    created_fixture = False
    completed = False
    cleanup_errors = []
    expected_inputs = None
    advapi = C.WinDLL('advapi32', use_last_error=True)
    create_key = g.api(advapi, 'RegCreateKeyExW', W.LONG, W.HKEY, W.LPCWSTR, W.DWORD,
                       W.LPWSTR, W.DWORD, W.DWORD, C.c_void_p, C.POINTER(W.HKEY), C.POINTER(W.DWORD))
    close_key = g.api(advapi, 'RegCloseKey', W.LONG, W.HKEY)
    redraw = g.api(g.U, 'RedrawWindow', W.BOOL, W.HWND, C.c_void_p, W.HANDLE, W.UINT)
    scroll_pos = g.api(g.U, 'GetScrollPos', C.c_int, W.HWND, C.c_int)
    screen_to_client = g.api(g.U, 'ScreenToClient', W.BOOL, W.HWND, C.POINTER(W.POINT))

    class GuiInfo(C.Structure):
        _fields_ = [('size', W.DWORD), ('flags', W.DWORD), ('active', W.HWND),
                    ('focus', W.HWND), ('capture', W.HWND), ('menu_owner', W.HWND),
                    ('move_size', W.HWND), ('caret', W.HWND), ('caret_rect', W.RECT)]

    gui_info = g.api(g.U, 'GetGUIThreadInfo', W.BOOL, W.DWORD, C.POINTER(GuiInfo))

    def own(hwnd):
        assert proc is not None and proc.poll() is None, ('product exited', None if proc is None else proc.returncode)
        pid = W.DWORD()
        assert g.pidof(hwnd, C.byref(pid)) and pid.value == proc.pid, 'foreign or destroyed window'
        return hwnd

    def popup(*labels):
        own(frame)
        menu = g.menu(frame)
        for label in labels:
            rows = g.menurows(menu)
            positions = [i for i, row in enumerate(rows) if row['text'] == label and 'children' in row]
            assert len(positions) == 1, (label, positions)
            index = positions[0]
            menu = g.submenu(menu, index)
            assert menu
            g.message(frame, 0x117, menu, index)
        return g.menurows(menu)

    def entry(path, label):
        matches = [row for row in popup(*path) if row['text'] == label and row['id'] is not None]
        assert len(matches) == 1, (path, label, matches)
        return matches[0]

    def invoke(path, label):
        row = entry(path, label)
        assert not row['state'] & 3 and g.enabled(own(frame)), ('disabled command', label)
        g.message(frame, 0x111, row['id'])
        g.message(frame, 0)
        report['commands'].append({'path': list(path), 'label': label, 'id': row['id']})

    def checked(path, label):
        return bool(entry(path, label)['state'] & 8)

    def toggle(path, label, want):
        if checked(path, label) != want:
            invoke(path, label)
        assert checked(path, label) == want, ('toggle failed', label, want)

    def select(group, label):
        invoke(('&View', group), label)
        assert checked(('&View', group), label)

    def selected(group, labels):
        result = [label for label in labels if checked(('&View', group), label)]
        assert len(result) == 1, (group, result)
        return result[0]

    def state():
        return {'channel': selected('Image Chan', [label for _, label in CHANNELS]),
                'zoom': selected('Image Zoom', [label for _, label, _ in ZOOMS]),
                'grid': checked(('&View', 'Overlays'), GRID),
                'scan': {label: checked(('&Options', 'Scan Segment'), label) for label in SCAN}}

    def dialog(caption):
        return next((w for w in g.owned(proc.pid) if g.visible(w) and g.txt(g.klass, w) == '#32770'
                     and g.txt(g.title, w) == caption), None)

    def analysis(name, psd=False):
        text = g.full_analysis_text(own(frame))
        if psd:
            assert '*** Photoshop PSD File Decoding ***' in text and 'Image data decode complete:' in text
            assert 'ERROR: There was a problem during decode.' not in text
        else:
            assert all(v in text for v in ('Marker: SOI', 'Marker: SOF0', 'Marker: EOI', 'Image Size = 64 x 48'))
        path = out / ('analysis/' + name + '.txt')
        path.write_text(text, encoding='utf-8')
        report['analysis'][name] = file_info(path)

    def open_image(path, name, first=False, psd=False):
        caption = 'Open Image / Video file'
        row = entry(('&File',), '&Open Image...\tCtrl+O')
        assert not row['state'] & 3 and g.enabled(own(frame))
        assert g.post(frame, 0x111, row['id'], 0)
        report['commands'].append({'path': ['&File'], 'label': '&Open Image...\tCtrl+O', 'id': row['id']})
        window = g.wait(lambda: dialog(caption), caption, 30)
        own(window)
        assert not g.enabled(frame)
        edit = g.wait(lambda: g.filename_edit(window), 'verified Open filename edit', 15)
        own(edit)
        buffer = C.create_unicode_buffer(str(path))
        assert g.message(edit, 0x000C, 0, C.addressof(buffer))
        assert g.child_text(edit) == str(path)
        ok = g.getdlgitem(window, 1)
        own(ok)
        assert g.visible(ok) and g.enabled(ok) and g.txt(g.klass, ok).lower() == 'button'
        assert g.post(window, 0x111, 1, ok)
        g.wait(lambda: not dialog(caption), 'Open dialog closed', 45)
        if first:
            g.accept_default_decode_note(frame, proc, out, legacy)
        g.wait(lambda: g.enabled(frame), 'main enabled after Open', 45)
        g.message(frame, 0)
        assert not [w for w in g.owned(proc.pid) if g.visible(w) and g.txt(g.klass, w) == '#32770']
        assert 'Filename: [' + str(path) + ']' in g.full_analysis_text(frame)
        analysis(name, psd)

    def pane():
        children = [w for w in g.collect(g.enumchild, own(frame)) if g.visible(w) and g.controlid(w) == 0xE910]
        assert len(children) == 1, ('image splitter pane count', len(children))
        return own(children[0])

    def prepare_image_geometry():
        # Hosted Windows can clamp even a programmatic frame resize to the
        # desktop's maximum tracking size. Use the product's real splitter
        # interaction, then independently measure the resulting image client.
        image_window = pane()
        splitter = own(g.parentwindow(image_window))
        assert g.controlid(splitter) == 0xE900 and g.parentwindow(splitter) == frame
        uppers = [w for w in g.collect(g.enumchild, splitter)
                  if g.parentwindow(w) == splitter and g.controlid(w) == 0xE900 and g.visible(w)]
        assert len(uppers) == 1, ('upper splitter pane count', len(uppers))
        upper = own(uppers[0])

        def measured():
            return {'frame': g.coords(g.rect, own(frame)), 'splitter': g.coords(g.rect, own(splitter)),
                    'splitter_client': g.coords(g.client, splitter), 'upper': g.coords(g.rect, own(upper)),
                    'image': g.coords(g.rect, own(image_window)), 'image_client': g.coords(g.client, image_window)}

        before = measured()
        setup = {'method': 'addressed_splitter_drag', 'target_image_height': 480, 'before': before}
        report['geometry_setup'] = setup
        top, bottom = before['upper'], before['image']
        assert 2 <= bottom[1] - top[3] <= 32, ('splitter bar gap', top, bottom)
        start_x = (max(top[0], bottom[0]) + min(top[2], bottom[2])) // 2
        start_y = (top[3] + bottom[1]) // 2
        end_y = start_y - (setup['target_image_height'] - before['image_client'][3])
        assert top[1] + 64 <= end_y < bottom[3] - 430, ('insufficient splitter height', before, end_y)

        def point(x, y):
            value = W.POINT(x, y)
            assert screen_to_client(splitter, C.byref(value))
            assert 0 <= value.x < 32768 and 0 <= value.y < 32768
            return [value.x, value.y]

        start, end = point(start_x, start_y), point(start_x, end_y)
        setup.update({'drag_start': start, 'drag_end': end})
        thread = g.pidof(splitter, None)
        assert thread

        def captured():
            info = GuiInfo()
            info.size = C.sizeof(info)
            assert gui_info(thread, C.byref(info)), ('splitter thread state', C.get_last_error())
            return info.capture

        lparam = lambda value: value[0] | (value[1] << 16)
        assert not captured(), 'unexpected mouse capture before splitter setup'
        try:
            # Posting avoids waiting inside a possible MFC tracking loop.
            # Every input message addresses the verified owned splitter.
            assert g.post(own(splitter), 0x0201, 1, lparam(start))  # WM_LBUTTONDOWN
            g.wait(lambda: captured() == splitter, 'real splitter capture', 10)
            assert g.post(own(splitter), 0x0200, 1, lparam(end))  # WM_MOUSEMOVE
            assert g.post(own(splitter), 0x0202, 0, lparam(end))  # WM_LBUTTONUP
            g.wait(lambda: captured() != splitter, 'splitter drag completed', 10)
            g.message(frame, 0)
        finally:
            if proc.poll() is None and g.iswindow(splitter) and captured() == splitter:
                g.post(splitter, 0x001F, 0, 0)  # WM_CANCELMODE, only our outstanding drag
        setup['after'] = measured()
        client = setup['after']['image_client']
        assert client[:2] == [0, 0] and 620 <= client[2] <= 4096 and 430 <= client[3] <= 4096, ('prepared image client dimensions', setup)

    def capture_once(window):
        own(window)
        client = g.coords(g.client, window)
        width, height = client[2:]
        assert client[:2] == [0, 0] and 620 <= width <= 4096 and 430 <= height <= 4096, ('image client dimensions', client)
        geometry = {'client': client, 'window': g.coords(g.rect, window), 'dpi': g.dpi(window),
                    'scroll': [scroll_pos(window, 0), scroll_pos(window, 1)], 'control_id': g.controlid(window)}
        assert geometry['scroll'] == [0, 0]
        dc = g.compatible(None)
        assert dc
        bitmap = old = None
        try:
            bits = C.c_void_p()
            info = g.BI(C.sizeof(g.BI), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
            bitmap = g.dib(dc, C.byref(info), 0, C.byref(bits), None, 0)
            assert bitmap and bits.value
            old = g.select(dc, bitmap)
            assert old and old != C.c_void_p(-1).value
            C.memset(bits, 0, width * height * 4)
            assert g.printwindow(window, dc, 1), ('PrintWindow image client', C.get_last_error())
            assert g.flush()
            image = Image.frombytes('RGB', (width, height), C.string_at(bits, width * height * 4), 'raw', 'BGRX')
            return geometry, image.tobytes()
        finally:
            if old and old != C.c_void_p(-1).value:
                g.select(dc, old)
            if bitmap:
                assert g.delete(bitmap)
            assert g.deletedc(dc)

    def capture(name, dimensions=(64, 48)):
        assert name in CAPTURES and name not in report['captures']
        actual = state()
        assert actual == expected_capture_state(name), ('unexpected product state', name, actual)
        window = pane()
        g.message(window, 0x114, 6)  # WM_HSCROLL, SB_LEFT
        g.message(window, 0x115, 6)  # WM_VSCROLL, SB_TOP
        previous = None
        for attempt in range(1, 17):
            own(window)
            assert redraw(window, None, None, 0x185)  # invalidate, erase, all children, update now
            g.message(frame, 0)
            current = capture_once(window)
            if previous is not None and current == previous:
                break
            previous = current
            time.sleep(0.1)
        else:
            raise AssertionError(('image client never settled', name))
        geometry, raw = current
        assert previous is not None
        width, height = geometry['client'][2:]
        prefix = out / ('captures/' + name)
        raw_path = Path(str(prefix) + '.rgb')
        repeated_path = Path(str(prefix) + '.repeat.rgb')
        raw_path.write_bytes(previous[1])
        repeated_path.write_bytes(raw)
        Image.frombytes('RGB', (width, height), raw).save(Path(str(prefix) + '.png'))
        scale = next(value for _, label, value in ZOOMS if label == actual['zoom'])
        boxes = {'image': [10, 30, int(dimensions[0] * scale), int(dimensions[1] * scale)]}
        if name == 'jpeg-histograms':
            boxes.update({'histogram-rgb': [10, 108, 128, 90], 'histogram-y': [10, 228, 512, 30]})
        regions = {}
        for region, box in boxes.items():
            raw_region = crop(raw, width, height, box)
            path = Path(str(prefix) + '.' + region + '.rgb')
            path.write_bytes(raw_region)
            regions[region] = {'box': box, 'rgb': file_info(path)}
        report['captures'][name] = {'state': actual, 'geometry': geometry,
                                    'rgb': file_info(raw_path), 'repeat_rgb': file_info(repeated_path),
                                    'stable_samples': 2, 'capture_attempts': attempt, 'regions': regions}
        for region in boxes:
            raw_region = Path(str(prefix) + '.' + region + '.rgb').read_bytes()
            if name.startswith('psd-'):
                assert raw_region == psd_rgb(), ('known PSD RGB mismatch', name)
            if (region == 'image' and dimensions == (64, 48) and actual['channel'] == CHANNELS[0][1]
                    and scale == 1 and not actual['grid'] and not actual['scan'][SCAN[1]]):
                assert sha(raw_region) == RGB_SHA, ('known JPEG DC RGB mismatch', name, sha(raw_region))
        print('Bitmap GUI observed ' + name, flush=True)

    def reprocess(name):
        invoke(('&File',), 'Reprocess File\tCtrl+R')
        g.wait(lambda: g.enabled(frame), 'reprocess completed', 30)
        g.message(frame, 0)
        analysis(name)

    def input_inventory():
        assert expected_inputs is not None
        return {name: file_info(root / name) for name in expected_inputs}

    try:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, g.REG):
                pass
        except FileNotFoundError:
            pass
        else:
            raise AssertionError('existing JPEGsnoop profile: refuse to touch')
        key, disposition = W.HKEY(), W.DWORD()
        status = create_key(W.HKEY(-2147483647), g.REG, 0, None, 0,
                            winreg.KEY_READ | winreg.KEY_WRITE, None, C.byref(key), C.byref(disposition))
        assert status == 0, ('RegCreateKeyExW', status)
        try:
            assert disposition.value == 1, 'profile appeared concurrently: refuse ownership'
            created_profile = True
        finally:
            assert close_key(key) == 0
        root.mkdir(parents=True, exist_ok=False)
        created_fixture = True
        (root / 'db').mkdir()
        g.seed_database(SOURCE, root / 'db')
        image = Image.new('RGB', (64, 48))
        image.putdata([((x * 3) % 256, (y * 5) % 256, ((x + y) * 2) % 256) for y in range(48) for x in range(64)])
        image.save(root / 'p122-fixture.jpg', format='JPEG', quality=90, subsampling=0, progressive=False)
        assert sha((root / 'p122-fixture.jpg').read_bytes()) == JPEG_SHA
        (root / 'merged-raw.psd').write_bytes(psd_bytes(False))
        (root / 'merged-packbits.psd').write_bytes(psd_bytes(True))
        expected_inputs = inventory(root)
        report['inputs_before'] = expected_inputs
        for name in expected_inputs:
            destination = out / ('inputs/' + name)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / name, destination)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG + r'\General') as key:
            for name, value in (('EulaAccepted', 1), ('UpdateAuto', 0), ('DbSubmitNet', 0)):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
            winreg.SetValueEx(key, 'UserDbPath', 0, winreg.REG_SZ, str(root / 'db') + '\\')
        proc = subprocess.Popen([str(exe)], cwd=root)

        def find_frame():
            assert proc.poll() is None, ('startup exit', proc.returncode)
            return next((w for w in g.owned(proc.pid) if g.visible(w) and g.menu(w)
                         and [row['text'] for row in g.menurows(g.menu(w))] == g.ROOTS), None)

        frame = g.wait(find_frame, 'Bitmap product main frame', 60)
        assert g.move(frame, None, 40, 40, 1000, 2100, 0x0004 | 0x0010)
        g.message(frame, 0)
        open_image(root / 'p122-fixture.jpg', 'jpeg-opened', first=True)
        prepare_image_geometry()
        report['settings_before'] = state()
        assert report['settings_before']['scan'] == SCAN_DEFAULT and not report['settings_before']['grid']
        select('Image Zoom', '100 %')
        for tag, label in CHANNELS:
            select('Image Chan', label)
            capture('jpeg-channel-' + tag)
        select('Image Chan', CHANNELS[0][1])
        for tag, label, _ in ZOOMS:
            select('Image Zoom', label)
            capture('jpeg-zoom-' + tag)
        select('Image Zoom', '100 %')
        for want, label in ((True, 'jpeg-grid-on'), (False, 'jpeg-grid-off')):
            toggle(('&View', 'Overlays'), GRID, want)
            capture(label)
        for label in ('Histogram RGB', 'Histogram Y'):
            toggle(('&Options', 'Scan Segment'), label, True)
        reprocess('jpeg-histograms')
        select('Image Zoom', '100 %')
        capture('jpeg-histograms')
        for label in ('Histogram Y', 'Histogram RGB'):
            toggle(('&Options', 'Scan Segment'), label, False)
        toggle(('&Options', 'Scan Segment'), SCAN[1], True)
        reprocess('jpeg-full-idct')
        select('Image Zoom', '100 %')
        capture('jpeg-full-idct')
        toggle(('&Options', 'Scan Segment'), SCAN[2], True)
        reprocess('jpeg-dc-restored')
        select('Image Zoom', '100 %')
        capture('jpeg-dc-restored')

        # This helper drives actual product JPEG/TIFF dialogs, writes the
        # real files and checks the frozen hashes, raw strips and cancel
        # behavior. Its historical top-level inventory gate is not called.
        g.actual_export_actions(frame, proc, root, out, legacy, SOURCE)
        report['exports'] = {name: file_info(out / name) for name in EXPORTS}
        report['ycbcr_default_decoder'] = legacy['manual_exports']['ycbcr_decoder']['actual_raw']['status']
        for filename, label in (('merged-raw.psd', 'psd-raw'), ('merged-packbits.psd', 'psd-packbits')):
            open_image(root / filename, label, psd=True)
            select('Image Zoom', '100 %')
            capture(label, PSD_SIZE)
        open_image(root / 'p122-fixture.jpg', 'jpeg-reopened')
        select('Image Zoom', '100 %')
        capture('jpeg-reopened')
        select('Image Chan', report['settings_before']['channel'])
        select('Image Zoom', report['settings_before']['zoom'])
        report['settings_after'] = state()
        assert report['settings_after'] == report['settings_before'], 'menu settings not restored'
        report['inputs_after'] = input_inventory()
        assert report['inputs_after'] == expected_inputs, 'source/database bytes changed'
        assert g.post(own(frame), 0x10, 0, 0)
        proc.wait(timeout=45)
        report['process_exit'] = proc.returncode
        assert proc.returncode == 0
        assert input_inventory() == expected_inputs, 'shutdown changed source/database bytes'
        expected_files = set(expected_inputs) | {'manual-exports/' + name.removeprefix('manual-') for name in EXPORTS}
        assert set(inventory(root)) == expected_files, ('unexpected fixture files', sorted(inventory(root)))
        completed = True
    except Exception:
        report['error'] = traceback.format_exc()
        if proc is not None and proc.poll() is None:
            try:
                save(out / 'failure-windows.json', g.startup_windows(proc.pid))
                if frame is not None:
                    report['failure_capture'] = g.capture(own(frame), out, 'failure-main')
            except Exception as exc:
                report['window_diagnostic_error'] = repr(exc)
        raise
    finally:
        if proc is not None and proc.poll() is None:
            try:
                proc.kill()
                proc.wait(timeout=10)
            except Exception as exc:
                cleanup_errors.append('process: ' + repr(exc))
        if created_profile:
            try:
                g.erase(g.REG)
                created_profile = False
            except Exception as exc:
                cleanup_errors.append('owned profile: ' + repr(exc))
        if created_fixture:
            try:
                if expected_inputs is not None:
                    report['inputs_after'] = input_inventory()
                    assert report['inputs_after'] == expected_inputs, 'owned input changed before cleanup'
                shutil.rmtree(root)
                created_fixture = False
            except Exception as exc:
                cleanup_errors.append('owned fixture: ' + repr(exc))
        report['cleanup'] = {'owned_profile_removed': not created_profile, 'owned_fixture_removed': not created_fixture}
        if cleanup_errors:
            report['cleanup_errors'] = cleanup_errors
        report['status'] = 'PASS' if completed and not cleanup_errors else 'FAIL'
        save(out / 'legacy-gui-observations.json', legacy)
        report['files'] = inventory(out, (REPORT,))
        save(out / REPORT, report)
    assert not cleanup_errors, cleanup_errors
    try:
        verify(out)
    except Exception:
        report['status'] = 'FAIL'
        report['error'] = traceback.format_exc()
        save(out / REPORT, report)
        raise
    return report


def self_test():
    """Offline fixture/codec checks; no product qualification is claimed."""
    width, height = PSD_SIZE
    rgb = psd_rgb()
    literal_packets = repeated_packets = 0
    for compressed in (False, True):
        raw = psd_bytes(compressed)
        assert raw[:4] == b'8BPS' and struct.unpack_from('>HIIHH', raw, 12) == (3, height, width, 8, 3)
        assert raw[26:38] == b'\0' * 12 and struct.unpack_from('>H', raw, 38)[0] == int(compressed)
        if not compressed:
            planes = raw[40:]
        else:
            lengths = struct.unpack_from('>' + 'H' * (3 * height), raw, 40)
            at = 40 + 6 * height
            planes = bytearray()
            for length in lengths:
                end = at + length
                row = bytearray()
                while at < end:
                    n = raw[at]
                    at += 1
                    if n <= 127:
                        literal_packets += 1
                        assert at + n + 1 <= end
                        row.extend(raw[at:at + n + 1])
                        at += n + 1
                    elif n >= 129:
                        repeated_packets += 1
                        assert at < end
                        row.extend(bytes([raw[at]]) * (257 - n))
                        at += 1
                assert at == end and len(row) == width
                planes.extend(row)
            assert at == len(raw)
        decoded = bytes(planes[c * width * height + p] for p in range(width * height) for c in range(3))
        assert decoded == rgb
    assert literal_packets > 0 and repeated_packets > 0
    source = bytes(range(18))
    assert crop(source, 3, 2, [1, 0, 2, 2]) == source[3:9] + source[12:18]
    for box in ([1, 0, 3, 2], [-1, 0, 1, 1], [0, 0, 0, 2]):
        try:
            crop(source, 3, 2, box)
        except AssertionError:
            pass
        else:
            raise AssertionError('out-of-bounds crop accepted')
    assert len(CAPTURES) == 25 and len(set(CAPTURES)) == 25
    return {'scope': 'offline fixture/parser checks only', 'psd_raw_and_packbits_roundtrips': 2,
            'literal_packets': literal_packets, 'repeat_packets': repeated_packets, 'bounded_crop_rejections': 3}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--verify', type=Path)
    parser.add_argument('--compare', type=Path, nargs=2)
    parser.add_argument('--exe', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--fixtures', type=Path)
    args = parser.parse_args()
    if args.self_test:
        result = self_test()
    elif args.verify:
        result = verify(args.verify)
    elif args.compare:
        result = compare(*args.compare)
    else:
        assert args.exe and args.out and args.fixtures
        run(args.exe, args.out, args.fixtures)
        result = verify(args.out)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
