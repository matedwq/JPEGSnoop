"""P2.4 standalone native bitmap trial against the actual frozen CDIB.

This gate owns its P23c production pin. It never invokes a historical P1/P2
gate whose fixed production-tree count predates the native Shell integration.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
BASELINE = {
    'production_pin': 'eaaa526e11afb61d914ee118371401a8daa85917',
    'legacy_sources': {
        'source/Dib.cpp': {'bytes': 10354, 'sha256': 'd5aaadba51fc803fc8674c34f7cde559c84246ffe5e9b487d13403d873fec59c', 'blob': '361a044d95278af6396b22a4a7cf2eb7b7236918'},
        'source/Dib.h': {'bytes': 2177, 'sha256': '198a500ce23f3c1dbc6e9c933c89998ebfcbc5c99fe9ce68f6cbf8999e2b4ffa', 'blob': 'f45214e19aee9141b829e0783b715702dae22105'},
        'source/stdafx.h': {'bytes': 3135, 'sha256': 'c210a016b3a4778579ea71be83ec678c700fdd1829977d961dcb8409cae5500b', 'blob': 'd335d8df8b47b74767e73fde3c4269ff284a0977'},
    },
}
PRODUCTION_PATHS = ('source', 'res', 'JPEGsnoop.sln', 'JPEGsnoop.vcxproj', 'JPEGsnoop.vcxproj.filters',
                    'third_party/libwebp/include', 'third_party/libwebp/COPYING', 'third_party/libwebp/PATENTS',
                    'LICENSE.txt', 'README-FILES.txt')
TRIAL_SOURCES = ('tests/P24NativeBitmap.h', 'tests/P24NativeBitmapTest.cpp', 'tests/P24NativeBitmap.py')
MACHINES = {'x64': 0x8664, 'ARM64': 0xaa64}
COMMON_CASES = ['empty_reset_and_null_dc', 'zeroed_header_and_layout', 'existing_create_preserves_buffer',
                'zero_and_over_budget_rejected', 'export_rgb8_and_rgb16_bytes', 'draw_orientation_and_integer_zoom',
                'draw_all_nine_ui_zoom_levels', 'draw_negative_offset', 'draw_explicit_clip',
                'draw_mapping_and_stretch_state', 'reserved_byte_is_not_alpha_blended',
                'subpixel_and_zero_destination_observation', 'histogram_extent_rendering',
                'borrowed_dc_and_selected_bitmap_survive']
NATIVE_CASES = ['native_layout_exact_cap', 'native_layout_rejects_overflow', 'native_unsupported_depths_rejected',
                'native_move_and_reset_ownership', 'native_invalid_scale_no_mutation', 'native_repeated_gdi_lifetime']
FORBIDDEN_IMPORTS = ('mfc', 'atl', 'vcruntime', 'msvcp', 'pgort', 'ucrtbase', 'api-ms-win-crt', 'python', 'mscoree')


def fingerprint(data):
    return {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def fileinfo(path):
    return fingerprint(path.read_bytes())


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True), encoding='utf-8')


def git(*arguments):
    return subprocess.check_output(['git', '-C', str(ROOT), *arguments])


def source_gate():
    def tree(revision):
        return git('ls-tree', '-r', '-z', revision, '--', *PRODUCTION_PATHS)
    reference = tree(BASELINE['production_pin'])
    current = tree('HEAD')
    assert reference and current == reference, 'P24 standalone trial changed the pinned production tree'
    assert not git('status', '--porcelain', '--untracked-files=no', '--', *PRODUCTION_PATHS, *TRIAL_SOURCES), 'Tracked source modified'
    for path, expected in BASELINE['legacy_sources'].items():
        raw = git('show', BASELINE['production_pin'] + ':' + path)
        actual = dict(fingerprint(raw), blob=hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest())
        assert actual == expected, (path, actual, expected)
        assert (ROOT / path).read_bytes().replace(b'\r\n', b'\n') == raw.replace(b'\r\n', b'\n'), path
    trial = {}
    for path in TRIAL_SOURCES:
        raw = git('show', 'HEAD:' + path)
        assert (ROOT / path).read_bytes().replace(b'\r\n', b'\n') == raw.replace(b'\r\n', b'\n'), path
        trial[path] = fingerprint(raw)
    return {'production_pin': BASELINE['production_pin'], 'production_tree': fingerprint(reference),
            'production_entries': len([row for row in reference.split(b'\0') if row]),
            'legacy_sources': BASELINE['legacy_sources'], 'trial_sources': trial}


def expected_records():
    rows = []
    def add(name, width, height, size=None):
        rows.append((name, width, height, width * height * 4 if size is None else size))
    add('empty-target', 9, 7)
    for width, height in ((1, 1), (1, 7), (7, 1), (3, 5), (17, 9), (128, 90), (512, 30)):
        add(f'zero-{width}x{height}', width, height, 48 + width * height * 4)
    add('source-bgrx-bottom-up', 17, 9)
    add('export-rgb8-top-down', 17, 9, 17 * 9 * 3)
    add('export-rgb16-big-endian-top-down', 17, 9, 17 * 9 * 6)
    for scale in (1, 2, 3, 4, 8):
        add(f'integer-zoom-{scale}', 5 * scale + 6, 3 * scale + 5)
    for index in range(9):
        add(f'ui-zoom-{index}', 160, 88)
    add('negative-offset', 20, 12)
    add('explicit-clip', 20, 14)
    add('dc-before', 0, 0, 40)
    add('dc-after', 0, 0, 40)
    add('mapped-destination', 80, 60)
    add('reserved-zero', 24, 16)
    add('reserved-varied', 24, 16)
    for index in range(2):
        add(f'zero-destination-result-{index}', 0, 0, 4)
        add(f'zero-destination-{index}', 9, 7)
    for width, height in ((128, 90), (512, 30)):
        add(f'histogram-{width}x{height}', width + 7, height + 5)
    add('borrowed-dc-final', 12, 10)
    assert len(rows) == 39
    return rows


EXPECTED_RECORDS = expected_records()


def parse_records(data):
    assert data[:8] == b'P24DIB\0\1', 'Record magic'
    offset = 8
    rows = []
    payloads = {}
    def u32():
        nonlocal offset
        assert offset + 4 <= len(data), 'Truncated record field'
        result = struct.unpack_from('<I', data, offset)[0]
        offset += 4
        return result
    while True:
        length = u32()
        if length == 0:
            break
        assert 0 < length < 1024 and offset + length <= len(data), 'Record name length'
        name = data[offset:offset + length].decode('ascii')
        offset += length
        assert name not in payloads, ('Duplicate record', name)
        width, height, size = u32(), u32(), u32()
        assert size <= 16 * 1024 * 1024 and offset + size <= len(data), (name, 'Record bounds')
        payloads[name] = data[offset:offset + size]
        offset += size
        rows.append((name, width, height, size))
    assert offset == len(data), 'Trailing record data'
    assert rows == EXPECTED_RECORDS, ('Record schema/order', rows)
    return payloads


def color(x, y):
    return ((x * 37 + y * 19 + 17) & 255, (x * 11 + y * 53 + 29) & 255, (x * 71 + y * 7 + 43) & 255)


def check_rgb(data, width, height, expected):
    assert len(data) == width * height * 4
    for y in range(height):
        for x in range(width):
            red, green, blue = expected(x, y)
            offset = (y * width + x) * 4
            assert data[offset:offset + 3] == bytes((blue, green, red)), ('Pixel mismatch', x, y)


def verify_binary(data):
    rows = parse_records(data)
    background = (59, 43, 27)
    bg_pixel = bytes((27, 43, 59, 213))
    assert rows['empty-target'] == bg_pixel * (9 * 7)
    for width, height in ((1, 1), (1, 7), (7, 1), (3, 5), (17, 9), (128, 90), (512, 30)):
        expected = struct.pack('<IiiHHIIiiII', 40, width, height, 1, 32, 0, 0, 1000, 1000, 0, 0)
        expected += bytes(width * height * 4 + 8)
        assert rows[f'zero-{width}x{height}'] == expected
    source = bytearray()
    export8 = bytearray()
    export16 = bytearray()
    for y in reversed(range(9)):
        for x in range(17):
            red, green, blue = color(x, y)
            source.extend((blue, green, red, (x * 13 + y * 5 + 91) & 255))
    for y in range(9):
        for x in range(17):
            red, green, blue = color(x, y)
            export8.extend((red, green, blue))
            export16.extend((red, 0, green, 0, blue, 0))
    assert rows['source-bgrx-bottom-up'] == source
    assert rows['export-rgb8-top-down'] == export8 and rows['export-rgb16-big-endian-top-down'] == export16
    def rectangle(x, y, origin_x, origin_y, width, height, scale=1):
        local_x, local_y = x - origin_x, y - origin_y
        return color(local_x // scale, local_y // scale) if 0 <= local_x < width * scale and 0 <= local_y < height * scale else background
    for scale in (1, 2, 3, 4, 8):
        check_rgb(rows[f'integer-zoom-{scale}'], 5 * scale + 6, 3 * scale + 5,
                  lambda x, y, s=scale: rectangle(x, y, 3, 2, 5, 3, s))
    check_rgb(rows['negative-offset'], 20, 12, lambda x, y: rectangle(x, y, -4, -2, 17, 9))
    check_rgb(rows['explicit-clip'], 20, 14, lambda x, y: color(x - 2, y - 1) if 4 <= x < 13 and 2 <= y < 8 else background)
    before = struct.unpack('<10i', rows['dc-before'])
    after = struct.unpack('<10i', rows['dc-after'])
    assert before == (8, 4, 2, 3, 5, 7, 7, 11, 14, 22), before
    assert after[0] == before[0] and after[1] == 3, after
    for name in ('reserved-zero', 'reserved-varied'):
        check_rgb(rows[name], 24, 16, lambda x, y: rectangle(x, y, 2, 3, 17, 9))
    for index in range(2):
        assert struct.unpack('<i', rows[f'zero-destination-result-{index}'])[0] in (0, 1)
        assert rows[f'zero-destination-{index}'] == bg_pixel * (9 * 7)
    for width, height in ((128, 90), (512, 30)):
        check_rgb(rows[f'histogram-{width}x{height}'], width + 7, height + 5,
                  lambda x, y, w=width, h=height: rectangle(x, y, 3, 2, w, h))
    check_rgb(rows['borrowed-dc-final'], 12, 10,
              lambda x, y: (11, 22, 33) if x == y == 0 else rectangle(x, y, 3, 2, 5, 3))
    # Fractional zoom and complete mapping-state truth come from the actual
    # frozen CDIB on the same runner. All four bytes are compared, with no masks.
    return {'records': len(rows), 'payloads': {name: fingerprint(payload) for name, payload in rows.items()},
            'zero_destination_results': [struct.unpack('<i', rows[f'zero-destination-result-{i}'])[0] for i in range(2)],
            'dc_before': list(before), 'dc_after': list(after)}


def verify_log(data, native=False):
    if native:
        expected = ''.join('PASS ' + name + '\r\n' for name in NATIVE_CASES + ['native_bitmap_service'])
    else:
        expected = ''.join('PASS ' + name + '\r\n' for name in COMMON_CASES) + 'RECORDS 39\r\nPASS bitmap_common\r\n'
    assert data == expected.encode('ascii'), ('Unexpected test log', data.decode('ascii', errors='replace'))


def parser_self_test():
    def encode(rows):
        data = bytearray(b'P24DIB\0\1')
        for name, width, height, size in rows:
            label = name.encode('ascii')
            data += struct.pack('<I', len(label)) + label + struct.pack('<III', width, height, size) + bytes(size)
        return bytes(data + bytes(4))
    valid_structure = encode(EXPECTED_RECORDS)
    assert len(parse_records(valid_structure)) == 39
    corruptions = [valid_structure[:-1], valid_structure + b'x', b'X' + valid_structure[1:],
                   encode(EXPECTED_RECORDS[:-1]), encode([EXPECTED_RECORDS[1], EXPECTED_RECORDS[0], *EXPECTED_RECORDS[2:]]),
                   encode([EXPECTED_RECORDS[0], EXPECTED_RECORDS[0], *EXPECTED_RECORDS[2:]])]
    changed = list(EXPECTED_RECORDS)
    name, width, height, size = changed[0]
    changed[0] = (name, width + 1, height, size)
    corruptions.append(encode(changed))
    for bad in corruptions:
        try:
            parse_records(bad)
        except (AssertionError, UnicodeError, struct.error):
            pass
        else:
            raise AssertionError('Parser accepted malformed evidence')
    try:
        verify_binary(valid_structure)
    except AssertionError:
        pass
    else:
        raise AssertionError('Ground-truth checks accepted zeroed fake pixels')
    return {'valid_schema': 1, 'malformed_schema_rejected': len(corruptions), 'fake_pixels_rejected': 1}


def machine(path):
    data = path.read_bytes()
    assert len(data) >= 64 and data[:2] == b'MZ'
    offset = struct.unpack_from('<I', data, 60)[0]
    assert offset + 24 <= len(data) and data[offset:offset + 4] == b'PE\0\0'
    return struct.unpack_from('<H', data, offset + 4)[0]


def verify_imports(data, native):
    names = sorted(set(re.findall(r'^\s+([A-Za-z0-9_.-]+\.dll)\s*$', data.decode('ascii', errors='strict'), re.MULTILINE)), key=str.lower)
    lower = [name.lower() for name in names]
    assert names and {'kernel32.dll', 'gdi32.dll', 'user32.dll'} <= set(lower), names
    if native:
        assert not any(word in name for name in lower for word in FORBIDDEN_IMPORTS), names
    return names


def build(folder, arch, legacy):
    folder.mkdir(parents=True, exist_ok=True)
    name = 'BitmapLegacy' if legacy else 'BitmapNative'
    sources = [ROOT / 'tests/P24NativeBitmapTest.cpp']
    if legacy:
        sources.append(ROOT / 'source/Dib.cpp')
    items = ''.join('<ClCompile Include="' + escape(str(path)) + '"' +
                    ('><TreatWarningAsError>false</TreatWarningAsError><WarningLevel>Level3</WarningLevel></ClCompile>'
                     if path.name == 'Dib.cpp' else '/>') for path in sources)
    definitions = 'NDEBUG;_CONSOLE;UNICODE;_UNICODE;' + ('P24_LEGACY;' if legacy else '')
    project = rf'''<?xml version="1.0" encoding="utf-8"?>
<Project DefaultTargets="Build" xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
<ItemGroup Label="ProjectConfigurations"><ProjectConfiguration Include="Release|{arch}"><Configuration>Release</Configuration><Platform>{arch}</Platform></ProjectConfiguration></ItemGroup>
<PropertyGroup Label="Globals"><ProjectGuid>{{BC07676D-8234-4644-A879-A904F3B3CA88}}</ProjectGuid><WindowsTargetPlatformVersion>10.0</WindowsTargetPlatformVersion></PropertyGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.Default.props"/>
<PropertyGroup Label="Configuration"><ConfigurationType>Application</ConfigurationType><PlatformToolset>v145</PlatformToolset><UseOfMfc>{'Static' if legacy else 'false'}</UseOfMfc><CharacterSet>Unicode</CharacterSet><UseDebugLibraries>false</UseDebugLibraries></PropertyGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.props"/>
<PropertyGroup><OutDir>$(ProjectDir)</OutDir><IntDir>$(ProjectDir)obj\</IntDir><TargetName>{name}</TargetName></PropertyGroup>
<ItemDefinitionGroup><ClCompile><PrecompiledHeader>NotUsing</PrecompiledHeader><RuntimeLibrary>MultiThreaded</RuntimeLibrary><LanguageStandard>stdcpp23</LanguageStandard><Optimization>MaxSpeed</Optimization><ExceptionHandling>Sync</ExceptionHandling><WarningLevel>Level4</WarningLevel><TreatWarningAsError>true</TreatWarningAsError><PreprocessorDefinitions>{definitions}%(PreprocessorDefinitions)</PreprocessorDefinitions><AdditionalIncludeDirectories>{escape(str(ROOT / 'source'))};{escape(str(ROOT / 'tests'))};%(AdditionalIncludeDirectories)</AdditionalIncludeDirectories><AdditionalOptions>/utf-8 %(AdditionalOptions)</AdditionalOptions></ClCompile><Link><SubSystem>Console</SubSystem><AdditionalDependencies>Gdi32.lib;User32.lib;%(AdditionalDependencies)</AdditionalDependencies></Link></ItemDefinitionGroup>
<ItemGroup>{items}</ItemGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.targets"/>
</Project>'''
    project_path = folder / 'project.vcxproj'
    project_path.write_text(project, encoding='utf-8')
    with (folder / 'build.log').open('wb') as log:
        result = subprocess.run(['msbuild', str(project_path), '/m', '/p:Configuration=Release', '/p:Platform=' + arch, '/v:normal'],
                                cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, timeout=600)
    assert result.returncode == 0, (folder / 'build.log').read_text(errors='replace')[-12000:]
    executable = folder / (name + '.exe')
    assert machine(executable) == MACHINES[arch]
    imports = subprocess.check_output(['dumpbin', '/nologo', '/dependents', str(executable)], timeout=60)
    (folder / 'imports.txt').write_bytes(imports)
    return executable, verify_imports(imports, not legacy)


def execute(executable, folder, native=False):
    label = 'native' if native else 'common'
    arguments = ['--native'] if native else ['--common', str(folder / 'common.bin')]
    result = subprocess.run([str(executable), *arguments], cwd=folder, capture_output=True, timeout=120)
    (folder / (label + '.log')).write_bytes(result.stdout)
    (folder / (label + '.stderr')).write_bytes(result.stderr)
    assert result.returncode == 0 and not result.stderr, (result.returncode, result.stderr.decode('utf-8', errors='replace'))
    verify_log(result.stdout, native)
    return None if native else verify_binary((folder / 'common.bin').read_bytes())


def native(out, arch):
    assert os.name == 'nt' and os.environ.get('GITHUB_ACTIONS') == 'true'
    assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted' and os.environ.get('RUNNER_ARCH', '').upper() == arch.upper()
    out.mkdir(parents=True, exist_ok=True)
    report = {'status': 'RUNNING', 'architecture': arch}
    save(out / 'report.json', report)
    try:
        source = source_gate()
        report.update(source=source, parser=parser_self_test())
        save(out / 'report.json', report)
        legacy_exe, legacy_imports = build(out / 'legacy', arch, True)
        native_exe, native_imports = build(out / 'native', arch, False)
        legacy_schema = execute(legacy_exe, out / 'legacy')
        native_schema = execute(native_exe, out / 'native')
        assert legacy_schema == native_schema
        assert (out / 'legacy/common.bin').read_bytes() == (out / 'native/common.bin').read_bytes(), 'Native/legacy full pixel-state stream mismatch'
        assert (out / 'legacy/common.log').read_bytes() == (out / 'native/common.log').read_bytes()
        execute(native_exe, out / 'native', True)
        assert source_gate() == source, 'Source changed during qualification'
        paths = []
        for kind, name in (('legacy', 'BitmapLegacy.exe'), ('native', 'BitmapNative.exe')):
            paths += [kind + '/' + path for path in (name, 'build.log', 'imports.txt', 'project.vcxproj', 'common.bin', 'common.log', 'common.stderr')]
        paths += ['native/native.log', 'native/native.stderr']
        report.update(status='PASS', decision='STANDALONE_BITMAP_PARITY_PASS', common=native_schema,
                      common_groups=len(COMMON_CASES), native_groups=len(NATIVE_CASES),
                      imports={'legacy': legacy_imports, 'native': native_imports},
                      files={path: fileinfo(out / path) for path in paths}, errors=[])
        save(out / 'report.json', report)
        print('P2.4 native bitmap ' + json.dumps({'status': report['status'], 'architecture': arch,
              'records': native_schema['records'], 'common_groups': len(COMMON_CASES), 'native_groups': len(NATIVE_CASES),
              'common_bytes': report['files']['native/common.bin'], 'imports': native_imports}), flush=True)
    except Exception as error:
        report.update(status='FAIL', errors=[str(error)])
        save(out / 'report.json', report)
        raise


def replay(folder, arch, source):
    report = json.loads((folder / 'report.json').read_text(encoding='utf-8'))
    assert report['status'] == 'PASS' and report['decision'] == 'STANDALONE_BITMAP_PARITY_PASS' and not report['errors']
    assert report['architecture'] == arch and report['source'] == source
    assert report['common_groups'] == 14 and report['native_groups'] == 6 and report['parser'] == parser_self_test()
    expected_files = set()
    for kind, name in (('legacy', 'BitmapLegacy.exe'), ('native', 'BitmapNative.exe')):
        expected_files.update(kind + '/' + path for path in (name, 'build.log', 'imports.txt', 'project.vcxproj', 'common.bin', 'common.log', 'common.stderr'))
    expected_files.update(('native/native.log', 'native/native.stderr'))
    assert set(report['files']) == expected_files
    for relative, evidence in report['files'].items():
        assert fileinfo(folder / relative) == evidence, relative
    for kind, name in (('legacy', 'BitmapLegacy.exe'), ('native', 'BitmapNative.exe')):
        assert machine(folder / kind / name) == MACHINES[arch]
        assert report['imports'][kind] == verify_imports((folder / kind / 'imports.txt').read_bytes(), kind == 'native')
        verify_log((folder / kind / 'common.log').read_bytes())
        assert not (folder / kind / 'common.stderr').read_bytes()
        assert verify_binary((folder / kind / 'common.bin').read_bytes()) == report['common']
    assert (folder / 'native/common.bin').read_bytes() == (folder / 'legacy/common.bin').read_bytes()
    assert (folder / 'native/common.log').read_bytes() == (folder / 'legacy/common.log').read_bytes()
    verify_log((folder / 'native/native.log').read_bytes(), True)
    assert not (folder / 'native/native.stderr').read_bytes()
    return report


def cross(inputs, out):
    source = source_gate()
    rows = {arch: replay(inputs / arch, arch, source) for arch in MACHINES}
    for relative in ('native/common.bin', 'native/common.log', 'native/native.log'):
        assert (inputs / 'x64' / relative).read_bytes() == (inputs / 'ARM64' / relative).read_bytes(), relative
    assert rows['x64']['common'] == rows['ARM64']['common']
    report = {'status': 'PASS', 'decision': 'NATIVE_BITMAP_INTEGRATION_TRIAL_ELIGIBLE', 'source': source,
              'architectures': rows, 'common_groups': 14, 'native_groups': 6, 'records': 39,
              'scope': 'Standalone 32-bpp bottom-up preview buffer, actual GDI rendering and synthetic export-layout consumers. No full-product export/UI qualification.',
              'errors': []}
    save(out, report)
    print('P2.4 bitmap cross ' + json.dumps({'status': report['status'], 'decision': report['decision'],
          'records': 39, 'common_groups': 14, 'native_groups': 6,
          'stream': rows['x64']['files']['native/common.bin']}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-only', action='store_true')
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--arch', choices=tuple(MACHINES))
    parser.add_argument('--cross', type=Path)
    parser.add_argument('--out', type=Path)
    arguments = parser.parse_args()
    if arguments.self_test:
        print('P2.4 parser self-test ' + json.dumps(parser_self_test()))
    elif arguments.source_only:
        print('P2.4 source gate ' + json.dumps({'source': source_gate(), 'parser': parser_self_test()}))
    elif arguments.cross is not None and arguments.out is not None:
        cross(arguments.cross.resolve(), arguments.out.resolve())
    elif arguments.arch is not None and arguments.out is not None:
        native(arguments.out.resolve(), arguments.arch)
    else:
        parser.error('Use --source-only, --self-test, --arch ARCH --out DIR, or --cross DIR --out FILE')
