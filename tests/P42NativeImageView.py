#!/usr/bin/env python3
"""Exact real-MFC/native image rendering and original leaf-view observations.

The original ImgDecode and JPEGsnoopViewImg sources are compiled unchanged.
The native side uses the independent forensic archive and a read-only accessor
patch applied to a private build copy. No product project is changed here.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import struct
import subprocess
import tarfile
import tempfile
import traceback
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
PIN = 'a3b71686340c479512bf4e1a47ba5fc873fcc6d7'
MACHINES = {'x64': 0x8664, 'ARM64': 0xaa64}
NS = 'http://schemas.microsoft.com/developer/msbuild/2003'
SCOPE = 'P4.2 image model, real GDI renderer and original leaf-view behavior; product frame adoption separate'
MODEL_CASES = ('raster_borrow_and_bounds', 'known_layouts_and_zoom_truncation',
               'complete_channel_and_zoom_titles', 'invalid_layout_is_atomic',
               'hit_testing_scrolling_and_stale_bounds', 'scroll_sizes_and_bounds', 'native_image_model')
UI = tuple('source/native_ui/' + name for name in (
    'NativeImageModel.h', 'NativeImageModel.cpp', 'NativeImageRenderer.h', 'NativeImageRenderer.cpp',
    'NativeImageView.h', 'NativeImageView.cpp', 'NativeImageView.vcxproj'))
SUPPORT = ('source/NativeMd5.h', 'source/SafeExport.h', 'source/LegacyDhtBounds.h',
           'source/LegacyThumbnailBounds.h', 'source/LegacyScanFast.h', 'source/LegacyExportSpan.h',
           'source/JpegIdctAvx2.cpp', 'source/JpegIdctAvx2.h', 'res/JPEGsnoop.manifest',
           'tests/P42NativeImageView.py', 'tests/P42NativeImageModelTest.cpp',
           'tests/P42ImageProbe.inl', 'tests/P42NativeImageCli.cpp', 'tests/P42PreviewAccessor.patch',
           'tests/P42DesktopRunner.cpp',
           'tests/Generate_Windows_Native_Batch.py', 'tests/WindowsNativeBatchEntry.inl',
           'tests/WindowsNativeBatchDriver.inl', 'tests/VideoDialogsNative.inl')
CORE_NAMES = ('AnalysisLog.h', 'ReadOnlyInput.h', 'ReadOnlyInput.cpp', 'RandomAccess.h',
              'RandomAccess.cpp', 'ByteWindow.h', 'ByteWindow.cpp')
FIXTURES = (
    {'name': 'unloaded', 'kind': 0, 'input': '-'},
    {'name': 'jpeg-ac', 'kind': 1, 'input': 'color.jpg'},
    {'name': 'jpeg-dc', 'kind': 2, 'input': 'color.jpg'},
    {'name': 'jpeg-histograms', 'kind': 3, 'input': 'color.jpg'},
    {'name': 'gray-histograms', 'kind': 4, 'input': 'gray.jpg'},
    {'name': 'psd-raw', 'kind': 5, 'input': 'raw.psd'},
    {'name': 'psd-packbits', 'kind': 6, 'input': 'packbits.psd'},
    {'name': 'decode-disabled', 'kind': 7, 'input': 'color.jpg'},
    {'name': 'wide-thumb', 'kind': 8, 'input': 'wide.jpg'},
)
BASE_STEPS = ('window-initial', 'hover-image', 'click-image', 'hover-outside', 'click-outside')
EXTRA_STEPS = ('explicit-scroll', 'hover-scrolled', 'click-scrolled', 'vertical-line', 'horizontal-page',
               'vertical-thumb', 'horizontal-thumb-track', 'vertical-bottom', 'vertical-top', 'horizontal-left',
               'wheel-start', 'wheel-down', 'wheel-up', 'wheel-control', 'wheel-shift', 'key-page-down',
               'key-arrow-down', 'key-home', 'resize-larger', 'resize-smaller', 'zoom-down-scrollbars',
               'resize-fit', 'zoom-back')


def fingerprint(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def info(path):
    return fingerprint(Path(path).read_bytes())


def save(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=True) + '\n', encoding='utf-8')


def run(command, log, timeout=300, cwd=None, required=True):
    log = Path(log); log.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run([str(item) for item in command], capture_output=True, timeout=timeout, cwd=cwd)
    log.write_bytes(result.stdout + result.stderr)
    if required:
        assert result.returncode == 0, (result.returncode, str(log), [str(item) for item in command])
    return result


def sources():
    paths = set(UI + SUPPORT)
    paths.update('source/native_core/' + name for name in CORE_NAMES)
    paths.update(p.relative_to(ROOT).as_posix() for p in (ROOT / 'source/native_forensic').iterdir()
                 if p.is_file() and p.suffix in ('.h', '.cpp', '.inl', '.vcxproj'))
    return {name: info(ROOT / name) for name in sorted(paths)}


@functools.lru_cache(maxsize=1)
def frozen():
    archive = subprocess.check_output(['git', '-C', str(ROOT), 'archive', PIN])
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        return {member.name: fingerprint(tar.extractfile(member).read())
                for member in tar.getmembers() if member.isfile()}


def source_gate():
    result = sources()
    for name in UI:
        if name.endswith(('.cpp', '.h')):
            raw = (ROOT / name).read_text(encoding='utf-8')
            assert not re.search(r'\b(?:CString|CFile|CScrollView|CDC|CFont)\s*[&*<]', raw)
            assert not re.search(r'^\s*#\s*include\s*[<"](?:afx|atl)', raw, re.M | re.I)
    assert (ROOT / 'tests/P42PreviewAccessor.patch').read_text().startswith('--- a/source/native_forensic/ScanDecoder.h\n')
    return result


def candidate(out):
    manifest = source_gate()
    snapshot = out / 'candidate'; snapshot.mkdir(parents=True)
    for name, expected in manifest.items():
        target = snapshot / name; target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
        assert info(target) == expected
    patch = snapshot / 'tests/P42PreviewAccessor.patch'
    run(['git', 'apply', '--check', str(patch)], out / 'accessor-check.log', cwd=snapshot)
    run(['git', 'apply', str(patch)], out / 'accessor-apply.log', cwd=snapshot)
    patched = {name: info(snapshot / name) for name in manifest}
    assert [name for name in manifest if manifest[name] != patched[name]] == ['source/native_forensic/ScanDecoder.h']
    return snapshot, {'original': manifest, 'compiled': patched, 'patch': info(patch)}


def model_build(out, snapshot, arch=None, sanitize=False):
    out.mkdir(parents=True)
    if os.name == 'nt':
        assert arch in MACHINES and not sanitize
        executable = out / 'P42NativeImageModelTest.exe'
        command = ['cl', '/nologo', '/std:c++23', '/EHsc', '/MT', '/O2', '/fp:precise', '/utf-8',
                   '/DNDEBUG', '/DUNICODE', '/D_UNICODE', '/DNOMINMAX', '/W4', '/WX',
                   snapshot / 'tests/P42NativeImageModelTest.cpp', snapshot / 'source/native_ui/NativeImageModel.cpp',
                   '/Fo' + str(out) + os.sep, '/Fe' + str(executable), '/link', '/SUBSYSTEM:CONSOLE']
    else:
        compiler = shutil.which('g++'); assert compiler
        executable = out / 'P42NativeImageModelTest'
        command = [compiler, '-std=c++23', '-O2', '-Wall', '-Wextra', '-Werror', '-fno-fast-math', '-ffp-contract=off']
        if sanitize: command += ['-fsanitize=undefined', '-fno-sanitize-recover=undefined']
        command += [snapshot / 'tests/P42NativeImageModelTest.cpp', snapshot / 'source/native_ui/NativeImageModel.cpp', '-o', executable]
    run(command, out / 'build.log')
    result = run([executable], out / 'stdout.txt')
    assert not result.stderr and result.stdout.decode('ascii').splitlines() == ['PASS ' + name for name in MODEL_CASES]
    return {'command': [str(value) for value in command], 'executable': info(executable),
            'stdout': info(out / 'stdout.txt'), 'cases': list(MODEL_CASES), 'ubsan': sanitize}


def inspect_pe(executable, out, arch):
    machine, actual_imports = read_pe(executable)
    assert machine == MACHINES[arch]
    result = run(['dumpbin', '/nologo', '/imports', executable], out / 'imports.txt')
    imports = sorted(set(re.findall(r'^\s+([^\s]+\.(?:dll|drv))\s*$', result.stdout.decode('utf-8', errors='replace'), re.I | re.M)))
    assert imports == actual_imports
    assert imports and not any(re.match(r'(?:mfc|atl|msvc[pr]|vcruntime|ucrtbase|api-ms-win-crt-)', item, re.I) for item in imports)
    return {'executable': info(executable), 'machine': MACHINES[arch], 'imports': imports}


def native_build(out, snapshot, arch):
    assert os.environ.get('VSCMD_ARG_TGT_ARCH', '').lower() == arch.lower()
    out.mkdir(parents=True)
    libraries = []
    reports = []
    for folder, project_name, library_name in (
            ('native_forensic', 'NativeForensic', 'JpegsnoopNativeForensic'),
            ('native_ui', 'NativeImageView', 'JpegsnoopNativeImageView')):
        build = out / project_name; build.mkdir()
        objects = build / 'objects'; objects.mkdir()
        project = snapshot / 'source' / folder / (project_name + '.vcxproj')
        command = ['msbuild', project, '/m:2', '/p:Configuration=Release', '/p:Platform=' + arch,
                   '/p:OutDir=' + str(build) + os.sep, '/p:IntDir=' + str(objects) + os.sep, '/v:normal']
        result = run(command, build / 'build.log', 1200)
        text = result.stdout.decode('utf-8', errors='replace')
        assert not re.search(r'including file:.*[\\/](?:afx|atl)[^\\/]*\.h', text, re.I)
        library = build / (library_name + '.lib')
        directives = run(['dumpbin', '/nologo', '/directives', library], build / 'directives.txt')
        assert not re.search(r'DEFAULTLIB:["\']?(?:mfc|mfcs|atls|atlthunk)', directives.stdout.decode('utf-8', errors='replace'), re.I)
        libraries.append(library)
        reports.append({'command': [str(value) for value in command], 'project': info(project), 'library': info(library)})
    executable = out / 'P42NativeImageCli.exe'
    command = ['cl', '/nologo', '/std:c++23', '/EHsc', '/MT', '/O2', '/fp:precise', '/utf-8',
               '/DNDEBUG', '/DUNICODE', '/D_UNICODE', '/DNOMINMAX', '/W4', '/WX',
               snapshot / 'tests/P42NativeImageCli.cpp', *libraries, 'user32.lib', 'gdi32.lib',
               '/Fo' + str(out / 'cli.obj'), '/Fe' + str(executable), '/link', '/SUBSYSTEM:CONSOLE']
    run(command, out / 'cli-build.log', 300)
    run(['mt', '-nologo', '-manifest', snapshot / 'res/JPEGsnoop.manifest', '-outputresource:' + str(executable) + ';#1'],
        out / 'manifest.log')
    report = inspect_pe(executable, out, arch)
    report.update(libraries=reports, command=[str(value) for value in command])
    return executable, report


def desktop_build(out, snapshot, arch):
    out.mkdir(parents=True)
    executable = out / 'P42DesktopRunner.exe'
    command = ['cl', '/nologo', '/std:c++23', '/EHsc', '/MT', '/O2', '/utf-8',
               '/DNDEBUG', '/DUNICODE', '/D_UNICODE', '/DNOMINMAX', '/W4', '/WX',
               snapshot / 'tests/P42DesktopRunner.cpp', 'user32.lib',
               '/Fo' + str(out / 'desktop.obj'), '/Fe' + str(executable), '/link', '/SUBSYSTEM:CONSOLE']
    run(command, out / 'build.log', 300)
    report = inspect_pe(executable, out, arch)
    report['command'] = [str(value) for value in command]
    return executable, report


def desktop_evidence(folder):
    path = folder.parent / (folder.name + '.desktop.jsonl')
    facts = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        row = json.loads(line)
        assert isinstance(row, dict) and len(row) == 1 and not (set(row) & set(facts))
        assert all(isinstance(value, str) for value in row.values())
        facts.update(row)
    assert set(facts) == {'session', 'station_flags', 'station', 'thread_before', 'input_before',
                          'created', 'created_access', 'thread_after_create', 'input_active',
                          'observer_process', 'observer_exit', 'input_restored', 'cleanup_error'}
    assert int(facts['session']) > 0 and int(facts['station_flags']) & 1
    assert facts['created'].startswith('JPEGsnoopP42_') and int(facts['created_access']) == 0x1c7
    assert facts['input_active'] == facts['created']
    assert facts['input_restored'] == facts['input_before']
    assert facts['observer_exit'] == facts['cleanup_error'] == '0' and int(facts['observer_process']) > 0
    return {'file': info(path), 'facts': facts}


def legacy_build(out, arch):
    from Generate_Windows_Native_Batch import generate
    out.mkdir(parents=True)
    snapshot = out / 'source'; snapshot.mkdir()
    archive = subprocess.check_output(['git', '-C', str(ROOT), 'archive', PIN])
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(snapshot, filter='data')
    assert {p.relative_to(snapshot).as_posix(): info(p) for p in snapshot.rglob('*') if p.is_file()} == frozen()
    run(['pwsh', '-NoProfile', '-File', snapshot / 'Restore_WebP.ps1', '-Platform', arch], out / 'restore-webp.log', 1200)
    restored = {p.relative_to(snapshot).as_posix(): info(p) for p in (snapshot / 'third_party/libwebp/lib').rglob('*.lib')}
    work = out / 'build'
    project = generate(snapshot, work, arch)
    tree = ET.parse(project)
    for node in tree.getroot().iter():
        if node.text:
            node.text = node.text.replace('$(MSBuildProjectDirectory)\\source', str(snapshot / 'source'))
    tree.write(project, encoding='utf-8', xml_declaration=True)
    app = work / 'NativeBatchApp.cpp'
    text = app.read_text(encoding='utf-8-sig')
    marker = 'BOOL CJPEGsnoopApp::InitInstance()'
    assert text.count(marker) == 1
    text = text.replace(marker, '#include "' + (ROOT / 'tests/P42ImageProbe.inl').as_posix() + '"\n' + marker)
    anchor = 'int result = argv ? ('
    assert text.count(anchor) == 1
    text = text.replace(anchor, anchor + 'argc==5 && wcscmp(argv[1],L"--image-view")==0 ? '
                        'RunImageProbe(argv[2],argv[3],static_cast<unsigned>(_wtoi(argv[4]))) : ')
    app.write_text(text, encoding='utf-8-sig')
    run(['msbuild', project, '/m:2', '/p:Configuration=Release', '/p:Platform=' + arch, '/v:normal'], out / 'build.log', 1200)
    executable = out / 'P42LegacyImage.exe'
    shutil.copyfile(work / 'out/NativeBatchHarness.exe', executable)
    report = inspect_pe(executable, out, arch)
    report.update(pin=PIN, snapshot=frozen(), restored_libraries=restored, observer=info(ROOT / 'tests/P42ImageProbe.inl'))
    # Verify the actual original view and drawing code remained untouched,
    # along with every other archived file, after all build preparation.
    assert all(info(snapshot / name) == expected for name, expected in frozen().items())
    return executable, report


def psd_fixture(compressed):
    width, height = 17, 13
    rgb = bytes(value for y in range(height) for x in range(width)
                for value in ((17 + y * 13) & 255 if x < 4 else (x * 29 + y * 7 + 31) & 255,
                              (73 + y * 17) & 255 if x < 4 else (x * 11 + y * 41 + 7) & 255,
                              (113 + y * 9) & 255 if x < 4 else (x * 53 + y * 19 + 23) & 255))
    header = b'8BPS\0\1' + b'\0' * 6 + struct.pack('>HIIHH', 3, height, width, 8, 3) + b'\0' * 12
    rows = [bytes(rgb[(y * width + x) * 3 + channel] for x in range(width))
            for channel in range(3) for y in range(height)]
    if not compressed: return header + b'\0\0' + b''.join(rows), rgb
    # Each row has an independently specified 4-byte repeated run, followed
    # by one literal run. Both PackBits packet forms are exercised.
    encoded = [bytes((253, row[0], 12)) + row[4:] for row in rows]
    return header + b'\0\1' + b''.join(struct.pack('>H', len(row)) for row in encoded) + b''.join(encoded), rgb


def fixture_files(out):
    from PIL import Image
    out.mkdir(parents=True)
    width, height = 127, 95
    rgb = bytes(value for y in range(height) for x in range(width)
                for value in ((x * 29 + y * 7 + 31) & 255, (x * 11 + y * 41 + 7) & 255, (x * 53 + y * 19 + 23) & 255))
    Image.frombytes('RGB', (width, height), rgb).save(out / 'color.jpg', 'JPEG', quality=87, subsampling=2)
    gray = bytes((x * 19 + y * 37) & 255 for y in range(17) for x in range(33))
    Image.frombytes('L', (33, 17), gray).save(out / 'gray.jpg', 'JPEG', quality=81)
    wide = bytes(value for y in range(17) for x in range(9001)
                 for value in ((x * 7 + y * 31) & 255, (x * 17 + y * 23) & 255, (x * 43 + y * 11) & 255))
    Image.frombytes('RGB', (9001, 17), wide).save(out / 'wide.jpg', 'JPEG', quality=71, subsampling=2)
    for compressed, name in ((False, 'raw.psd'), (True, 'packbits.psd')):
        raw, _ = psd_fixture(compressed); (out / name).write_bytes(raw)
    return {path.name: info(path) for path in sorted(out.iterdir())}


def expected_records(kind):
    if kind == 1:
        renders = [f'zoom-{zoom}-grid-{grid}' for grid in range(2) for zoom in range(1, 10)]
        renders += [f'channel-{channel}' for channel in range(1, 9)] + ['scrolled', 'clipped']
    else:
        renders = ['full', 'small'] + (['histogram-y-channel'] if kind in (3, 4) else [])
    steps = BASE_STEPS + (EXTRA_STEPS if kind == 1 else ())
    if kind == 8: steps += ('wide-explicit-scroll', 'wide-track-start', 'wide-track-end')
    return ({name + '.render' for name in renders} | {name + '.view' for name in steps}
            | ({'wide-thumb.track'} if kind == 8 else set()))


class Reader:
    def __init__(self, raw): self.raw, self.at = raw, 0
    def number(self, kind):
        assert self.at + 4 <= len(self.raw)
        result = struct.unpack_from('<' + kind, self.raw, self.at)[0]; self.at += 4; return result
    def u32(self): return self.number('I')
    def i32(self): return self.number('i')
    def blob(self):
        length = self.u32(); assert length <= len(self.raw) - self.at
        result = self.raw[self.at:self.at+length]; self.at += length; return result
    def text(self):
        raw = self.blob(); assert len(raw) % 2 == 0; return raw.decode('utf-16-le', errors='strict')
    def name(self): return self.blob().decode('ascii')
    def flag(self):
        value = self.u32(); assert value in (0, 1); return value
    def end(self): assert self.at == len(self.raw), 'trailing bytes in actual observation'


def parse_record(path, fixture):
    raw = path.read_bytes(); reader = Reader(raw)
    magic, name = reader.name(), reader.name()
    assert name == path.stem and path.name in expected_records(fixture['kind'])
    parsed = {'name': name, 'file': info(path), 'format': magic}
    if path.suffix == '.track':
        assert fixture['kind'] == 8 and name == 'wide-thumb' and magic == 'P42T0001'
        geometry = [reader.i32() for _ in range(6)]
        track, final = reader.i32(), reader.i32(); reader.end()
        assert geometry[0] > 100 and 0 < geometry[1] < 100
        assert 0 <= geometry[2] < geometry[4] < geometry[0] and geometry[3] == geometry[5]
        assert 65535 < track < 100000 and 0 <= final < 100000
        parsed.update(scrollbar=geometry, full_track_position=track, final_position=final)
        return parsed, None
    if path.suffix == '.render':
        assert magic == 'P42R0001'
        zoom, channel, grid, clipped = reader.u32(), reader.u32(), reader.flag(), reader.flag()
        scroll = [reader.i32(), reader.i32()]
        width, height = reader.i32(), reader.i32()
        assert (width, height) == (700, 600) and 1 <= zoom <= 9 and 1 <= channel <= 8
        if name.startswith('zoom-'):
            assert (zoom, channel, grid, clipped, scroll) == (int(name[5]), 1, int(name[-1]), 0, [0, 0])
        elif name.startswith('channel-'):
            assert (zoom, channel, grid, clipped, scroll) == (5, int(name[-1]), 1, 0, [0, 0])
        elif name in ('scrolled', 'clipped'):
            assert (zoom, channel, grid, clipped, scroll) == (9, 1, 1, int(name == 'clipped'), [43, 61])
        else:
            assert (zoom, channel, grid, clipped, scroll) == (1 if name == 'small' else 4,
                6 if name == 'histogram-y-channel' else 1, 1, 0, [0, 0])
        basic = [reader.flag(), reader.u32(), reader.u32(), reader.flag()]
        assert basic[1:] == [channel, zoom, grid]
        page = [reader.i32(), reader.i32()]
        origin = [reader.i32(), reader.i32()]
        size = [reader.i32(), reader.i32()]
        viewport = [reader.i32(), reader.i32()]
        current = [reader.i32(), reader.i32()]
        modes = [reader.i32(), reader.i32(), reader.i32()]
        colors = [reader.u32(), reader.u32()]
        assert viewport == [-scroll[0], -scroll[1]] and modes[0] == 1 and modes[2] == 2
        assert colors == [0xD9E7F2, 0] and reader.flag() == 1 and reader.flag() == 1
        assert page[0] >= 610 and page[1] >= 10
        if fixture['kind'] in (0, 7):
            assert not basic[0] and page == [610, 10] and size == [0, 0] and origin == [0, 0] and modes[1] == 4
        else:
            assert origin == [10, 30] and size[0] >= 0 and size[1] >= 0 and modes[1] == 3
        parsed.update(zoom=zoom, channel=channel, grid=grid, clipped=clipped, scroll=scroll,
                      page=page, image_origin=origin, image_size=size, dc_modes=modes, current_point=current, basic=basic)
    else:
        assert path.suffix == '.view' and magic == 'P42V0001'
        result = reader.i32()
        outer = [reader.i32(), reader.i32()]
        width, height = reader.i32(), reader.i32()
        assert 200 <= width <= 1000 and 200 <= height <= 800 and width <= outer[0] and height <= outer[1]
        sizes = [reader.i32() for _ in range(6)]
        style = reader.u32(); assert style & ~0x300000 == 0
        bars = []
        for _ in range(2):
            present = reader.flag(); values = [reader.i32() for _ in range(5)]
            assert values[0] >= 0 and values[1] >= values[0] and values[2] >= 0 and values[3] >= 0
            bars.append({'available': present, 'values': values})
        focus = reader.flag()
        basic = [reader.flag(), reader.u32(), reader.u32(), reader.flag()]
        status = [reader.text() for _ in range(4)]
        count = reader.u32(); assert count <= 1024
        markers = [[reader.i32(), reader.i32()] for _ in range(count)]
        count = reader.u32(); assert count <= 30001
        log = []
        for _ in range(count):
            color, text = reader.u32(), reader.text()
            assert color in (0x00010101, 0x00ff0101, 0x00ff2020, 0x00010180, 0x000101ff, 0x00108010)
            log.append({'color': color, 'text': text})
        parsed.update(result=result, outer=outer, scroll_sizes=sizes, scroll_style=style, bars=bars,
                      focus=focus, basic=basic, status=status, markers=markers, log=log)
    pixels = reader.blob(); reader.end()
    assert len(pixels) == width * height * 3
    parsed.update(width=width, height=height, pixels=fingerprint(pixels))
    if path.suffix == '.render' and fixture['kind'] in (5, 6) and name == 'full':
        _, truth = psd_fixture(fixture['kind'] == 6)
        observed = b''.join(pixels[((30+y)*width+10)*3:((30+y)*width+27)*3] for y in range(13))
        assert observed == truth, 'independent complete PSD RGB pixels'
    return parsed, pixels


def product_contract(records, fixture):
    views = {name[:-5]: value for name, value in records.items() if name.endswith('.view')}
    initial = views['window-initial']
    assert initial['status'][0] == 'general retained' and initial['markers'] == [] and initial['log'] == []
    assert views['hover-outside']['status'][1:] == ['', '', ''] and views['click-outside']['status'][0] == ''
    if fixture['kind'] in (0, 5, 6, 7):
        assert views['hover-image']['status'][1:] == ['', '', ''] and views['click-image']['markers'] == []
        assert views['click-image']['status'][0] == ''
    else:
        assert re.fullmatch(r'MCU \[\d{4},\d{4}\]', views['hover-image']['status'][1])
        assert re.fullmatch(r'File: 0x[0-9A-F]{8}:\d+', views['hover-image']['status'][2])
        assert re.fullmatch(r'YCC DC=\[-?\d+,-?\d+,-?\d+\]', views['hover-image']['status'][3])
        assert len(views['click-image']['markers']) == 1 and views['click-image']['log']
    if fixture['kind'] == 1:
        assert len(views['click-scrolled']['markers']) == 2
        keys = ['scroll_sizes', 'scroll_style', 'bars', 'basic', 'markers', 'log']
        before = views['wheel-shift']
        for name in ('key-page-down', 'key-arrow-down', 'key-home'):
            assert all(views[name][key] == before[key] for key in keys), 'original leaf has no keyboard scroll handler'
        assert views['resize-fit']['scroll_style'] == 0 and views['zoom-back']['scroll_style'] == 0x300000
    if fixture['kind'] == 8:
        assert views['wide-explicit-scroll']['bars'][0]['values'][3] == 70000
        assert views['wide-track-start']['bars'][0]['values'][3] == 0
        assert records['wide-thumb.track']['final_position'] == views['wide-track-end']['bars'][0]['values'][3]


def read_pe(path):
    raw = path.read_bytes(); assert raw[:2] == b'MZ' and len(raw) >= 64
    position = struct.unpack_from('<I', raw, 60)[0]
    assert 64 <= position <= len(raw)-24 and raw[position:position+4] == b'PE\0\0'
    machine, count = struct.unpack_from('<HH', raw, position+4)
    optional_size = struct.unpack_from('<H', raw, position+20)[0]
    optional = position+24
    assert optional_size >= 128 and optional+optional_size <= len(raw)
    assert struct.unpack_from('<H', raw, optional)[0] == 0x20b
    assert struct.unpack_from('<I', raw, optional+108)[0] >= 2
    header_size = struct.unpack_from('<I', raw, optional+60)[0]
    imports_rva, imports_size = struct.unpack_from('<II', raw, optional+120)
    sections = optional+optional_size
    assert 0 < count <= 96 and sections+40*count <= len(raw)
    mappings = []
    for i in range(count):
        _, address, size, file_offset = struct.unpack_from('<IIII', raw, sections+40*i+8)
        assert file_offset <= len(raw) and size <= len(raw)-file_offset
        mappings.append((address, size, file_offset))
    def offset(address, size):
        if address < header_size:
            assert size <= min(header_size, len(raw))-address
            return address
        for start, length, at in mappings:
            if start <= address and address-start < length:
                assert size <= length-(address-start)
                return at+(address-start)
        raise AssertionError('unmapped PE RVA')
    assert imports_rva and 20 <= imports_size <= len(raw)
    names = []
    for relative in range(0, imports_size-19, 20):
        fields = struct.unpack_from('<IIIII', raw, offset(imports_rva+relative, 20))
        if fields == (0, 0, 0, 0, 0): break
        name_rva = fields[3]
        characters = bytearray()
        for i in range(512):
            value = raw[offset(name_rva+i, 1)]
            if value == 0: break
            characters.append(value)
        else: raise AssertionError('unbounded PE import name')
        name = characters.decode('ascii'); assert name and '/' not in name and '\\' not in name
        names.append(name)
    else: raise AssertionError('unterminated PE import directory')
    assert names
    return machine, sorted(set(names))


def verify(out):
    from PIL import Image
    out = Path(out)
    report = json.loads((out / 'p42-report.json').read_text(encoding='utf-8'))
    assert report['status'] == 'PASS' and report['scope'] == SCOPE and report['sources'] == source_gate()
    assert report['candidate']['original'] == report['sources']
    for name, expected in report['candidate']['compiled'].items(): assert info(out / 'candidate' / name) == expected
    original = report['candidate']['original']; compiled = report['candidate']['compiled']
    assert [name for name in original if original[name] != compiled[name]] == ['source/native_forensic/ScanDecoder.h']
    # Reapply the exact reviewed patch independently, including its original
    # preimage, rather than trusting the producer's replacement-header hash.
    with tempfile.TemporaryDirectory(prefix='p42-accessor-') as tmp:
        snapshot, fresh = candidate(Path(tmp))
        assert fresh == report['candidate'] and info(snapshot / 'source/native_forensic/ScanDecoder.h') == compiled['source/native_forensic/ScanDecoder.h']
    model = report['model']
    assert model['cases'] == list(MODEL_CASES) and info(out / 'model/stdout.txt') == model['stdout']
    assert (out / 'model/stdout.txt').read_text().splitlines() == ['PASS ' + name for name in MODEL_CASES]
    if report['platform'] == 'portable':
        assert model['ubsan'] is True and info(out / 'model/P42NativeImageModelTest') == model['executable']
        return {'status': 'PASS', 'scope': SCOPE, 'platform': 'portable', 'model_cases': len(MODEL_CASES)-1}
    arch = report['arch']; assert arch in MACHINES and not model['ubsan']
    assert info(out / 'model/P42NativeImageModelTest.exe') == model['executable']
    assert read_pe(out / 'model/P42NativeImageModelTest.exe')[0] == MACHINES[arch]
    assert report['fixtures'] == list(FIXTURES) and report['failures'] == []
    with tempfile.TemporaryDirectory(prefix='p42-input-') as tmp:
        assert fixture_files(Path(tmp) / 'inputs') == report['inputs']
    for name, expected in report['inputs'].items(): assert info(out / 'inputs' / name) == expected
    for variant, executable in (('native', 'P42NativeImageCli.exe'), ('legacy', 'P42LegacyImage.exe'),
                                ('desktop', 'P42DesktopRunner.exe')):
        lane = report[variant]
        actual_machine, actual_imports = read_pe(out / variant / executable)
        assert info(out / variant / executable) == lane['executable'] and actual_machine == MACHINES[arch] == lane['machine']
        text = (out / variant / 'imports.txt').read_text(encoding='utf-8', errors='replace')
        imports = sorted(set(re.findall(r'^\s+([^\s]+\.(?:dll|drv))\s*$', text, re.I | re.M)))
        assert imports == actual_imports == lane['imports'] and imports
        assert not any(re.match(r'(?:mfc|atl|msvc[pr]|vcruntime|ucrtbase|api-ms-win-crt-)', item, re.I) for item in imports)
    assert len(report['native']['libraries']) == 2
    for (build_name, relative_project, library_name), library in zip((
            ('NativeForensic', 'source/native_forensic/NativeForensic.vcxproj', 'JpegsnoopNativeForensic.lib'),
            ('NativeImageView', 'source/native_ui/NativeImageView.vcxproj', 'JpegsnoopNativeImageView.lib')),
            report['native']['libraries'], strict=True):
        assert info(out / 'native' / build_name / library_name) == library['library']
        assert info(out / 'candidate' / relative_project) == library['project']
        directives = (out / 'native' / build_name / 'directives.txt').read_text(encoding='utf-8', errors='replace')
        assert not re.search(r'DEFAULTLIB:["\']?(?:mfc|mfcs|atls|atlthunk)', directives, re.I)
        includes = (out / 'native' / build_name / 'build.log').read_text(encoding='utf-8', errors='replace')
        assert not re.search(r'including file:.*[\\/](?:afx|atl)[^\\/]*\.h', includes, re.I)
    assert report['legacy']['pin'] == PIN and report['legacy']['snapshot'] == frozen()
    for name, expected in frozen().items(): assert info(out / 'legacy/source' / name) == expected
    for name, expected in report['legacy']['restored_libraries'].items(): assert info(out / 'legacy/source' / name) == expected
    raw_bytes = count = 0
    hashes = {}
    for fixture in FIXTURES:
        pair = []
        expected = expected_records(fixture['kind'])
        for variant in ('legacy', 'native'):
            folder = out / 'observations' / variant / fixture['name']
            assert desktop_evidence(folder) == report['desktops'][variant][fixture['name']]
            actual = {path.name for path in folder.iterdir() if path.suffix in ('.render', '.view', '.track')}
            assert actual == expected
            records = {}
            for name in sorted(actual):
                parsed, pixels = parse_record(folder / name, fixture)
                records[name] = parsed
                if pixels is not None:
                    png = folder / (name + '.png')
                    with Image.open(png) as image:
                        image.load()
                        assert image.mode == 'RGB' and image.size == (parsed['width'], parsed['height']) and image.tobytes() == pixels
            assert records == report['observations'][variant][fixture['name']]
            product_contract(records, fixture)
            pair.append(records)
        assert pair[0] == pair[1], ('complete records differ', fixture['name'])
        for name in sorted(expected):
            left = out / 'observations/legacy' / fixture['name'] / name
            right = out / 'observations/native' / fixture['name'] / name
            assert left.read_bytes() == right.read_bytes(), ('exact pixel/state parity', fixture['name'], name)
            count += 1; raw_bytes += left.stat().st_size
            hashes[fixture['name'] + '/' + name] = info(left)
    return {'status': 'PASS', 'scope': SCOPE, 'platform': arch, 'fixtures': len(FIXTURES),
            'records': count, 'bytes_per_variant': raw_bytes, 'records_manifest': hashes, 'comparison': 'EXACT'}


def execute(out, arch=None, sanitize=False):
    from PIL import Image
    out = Path(out).resolve(); out.mkdir(parents=True)
    assert not any(out.iterdir()), 'output must be a new owned directory'
    report = {'status': 'FAIL', 'scope': SCOPE, 'sources': source_gate(),
              'platform': 'native' if os.name == 'nt' else 'portable'}
    try:
        snapshot, report['candidate'] = candidate(out)
        report['model'] = model_build(out / 'model', snapshot, arch, sanitize)
        if os.name != 'nt':
            assert sanitize
            report['status'] = 'PASS'; save(out / 'p42-report.json', report)
            return verify(out)
        report['arch'] = arch
        native, report['native'] = native_build(out / 'native', snapshot, arch)
        legacy, report['legacy'] = legacy_build(out / 'legacy', arch)
        desktop, report['desktop'] = desktop_build(out / 'desktop', snapshot, arch)
        report['fixtures'] = list(FIXTURES)
        report['inputs'] = fixture_files(out / 'inputs')
        report['observations'] = {'legacy': {}, 'native': {}}
        report['desktops'] = {'legacy': {}, 'native': {}}
        report['failures'] = []
        for fixture in FIXTURES:
            for variant, executable in (('legacy', legacy), ('native', native)):
                folder = out / 'observations' / variant / fixture['name']; folder.mkdir(parents=True)
                command = [executable] + (['--image-view'] if variant == 'legacy' else [])
                command += [fixture['input'], folder, str(fixture['kind'])]
                command = [desktop, folder.parent / (folder.name + '.desktop.jsonl'), '--', *command]
                try:
                    result = run(command, folder.parent / (fixture['name'] + '.log'), 120, out / 'inputs', False)
                    assert result.returncode == 0 and not result.stdout and not result.stderr, (
                        'observer process', result.returncode, result.stdout.decode('utf-8', 'replace'),
                        result.stderr.decode('utf-8', 'replace'))
                    report['desktops'][variant][fixture['name']] = desktop_evidence(folder)
                    actual = {p.name for p in folder.iterdir() if p.suffix in ('.render', '.view', '.track')}
                    assert actual == expected_records(fixture['kind']), ('missing actual observations', sorted(actual))
                    records = {}
                    for name in sorted(actual):
                        parsed, pixels = parse_record(folder / name, fixture)
                        records[name] = parsed
                        if pixels is not None:
                            Image.frombytes('RGB', (parsed['width'], parsed['height']), pixels).save(folder / (name + '.png'))
                    report['observations'][variant][fixture['name']] = records
                    product_contract(records, fixture)
                except Exception as error:
                    report['failures'].append({'variant': variant, 'fixture': fixture['name'],
                                               'error': repr(error), 'traceback': traceback.format_exc()})
                save(out / 'p42-report.json', report)
        for fixture in FIXTURES:
            left = report['observations']['legacy'].get(fixture['name'])
            right = report['observations']['native'].get(fixture['name'])
            if left is None or right is None or left != right:
                differences = {}
                for name in sorted(set(left or {}) | set(right or {})):
                    first, second = (left or {}).get(name), (right or {}).get(name)
                    if first == second:
                        continue
                    if first is None or second is None:
                        differences[name] = {'present': [first is not None, second is not None]}
                    else:
                        differences[name] = {key: [first[key], second[key]] for key in first
                                             if first[key] != second[key]}
                report['failures'].append({'fixture': fixture['name'],
                                           'error': 'complete legacy/native records differ',
                                           'differences': differences})
        assert not report['failures'], report['failures']
        report['status'] = 'PASS'; save(out / 'p42-report.json', report)
        verdict = verify(out); save(out / 'verification.json', verdict)
        return verdict
    finally:
        save(out / 'p42-report.json', report)


def cross(paths, output):
    values = [verify(path) for path in paths]
    assert len(values) == 3 and {value['platform'] for value in values} == {'portable', 'x64', 'ARM64'}
    windows = [value for value in values if value['platform'] != 'portable']
    # Fonts and OS theme are observed on each actual runner. Cross-architecture
    # replay requalifies every complete local MFC/native pair, without claiming
    # that different Windows installations rasterize their fonts identically.
    assert windows[0]['records'] == windows[1]['records']
    value = {'status': 'PASS', 'scope': SCOPE, 'local_exact_pairs': True,
             'platforms': values, 'sources': source_gate()}
    save(output, value)
    return value


def self_test():
    assert sum(len(expected_records(row['kind'])) for row in FIXTURES) == 118
    for length in range(4):
        try: Reader(b'\0' * length).u32()
        except AssertionError: pass
        else: raise AssertionError('truncated scalar accepted')
    for raw in (b'\x02\0\0\0x', b'\xff\xff\xff\xff'):
        try: Reader(raw).blob()
        except AssertionError: pass
        else: raise AssertionError('truncated blob accepted')
    raw, rgb = psd_fixture(False); packed, expected = psd_fixture(True)
    assert len(rgb) == 17*13*3 and expected == rgb and raw != packed
    return {'status': 'PASS', 'scope': 'offline reader/schema checks', 'records_per_variant': 118}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-only', action='store_true')
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--arch', choices=tuple(MACHINES))
    parser.add_argument('--sanitize', action='store_true')
    parser.add_argument('--verify', type=Path)
    parser.add_argument('--cross', nargs=3, type=Path)
    args = parser.parse_args()
    if args.source_only: result = {'sources': source_gate(), 'frozen_files': len(frozen())}
    elif args.self_test: result = self_test()
    elif args.verify: result = verify(args.verify)
    elif args.cross:
        assert args.out; result = cross(args.cross, args.out)
    else:
        assert args.out; result = execute(args.out, args.arch, args.sanitize)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
