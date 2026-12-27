#!/usr/bin/env python3
"""Actual native forensic archive versus frozen MFC decoder observations.

The prospective gate compares complete typed reports, signatures, eight raster
channels and YCC planes. It does not claim final product or frontend adoption.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import functools
import hashlib
import io
import json
import os
from pathlib import Path
import random
import re
import shutil
import struct
import subprocess
import tarfile
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
PIN = 'a3b71686340c479512bf4e1a47ba5fc873fcc6d7'
MACHINES = {'x64': 0x8664, 'ARM64': 0xaa64}
NS = 'http://schemas.microsoft.com/developer/msbuild/2003'
SOURCES = tuple('source/native_forensic/' + name + '.cpp' for name in (
    'AnalysisSession', 'General', 'PsdDecoder', 'DicomDecoder', 'DicomTags', 'ScanDecoder',
    'JpegDecoder', 'SignatureDatabase', 'TiffExport', 'CpuFeatures')) + tuple(
    'source/native_core/' + name + '.cpp' for name in ('RandomAccess', 'ByteWindow', 'ReadOnlyInput'))
SUPPORT = ('source/NativeMd5.h', 'source/SafeExport.h', 'source/LegacyDhtBounds.h',
           'source/LegacyThumbnailBounds.h', 'source/LegacyScanFast.h',
           'source/LegacyExportSpan.h', 'source/JpegIdctAvx2.cpp', 'source/JpegIdctAvx2.h',
           'tests/P34ForensicDriver.inl', 'tests/P34NativeForensicCli.cpp',
           'tests/P34NativeForensic.py', 'tests/P24ProductBitmapGui.py',
           'tests/Generate_Windows_Native_Batch.py', 'tests/WindowsNativeBatchEntry.inl',
           'tests/WindowsNativeBatchDriver.inl', 'tests/WindowsNativeBatchStop.h',
           'tests/WindowsNativeBatchMemory.h', 'tests/VideoDialogsNative.inl',
           '.github/workflows/native-forensic-core.yml')
TIFF_CASES = [{'width': w, 'height': h, 'mode': mode}
              for w, h in ((1, 1), (17, 13), (65, 17)) for mode in range(8)]


def info(path):
    raw = Path(path).read_bytes()
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def save(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def source_manifest():
    paths = set(SUPPORT)
    for folder in ('source/native_forensic', 'source/native_core'):
        paths.update(p.relative_to(ROOT).as_posix() for p in (ROOT / folder).iterdir()
                     if p.is_file() and p.suffix in ('.h', '.cpp', '.inl', '.vcxproj', '.txt', '.json', '.md'))
    return {p: info(ROOT / p) for p in sorted(paths)}


@functools.lru_cache(maxsize=1)
def frozen_manifest():
    archive = subprocess.check_output(['git', '-C', str(ROOT), 'archive', PIN])
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        return {member.name: {'bytes': member.size,
                             'sha256': hashlib.sha256(tar.extractfile(member).read()).hexdigest()}
                for member in tar.getmembers() if member.isfile()}


def run(command, log, timeout=300, cwd=None):
    log = Path(log)
    log.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run([str(x) for x in command], cwd=cwd, capture_output=True, timeout=timeout)
    log.write_bytes(result.stdout + result.stderr)
    assert result.returncode == 0, (result.returncode, str(log), command)
    return (result.stdout + result.stderr).decode('utf-8', errors='replace')


def build_native(out, arch, sanitize):
    out.mkdir(parents=True)
    objects = out / 'objects'; objects.mkdir()
    commands = []
    if os.name == 'nt':
        assert not sanitize
        assert os.environ.get('VSCMD_ARG_TGT_ARCH', '').lower() == arch.lower()
        library = out / 'JpegsnoopNativeForensic.lib'
        project = ROOT / 'source/native_forensic/NativeForensic.vcxproj'
        command = ['msbuild', project, '/m:2', '/p:Configuration=Release', '/p:Platform=' + arch,
                   '/p:OutDir=' + str(out) + os.sep, '/p:IntDir=' + str(objects) + os.sep, '/v:normal']
        commands.append(command); run(command, out / 'build.log', 900)
        cli = out / 'P34NativeForensicCli.exe'
        command = ['cl', '/nologo', '/std:c++23', '/EHsc', '/MT', '/O2', '/fp:precise', '/utf-8',
                   '/DNDEBUG', '/DUNICODE', '/D_UNICODE', '/DNOMINMAX', '/W4', '/WX',
                   ROOT / 'tests/P34NativeForensicCli.cpp', library,
                   '/Fo' + str(objects / 'Cli.obj'), '/Fe' + str(cli), '/link', '/SUBSYSTEM:CONSOLE']
        commands.append(command); run(command, out / 'cli-build.log', 300)
        directives = run(['dumpbin', '/nologo', '/directives', library], out / 'archive-directives.txt')
        assert not re.search(r'DEFAULTLIB:["\']?(?:mfc|mfcs|atls|atlthunk)', directives, re.I)
        includes = (out / 'build.log').read_text(encoding='utf-8', errors='replace')
        assert not re.search(r'including file:.*[\\/](?:afx|atl)[^\\/]*\.h', includes, re.I)
        text = run(['dumpbin', '/nologo', '/imports', cli], out / 'imports.txt')
        dlls = sorted(set(re.findall(r'^\s+([^\s]+\.dll)\s*$', text, re.I | re.M)))
        assert dlls and not any(re.match(r'(mfc|atl|msvc[pr]|vcruntime|ucrtbase|api-ms-win-crt-)', d, re.I) for d in dlls)
        raw = cli.read_bytes(); pe = struct.unpack_from('<I', raw, 0x3c)[0]
        assert struct.unpack_from('<H', raw, pe + 4)[0] == MACHINES[arch]
        platform = {'imports': dlls, 'archive_has_no_mfc_atl': True}
    else:
        compiler = shutil.which('g++'); assert compiler
        flags = ['-std=c++23', '-O2', '-DNDEBUG', '-DUNICODE', '-D_UNICODE',
                 '-fno-fast-math', '-ffp-contract=off', '-pthread']
        if sanitize: flags += ['-fsanitize=undefined', '-fno-sanitize-recover=undefined']
        work = []
        for source in SOURCES:
            obj = objects / (Path(source).stem + '.o')
            cmd = [compiler, *flags, '-c', ROOT / source, '-o', obj]
            commands.append(cmd); work.append((cmd, out / (obj.stem + '.log'), obj))
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            futures = [pool.submit(run, cmd, log, 600) for cmd, log, _ in work]
            for future in futures: future.result()
        library = out / 'libJpegsnoopNativeForensic.a'
        command = ['ar', 'rcs', library, *[item[2] for item in work]]
        commands.append(command); run(command, out / 'archive.log')
        cli = out / 'P34NativeForensicCli'
        command = [compiler, *flags, ROOT / 'tests/P34NativeForensicCli.cpp', library, '-o', cli]
        commands.append(command); run(command, out / 'cli-build.log')
        platform = {'ubsan': sanitize, 'no_mfc_emulation': True}
    return cli, {'library': info(library), 'cli': info(cli),
                 'commands': [[str(x) for x in command] for command in commands], **platform}


def build_legacy(out, arch):
    from Generate_Windows_Native_Batch import generate
    out.mkdir(parents=True)
    snapshot = out / 'source'; snapshot.mkdir()
    archive = subprocess.check_output(['git', '-C', str(ROOT), 'archive', PIN])
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(snapshot, filter='data')
    frozen = {p.relative_to(snapshot).as_posix(): info(p) for p in snapshot.rglob('*') if p.is_file()}
    assert frozen == frozen_manifest()
    run(['pwsh', '-NoProfile', '-File', snapshot/'Restore_WebP.ps1', '-Platform', arch],
        out/'restore-webp.log', 900)
    restored = {p.relative_to(snapshot).as_posix(): info(p)
                for p in (snapshot/'third_party/libwebp/lib').rglob('*.lib')}
    work = out / 'build'
    project = generate(snapshot, work, arch)
    tree = ET.parse(project)
    # Correct an existing generated-project include path, preserving all actual
    # source files and algorithms. This is the same adapter used by P2 gates.
    for node in tree.getroot().iter():
        if node.text:
            node.text = node.text.replace('$(MSBuildProjectDirectory)\\source', str(snapshot / 'source'))
    tree.write(project, encoding='utf-8', xml_declaration=True)
    app = work / 'NativeBatchApp.cpp'
    text = app.read_text(encoding='utf-8-sig')
    driver = (ROOT / 'tests/P34ForensicDriver.inl').resolve().as_posix()
    marker = 'BOOL CJPEGsnoopApp::InitInstance()'
    assert text.count(marker) == 1
    text = text.replace(marker, '#include "' + driver + '"\n' + marker)
    anchor = 'int result = argv ? ('
    assert text.count(anchor) == 1
    text = text.replace(anchor, anchor + 'argc==6 && wcscmp(argv[1],L"--tiff")==0 ? '
                        'RunTiffProbe(argv[2],static_cast<unsigned>(_wtoi(argv[3])),static_cast<unsigned>(_wtoi(argv[4])),static_cast<unsigned>(_wtoi(argv[5]))) : '
                        'argc==6 && wcscmp(argv[1],L"--forensic")==0 ? '
                        'RunForensicProbe(argv[2],argv[3],static_cast<unsigned>(_wtoi(argv[4])),static_cast<unsigned>(_wtoi(argv[5]))) : ')
    app.write_text(text, encoding='utf-8-sig')
    run(['msbuild', project, '/m:2', '/p:Configuration=Release', '/p:Platform=' + arch, '/v:normal'],
        out / 'build.log', 1200)
    exe = out / 'LegacyForensic.exe'
    shutil.copyfile(work / 'out/NativeBatchHarness.exe', exe)
    return exe, {'pin': PIN, 'snapshot': frozen, 'exe': info(exe),
                 'restored_libraries': restored, 'observer': info(ROOT / 'tests/P34ForensicDriver.inl')}


def fixtures(out):
    from PIL import Image
    import P24ProductBitmapGui as bitmap
    out.mkdir(parents=True)
    rng = random.Random(1869034001)
    cases = []
    def add(name, data, modes, offset=0):
        (out / name).write_bytes(data)
        for mode in modes: cases.append({'input': name, 'mode': mode, 'offset': offset})
    for i, (width, height, sampling) in enumerate(((17, 13, 0), (33, 31, 1), (64, 48, 2), (128, 96, 2))):
        image = Image.frombytes('RGB', (width, height), rng.randbytes(width * height * 3))
        f = io.BytesIO(); image.save(f, 'JPEG', quality=55+i*11, subsampling=sampling)
        data = f.getvalue()
        add(f'rgb-{i}.jpg', data, [256, 257, 259, 263, 511])
        if i == 0:
            add('embedded.jpg', b'P34-prefix-' + bytes(range(26)) + data, [257], 37)
            add('truncated.jpg', data[:-27], [257, 321])
            # Independent COM envelope: marker and literal data lengths are exact.
            comment = b'P34 ASCII comment\nline two'
            add('comment.jpg', data[:2] + b'\xff\xfe' + struct.pack('>H', len(comment)+2) + comment + data[2:], [257])
        if i == 1:
            f = io.BytesIO(); image.save(f, 'JPEG', quality=83, progressive=True)
            add('progressive.jpg', f.getvalue(), [0, 1, 255])
    image = Image.frombytes('L', (33, 17), rng.randbytes(33*17))
    f = io.BytesIO(); image.save(f, 'JPEG', quality=81)
    add('gray.jpg', f.getvalue(), [0, 1, 3, 255])
    for rle in (False, True): add('psd-rle.psd' if rle else 'psd-raw.psd', bitmap.psd_bytes(rle), [0, 1, 255])
    add('nonimage.bin', bytes(range(256))*2, [0, 1, 64])
    add('empty.bin', b'', [0])
    # Reuse the exact 48 authored YCC fixture definitions adopted by P1.4.
    rng = random.Random(1869056)
    for i in range(48):
        width, height = 32+16*(i % 5), 32+16*((i//5) % 5)
        image = Image.frombytes('RGB', (width, height), rng.randbytes(width*height*3))
        f = io.BytesIO(); image.save(f, 'JPEG', quality=45+(i*11) % 53, subsampling=i % 3, progressive=False)
        add(f'adopted-ycc-{i:02}.jpg', f.getvalue(), [257])
    return {'inputs': {p.name: info(p) for p in sorted(out.iterdir())}, 'cases': cases}


def check_record(path, expected):
    raw = path.read_bytes(); pos = 0
    def u32():
        nonlocal pos
        assert pos + 4 <= len(raw)
        value = struct.unpack_from('<I', raw, pos)[0]; pos += 4; return value
    def blob():
        nonlocal pos
        length = u32(); assert length <= len(raw)-pos
        data = raw[pos:pos+length]; pos += length; return data
    assert blob() == b'P34F0001'
    assert (u32(), u32()) == (expected['mode'], expected['offset'])
    status, start, end = u32(), u32(), u32()
    assert status in (0, 1)
    summaries = [blob() for _ in range(6)]
    assert all(len(x) % 2 == 0 for x in summaries)
    suggest, count = u32(), u32(); assert count <= 30001
    colors = {0x00010101, 0x00ff0101, 0x00ff2020, 0x00010180, 0x000101ff, 0x00108010}
    for _ in range(count):
        assert u32() in colors
        assert len(blob()) % 2 == 0
    width, height, ready = u32(), u32(), u32()
    assert ready in (0, 1) and width <= 4096 and height <= 4096
    if expected['mode'] & 256 and ready and width and height:
        for _ in range(3):
            present = u32(); assert present in (0, 1)
            if present: pos += width*height*2; assert pos <= len(raw)
    else: assert u32() == 0xffffffff
    raster_sizes = []
    for _ in range(8):
        data = blob()
        if data:
            size, w, h = struct.unpack_from('<Iii', data)
            assert size == 40 and 0 < w <= 4096 and 0 < h <= 4096 and len(data) == 40+w*h*4
            assert struct.unpack_from('<HH', data, 12) == (1, 32)
        raster_sizes.append(len(data))
    assert pos == len(raw)
    return {'decode_status': status, 'embedded': [start, end], 'report_lines': count,
            'signature': summaries[0].decode('utf-16-le'), 'suggestion': suggest,
            'image': [width, height, ready], 'raster_bytes': raster_sizes}


def check_tiff(path, case):
    raw = path.read_bytes()
    assert raw[:8] == b'MM\0*\0\0\0\x08'
    count = struct.unpack_from('>H', raw, 8)[0]
    entries = {}
    for i in range(count):
        tag, kind, length, value = struct.unpack_from('>HHII', raw, 10+12*i)
        assert tag not in entries and kind in (1, 2, 3, 4, 5)
        size = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8}[kind]
        start = 10+12*i+8 if length*size <= 4 else value
        assert start <= len(raw) and length*size <= len(raw)-start
        entries[tag] = kind, raw[start:start+length*size]
    assert struct.unpack_from('>I', raw, 10+12*count)[0] == 0
    def number(tag):
        kind, data = entries[tag]
        assert kind in (3, 4) and len(data) in (2, 4)
        return int.from_bytes(data, 'big')
    width, height, mode = case['width'], case['height'], case['mode']
    assert (number(256), number(257), number(259), number(262), number(277)) == (
        width, height, 1, 6 if mode & 1 else 2, 3)
    bits = 16 if mode & 2 else 8
    assert entries[258] == (3, struct.pack('>HHH', bits, bits, bits))
    start, length = number(273), number(279)
    assert start+length == len(raw) and length == width*height*3*(bits//8)
    if mode & 4:
        expected = bytearray()
        for y in range(height):
            for x in range(width):
                for value in (x*32+y*16, 0x20+x*16+y*16, 0x80+x*8+y*16):
                    expected.extend((value % (1 << bits)).to_bytes(bits//8, 'big'))
    else:
        expected = bytes((i*73+(i//11)*19+mode*31) & 255 for i in range(length))
    assert raw[start:] == expected
    return {'width': width, 'height': height, 'bits': bits, 'ycc': bool(mode & 1),
            'samples': length, 'sample_sha256': hashlib.sha256(expected).hexdigest()}


def check_binary(path, arch, windows):
    raw = path.read_bytes()
    if windows:
        assert raw[:2] == b'MZ'
        pe = struct.unpack_from('<I', raw, 0x3c)[0]
        assert raw[pe:pe+4] == b'PE\0\0' and struct.unpack_from('<H', raw, pe+4)[0] == MACHINES[arch]
        optional = pe+24
        assert struct.unpack_from('<H', raw, optional)[0] == 0x20b
        nsections = struct.unpack_from('<H', raw, pe+6)[0]
        section = optional+struct.unpack_from('<H', raw, pe+20)[0]
        sections = [struct.unpack_from('<IIII', raw, section+40*i+8) for i in range(nsections)]
        header = struct.unpack_from('<I', raw, optional+60)[0]
        def offset(rva, length=1):
            if rva < header:
                assert length <= min(header, len(raw))-rva
                return rva
            for virtual_size, va, disk_size, disk in sections:
                if va <= rva < va+max(virtual_size, disk_size):
                    start = disk+rva-va
                    assert rva-va <= disk_size and length <= disk_size-(rva-va) and start+length <= len(raw)
                    return start
            raise AssertionError(('unmapped PE RVA', rva))
        assert struct.unpack_from('<I', raw, optional+108)[0] >= 16
        delayed = struct.unpack_from('<II', raw, optional+112+13*8)
        assert delayed == (0, 0), 'unexpected delayed imports'
        imports, size = struct.unpack_from('<II', raw, optional+120)
        assert imports and size >= 20
        dlls = []
        for i in range(256):
            fields = struct.unpack_from('<IIIII', raw, offset(imports+i*20, 20))
            if not any(fields): break
            start = offset(fields[3]); end = raw.index(0, start, min(len(raw), start+260))
            dlls.append(raw[start:end].decode('ascii').lower())
        else: raise AssertionError('unterminated PE imports')
        return sorted(set(dlls))
    else:
        assert raw[:6] == b'\x7fELF\x02\x01' and struct.unpack_from('<H', raw, 18)[0] == 62
        return []


def verify(folder):
    folder = Path(folder)
    report = json.loads((folder / 'report.json').read_text())
    assert report['status'] in ('PASS_PAIRED_FORENSIC', 'PASS_NATIVE_PORTABLE')
    assert report['source'] == source_manifest()
    with tempfile.TemporaryDirectory(prefix='p34-fixtures-') as tmp:
        assert report['fixture'] == fixtures(Path(tmp)/'fixtures'), 'fixture catalog or bytes differ from independent regeneration'
    for name, fingerprint in report['fixture']['inputs'].items(): assert info(folder / 'fixtures' / name) == fingerprint
    kinds = ['native', 'legacy'] if report['platform'] == 'nt' else ['native']
    assert report['variants'] == kinds and len(report['results']) == len(report['fixture']['cases'])
    assert len(report['results']) == 89
    native = folder / 'native'
    windows = report['platform'] == 'nt'
    cli = native / ('P34NativeForensicCli.exe' if windows else 'P34NativeForensicCli')
    library = native / ('JpegsnoopNativeForensic.lib' if windows else 'libJpegsnoopNativeForensic.a')
    assert info(cli) == report['builds']['native']['cli'] and info(library) == report['builds']['native']['library']
    dlls = check_binary(cli, report['arch'], windows)
    if windows:
        assert dlls == sorted(x.lower() for x in report['builds']['native']['imports'])
        assert not any(re.match(r'(mfc|atl|msvc[pr]|vcruntime|ucrtbase|api-ms-win-crt-)', x) for x in dlls)
        legacy = folder / 'legacy/LegacyForensic.exe'
        assert info(legacy) == report['builds']['legacy']['exe']
        assert report['builds']['legacy']['pin'] == PIN
        assert report['builds']['legacy']['observer'] == info(ROOT/'tests/P34ForensicDriver.inl')
        check_binary(legacy, report['arch'], True)
        assert report['builds']['legacy']['snapshot'] == frozen_manifest()
        for path, fingerprint in report['builds']['legacy']['snapshot'].items():
            assert info(folder/'legacy/source'/path) == fingerprint
        for path, fingerprint in report['builds']['legacy']['restored_libraries'].items():
            assert info(folder/'legacy/source'/path) == fingerprint
    for i, case in enumerate(report['fixture']['cases']):
        files = [folder / 'records' / kind / f'{i:03}.bin' for kind in kinds]
        records = report['results'][i]
        for kind, path in zip(kinds, files):
            assert info(path) == records[kind]
            assert check_record(path, case) == records['observation']
            assert not (path.with_suffix('.log')).read_bytes()
        if len(files) == 2: assert files[0].read_bytes() == files[1].read_bytes()
    assert len(report['tiff_results']) == len(TIFF_CASES) == 24
    for i, case in enumerate(TIFF_CASES):
        row = report['tiff_results'][i]
        files = [folder/'tiff'/kind/f'{i:03}.tif' for kind in kinds]
        for kind, path in zip(kinds, files):
            assert info(path) == row[kind] and check_tiff(path, case) == row['observation']
            assert not path.with_suffix('.log').read_bytes()
        if len(files) == 2: assert files[0].read_bytes() == files[1].read_bytes()
    for log in (folder/'native').glob('*.log'):
        assert 'runtime error:' not in log.read_text(encoding='utf-8', errors='replace')
    return {'status': report['status'], 'revision': report['revision'], 'arch': report['arch'],
            'cases': len(report['results']), 'source': report['source'], 'results': report['results'],
            'tiff_results': report['tiff_results']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--arch', choices=MACHINES, default='x64')
    parser.add_argument('--sanitize', action='store_true')
    parser.add_argument('--verify', type=Path)
    parser.add_argument('--cross', type=Path, nargs='+')
    args = parser.parse_args()
    if args.cross:
        rows = [verify(path) for path in args.cross]
        assert len(rows) == 3 and sorted(r['arch'] for r in rows) == ['ARM64', 'x64', 'x64']
        for row in rows[1:]:
            assert row['source'] == rows[0]['source'] and row['revision'] == rows[0]['revision']
            assert [x['native'] for x in row['results']] == [x['native'] for x in rows[0]['results']]
            assert [x['native'] for x in row['tiff_results']] == [x['native'] for x in rows[0]['tiff_results']]
        result = {'status': 'PASS_EXACT_FORENSIC_CROSS', 'revision': rows[0]['revision'],
                  'forensic_cases': 89, 'tiff_cases': 24,
                  'results': rows[0]['results'], 'tiff_results': rows[0]['tiff_results']}
        assert args.out
        save(args.out, result); print(json.dumps({k: result[k] for k in ('status', 'forensic_cases', 'tiff_cases')})); return
    if args.verify:
        result = verify(args.verify); print(json.dumps({'status': result['status'], 'cases': result['cases']})); return
    assert args.out
    out = args.out.resolve(); out.mkdir(parents=True, exist_ok=False)
    report = {'status': 'FAIL', 'platform': os.name, 'arch': args.arch,
              'source': source_manifest(), 'results': [], 'tiff_results': [], 'builds': {},
              'revision': subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], text=True).strip()}
    try:
        report['fixture'] = fixtures(out / 'fixtures')
        native, report['builds']['native'] = build_native(out / 'native', args.arch, args.sanitize)
        executables = {'native': native}
        if os.name == 'nt':
            legacy, report['builds']['legacy'] = build_legacy(out / 'legacy', args.arch)
            executables['legacy'] = legacy
        report['variants'] = list(executables)
        for i, case in enumerate(report['fixture']['cases']):
            row = {}
            for kind, exe in executables.items():
                record = out / 'records' / kind / f'{i:03}.bin'; record.parent.mkdir(parents=True, exist_ok=True)
                cmd = [exe] + (['--forensic'] if kind == 'legacy' else []) + [case['input'], record, case['mode'], case['offset']]
                run(cmd, record.with_suffix('.log'), 60, cwd=out/'fixtures')
                row[kind] = info(record)
                observation = check_record(record, case)
                if 'observation' in row: assert row['observation'] == observation, (i, case, row['observation'], observation)
                row['observation'] = observation
            if 'legacy' in row: assert row['native'] == row['legacy'], ('raw forensic parity', i, case, row)
            report['results'].append(row)
        for i, case in enumerate(TIFF_CASES):
            row = {}
            for kind, exe in executables.items():
                target = out/'tiff'/kind/f'{i:03}.tif'; target.parent.mkdir(parents=True, exist_ok=True)
                run([exe, '--tiff', target, case['width'], case['height'], case['mode']], target.with_suffix('.log'), 60)
                row[kind] = info(target)
                observation = check_tiff(target, case)
                if 'observation' in row: assert row['observation'] == observation
                row['observation'] = observation
            if 'legacy' in row: assert row['native'] == row['legacy'], ('raw TIFF parity', i, case, row)
            report['tiff_results'].append(row)
        report['status'] = 'PASS_PAIRED_FORENSIC' if os.name == 'nt' else 'PASS_NATIVE_PORTABLE'
        save(out / 'report.json', report)
        verify(out)
    except Exception as error:
        report['status'] = 'FAIL'
        report['error'] = repr(error)
        raise
    finally:
        save(out / 'report.json', report)
    print(json.dumps({'status': report['status'], 'cases': len(report['results'])}))


if __name__ == '__main__': main()
