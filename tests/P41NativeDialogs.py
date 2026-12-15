"""P4.1 four-dialog trial: actual legacy implementations versus native Win32.

The reference EXE supplies resources only. The legacy host separately builds
the original About/Export/ExportTiff/VideoRange source at a pinned commit.
Every visible dialog is compared on the same hosted Windows machine using
all raw RGB bytes, control geometry, focus, tab order and returned values.
This cohort is not a qualification of the remaining dialogs or main frame.
"""
from __future__ import annotations

import argparse
import ctypes as C
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import struct
import subprocess
import time
import traceback
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
PIN = 'a3b71686340c479512bf4e1a47ba5fc873fcc6d7'
SCHEMA = 'jpeg-snoop-p41-native-dialogs-v1'
SCOPE = ('Four resource dialogs only: About, JPEG export, TIFF export, Video Range. '
         'Original legacy source is the independent behavioral reference; the product EXE is loaded '
         'as resource data only. Addressed control messages exercise functional routes; no global input. '
         'Same-host complete dialog pixels are exact, without masks or tolerances.')
LIBRARY = ('source/native_ui/Dialogs.h', 'source/native_ui/Dialogs.cpp',
           'source/native_ui/DialogRuntime.h', 'source/native_ui/DialogRuntime.cpp',
           'source/native_ui/NativeUi.vcxproj')
TRIAL = LIBRARY + ('tests/P41NativeDialogsHost.cpp', 'tests/P41NativeDialogs.py', 'tests/P41UiCapture.h')
SUPPORT = ('tests/P121UiResourceBaseline.py', 'tests/P122RuntimeBaseline.py',
           'tests/P122CommandBaseline.py', 'tests/P23NativeShell.py')
LEGACY_CPP = ('AboutDlg', 'ExportDlg', 'ExportTiffDlg', 'VideoRangeDlg')
LEGACY_FILES = tuple('source/' + name + '.' + ext for name in LEGACY_CPP for ext in ('cpp', 'h')) + (
    'source/AboutLicense.h', 'source/resource.h', 'source/stdafx.h', 'source/snoop.h',
    'source/ExportSizeRange.h', 'source/JPEGsnoop.rc', 'res/JPEGsnoop.manifest', 'LICENSE.txt')
COHORT = {'about': (100, 'About JPEGsnoop'), 'export-jpeg': (112, 'Export JPEG Settings'),
          'export-tiff': (116, 'Export as TIFF'), 'video-range': (147, 'Video Export Range')}
MACHINES = {'x64': 0x8664, 'ARM64': 0xAA64}
# Exact adopted P22g product artifacts, run 49553552414. No unadmitted EXE
# may serve as the resource oracle, even if a caller supplies its own hash.
RESOURCE_PRODUCTS = {
    'x64': {'bytes': 4528640, 'sha256': 'c42132faf4254a6677b0463b01514bc5d8268a05d6735ab44c0234502df80f25'},
    'ARM64': {'bytes': 5159424, 'sha256': 'ec338fe3eb4b6df133cb4fec18ae211daf63abaddc155861049d2bbc6bc0a44c'},
}
JPEG_IDS = (1052, 1053, 1077, 1081, 1078, 1122)
TIFF_IDS = (1115, 1113, 1114)
FILENAME = 'C:\\P41 fixture Ж\\image 图像.tif'
# Actual original UINT DDX observations on both architectures, run 49597309112.
# None means numeric validation failed without changing the original value.
NUMERIC_ORACLE = (
    ('', None), ('invalid', None), ('0', 0), ('17', 17), ('+17', 17), ('-1', 0xffffffff),
    ('4294967295', 0xffffffff), ('4294967296', 0), ('4294967297', 1),
    ('18446744073709551615', 0xffffffff), ('18446744073709551616', 0xffffffff),
    (' 17', 17), ('17 ', 17), ('\t17\t', 17), ('17garbage', 17), ('17\n', 17), ('0x10', 0),
    ('000000000000000000000000000000017', 17), ('0000000000000000000000000000000017', 17),
    ('99999999999999999999999999999999999', 0xffffffff), ('-4294967296', 0),
    ('-18446744073709551615', 1), ('\v17', 17), ('17\v', 17),
)
CAPTURE_IDLE_SECONDS = .35
CAPTURE_INTERVAL_SECONDS = .15
CAPTURE_SAMPLES = 3
GDI_CAPTURE_MESSAGE = 0x8000 + 0x542
GDI_COMPLETION = {'all_windows_on_owner_thread': True, 'captured_on_owner_thread': True,
                  'child_threads_verified': True, 'gdi_flushed_before_read': True, 'capture_reply': 1}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def info(path):
    raw = Path(path).read_bytes()
    return {'bytes': len(raw), 'sha256': sha(raw)}


def save(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=True) + '\n', encoding='utf-8')


def decode_capture_record(data, width, height):
    assert 0 < width <= 4096 and 0 < height <= 4096
    assert len(data) == 20 + width * height * 3 and data[:8] == b'P41RGB01', 'invalid native capture record'
    assert struct.unpack_from('<III', data, 8) == (width, height, 7), 'native capture dimensions/completion'
    return data[20:]


def capture_from_owner(g, owner, window, folder, sequence, width, height):
    assert 0 <= sequence < 1000000
    ui_thread = g.pidof(owner, None)
    assert ui_thread and {g.pidof(item, None) for item in [window] + g.collect(g.enumchild, window)} == {ui_thread}
    file = folder / f'p41-ui-{sequence:06d}.bin'
    assert not file.exists(), 'capture destination already exists'
    reply = g.message(owner, GDI_CAPTURE_MESSAGE, window, sequence)
    assert reply == 1, ('native GUI-thread capture failed', reply)
    assert file.stat().st_size == 20 + width * height * 3
    raw = decode_capture_record(file.read_bytes(), width, height)
    completion = {'all_windows_on_owner_thread': True, 'captured_on_owner_thread': True,
                  'child_threads_verified': True, 'gdi_flushed_before_read': True, 'capture_reply': reply}
    record = {'sequence': sequence, 'file': file.name, 'record': info(file)}
    return raw, completion, record


def verify_capture_record(folder, sample, sequence, width, height, raw):
    filename = f'p41-ui-{sequence:06d}.bin'
    file = safe_file(folder, filename)
    assert sample['capture_record'] == {'sequence': sequence, 'file': filename, 'record': info(file)}
    assert sample['gdi_completion'] == GDI_COMPLETION
    assert decode_capture_record(file.read_bytes(), width, height) == raw


def capture_record_self_test():
    pixels = bytes((0, 17, 255, 254, 33, 1))
    record = b'P41RGB01' + struct.pack('<III', 2, 1, 7) + pixels
    assert decode_capture_record(record, 2, 1) == pixels
    malformed = (b'BADMAGIC' + record[8:], record[:-1], record + b'\0',
                 record[:16] + struct.pack('<I', 3) + record[20:])
    for data in malformed:
        try:
            decode_capture_record(data, 2, 1)
        except AssertionError:
            continue
        raise AssertionError('malformed native capture record accepted')
    return 5


def inventory(root):
    result = {}
    for path in sorted(Path(root).rglob('*')):
        assert not path.is_symlink()
        if path.is_file() and path.name != 'p41-report.json' and 'obj' not in path.relative_to(root).parts:
            result[path.relative_to(root).as_posix()] = info(path)
    return result


def safe_file(root, name):
    relative = PurePosixPath(name)
    assert relative.parts and not relative.is_absolute() and '..' not in relative.parts
    path = Path(root).joinpath(*relative.parts)
    assert path.is_file() and not path.is_symlink(), name
    return path


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args])


def source_gate():
    legacy = {}
    for name in LEGACY_FILES:
        raw = git('show', PIN + ':' + name)
        assert (ROOT / name).read_bytes().replace(b'\r\n', b'\n') == raw.replace(b'\r\n', b'\n'), name
        legacy[name] = {'bytes': len(raw), 'sha256': sha(raw)}
    native = {}
    for name in TRIAL:
        raw = (ROOT / name).read_bytes().replace(b'\r\n', b'\n')
        native[name] = {'bytes': len(raw), 'sha256': sha(raw)}
    for name in LIBRARY:
        if not name.endswith(('.cpp', '.h')):
            continue
        code = (ROOT / name).read_text(encoding='utf-8')
        assert not re.search(r'^\s*#\s*include\s*[<"](?:afx|atl)', code, re.I | re.M), name
        assert not re.search(r'\b(?:CString|CDialog|CWnd|CWinApp|CDataExchange|AfxMessageBox)\b',
                             re.sub(r'//[^\n]*|/\*.*?\*/', '', code, flags=re.S)), name
    support = {}
    for name in SUPPORT:
        raw = git('show', PIN + ':' + name)
        assert (ROOT / name).read_bytes().replace(b'\r\n', b'\n') == raw.replace(b'\r\n', b'\n'), name
        support[name] = {'bytes': len(raw), 'sha256': sha(raw)}
    return {'legacy_pin': PIN, 'legacy': legacy, 'candidate': native, 'unchanged_support': support}


def frozen_sources(destination):
    """Materialize exact committed originals and transitive headers, no rewrites."""
    listing = git('ls-tree', '-r', '-z', PIN, '--', 'source', 'third_party/libwebp/include', 'res/JPEGsnoop.manifest', 'LICENSE.txt')
    result = {}
    for record in listing.split(b'\0'):
        if not record:
            continue
        metadata, raw_name = record.split(b'\t', 1)
        mode, kind, blob = metadata.decode('ascii').split()
        assert mode == '100644' and kind == 'blob'
        name = raw_name.decode('utf-8')
        assert '..' not in PurePosixPath(name).parts
        raw = git('cat-file', 'blob', blob)
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        result[name] = {'blob': blob, 'bytes': len(raw), 'sha256': sha(raw)}
    assert all(name in result for name in LEGACY_FILES)
    return result


def jpeg_model(seeded=False):
    value = dict(zip(('overlays', 'insert_dht', 'force_eoi', 'ignore_eoi', 'force_soi', 'extract_all'),
                     (seeded, False, seeded, False, seeded, False)))
    value['offset_start'] = '0xFEDCBA98' if seeded else '0x00012345'
    return value


def video_model(seeded=False):
    return dict(zip(('minimum_value', 'maximum_value', 'minimum_unit', 'maximum_unit'),
                    (17, 42, 1, 2) if seeded else (2048, 20, 0, 3)))


def cases():
    rows = []
    def add(name, dialog, actions=(), *, seeded=False, close='ok', model=None, error=None):
        rows.append({'name': name, 'dialog': dialog, 'seeded': seeded, 'actions': list(actions),
                     'close': close, 'model': model, 'error': error})
    click = lambda control: ['click', control]
    text = lambda control, value: ['text', control, value]
    combo = lambda control, value: ['combo', control, value]
    add('about-ok', 'about')
    add('about-close', 'about', close='close')
    add('jpeg-default-ok', 'export-jpeg', model=jpeg_model())
    all_flags = jpeg_model()
    all_flags.update({key: True for key in all_flags if key != 'offset_start'})
    add('jpeg-all-ok', 'export-jpeg', [click(cid) for cid in JPEG_IDS], model=all_flags)
    add('jpeg-seeded-cancel', 'export-jpeg', [click(cid) for cid in JPEG_IDS], seeded=True,
        close='cancel', model=jpeg_model(True))
    mixed = jpeg_model()
    mixed['insert_dht'] = mixed['ignore_eoi'] = mixed['extract_all'] = True
    add('jpeg-mixed-ok', 'export-jpeg', [click(cid) for cid in (1053, 1081, 1122)], model=mixed)
    for fmt, name in enumerate(('rgb8', 'rgb16', 'ycc8')):
        add('tiff-' + name + '-ok', 'export-tiff', [click(TIFF_IDS[fmt])],
            model={'format': fmt, 'filename': FILENAME})
    add('tiff-seeded-cancel', 'export-tiff', [click(TIFF_IDS[2])], seeded=True, close='cancel',
        model={'format': 0, 'filename': FILENAME})
    add('video-default-ok', 'video-range', model=video_model())
    add('video-seeded-ok', 'video-range', seeded=True, model=video_model(True))
    edit = [text(1157, '37'), text(1158, '91'), combo(1159, 1), combo(1160, 2)]
    add('video-edit-ok', 'video-range', edit, model=dict(minimum_value=37, maximum_value=91, minimum_unit=1, maximum_unit=2))
    add('video-edit-cancel', 'video-range', edit, close='cancel', model=video_model())
    add('video-unlimited-ok', 'video-range', [text(1157, '4294967295'), text(1158, '0'), combo(1159, 3)],
        model=dict(minimum_value=4294967295, maximum_value=0, minimum_unit=3, maximum_unit=3))
    add('video-invalid-range', 'video-range', [text(1157, '21'), combo(1159, 3)], close='error-cancel',
        model=dict(minimum_value=21, maximum_value=20, minimum_unit=3, maximum_unit=3),
        error='The video minimum cannot exceed the video maximum.')
    add('video-invalid-min-unit', 'video-range', [combo(1159, -1)], close='error-cancel',
        model=dict(minimum_value=2048, maximum_value=20, minimum_unit=-1, maximum_unit=3),
        error='Select valid video size units.')
    add('video-invalid-max-unit', 'video-range', [combo(1160, -1)], close='error-cancel',
        model=dict(minimum_value=2048, maximum_value=20, minimum_unit=0, maximum_unit=-1),
        error='Select valid video size units.')
    for name, actions, model in (
        ('min-empty', [text(1157, '')], video_model()),
        ('min-nonnumeric', [text(1157, 'invalid')], video_model()),
        ('min-overflow', [text(1157, '4294967296')],
         dict(minimum_value=0, maximum_value=20, minimum_unit=0, maximum_unit=3)),
        ('max-nonnumeric', [text(1157, '19'), text(1158, 'invalid')],
         dict(minimum_value=19, maximum_value=20, minimum_unit=0, maximum_unit=3)),
    ):
        accepted = name == 'min-overflow'
        add('video-' + name, 'video-range', actions, close='ok' if accepted else 'error-cancel', model=model,
            error=None if accepted else 'Enter a positive integer.')
    for index, (value, parsed) in enumerate(NUMERIC_ORACLE):
        accepted = parsed is not None
        add(f'video-numeric-{index:02d}', 'video-range', [text(1157, value), text(1158, '0')],
            close='ok' if accepted else 'error-cancel',
            model=dict(minimum_value=parsed, maximum_value=0, minimum_unit=0, maximum_unit=3) if accepted else video_model(),
            error=None if accepted else 'Enter a positive integer.')
    assert len(rows) == 46 and len({row['name'] for row in rows}) == len(rows)
    return rows


CASES = cases()


def build(out, arch, snapshot):
    native = out / 'native'
    legacy = out / 'legacy'
    native.mkdir()
    legacy.mkdir()
    with (native / 'library-build.log').open('wb') as log:
        result = subprocess.run(['msbuild', str(ROOT / LIBRARY[-1]), '/m', '/p:Configuration=Release',
                                 '/p:Platform=' + arch, '/p:OutDir=' + str(native) + os.sep,
                                 '/p:IntDir=' + str(native / 'obj/library') + os.sep, '/v:normal'],
                                cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, timeout=600)
    assert result.returncode == 0, (native / 'library-build.log').read_text(errors='replace')[-18000:]
    assert (native / 'NativeUi.lib').is_file()
    raw = subprocess.check_output(['dumpbin', '/nologo', '/symbols', str(native / 'NativeUi.lib')], timeout=60)
    (native / 'library-symbols.txt').write_bytes(raw)
    assert not re.search(rb'\b(?:Afx[A-Za-z_]|CDialog|CWinApp|CDataExchange|CStringT|ATL::)', raw)
    headers = (native / 'library-build.log').read_text(errors='replace')
    assert not re.search(r'\b(?:afxwin|afxext|atlbase|atlstr)\.h\b', headers, re.I)
    executables = {}
    for mode, folder in (('legacy', legacy), ('native', native)):
        old = mode == 'legacy'
        sources = [ROOT / 'tests/P41NativeDialogsHost.cpp']
        if old:
            sources.extend(snapshot / ('source/' + name + '.cpp') for name in LEGACY_CPP)
        items = ''.join('<ClCompile Include="' + escape(str(path)) + '">' +
                        ('<WarningLevel>Level3</WarningLevel><TreatWarningAsError>false</TreatWarningAsError>' if path.name != 'P41NativeDialogsHost.cpp' else '') +
                        '</ClCompile>' for path in sources)
        includes = ([snapshot / 'source', snapshot / 'third_party/libwebp/include'] if old else []) + [ROOT / 'source']
        definitions = 'NDEBUG;_CONSOLE;UNICODE;_UNICODE;' + ('P41_LEGACY;' if old else 'NOMINMAX;')
        dependencies = 'Comctl32.lib;User32.lib;Gdi32.lib;' + ('' if old else escape(str(native / 'NativeUi.lib')) + ';')
        project = rf'''<?xml version="1.0" encoding="utf-8"?>
<Project DefaultTargets="Build" xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
<ItemGroup Label="ProjectConfigurations"><ProjectConfiguration Include="Release|{arch}"><Configuration>Release</Configuration><Platform>{arch}</Platform></ProjectConfiguration></ItemGroup>
<PropertyGroup Label="Globals"><ProjectGuid>{{43A02B1B-A773-4D50-98C8-81156544CBA9}}</ProjectGuid><WindowsTargetPlatformVersion>10.0</WindowsTargetPlatformVersion></PropertyGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.Default.props"/>
<PropertyGroup Label="Configuration"><ConfigurationType>Application</ConfigurationType><PlatformToolset>v145</PlatformToolset><UseOfMfc>{'Static' if old else 'false'}</UseOfMfc><CharacterSet>Unicode</CharacterSet><UseDebugLibraries>false</UseDebugLibraries></PropertyGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.props"/>
<PropertyGroup><OutDir>$(ProjectDir)</OutDir><IntDir>$(ProjectDir)obj\host\</IntDir><TargetName>P41Dialogs</TargetName></PropertyGroup>
<ItemDefinitionGroup><ClCompile><PrecompiledHeader>NotUsing</PrecompiledHeader><RuntimeLibrary>MultiThreaded</RuntimeLibrary><LanguageStandard>stdcpp23</LanguageStandard><Optimization>MaxSpeed</Optimization><ExceptionHandling>Sync</ExceptionHandling><WarningLevel>Level4</WarningLevel><TreatWarningAsError>true</TreatWarningAsError><PreprocessorDefinitions>{definitions}%(PreprocessorDefinitions)</PreprocessorDefinitions><AdditionalIncludeDirectories>{';'.join(escape(str(path)) for path in includes)};%(AdditionalIncludeDirectories)</AdditionalIncludeDirectories><AdditionalOptions>/utf-8 /permissive- /Zc:__cplusplus %(AdditionalOptions)</AdditionalOptions></ClCompile><Link><SubSystem>Console</SubSystem><AdditionalDependencies>{dependencies}%(AdditionalDependencies)</AdditionalDependencies><GenerateDebugInformation>false</GenerateDebugInformation></Link><Manifest><AdditionalManifestFiles>{escape(str(snapshot / 'res/JPEGsnoop.manifest'))};%(AdditionalManifestFiles)</AdditionalManifestFiles></Manifest></ItemDefinitionGroup>
<ItemGroup>{items}</ItemGroup><Import Project="$(VCTargetsPath)\Microsoft.Cpp.targets"/>
</Project>'''
        project_path = folder / 'host.vcxproj'
        project_path.write_text(project, encoding='utf-8')
        with (folder / 'host-build.log').open('wb') as log:
            result = subprocess.run(['msbuild', str(project_path), '/m', '/p:Configuration=Release', '/p:Platform=' + arch, '/v:normal'],
                                    cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, timeout=600)
        assert result.returncode == 0, (folder / 'host-build.log').read_text(errors='replace')[-18000:]
        exe = folder / 'P41Dialogs.exe'
        raw = subprocess.check_output(['dumpbin', '/nologo', '/dependents', str(exe)], timeout=60)
        (folder / 'imports.txt').write_bytes(raw)
        executables[mode] = exe
    import P23NativeShell as shell
    imports = shell.pe_imports(executables['native'], arch)
    result = subprocess.run([str(executables['native']), '--contract'], capture_output=True, timeout=30)
    (native / 'contract.stdout').write_bytes(result.stdout)
    (native / 'contract.stderr').write_bytes(result.stderr)
    assert result.returncode == 0 and not result.stderr
    assert result.stdout.decode('ascii').replace('\r\n', '\n') == (
        'PASS invalid_context_without_ui\nPASS missing_template_without_ui\nPASS modal_result_values\n'
        'PASS native_dialog_contract cases=3\n')
    return executables, imports


def resource_evidence(product, out, arch):
    import P121UiResourceBaseline as resource
    raw = product.read_bytes()
    pe = struct.unpack_from('<I', raw, 60)[0]
    assert struct.unpack_from('<H', raw, pe + 4)[0] == MACHINES[arch]
    rows = {}
    selected = {value[0] for value in COHORT.values()}
    for path, payload, codepage in resource.pe_resources(raw):
        if path[0] == 5 and path[1] in selected:
            assert path[1] not in rows and path[2] == 1033
            name = f'resources/dialog-{path[1]}.bin'
            target = out / name
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(payload)
            parsed = resource.dialog(payload)
            rows[path[1]] = {'path': path, 'file': name, 'payload': info(target), 'codepage': codepage, 'parsed': parsed}
    assert set(rows) == selected
    return rows


def run_case(exe, product, folder, case):
    import P122RuntimeBaseline as g
    from ctypes import wintypes as W
    from PIL import Image

    folder.mkdir(parents=True)
    command = [str(exe), '--resource', str(product), '--dialog', case['dialog'], '--show', '--capture-dir', str(folder)]
    if case['seeded']:
        command.append('--seeded')
    process = subprocess.Popen(command, cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               creationflags=subprocess.CREATE_NO_WINDOW)
    observation = {'case': case, 'snapshots': {}, 'actions': []}
    capture_sequence = 0
    get_next = g.api(g.U, 'GetNextDlgTabItem', W.HWND, W.HWND, W.HWND, W.BOOL)
    get_long = g.api(g.U, 'GetWindowLongPtrW', C.c_ssize_t, W.HWND, C.c_int)
    get_window = g.api(g.U, 'GetWindow', W.HWND, W.HWND, W.UINT)
    redraw = g.api(g.U, 'RedrawWindow', W.BOOL, W.HWND, C.c_void_p, W.HANDLE, W.UINT)
    class GuiInfo(C.Structure):
        _fields_ = [('size', W.DWORD), ('flags', W.DWORD), ('active', W.HWND), ('focus', W.HWND),
                    ('capture', W.HWND), ('menu', W.HWND), ('move', W.HWND), ('caret', W.HWND), ('rect', W.RECT)]
    gui_info = g.api(g.U, 'GetGUIThreadInfo', W.BOOL, W.DWORD, C.POINTER(GuiInfo))

    def own(window):
        assert process.poll() is None, ('host exited before action', case['name'], process.returncode)
        pid = W.DWORD()
        assert window and g.pidof(window, C.byref(pid)) and pid.value == process.pid, 'foreign window'
        return window

    def find(caption):
        return next((w for w in g.owned(process.pid) if g.visible(w) and g.txt(g.klass, w) == '#32770'
                     and g.txt(g.title, w) == caption), None)

    def text(window):
        length = g.message(own(window), 0xE)
        assert 0 <= length <= 128 * 1024
        value = C.create_unicode_buffer(length + 2)
        copied = g.message(window, 0xD, len(value), C.addressof(value))
        assert copied <= length + 1
        return value.value

    def focus(window):
        data = GuiInfo()
        data.size = C.sizeof(data)
        assert gui_info(g.pidof(own(window), None), C.byref(data))
        return data.focus

    def control(window, cid):
        item = own(g.getdlgitem(own(window), cid))
        assert g.visible(item) and g.enabled(item)
        return item

    def tabs(window):
        first = get_next(own(window), None, False)
        assert first
        sequence = []
        item = first
        for _ in range(64):
            own(item)
            sequence.append(g.controlid(item))
            item = get_next(window, item, False)
            if item == first:
                return sequence
        raise AssertionError('unbounded tab cycle')

    def snapshot(window, name):
        own(window)
        # Observe the actual focus, edit selections and default button before
        # capture. Do not move focus to settle a caret: that could conceal a
        # DDX-selection or default-button mismatch between the two hosts.
        def current_state():
            children = []
            for child in g.collect(g.enumchild, window):
                own(child)
                row = {'id': g.controlid(child), 'class': g.txt(g.klass, child), 'text': text(child),
                       'rect': g.coords(g.rect, child), 'client': g.coords(g.client, child),
                       'visible': bool(g.visible(child)), 'enabled': bool(g.enabled(child)),
                       'style': get_long(child, -16) & 0xffffffff, 'exstyle': get_long(child, -20) & 0xffffffff}
                if row['class'].lower() == 'button':
                    row['check'] = g.message(child, 0xf0)
                if row['class'].lower() == 'combobox':
                    current = g.message(child, 0x147)
                    row['selection'] = C.c_ssize_t(current).value
                    row['item_count'] = g.message(child, 0x146)
                if row['class'].lower() == 'edit':
                    selection = g.message(child, 0xb0)
                    row['selection'] = [selection & 0xffff, (selection >> 16) & 0xffff]
                    row['first_line'] = g.message(child, 0xce)
                children.append(row)
            metadata = {'title': text(window), 'class': g.txt(g.klass, window), 'rect': g.coords(g.rect, window),
                        'client': g.coords(g.client, window), 'dpi': g.dpi(window),
                        'focus_id': g.controlid(focus(window)) if focus(window) else None,
                        'tab_order': tabs(window), 'children': children,
                        'default_button': g.message(window, 0x400)}  # DM_GETDEFID, complete result
            return metadata
        metadata = current_state()
        left, top, right, bottom = metadata['rect']
        width, height = right - left, bottom - top
        assert 80 <= width <= 2048 and 60 <= height <= 2048
        def pixels():
            nonlocal capture_sequence
            assert redraw(window, None, None, 0x185)
            result = capture_from_owner(g, own(owner), own(window), folder, capture_sequence, width, height)
            capture_sequence += 1
            return result
        # Fixed read-only readiness protocol, identical for both lanes. The
        # old 80-ms pair once captured a focused edit as parent background.
        # Do not retry based on reference pixels or move focus to fix paint.
        trace = {'idle_seconds': CAPTURE_IDLE_SECONDS, 'interval_seconds': CAPTURE_INTERVAL_SECONDS,
                 'metadata_before_idle': metadata.copy(), 'samples': []}
        time.sleep(CAPTURE_IDLE_SECONDS)
        frames = []
        for index, extension in enumerate(('.sample-0.rgb', '.repeat.rgb', '.rgb')):
            if index:
                time.sleep(CAPTURE_INTERVAL_SECONDS)
            before = current_state()
            raw, completion, capture_record = pixels()
            after = current_state()
            filename = name + extension
            (folder / filename).write_bytes(raw)
            frames.append(raw)
            trace['samples'].append({'index': index, 'file': filename, 'raw': info(folder / filename),
                                     'metadata_before': before, 'metadata_after': after, 'gdi_completion': completion, 'capture_record': capture_record})
        save(folder / (name + '.samples.json'), trace)
        Image.frombytes('RGB', (width, height), raw).save(folder / (name + '.png'))
        metadata['raw'] = info(folder / (name + '.rgb'))
        metadata['stable_samples'] = CAPTURE_SAMPLES
        observation['snapshots'][name] = metadata
        save(folder / 'observation.json', observation)
        assert all(frame == frames[0] for frame in frames), ('dialog pixels did not settle', case['name'], name)
        state = trace['metadata_before_idle']
        assert all(sample['metadata_before'] == sample['metadata_after'] == state for sample in trace['samples']), (
            'dialog state changed during read-only capture', case['name'], name)

    def press(window, cid):
        item = control(window, cid)
        assert g.txt(g.klass, item).lower() == 'button'
        assert g.post(own(window), 0x111, cid, item)

    try:
        caption = COHORT[case['dialog']][1]
        window = g.wait(lambda: find(caption) if process.poll() is None else None, caption, 30)
        own(window)
        owner = own(get_window(window, 4))
        assert text(owner) == 'P41 original resource owner' and not g.enabled(owner)
        observation['owner'] = {'rect': g.coords(g.rect, owner), 'client': g.coords(g.client, owner), 'dpi': g.dpi(owner)}
        snapshot(window, 'initial')
        original_focus = focus(window)
        cycle = []
        for _ in tabs(window):
            g.message(window, 0x28)
            cycle.append(g.controlid(own(focus(window))))
        assert focus(window) == original_focus
        observation['tab_cycle'] = cycle
        for action in case['actions']:
            kind, cid, *values = action
            item = control(window, cid)
            if kind == 'click':
                assert g.txt(g.klass, item).lower() == 'button'
                g.message(item, 0xf5)
            elif kind == 'text':
                assert g.txt(g.klass, item).lower() == 'edit'
                value = C.create_unicode_buffer(values[0])
                assert g.message(item, 0xc, 0, C.addressof(value))
                assert text(item) == values[0]
            else:
                assert kind == 'combo' and g.txt(g.klass, item).lower() == 'combobox'
                g.message(item, 0x14e, values[0] & ((1 << (C.sizeof(C.c_void_p) * 8)) - 1))
                assert C.c_ssize_t(g.message(item, 0x147)).value == values[0]
                g.message(window, 0x111, cid | (1 << 16), item)
            observation['actions'].append(action)
        snapshot(window, 'edited')
        if case['close'] == 'error-cancel':
            press(window, 1)
            error = g.wait(lambda: find('JPEGsnoop'), 'validation message', 15)
            own(error)
            assert not g.enabled(window)
            messages = [text(child) for child in g.collect(g.enumchild, error) if g.txt(g.klass, child).lower() == 'static']
            snapshot(error, 'validation')
            assert case['error'] in messages, ('validation text', case['name'], messages)
            # A system MessageBox can expose its sole OK button as IDCANCEL
            # (observed on both actual MFC hosts), despite DM_GETDEFID=IDOK.
            # Route dismissal through the owned observed button; its complete
            # ID, focus, default-button, styles and pixels remain in comparison.
            buttons = [child for child in g.collect(g.enumchild, error)
                       if g.txt(g.klass, child).lower() == 'button' and g.visible(child) and g.enabled(child)]
            assert len(buttons) == 1 and text(own(buttons[0])) == 'OK'
            press(error, g.controlid(buttons[0]))
            g.wait(lambda: not find('JPEGsnoop') and g.enabled(window), 'validation dismissed', 15)
            snapshot(window, 'after-validation')
            press(window, 2)
        elif case['close'] == 'close':
            assert g.post(own(window), 0x10, 0, 0)
        else:
            press(window, 1 if case['close'] == 'ok' else 2)
        stdout, stderr = process.communicate(timeout=20)
        (folder / 'host.stdout').write_bytes(stdout)
        (folder / 'host.stderr').write_bytes(stderr)
        assert process.returncode == 0 and not stderr, (case['name'], process.returncode, stderr)
        observed = json.loads(stdout.decode('utf-8'))
        assert observed['schema'] == 'jpeg-snoop-p41-dialog-result-v1' and observed['dialog'] == case['dialog']
        assert observed['error'] == 0
        assert observed['result'] == (1 if case['close'] == 'ok' else 2)
        if case['model'] is not None:
            assert observed['model'] == case['model'], ('returned values', case['name'], observed)
        observation['result'] = observed
        observation['exit_code'] = process.returncode
        save(folder / 'observation.json', observation)
        print('P41 observed ' + exe.parent.name + ' ' + case['name'], flush=True)
        return observation
    except Exception:
        observation['error'] = traceback.format_exc()
        if process.poll() is None:
            try:
                save(folder / 'failure-windows.json', g.startup_windows(process.pid))
            except Exception as exc:
                observation['diagnostic_error'] = repr(exc)
        save(folder / 'observation.json', observation)
        raise
    finally:
        if process.poll() is None:
            process.kill()
        stdout, stderr = process.communicate(timeout=10)
        if not (folder / 'host.stdout').exists():
            (folder / 'host.stdout').write_bytes(stdout)
            (folder / 'host.stderr').write_bytes(stderr)


def verify(out):
    from PIL import Image
    import P121UiResourceBaseline as resource
    import P23NativeShell as shell

    out = Path(out)
    report = json.loads((out / 'p41-report.json').read_text(encoding='utf-8'))
    assert report['schema'] == SCHEMA and report['scope'] == SCOPE and report['status'] == 'PASS'
    assert report['case_failures'] == []
    assert report['files'] == inventory(out), 'evidence inventory changed'
    assert report['source'] == source_gate() and report['cases'] == CASES
    assert report['resource_product'] == info(out / 'resource-product.exe') == RESOURCE_PRODUCTS[report['arch']]
    assert len(report['files']) < 2500 and sum(value['bytes'] for value in report['files'].values()) < 512 * 1024 * 1024
    assert report['native_imports'] == shell.pe_imports(out / 'native/P41Dialogs.exe', report['arch'])
    expected_snapshot = {}
    listing = git('ls-tree', '-r', '-z', PIN, '--', 'source', 'third_party/libwebp/include', 'res/JPEGsnoop.manifest', 'LICENSE.txt')
    for record in listing.split(b'\0'):
        if not record:
            continue
        metadata, name = record.split(b'\t', 1)
        mode, kind, blob = metadata.decode('ascii').split()
        assert mode == '100644' and kind == 'blob'
        name = name.decode('utf-8')
        raw = safe_file(out, 'legacy-source/' + name).read_bytes()
        assert hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest() == blob
        expected_snapshot[name] = {'blob': blob, 'bytes': len(raw), 'sha256': sha(raw)}
    assert report['legacy_snapshot'] == expected_snapshot
    license_text = (out / 'legacy-source/LICENSE.txt').read_bytes().decode('ascii').replace('\n', '\r\n')
    version_source = (out / 'legacy-source/source/snoop.h').read_text(encoding='utf-8-sig')
    version = re.search(r'#define\s+VERSION_STR\s+_T\("([^"]+)"\)', version_source).group(1)
    resources = {str(path[1]): payload for path, payload, _ in resource.pe_resources((out / 'resource-product.exe').read_bytes())
                 if path[0] == 5 and path[1] in {value[0] for value in COHORT.values()}}
    assert set(resources) == set(report['resources'])
    for key, item in report['resources'].items():
        raw = safe_file(out, item['file']).read_bytes()
        assert raw == resources[key] and item['payload'] == info(out / item['file']) and item['parsed'] == resource.dialog(raw)
    captures = 0
    for case in CASES:
        pair = []
        for mode in ('legacy', 'native'):
            folder = out / mode / 'cases' / case['name']
            observed = json.loads((folder / 'observation.json').read_text(encoding='utf-8'))
            assert observed['case'] == case and observed['actions'] == case['actions'] and observed['exit_code'] == 0
            assert not (folder / 'host.stderr').read_bytes()
            assert observed['result'] == json.loads((folder / 'host.stdout').read_text(encoding='utf-8'))
            assert observed['result']['error'] == 0 and observed['result']['result'] == (1 if case['close'] == 'ok' else 2)
            if case['model'] is not None:
                assert observed['result']['model'] == case['model']
            else:
                assert observed['result']['model'] == {'version': version}
            expected = ['initial', 'edited'] + (['validation', 'after-validation'] if case['error'] else [])
            assert list(observed['snapshots']) == expected
            initial = observed['snapshots']['initial']
            assert initial['title'] == COHORT[case['dialog']][1]
            assert initial['focus_id'] == (1157 if case['dialog'] == 'video-range' else 1)
            assert initial['default_button'] == 0x534b0001
            assert len(observed['tab_cycle']) == len(initial['tab_order'])
            assert observed['tab_cycle'][-1] == initial['focus_id']
            if case['dialog'] == 'about':
                controls = {row['id']: row for row in initial['children'] if row['id'] in (1003, 1161)}
                assert controls[1003]['text'] == 'Version ' + version + ' (' + ('AMD64' if report['arch'] == 'x64' else 'ARM64') + ')'
                assert controls[1161]['text'] == license_text
                assert controls[1161]['selection'] == [0, 0] and controls[1161]['first_line'] == 0
            if case['error']:
                validation = observed['snapshots']['validation']
                buttons = [row for row in validation['children'] if row['class'].lower() == 'button']
                assert len(buttons) == 1 and buttons[0]['text'] == 'OK'
                assert buttons[0]['visible'] and buttons[0]['enabled']
                assert validation['title'] == 'JPEGsnoop' and validation['focus_id'] == buttons[0]['id']
                assert validation['tab_order'] == [buttons[0]['id']]
                assert validation['default_button'] == 0x534b0001
                assert case['error'] in [row['text'] for row in validation['children'] if row['class'].lower() == 'static']
                if case['error'] == 'Enter a positive integer.':
                    cid = 1158 if case['name'] == 'video-max-nonnumeric' else 1157
                    after = observed['snapshots']['after-validation']
                    assert after['focus_id'] == cid
                    edit = next(row for row in after['children'] if row['id'] == cid)
                    assert edit['selection'] == [0, len(edit['text'])]
            capture_sequence = 0
            for name, metadata in observed['snapshots'].items():
                x, y, right, bottom = metadata['rect']
                width, height = right - x, bottom - y
                assert 80 <= width <= 2048 and 60 <= height <= 2048 and metadata['stable_samples'] == CAPTURE_SAMPLES
                raw = (folder / (name + '.rgb')).read_bytes()
                assert len(raw) == width * height * 3 and raw == (folder / (name + '.repeat.rgb')).read_bytes()
                assert metadata['raw'] == info(folder / (name + '.rgb'))
                trace = json.loads((folder / (name + '.samples.json')).read_text(encoding='utf-8'))
                assert trace['idle_seconds'] == CAPTURE_IDLE_SECONDS and trace['interval_seconds'] == CAPTURE_INTERVAL_SECONDS
                state = {key: value for key, value in metadata.items() if key not in ('raw', 'stable_samples')}
                assert trace['metadata_before_idle'] == state and len(trace['samples']) == CAPTURE_SAMPLES
                for index, extension in enumerate(('.sample-0.rgb', '.repeat.rgb', '.rgb')):
                    sample = trace['samples'][index]
                    assert sample['index'] == index and sample['file'] == name + extension
                    assert sample['metadata_before'] == sample['metadata_after'] == state
                    assert sample['gdi_completion'] == GDI_COMPLETION
                    verify_capture_record(folder, sample, capture_sequence, width, height, raw)
                    capture_sequence += 1
                    assert sample['raw'] == info(folder / sample['file']) == metadata['raw']
                    assert (folder / sample['file']).read_bytes() == raw
                with Image.open(folder / (name + '.png')) as image:
                    image.load()
                    assert image.mode == 'RGB' and image.size == (width, height) and image.tobytes() == raw
                captures += 1
            assert {p.name for p in folder.glob('p41-ui-*.bin')} == {f'p41-ui-{i:06d}.bin' for i in range(capture_sequence)}
            pair.append(observed)
        assert pair[0] == pair[1], ('exact legacy/native observation differs', case['name'])
        for name in pair[0]['snapshots']:
            for extension in ('.rgb', '.repeat.rgb', '.sample-0.rgb', '.samples.json', '.png'):
                relative = 'cases/' + case['name'] + '/' + name + extension
                assert (out / 'legacy' / relative).read_bytes() == (out / 'native' / relative).read_bytes(), ('dialog pixels differ', case['name'], name)
    assert captures == sum(4 + (4 if row['error'] else 0) for row in CASES)
    return {'status': 'PASS', 'scope': SCOPE, 'dialogs': len(COHORT), 'cases': len(CASES),
            'captured_dialogs': captures, 'raw_stable_images': captures * CAPTURE_SAMPLES, 'comparison': 'EXACT'}


def native(out, arch, product, product_sha):
    assert os.name == 'nt' and os.environ.get('GITHUB_ACTIONS') == 'true'
    assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    assert os.environ.get('RUNNER_ARCH', '').upper() == arch.upper()
    out, product = out.resolve(), product.resolve()
    assert not out.exists() and product.is_file() and sha(product.read_bytes()) == product_sha
    assert info(product) == RESOURCE_PRODUCTS[arch]
    out.mkdir(parents=True)
    report = {'schema': SCHEMA, 'scope': SCOPE, 'status': 'RUNNING', 'arch': arch, 'cases': CASES}
    try:
        report['source'] = source_gate()
        shutil.copyfile(product, out / 'resource-product.exe')
        report['resource_product'] = info(out / 'resource-product.exe')
        report['resources'] = resource_evidence(product, out, arch)
        snapshot = out / 'legacy-source'
        report['legacy_snapshot'] = frozen_sources(snapshot)
        executables, report['native_imports'] = build(out, arch, snapshot)
        failures = []
        for case in CASES:
            observed = []
            for mode in ('legacy', 'native'):
                try:
                    observed.append(run_case(executables[mode], out / 'resource-product.exe', out / mode / 'cases' / case['name'], case))
                except Exception:
                    # Each process is disposed by run_case before the next
                    # independent case. Keep all evidence, then fail the gate.
                    failures.append({'case': case['name'], 'lane': mode, 'error': traceback.format_exc()})
            if len(observed) == 2 and observed[0] != observed[1]:
                failures.append({'case': case['name'], 'error': 'exact legacy/native observation differs'})
        report['case_failures'] = failures
        assert not failures, ('native dialog qualification failures', failures)
        report['status'] = 'PASS'
    except Exception:
        report['status'] = 'FAIL'
        report['error'] = traceback.format_exc()
        raise
    finally:
        report['files'] = inventory(out)
        save(out / 'p41-report.json', report)
    try:
        return verify(out)
    except Exception:
        report['status'] = 'FAIL'
        report['error'] = traceback.format_exc()
        save(out / 'p41-report.json', report)
        raise


def cross(folders):
    assert len(folders) == 2
    result = [verify(folder) for folder in folders]
    assert result[0] == result[1]
    reports = [json.loads((Path(folder) / 'p41-report.json').read_text()) for folder in folders]
    assert {row['arch'] for row in reports} == {'x64', 'ARM64'}
    assert reports[0]['resources'] == reports[1]['resources']
    assert reports[0]['source'] == reports[1]['source']
    for case in CASES:
        outcomes = [json.loads((Path(folder) / 'native/cases' / case['name'] / 'host.stdout').read_text(encoding='utf-8')) for folder in folders]
        assert outcomes[0] == outcomes[1]
    return {**result[0], 'architectures': ['x64', 'ARM64'],
            'cross_scope': 'Replays each exact same-host UI comparison; cross-architecture returned models and resources match.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-only', action='store_true')
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--native', action='store_true')
    parser.add_argument('--arch', choices=tuple(MACHINES))
    parser.add_argument('--out', type=Path)
    parser.add_argument('--resource-product', type=Path)
    parser.add_argument('--resource-sha256')
    parser.add_argument('--verify', type=Path)
    parser.add_argument('--cross', nargs=2, type=Path)
    args = parser.parse_args()
    if args.source_only:
        result = source_gate()
    elif args.self_test:
        import P121UiResourceBaseline as resource
        resource.dialog_self_test()
        assert capture_record_self_test() == 5
        assert len(CASES) == 46 and len(COHORT) == 4 and len(NUMERIC_ORACLE) == 24
        assert all(row['model'] is not None for row in CASES if row['dialog'] != 'about')
        result = {'scope': 'offline schema and resource parser checks only', 'cases': len(CASES), 'dialogs': len(COHORT)}
    elif args.verify:
        result = verify(args.verify)
    elif args.cross:
        try:
            result = cross(args.cross)
        except Exception:
            if args.out:
                save(args.out / 'comparison.json', {'status': 'FAIL', 'scope': SCOPE, 'error': traceback.format_exc()})
            raise
        if args.out:
            save(args.out / 'comparison.json', result)
    else:
        assert args.native and args.out and args.arch and args.resource_product and args.resource_sha256
        result = native(args.out, args.arch, args.resource_product, args.resource_sha256)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
