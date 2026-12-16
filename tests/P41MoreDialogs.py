"""Five additional resource dialogs versus the complete frozen legacy App.

Settings, Offset, DecodeDetail, Lookup and DbManage are exercised through real
owned controls. The reference retains actual dialog and CSnoopConfig bodies;
only generated startup and a test observer change. Complete same-host dialog
RGB, resource bytes, focus, selections, tab order, models and callback effects
must match exactly. Persistence, the remaining dialogs and main frame are
outside this cohort. No image masks, tolerance or global input are used.
"""
from __future__ import annotations

import argparse
import ctypes as C
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import struct
import sys
import subprocess
import tarfile
import tempfile
import time
import traceback
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

import P41NativeDialogs as first

ROOT = Path(__file__).resolve().parents[1]
PIN = first.PIN
SCHEMA = 'jpeg-snoop-p41-more-dialogs-v1'
SCOPE = ('Five resource dialogs only: Settings, Offset, DecodeDetail, Lookup, DbManage. '
         'Actual complete frozen legacy App/config is the behavioral reference. '
         'Whole same-host dialog RGB and all recorded control state are exact. '
         'Shell state is prepared by recorded exact A/A and A/B controls; cold captures are retained. '
         'Addressed control messages qualify functional routes; no global input. '
         'Reset/default effects are immediate; no registry persistence or full-UI qualification is claimed.')
NS = 'http://schemas.microsoft.com/developer/msbuild/2003'
MORE_LIBRARY = ('source/native_ui/MoreDialogs.h', 'source/native_ui/MoreDialogs.cpp',
                'source/native_ui/MoreDialogs.vcxproj')
TRIAL = first.LIBRARY + MORE_LIBRARY + ('tests/P41ShellCacheControl.py', 'tests/P41DialogProbeSupport.h', 'tests/P41MoreDialogsHost.cpp',
                                      'tests/P41MoreDialogs.py', 'tests/P41NativeDialogs.py', 'tests/P41UiCapture.h')
SUPPORT = first.SUPPORT + ('tests/Generate_Windows_Native_Batch.py', 'tests/WindowsNativeBatchEntry.inl',
                          'tests/WindowsNativeBatchDriver.inl', 'tests/VideoDialogsNative.inl')
COHORT = {'settings': (103, 'JPEGsnoop Configuration'), 'offset': (133, 'Starting File Offset'),
          'decode-detail': (113, 'Detailed Scan Decode Options'), 'lookup': (132, 'Lookup File Offset of MCU'),
          'database-manage': (109, 'Manage User Database')}
SETTINGS_PATH = r'C:\P41 fixture Ж\existing db'
EDITED_PATH = r'C:\P41 modified Ω\database 图像'
POSITIVE = 'Enter a positive integer.'
DEFAULT_PATH = '<default-directory>'
SELECTED_PATH = '<selected-directory>'
PROMPT = 'Please select folder for User Database'

sha, info, save, git, safe_file = first.sha, first.info, first.save, first.git, first.safe_file


def tracked_sources():
    result = {}
    for record in git('ls-tree', '-r', '-z', PIN).split(b'\0'):
        if not record:
            continue
        metadata, raw_name = record.split(b'\t', 1)
        mode, kind, blob = metadata.decode('ascii').split()
        assert mode == '100644' and kind == 'blob'
        name = raw_name.decode('utf-8')
        assert not PurePosixPath(name).is_absolute() and '..' not in PurePosixPath(name).parts
        result[name] = blob
    return result


def source_gate():
    legacy = {}
    for name, blob in tracked_sources().items():
        if not (name.startswith(('source/', 'res/', 'third_party/'))
                or name in ('JPEGsnoop.vcxproj', 'Restore_WebP.ps1', 'LICENSE.txt')):
            continue
        raw = git('cat-file', 'blob', blob)
        assert (ROOT / name).read_bytes().replace(b'\r\n', b'\n') == raw.replace(b'\r\n', b'\n'), name
        legacy[name] = {'blob': blob, 'bytes': len(raw), 'sha256': sha(raw)}
    candidate = {name: info(ROOT / name) for name in TRIAL}
    for name in first.LIBRARY + MORE_LIBRARY:
        if not name.endswith(('.h', '.cpp')):
            continue
        code = (ROOT / name).read_text(encoding='utf-8')
        assert not re.search(r'^\s*#\s*include\s*[<"](?:afx|atl)', code, re.I | re.M), name
        code = re.sub(r'//[^\n]*|/\*.*?\*/', '', code, flags=re.S)
        assert not re.search(r'\b(?:CString|CDialog|CWnd|CWinApp|CDataExchange|AfxMessageBox)\b', code), name
    support = {}
    for name in SUPPORT:
        raw = git('show', PIN + ':' + name)
        assert (ROOT / name).read_bytes().replace(b'\r\n', b'\n') == raw.replace(b'\r\n', b'\n'), name
        support[name] = {'bytes': len(raw), 'sha256': sha(raw)}
    return {'legacy_pin': PIN, 'legacy': legacy, 'candidate': candidate, 'unchanged_support': support}


def frozen_sources(out):
    out.mkdir()
    with tarfile.open(fileobj=io.BytesIO(git('archive', PIN))) as archive:
        archive.extractall(out, filter='data')
    result = {}
    for name, blob in tracked_sources().items():
        raw = safe_file(out, name).read_bytes()
        assert hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest() == blob, name
        result[name] = {'blob': blob, 'bytes': len(raw), 'sha256': sha(raw)}
    return result


def inventory(out):
    result = {}
    for path in sorted(out.rglob('*')):
        assert not path.is_symlink(), ('unexpected evidence symlink', str(path))
        if path.is_file() and 'obj' not in path.relative_to(out).parts and path.name != 'p41-more-report.json':
            result[path.relative_to(out).as_posix()] = info(path)
    return result


def core(coach=False, calls=()):
    return {'coach_reprocess': coach, 'coach_decode': coach, 'dirty': coach, 'lookup_calls': list(calls)}


def settings(path=SETTINGS_PATH, errors=25):
    return {'database_directory': path, 'maximum_scan_errors': errors}


def detail(x=3, y=5, length=11, enabled=False):
    return {'mcu_x': x, 'mcu_y': y, 'mcu_length': length, 'enabled': enabled,
            'load_x': 7, 'load_y': 9, 'load_length': 13}


def cases():
    rows = []
    def add(name, dialog, actions=(), *, seeded=False, close='ok', model=None, effects=None):
        assert model is not None
        rows.append({'name': name, 'dialog': dialog, 'actions': list(actions), 'seeded': seeded,
                     'close': close, 'model': model, 'core': effects if effects is not None else core()})
    def text(cid, value):
        return {'kind': 'text', 'id': cid, 'value': value}
    def click(cid, error=None, expect=None):
        return {'kind': 'click', 'id': cid, 'error': error, 'expect': expect or {}}
    def validate(error, focus=None):
        return {'kind': 'validate', 'id': 1, 'error': error, 'focus': focus}
    def selected(index):
        return {'kind': 'select', 'id': 1020, 'value': index}
    def browse(accept):
        return {'kind': 'browse', 'id': 1001, 'accept': accept}

    add('settings-default-ok', 'settings', model=settings())
    edits = [text(1000, EDITED_PATH), text(1028, '4294967295')]
    add('settings-edit-ok', 'settings', edits, model=settings(EDITED_PATH, 0xffffffff))
    add('settings-edit-cancel', 'settings', edits, close='cancel', model=settings())
    add('settings-invalid-max-partial', 'settings', [text(1000, EDITED_PATH), text(1028, 'invalid'), validate(POSITIVE, 1028)],
        close='cancel', model=settings(EDITED_PATH))
    for close in ('ok', 'cancel'):
        add('settings-default-button-' + close, 'settings', edits + [click(1003, expect={'1000': DEFAULT_PATH, '1028': '25'})],
            close=close, model=settings(DEFAULT_PATH))
        add('settings-coach-reset-' + close, 'settings', [text(1028, '17'), click(1015)], close=close,
            model=settings(errors=17 if close == 'ok' else 25), effects=core(True))
    add('settings-browse-cancel', 'settings', [text(1028, '99'), browse(False)], close='cancel', model=settings())
    for close in ('ok', 'cancel'):
        add('settings-browse-accept-' + close, 'settings', [text(1028, '99'), browse(True)],
            close=close, model=settings(SELECTED_PATH))
    # Establish the same observed integer grammar through the actual Settings
    # dialog too. Its original DDX body, not a model stub, is executed here.
    for index, (value, parsed) in enumerate(first.NUMERIC_ORACLE):
        actions = [text(1028, value)]
        if parsed is None:
            actions.append(validate(POSITIVE, 1028))
        add(f'settings-numeric-{index:02d}', 'settings', actions,
            close='cancel' if parsed is None else 'ok', model=settings(errors=25 if parsed is None else parsed))

    add('offset-default-ok', 'offset', model={'value': 0x12345})
    add('offset-seeded-cancel', 'offset', [text(1009, '0')], seeded=True, close='cancel', model={'value': 0xffffffff})
    for name, value, expected in (('hex-lower', '0xdeadbeef', 0xdeadbeef), ('empty', '', 0),
                                  ('prefix-empty', '0x', 0), ('hex-overflow', '100000000', 0xffffffff),
                                  ('prefix-truncation', '0x00000000000000000001ignored', 1)):
        add('offset-' + name, 'offset', [text(1009, value)], model={'value': expected})
    add('offset-invalid-hex', 'offset', [text(1009, 'xyz'), validate('Invalid hex string')],
        close='cancel', model={'value': 0x12345})
    add('offset-invalid-conversion', 'offset', [text(1009, 'xyz'), click(1008, 'Invalid hex string', {'1009': '0'})],
        close='cancel', model={'value': 0})
    add('offset-to-decimal', 'offset', [text(1009, '0x2A'), click(1008, expect={'1009': '42'})], model={'value': 42})
    for name, value in (('decimal-max', '4294967295'), ('decimal-overflow', '4294967296')):
        add('offset-' + name, 'offset', [click(1008, expect={'1009': '74565'}), text(1009, value)], model={'value': 0xffffffff})
    add('offset-invalid-decimal', 'offset', [click(1008, expect={'1009': '74565'}), text(1009, '-1'),
                                          validate('Invalid decimal string')], close='cancel', model={'value': 0x12345})
    add('offset-same-base-discards-edit', 'offset', [text(1009, '0x99'), click(1007, expect={'1009': '0x00012345'})],
        model={'value': 0x12345})

    add('detail-default-ok', 'decode-detail', model=detail())
    add('detail-seeded-cancel', 'decode-detail', [click(1074)], seeded=True, close='cancel', model=detail(enabled=True))
    edits = [text(1071, '0'), text(1072, '4294967295'), text(1073, '0'), click(1074)]
    add('detail-edit-ok', 'decode-detail', edits, model=detail(0, 0xffffffff, 0, True))
    add('detail-edit-cancel', 'decode-detail', edits, close='cancel', model=detail())
    for close in ('ok', 'cancel'):
        add('detail-load-' + close, 'decode-detail', [text(1071, '99'), click(1109, expect={'1071': '7', '1072': '9', '1073': '13'})],
            close=close, model=detail(7, 9, 13, True))
    add('detail-invalid-y-partial', 'decode-detail', [text(1071, '19'), text(1072, 'invalid'), validate(POSITIVE, 1072)],
        close='cancel', model=detail(19, 5))
    add('detail-invalid-length-partial', 'decode-detail', [text(1071, '19'), text(1072, '20'), text(1073, 'invalid'), validate(POSITIVE, 1073)],
        close='cancel', model=detail(19, 20))
    add('detail-empty-x', 'decode-detail', [text(1071, ''), validate(POSITIVE, 1071)], close='cancel', model=detail())

    lookup_model = {'width': 64, 'height': 48}
    add('lookup-default-ok', 'lookup', model=lookup_model)
    for close in ('ok', 'cancel'):
        add('lookup-recalc-' + close, 'lookup', [text(1010, '17'), text(1011, '29'), click(1013, expect={'1012': '0x123404A4 : 0'})],
            close=close, model=lookup_model, effects=core(calls=(17, 29)))
    add('lookup-edge', 'lookup', [text(1010, '63'), text(1011, '47'), click(1013, expect={'1012': '0x123409E0 : 4'})],
        model=lookup_model, effects=core(calls=(63, 47)))
    add('lookup-zero-dimensions-wrap', 'lookup', [text(1010, '4294967295'), text(1011, '4294967295'),
                                                click(1013, expect={'1012': '0x1233FFD0 : 4'})],
        seeded=True, model={'width': 0, 'height': 0}, effects=core(calls=(0xffffffff, 0xffffffff)))
    add('lookup-out-of-range-x', 'lookup', [text(1010, '64'), click(1013, 'Pixel X coord out of range')],
        close='cancel', model=lookup_model)
    add('lookup-out-of-range-y', 'lookup', [text(1010, '17'), text(1011, '48'), click(1013, 'Pixel Y coord out of range')],
        close='cancel', model=lookup_model)
    add('lookup-invalid-x-continues', 'lookup', [text(1010, 'invalid'), click(1013, POSITIVE, {'1010': '0', '1012': '0x12340000 : 0'})],
        close='cancel', model=lookup_model, effects=core(calls=(0, 0)))
    add('lookup-invalid-y-partial-continues', 'lookup', [text(1010, '19'), text(1011, 'invalid'),
                                                     click(1013, POSITIVE, {'1010': '19', '1011': '0', '1012': '0x12340143 : 3'})],
        close='cancel', model=lookup_model, effects=core(calls=(19, 0)))
    add('lookup-invalid-ok', 'lookup', [text(1010, 'invalid'), validate(POSITIVE, 1010)], close='cancel', model=lookup_model)

    add('database-default-ok', 'database-manage', model={'remaining_indices': [0, 1, 2]})
    add('database-remove-without-selection', 'database-manage', [click(1023)], model={'remaining_indices': [0, 1, 2]})
    add('database-remove-middle', 'database-manage', [selected(1), click(1023)], model={'remaining_indices': [0, 2]})
    add('database-remove-first-cancel', 'database-manage', [selected(0), click(1023)], close='cancel', model={'remaining_indices': [1, 2]})
    add('database-remove-last', 'database-manage', [selected(2), click(1023)], model={'remaining_indices': [0, 1]})
    for close in ('ok', 'cancel'):
        add('database-remove-all-' + close, 'database-manage', [click(1022)], close=close, model={'remaining_indices': []})
    add('database-empty', 'database-manage', [click(1023), click(1022)], seeded=True, model={'remaining_indices': []})
    add('database-two-removals', 'database-manage', [selected(1), click(1023), selected(1), click(1023)], model={'remaining_indices': [0]})
    assert len(rows) == 77 and len({row['name'] for row in rows}) == len(rows)
    return rows


CASES = cases()


def run_build(command, log, timeout=900):
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open('wb') as output:
        result = subprocess.run([str(v) for v in command], stdout=output, stderr=subprocess.STDOUT, timeout=timeout, cwd=ROOT)
    assert result.returncode == 0, (str(log), log.read_text(errors='replace')[-12000:])


def build_native(out, arch, snapshot):
    out.mkdir()
    for project, name in ((ROOT / first.LIBRARY[-1], 'NativeUi'), (ROOT / MORE_LIBRARY[-1], 'NativeUiMoreDialogs')):
        run_build(['msbuild', project, '/m:2', '/p:Configuration=Release', '/p:Platform=' + arch,
                   '/p:OutDir=' + str(out) + os.sep, '/p:IntDir=' + str(out / 'obj' / name) + os.sep, '/v:normal'],
                  out / (name + '-build.log'))
        symbols = subprocess.check_output(['dumpbin', '/nologo', '/symbols', str(out / (name + '.lib'))], timeout=60)
        (out / (name + '-symbols.txt')).write_bytes(symbols)
        assert not re.search(rb'\b(?:Afx[A-Za-z_]|CDialog|CWinApp|CDataExchange|CStringT|ATL::)', symbols)
        assert not re.search(r'\b(?:afxwin|afxext|atlbase|atlstr)\.h\b', (out / (name + '-build.log')).read_text(errors='replace'), re.I)
    dependencies = ';'.join(escape(str(out / (name + '.lib'))) for name in ('NativeUiMoreDialogs', 'NativeUi'))
    project = rf'''<?xml version="1.0" encoding="utf-8"?>
<Project DefaultTargets="Build" xmlns="{NS}">
<ItemGroup Label="ProjectConfigurations"><ProjectConfiguration Include="Release|{arch}"><Configuration>Release</Configuration><Platform>{arch}</Platform></ProjectConfiguration></ItemGroup>
<PropertyGroup Label="Globals"><ProjectGuid>{{AE513A9A-E47F-423C-B7B1-AF4E75E115DA}}</ProjectGuid><WindowsTargetPlatformVersion>10.0</WindowsTargetPlatformVersion></PropertyGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.Default.props"/>
<PropertyGroup Label="Configuration"><ConfigurationType>Application</ConfigurationType><PlatformToolset>v145</PlatformToolset><UseOfMfc>false</UseOfMfc><CharacterSet>Unicode</CharacterSet><UseDebugLibraries>false</UseDebugLibraries></PropertyGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.props"/>
<PropertyGroup><OutDir>$(ProjectDir)</OutDir><IntDir>$(ProjectDir)obj\host\</IntDir><TargetName>P41MoreDialogs</TargetName></PropertyGroup>
<ItemDefinitionGroup><ClCompile><PrecompiledHeader>NotUsing</PrecompiledHeader><RuntimeLibrary>MultiThreaded</RuntimeLibrary><LanguageStandard>stdcpp23</LanguageStandard><Optimization>MaxSpeed</Optimization><ExceptionHandling>Sync</ExceptionHandling><WarningLevel>Level4</WarningLevel><TreatWarningAsError>true</TreatWarningAsError><PreprocessorDefinitions>NDEBUG;_CONSOLE;UNICODE;_UNICODE;NOMINMAX;%(PreprocessorDefinitions)</PreprocessorDefinitions><AdditionalIncludeDirectories>{escape(str(ROOT / 'source'))};{escape(str(ROOT / 'tests'))};%(AdditionalIncludeDirectories)</AdditionalIncludeDirectories><AdditionalOptions>/utf-8 /permissive- /Zc:__cplusplus /showIncludes %(AdditionalOptions)</AdditionalOptions></ClCompile><Link><SubSystem>Console</SubSystem><AdditionalDependencies>{dependencies};Comctl32.lib;User32.lib;Gdi32.lib;Shell32.lib;Ole32.lib;Shlwapi.lib;%(AdditionalDependencies)</AdditionalDependencies><GenerateDebugInformation>false</GenerateDebugInformation></Link><Manifest><EnableDpiAwareness>true</EnableDpiAwareness><AdditionalManifestFiles>{escape(str(snapshot / 'res/JPEGsnoop.manifest'))};%(AdditionalManifestFiles)</AdditionalManifestFiles></Manifest></ItemDefinitionGroup>
<ItemGroup><ClCompile Include="{escape(str(ROOT / 'tests/P41MoreDialogsHost.cpp'))}"/></ItemGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.targets"/></Project>'''
    project_path = out / 'host.vcxproj'
    project_path.write_text(project, encoding='utf-8')
    run_build(['msbuild', project_path, '/m:2', '/p:Configuration=Release', '/p:Platform=' + arch, '/v:normal'], out / 'host-build.log')
    assert not re.search(r'\b(?:afxwin|afxext|atlbase|atlstr)\.h\b', (out / 'host-build.log').read_text(errors='replace'), re.I)
    exe = out / 'P41MoreDialogs.exe'
    import P23NativeShell as shell
    imports = shell.pe_imports(exe, arch)
    result = subprocess.run([str(exe), '--contract'], capture_output=True, timeout=30)
    (out / 'contract.stdout').write_bytes(result.stdout)
    (out / 'contract.stderr').write_bytes(result.stderr)
    assert result.returncode == 0 and not result.stderr
    assert result.stdout.decode('ascii').replace('\r\n', '\n') == (
        'PASS invalid_context_five_dialogs\nPASS missing_settings_callbacks_without_ui\n'
        'PASS missing_template_five_dialogs\nPASS native_more_dialog_contract cases=3\n')
    return exe, imports


def build_legacy(out, arch, snapshot):
    out.mkdir()
    # The snapshot contains the original compressed x64 library. ARM64 uses
    # the original pinned restoration script and its verified source archive.
    run_build(['pwsh', '-NoLogo', '-NoProfile', '-File', snapshot / 'Restore_WebP.ps1', '-Platform', arch],
              out / 'webp-restore.log', 1200)
    library_dir = snapshot / 'third_party/libwebp/lib' / ('ARM64' if arch == 'ARM64' else '')
    restored = {p.name: info(p) for p in sorted(library_dir.glob('*.lib'))}
    assert set(restored) == ({'libwebp.lib', 'libwebpdemux.lib', 'libsharpyuv.lib'} if arch == 'ARM64'
                             else {'libwebp.lib', 'libwebpdemux.lib'})
    # These are exclusively generated intermediate directories. Retain the
    # pinned compressed archive, restored libraries and complete restore log.
    if arch == 'ARM64':
        archive = snapshot / '_webp_arm64/libwebp-1.6.0.tar.gz'
        assert sha(archive.read_bytes()) == 'e4ab7009bf0629fd11982d4c2aa83964cf244cffba7347ecd39019a9e38c4564'
        for name in ('build', 'libwebp-1.6.0'):
            shutil.rmtree(snapshot / '_webp_arm64' / name)
    work = out / 'build'
    project = prepare_legacy_project(work, arch, snapshot)
    run_build(['msbuild', project, '/m:2', '/p:Configuration=Release', '/p:Platform=' + arch, '/v:normal'], out / 'host-build.log', 1200)
    exe = out / 'P41MoreDialogs.exe'
    shutil.copyfile(work / 'out/NativeBatchHarness.exe', exe)
    raw = subprocess.check_output(['dumpbin', '/nologo', '/dependents', str(exe)], timeout=60)
    (out / 'imports.txt').write_bytes(raw)
    return exe, restored


def prepare_legacy_project(work, arch, snapshot):
    from Generate_Windows_Native_Batch import generate
    project = generate(snapshot, work, arch)
    tree = ET.parse(project)
    for node in tree.getroot().iter():
        if node.text:
            node.text = node.text.replace('$(MSBuildProjectDirectory)\\source', str(snapshot / 'source'))
    group = ET.SubElement(tree.getroot(), f'{{{NS}}}ItemGroup')
    observer = ET.SubElement(group, f'{{{NS}}}ClCompile', Include=str(ROOT / 'tests/P41MoreDialogsHost.cpp'))
    for key, value in (
        ('PrecompiledHeader', 'NotUsing'), ('PreprocessorDefinitions', 'P41_MORE_LEGACY;%(PreprocessorDefinitions)'),
        ('AdditionalIncludeDirectories', str(snapshot / 'source') + ';' + str(ROOT / 'source') + ';' + str(ROOT / 'tests') + ';%(AdditionalIncludeDirectories)'),
        ('WarningLevel', 'Level4'), ('TreatWarningAsError', 'true'),
        ('AdditionalOptions', '/utf-8 /permissive- /Zc:__cplusplus %(AdditionalOptions)')):
        ET.SubElement(observer, f'{{{NS}}}{key}').text = value
    tree.write(project, encoding='utf-8', xml_declaration=True)
    app = work / 'NativeBatchApp.cpp'
    text = app.read_text(encoding='utf-8-sig')
    marker, anchor = 'BOOL CJPEGsnoopApp::InitInstance()', 'int result = argv ? ('
    assert text.count(marker) == text.count(anchor) == 1
    text = text.replace(marker, 'int RunP41MoreDialogs(int, wchar_t**);\n' + marker)
    text = text.replace(anchor, anchor + 'argc==6 && wcscmp(argv[1],L"--ui-cohort")==0 ? RunP41MoreDialogs(argc,argv) : ')
    app.write_text(text, encoding='utf-8-sig')
    return project


def resolve(value, environment):
    if isinstance(value, str):
        return {DEFAULT_PATH: environment['default_directory'], SELECTED_PATH: environment['selected_directory']}.get(value, value)
    if isinstance(value, list):
        return [resolve(v, environment) for v in value]
    if isinstance(value, dict):
        return {k: resolve(v, environment) for k, v in value.items()}
    return value


class Probe:
    def __init__(self, process, folder, observation):
        import P122RuntimeBaseline as g
        from ctypes import wintypes as W
        self.g, self.W = g, W
        self.process, self.folder, self.observation = process, folder, observation
        self.owner = None
        self.capture_sequence = 0
        self.get_next = g.api(g.U, 'GetNextDlgTabItem', W.HWND, W.HWND, W.HWND, W.BOOL)
        self.get_long = g.api(g.U, 'GetWindowLongPtrW', C.c_ssize_t, W.HWND, C.c_int)
        self.get_window = g.api(g.U, 'GetWindow', W.HWND, W.HWND, W.UINT)
        self.redraw = g.api(g.U, 'RedrawWindow', W.BOOL, W.HWND, C.c_void_p, W.HANDLE, W.UINT)
        class GuiInfo(C.Structure):
            _fields_ = [('size', W.DWORD), ('flags', W.DWORD), ('active', W.HWND), ('focus', W.HWND),
                        ('capture', W.HWND), ('menu', W.HWND), ('move', W.HWND), ('caret', W.HWND), ('rect', W.RECT)]
        self.GuiInfo = GuiInfo
        self.gui_info = g.api(g.U, 'GetGUIThreadInfo', W.BOOL, W.DWORD, C.POINTER(GuiInfo))

    def own(self, window):
        assert self.process.poll() is None, ('host exited', self.process.returncode)
        pid = self.W.DWORD()
        assert window and self.g.pidof(window, C.byref(pid)) and pid.value == self.process.pid, 'foreign window'
        return window

    def find(self, caption):
        return next((w for w in self.g.owned(self.process.pid) if self.g.visible(w) and self.g.txt(self.g.klass, w) == '#32770'
                     and self.g.txt(self.g.title, w) == caption), None)

    def text(self, window):
        length = self.g.message(self.own(window), 0xe)
        assert 0 <= length <= 128 * 1024
        buffer = C.create_unicode_buffer(length + 2)
        copied = self.g.message(window, 0xd, len(buffer), C.addressof(buffer))
        assert copied <= length + 1
        return buffer.value

    def control(self, window, cid):
        item = self.own(self.g.getdlgitem(self.own(window), cid))
        assert self.g.visible(item) and self.g.enabled(item)
        return item

    def focus(self, window):
        state = self.GuiInfo()
        state.size = C.sizeof(state)
        assert self.gui_info(self.g.pidof(self.own(window), None), C.byref(state))
        return state.focus

    def tabs(self, window):
        first_item = self.get_next(self.own(window), None, False)
        assert first_item
        item, sequence = first_item, []
        for _ in range(64):
            self.own(item)
            sequence.append(self.g.controlid(item))
            item = self.get_next(window, item, False)
            if item == first_item:
                return sequence
        raise AssertionError('unbounded dialog tab cycle')

    def snapshot(self, window, name):
        from PIL import Image
        g = self.g
        self.own(window)
        assert name not in self.observation['snapshots']
        def current_state():
            children = []
            for child in g.collect(g.enumchild, window):
                self.own(child)
                row = {'id': g.controlid(child), 'class': g.txt(g.klass, child), 'text': self.text(child),
                       'rect': g.coords(g.rect, child), 'client': g.coords(g.client, child),
                       'visible': bool(g.visible(child)), 'enabled': bool(g.enabled(child)),
                       'style': self.get_long(child, -16) & 0xffffffff, 'exstyle': self.get_long(child, -20) & 0xffffffff}
                kind = row['class'].lower()
                if kind == 'button':
                    row['check'] = g.message(child, 0xf0)
                if kind == 'edit':
                    selected = g.message(child, 0xb0)
                    row['selection'] = [selected & 0xffff, (selected >> 16) & 0xffff]
                    row['first_line'] = g.message(child, 0xce)
                if kind == 'listbox':
                    count = C.c_ssize_t(g.message(child, 0x18b)).value
                    assert 0 <= count <= 32
                    row['selection'] = C.c_ssize_t(g.message(child, 0x188)).value
                    row['top_index'] = g.message(child, 0x18e)
                    row['items'] = []
                    for index in range(count):
                        length = C.c_ssize_t(g.message(child, 0x18a, index)).value
                        assert 0 <= length < 4096
                        buffer = C.create_unicode_buffer(length + 2)
                        assert g.message(child, 0x189, index, C.addressof(buffer)) == length
                        row['items'].append({'text': buffer.value, 'data': g.message(child, 0x199, index)})
                children.append(row)
            # Capture the untouched focus/selection/default state. No focus
            # roundtrip, selection rewrite, caret suppression or pixel masks.
            focused = self.focus(window)
            metadata = {'title': self.text(window), 'class': g.txt(g.klass, window), 'rect': g.coords(g.rect, window),
                        'client': g.coords(g.client, window), 'dpi': g.dpi(window),
                        'focus_id': g.controlid(focused) if focused else None, 'tab_order': self.tabs(window),
                        'children': children, 'default_button': g.message(window, 0x400)}
            return metadata
        metadata = current_state()
        left, top, right, bottom = metadata['rect']
        width, height = right - left, bottom - top
        assert 80 <= width <= 2048 and 60 <= height <= 2048

        def pixels():
            assert self.redraw(window, None, None, 0x185)
            result = first.capture_from_owner(g, self.own(self.owner), self.own(window), self.folder,
                                              self.capture_sequence, width, height)
            self.capture_sequence += 1
            return result

        trace = {'idle_seconds': first.CAPTURE_IDLE_SECONDS, 'interval_seconds': first.CAPTURE_INTERVAL_SECONDS,
                 'metadata_before_idle': metadata.copy(), 'samples': []}
        time.sleep(first.CAPTURE_IDLE_SECONDS)
        frames = []
        for index, extension in enumerate(('.sample-0.rgb', '.repeat.rgb', '.rgb')):
            if index:
                time.sleep(first.CAPTURE_INTERVAL_SECONDS)
            before = current_state()
            raw, completion, capture_record = pixels()
            after = current_state()
            filename = name + extension
            (self.folder / filename).write_bytes(raw)
            frames.append(raw)
            trace['samples'].append({'index': index, 'file': filename, 'raw': info(self.folder / filename),
                                     'metadata_before': before, 'metadata_after': after, 'gdi_completion': completion, 'capture_record': capture_record})
        save(self.folder / (name + '.samples.json'), trace)
        Image.frombytes('RGB', (width, height), raw).save(self.folder / (name + '.png'))
        metadata['raw'] = info(self.folder / (name + '.rgb'))
        metadata['stable_samples'] = first.CAPTURE_SAMPLES
        self.observation['snapshots'][name] = metadata
        save(self.folder / 'observation.json', self.observation)
        assert all(frame == frames[0] for frame in frames), ('dialog pixels did not settle', name)
        state = trace['metadata_before_idle']
        assert all(s['metadata_before'] == s['metadata_after'] == state for s in trace['samples']), (
            'dialog state changed during read-only capture', name)

    def press(self, window, cid):
        item = self.control(window, cid)
        assert self.g.txt(self.g.klass, item).lower() == 'button'
        assert self.g.post(self.own(window), 0x111, cid, item)

    def validation(self, window, expected, name, focus_id=None):
        g = self.g
        error = g.wait(lambda: self.find('JPEGsnoop'), 'validation message', 20)
        assert not g.enabled(self.own(window))
        self.snapshot(error, name + '-validation')
        state = self.observation['snapshots'][name + '-validation']
        assert expected in [row['text'] for row in state['children'] if row['class'].lower() == 'static']
        buttons = [child for child in g.collect(g.enumchild, error)
                   if g.txt(g.klass, child).lower() == 'button' and g.visible(child) and g.enabled(child)]
        assert len(buttons) == 1 and self.text(self.own(buttons[0])) == 'OK'
        self.press(error, g.controlid(buttons[0]))
        g.wait(lambda: not self.find('JPEGsnoop') and g.enabled(window), 'validation dismissed', 20)
        if focus_id is not None:
            item = self.control(window, focus_id)
            def focused_selection():
                selected = g.message(item, 0xb0)
                return self.focus(window) == item and [selected & 0xffff, selected >> 16] == [0, len(self.text(item))]
            g.wait(focused_selection, 'numeric validation focus and selection', 10)

    def select_folder(self, picker, path, fixture_root):
        g, W = self.g, self.W
        self.own(picker)
        path = Path(path)
        assert path.is_dir() and Path(fixture_root) in path.parents
        assert '\0' not in str(path) and len(str(path)) < 260
        # Resolve the exact owned fixture independently, then select its
        # filesystem PIDL and retain it until the Shell accepts selection.
        # This changes only the test action, never the product picker, its
        # state, pixels or the check of its actual returned filesystem path.
        shell = C.WinDLL('shell32', use_last_error=True)
        ole = C.WinDLL('ole32', use_last_error=True)
        parse = g.api(shell, 'SHParseDisplayName', C.c_long, W.LPCWSTR, C.c_void_p,
                      C.POINTER(C.c_void_p), W.ULONG, C.POINTER(W.ULONG))
        size = g.api(shell, 'ILGetSize', W.UINT, C.c_void_p)
        decode = g.api(shell, 'SHGetPathFromIDListW', W.BOOL, C.c_void_p, W.LPWSTR)
        release = g.api(ole, 'CoTaskMemFree', None, C.c_void_p)
        initialize = g.api(ole, 'CoInitializeEx', C.c_long, C.c_void_p, W.DWORD)
        uninitialize = g.api(ole, 'CoUninitialize', None)
        assert initialize(None, 2) >= 0, 'fixture PIDL resolution requires an STA'
        item, attributes = C.c_void_p(), W.ULONG()
        try:
            assert parse(str(path), None, C.byref(item), 0x60000000, C.byref(attributes)) >= 0 and item.value
            assert attributes.value & 0x60000000 == 0x60000000, 'fixture must be a filesystem folder'
            decoded = C.create_unicode_buffer(260)
            assert decode(item, decoded) and decoded.value == str(path), 'independent full PIDL path'
            length = size(item)
            assert 2 <= length <= 65536
            payload = C.string_at(item, length)
            assert payload[-2:] == b'\0\0'
        finally:
            release(item)
            uninitialize()
        kernel = C.WinDLL('kernel32', use_last_error=True)
        open_process = g.api(kernel, 'OpenProcess', W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
        process_id = g.api(kernel, 'GetProcessId', W.DWORD, W.HANDLE)
        close_handle = g.api(kernel, 'CloseHandle', W.BOOL, W.HANDLE)
        alloc = g.api(kernel, 'VirtualAllocEx', C.c_void_p, W.HANDLE, C.c_void_p, C.c_size_t, W.DWORD, W.DWORD)
        write = g.api(kernel, 'WriteProcessMemory', W.BOOL, W.HANDLE, C.c_void_p, C.c_void_p, C.c_size_t, C.POINTER(C.c_size_t))
        free = g.api(kernel, 'VirtualFreeEx', W.BOOL, W.HANDLE, C.c_void_p, C.c_size_t, W.DWORD)
        handle = open_process(0x1000 | 0x8 | 0x20, False, self.process.pid)
        assert handle
        address, in_flight = None, False
        try:
            assert process_id(handle) == self.process.pid
            self.own(picker)
            address = alloc(handle, None, len(payload), 0x3000, 0x04)
            assert address
            buffer = C.create_string_buffer(payload)
            written = C.c_size_t()
            assert write(handle, address, C.addressof(buffer), len(payload), C.byref(written)) and written.value == len(payload)
            result = C.c_size_t()
            in_flight = True
            assert g.send(self.own(picker), 0x400 + 103, 0, address, 0x23, 10000, C.byref(result)), 'folder selection timed out'
            in_flight = False
            # Keep the complete receiving-process PIDL alive until the tree
            # has accepted the selection, including any deferred Shell work.
            okay = self.own(g.getdlgitem(self.own(picker), 1))
            g.wait(lambda: g.enabled(okay), 'folder PIDL accepted', 20)
        finally:
            try:
                if in_flight:
                    if self.process.poll() is None:
                        self.process.kill()
                        self.process.wait(timeout=10)
                elif address and self.process.poll() is None:
                    assert free(handle, address, 0, 0x8000)
            finally:
                assert close_handle(handle)
        g.message(self.own(picker), 0)

    def browse(self, window, action, environment, name):
        g = self.g
        before = set(g.owned(self.process.pid))
        self.press(window, action['id'])
        def locate():
            for candidate in g.owned(self.process.pid):
                if candidate in before or not g.visible(candidate) or g.txt(g.klass, candidate) != '#32770':
                    continue
                children = g.collect(g.enumchild, candidate)
                if (any(g.txt(g.klass, child).lower() == 'systreeview32' for child in children)
                        and any(PROMPT in self.text(child) for child in children)):
                    return candidate
            return None
        picker = g.wait(locate, 'owned database folder picker', 30)
        assert self.get_window(self.own(picker), 4) == window and not g.enabled(window)
        self.snapshot(picker, name + '-picker')
        if action['accept']:
            self.select_folder(picker, environment['selected_directory'], environment['fixture_root'])
            okay = self.own(g.getdlgitem(self.own(picker), 1))
            assert g.visible(okay)
            g.wait(lambda: g.enabled(okay), 'folder OK enabled', 20)
            self.snapshot(picker, name + '-selected')
        self.press(picker, 1 if action['accept'] else 2)
        g.wait(lambda: picker not in g.owned(self.process.pid) and g.enabled(window), 'folder picker closed', 30)
        expected = environment['selected_directory'] if action['accept'] else SETTINGS_PATH
        g.wait(lambda: self.text(self.control(window, 1000)) == expected, 'database selection displayed', 10)
        assert self.text(self.control(window, 1028)) == ('25' if action['accept'] else '99')


def run_case(exe, product, folder, case, environment):
    import P122RuntimeBaseline as g
    folder.mkdir(parents=True)
    result_file = folder / 'host-result.json'
    process = subprocess.Popen([str(exe), '--ui-cohort', case['dialog'], str(product), str(result_file),
                                'seeded' if case['seeded'] else 'default'], cwd=folder,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
    observed = {'case': case, 'snapshots': {}, 'actions': []}
    p = Probe(process, folder, observed)
    try:
        window = g.wait(lambda: p.find(COHORT[case['dialog']][1]), case['name'], 30)
        owner = p.own(p.get_window(p.own(window), 4))
        p.owner = owner
        assert p.text(owner) == 'P41 original resource owner' and not g.enabled(owner)
        observed['owner'] = {'rect': g.coords(g.rect, owner), 'client': g.coords(g.client, owner), 'dpi': g.dpi(owner)}
        p.snapshot(window, 'initial')
        original_focus = p.focus(window)
        cycle = []
        for _ in p.tabs(window):
            g.message(window, 0x28)
            cycle.append(g.controlid(p.own(p.focus(window))))
        assert p.focus(window) == original_focus
        observed['tab_cycle'] = cycle
        for index, action in enumerate(case['actions']):
            name = f'action-{index:02d}'
            kind, cid = action['kind'], action['id']
            item = p.control(window, cid)
            if kind == 'text':
                assert g.txt(g.klass, item).lower() == 'edit'
                text = resolve(action['value'], environment)
                buffer = C.create_unicode_buffer(text)
                assert g.message(item, 0xc, 0, C.addressof(buffer))
                assert p.text(item) == text
            elif kind == 'click':
                assert g.txt(g.klass, item).lower() == 'button'
                if action['error']:
                    assert g.post(item, 0xf5, 0, 0)
                    p.validation(window, action['error'], name)
                else:
                    g.message(item, 0xf5)
                for target, value in resolve(action['expect'], environment).items():
                    g.wait(lambda target=target, value=value: p.text(p.control(window, int(target))) == value,
                           'command field update', 10)
                p.snapshot(window, name + '-after')
            elif kind == 'validate':
                p.press(window, cid)
                p.validation(window, action['error'], name, action['focus'])
                p.snapshot(window, name + '-after')
            elif kind == 'select':
                assert g.txt(g.klass, item).lower() == 'listbox'
                assert C.c_ssize_t(g.message(item, 0x186, action['value'])).value == action['value']
                g.message(window, 0x111, cid | (1 << 16), item)
                p.snapshot(window, name + '-after')
            elif kind == 'browse':
                p.browse(window, action, environment, name)
                p.snapshot(window, name + '-after')
            else:
                raise AssertionError(('unknown action', action))
            observed['actions'].append(action)
        p.snapshot(window, 'edited')
        p.press(window, 1 if case['close'] == 'ok' else 2)
        stdout, stderr = process.communicate(timeout=20)
        (folder / 'host.stdout').write_bytes(stdout)
        (folder / 'host.stderr').write_bytes(stderr)
        assert process.returncode == 0 and not stdout and not stderr, (case['name'], process.returncode, stdout, stderr)
        result = json.loads(result_file.read_text(encoding='utf-8'))
        assert result == {'schema': 'jpeg-snoop-p41-more-dialog-result-v1', 'dialog': case['dialog'],
                          'result': 1 if case['close'] == 'ok' else 2, 'error': 0,
                          'model': resolve(case['model'], environment), 'core': case['core']}, (case['name'], result)
        observed['result'] = result
        observed['exit_code'] = process.returncode
        save(folder / 'observation.json', observed)
        print('P41 more observed ' + exe.parent.name + ' ' + case['name'], flush=True)
        return observed
    except Exception:
        observed['error'] = traceback.format_exc()
        observed['windows'] = [{'class': g.txt(g.klass, w), 'text': g.txt(g.title, w)}
                               for w in g.owned(process.pid) if g.visible(w)]
        save(folder / 'observation.json', observed)
        raise
    finally:
        if process.poll() is None:
            process.kill()
        stdout, stderr = process.communicate(timeout=10)
        if not (folder / 'host.stdout').exists():
            (folder / 'host.stdout').write_bytes(stdout)
            (folder / 'host.stderr').write_bytes(stderr)


def registry_snapshot():
    import winreg
    path = r'Software\ImpulseAdventure\JPEGsnoop'
    def walk(key):
        values, children = [], {}
        count_keys, count_values, _ = winreg.QueryInfoKey(key)
        for index in range(count_values):
            name, value, kind = winreg.EnumValue(key, index)
            values.append([name, kind, {'hex': value.hex()} if isinstance(value, bytes) else value])
        for index in range(count_keys):
            name = winreg.EnumKey(key, index)
            with winreg.OpenKey(key, name, 0, winreg.KEY_READ) as child:
                children[name] = walk(child)
        return {'values': sorted(values, key=lambda row: row[0]), 'children': dict(sorted(children.items()))}
    result = {}
    for name, view in (('64', winreg.KEY_WOW64_64KEY), ('32', winreg.KEY_WOW64_32KEY)):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_READ | view) as key:
                result[name] = walk(key)
        except FileNotFoundError:
            result[name] = None
    return result


def prepare_environment(out):
    from ctypes import wintypes as W
    import P122RuntimeBaseline as g
    shell = C.WinDLL('shell32', use_last_error=True)
    special = g.api(shell, 'SHGetSpecialFolderPathW', W.BOOL, W.HWND, W.LPWSTR, C.c_int, W.BOOL)
    buffer = C.create_unicode_buffer(260)
    assert special(None, buffer, 0x1a, False)  # CSIDL_APPDATA; read existing location.
    default = Path(buffer.value) / 'JPEGsnoop'
    assert not default.exists(), 'default-directory probe requires an absent disposable app directory'
    # Use an owned visible workspace folder. The old Shell tree does not
    # expose hidden AppData branches used by the system temporary directory.
    root = Path(tempfile.mkdtemp(prefix='P41MoreFixture_', suffix='_Ж_图像', dir=out.parent))
    try:
        long_path = g.api(C.WinDLL('kernel32', use_last_error=True), 'GetLongPathNameW', W.DWORD,
                          W.LPCWSTR, W.LPWSTR, W.DWORD)
        buffer = C.create_unicode_buffer(32768)
        count = long_path(str(root), buffer, len(buffer))
        assert 0 < count < len(buffer)
        root = Path(buffer.value)
        selected = root / 'database selected Ж 图像'
        selected.mkdir()
        assert len(str(selected)) < 260
        z = lambda s: (s + '\0').encode('utf-16le')
        payload = z('JPEGsnoop') + z('03') + z('*DB*') + struct.pack('<I', 0) + z('*Z*')
        assert len(payload) == 48 and sha(payload) == '473a63a798a476691dba4bb64f2c72b3b1f772c150c4e65b9cb5452c6d6c938c'
        database = selected / 'JPEGsnoop_db.dat'
        database.write_bytes(payload)
        (out / 'fixture-database.bin').write_bytes(payload)
        return {'fixture_root': str(root), 'selected_directory': str(selected), 'default_directory': str(default),
                'database': info(database), 'registry_before': registry_snapshot()}
    except Exception:
        shutil.rmtree(root)
        raise


def manifest_contract(exe):
    import P121UiResourceBaseline as resources
    values = [data for key, data, _ in resources.pe_resources(exe.read_bytes()) if key[0] == 24 and key[1] == 1]
    assert len(values) == 1
    root = ET.fromstring(values[0].decode('utf-8-sig'))
    dpi = [node.text for node in root.iter() if node.tag == '{http://schemas.microsoft.com/SMI/2005/WindowsSettings}dpiAware']
    assert dpi == ['true'], 'the original full application is DPI-aware'
    return {'bytes': len(values[0]), 'sha256': sha(values[0]), 'dpiAware': dpi[0]}


def resource_evidence(product, out, arch):
    import P121UiResourceBaseline as resources
    raw = product.read_bytes()
    pe = struct.unpack_from('<I', raw, 60)[0]
    assert struct.unpack_from('<H', raw, pe + 4)[0] == first.MACHINES[arch]
    rows = {}
    selected = {item[0] for item in COHORT.values()}
    for key, payload, codepage in resources.pe_resources(raw):
        if key[0] == 5 and key[1] in selected:
            assert key[1] not in rows and key[2] == 1033
            name = f'resources/dialog-{key[1]}.bin'
            target = out / name
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(payload)
            rows[key[1]] = {'path': key, 'file': name, 'payload': info(target), 'codepage': codepage,
                            'parsed': resources.dialog(payload)}
    assert set(rows) == selected
    return rows


def snapshot_names(case):
    result = ['initial']
    for index, action in enumerate(case['actions']):
        name = f'action-{index:02d}'
        if action['kind'] in ('validate', 'click') and action.get('error'):
            result.append(name + '-validation')
        if action['kind'] == 'browse':
            result.append(name + '-picker')
            if action['accept']:
                result.append(name + '-selected')
        if action['kind'] != 'text':
            result.append(name + '-after')
    return result + ['edited']


def validate_observation(observed, case, environment):
    assert observed['case'] == case and observed['actions'] == case['actions']
    assert observed['exit_code'] == 0 and 'error' not in observed
    assert observed['result'] == {'schema': 'jpeg-snoop-p41-more-dialog-result-v1', 'dialog': case['dialog'],
                                  'result': 1 if case['close'] == 'ok' else 2, 'error': 0,
                                  'model': resolve(case['model'], environment), 'core': case['core']}
    assert list(observed['snapshots']) == snapshot_names(case)
    initial = observed['snapshots']['initial']
    assert initial['title'] == COHORT[case['dialog']][1]
    assert initial['focus_id'] == (1000 if case['dialog'] == 'settings' else 1)
    assert initial['default_button'] == 0x534b0001
    assert len(observed['tab_cycle']) == len(initial['tab_order']) and observed['tab_cycle'][-1] == initial['focus_id']
    expected_default = any(a['kind'] == 'click' and case['dialog'] == 'settings' and a['id'] == 1003 for a in case['actions'])
    assert observed['side_effects'] == {'default_directory_created': expected_default,
                                       'registry_unchanged': True, 'fixture_unchanged': True}
    for index, action in enumerate(case['actions']):
        name = f'action-{index:02d}'
        if action.get('error'):
            message = observed['snapshots'][name + '-validation']
            buttons = [c for c in message['children'] if c['class'].lower() == 'button']
            assert len(buttons) == 1 and buttons[0]['text'] == 'OK' and buttons[0]['visible'] and buttons[0]['enabled']
            assert message['title'] == 'JPEGsnoop' and message['focus_id'] == buttons[0]['id']
            assert message['tab_order'] == [buttons[0]['id']] and message['default_button'] == 0x534b0001
            assert action['error'] in [c['text'] for c in message['children'] if c['class'].lower() == 'static']
            if action.get('focus') is not None:
                after = observed['snapshots'][name + '-after']
                assert after['focus_id'] == action['focus']
                edit = next(c for c in after['children'] if c['id'] == action['focus'])
                assert edit['selection'] == [0, len(edit['text'])]
        if action['kind'] == 'click':
            after = observed['snapshots'][name + '-after']
            for cid, value in resolve(action['expect'], environment).items():
                assert next(c['text'] for c in after['children'] if c['id'] == int(cid)) == value
    if case['dialog'] == 'database-manage':
        expected_rows = [] if case['seeded'] else ['Make: [Zulu camera]\tModel: [Model Z]\tQual: [Q90]',
                                                 'Make: [Alpha software]\tModel: []\tQual: [Custom]',
                                                 'Make: [Камера 图像]\tModel: [Model Ω]\tQual: [Q75]']
        initial_list = next(c for c in initial['children'] if c['id'] == 1020)
        assert initial_list['items'] == [{'text': text, 'data': index} for index, text in enumerate(expected_rows)]
        remaining = next(c for c in observed['snapshots']['edited']['children'] if c['id'] == 1020)
        assert remaining['items'] == [{'text': expected_rows[index], 'data': index} for index in case['model']['remaining_indices']]


def verify(out):
    from PIL import Image
    import P121UiResourceBaseline as resources
    import P23NativeShell as shell
    out = Path(out)
    report = json.loads((out / 'p41-more-report.json').read_text(encoding='utf-8'))
    assert report['schema'] == SCHEMA and report['scope'] == SCOPE and report['status'] == 'PASS'
    assert report['case_failures'] == [] and report['cases'] == CASES
    assert report['source'] == source_gate() and report['files'] == inventory(out)
    assert report['resource_product'] == info(out / 'resource-product.exe') == first.RESOURCE_PRODUCTS[report['arch']]
    assert report['native_imports'] == shell.pe_imports(out / 'native/P41MoreDialogs.exe', report['arch'])
    assert report['executables'] == {mode: info(out / mode / 'P41MoreDialogs.exe') for mode in ('legacy', 'native')}
    assert report['manifests'] == {mode: manifest_contract(out / mode / 'P41MoreDialogs.exe') for mode in ('legacy', 'native')}
    assert report['manifests']['legacy'] == report['manifests']['native']
    assert report['readonly_snapshot_checked'] and report['environment_restored']
    assert report['environment']['registry_before'] == report['registry_after']
    import P41ShellCacheControl as shell_control
    assert report['shell_cache_control'] == shell_control.replay(sys.modules[__name__],
        out / 'shell-cache-control', report['environment'], 'settings-browse-accept-cancel')
    assert json.loads((out/'shell-cache-control/control.json').read_text(encoding='utf-8')) == report['shell_cache_control']
    assert report['environment']['database'] == info(out / 'fixture-database.bin') == {
        'bytes': 48, 'sha256': '473a63a798a476691dba4bb64f2c72b3b1f772c150c4e65b9cb5452c6d6c938c'}
    snapshot = {}
    for name, blob in tracked_sources().items():
        raw = safe_file(out, 'legacy-source/' + name).read_bytes()
        assert hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest() == blob
        snapshot[name] = {'blob': blob, 'bytes': len(raw), 'sha256': sha(raw)}
    assert report['legacy_snapshot'] == snapshot
    libraries = out / 'legacy-source/third_party/libwebp/lib' / ('ARM64' if report['arch'] == 'ARM64' else '')
    assert report['restored_libraries'] == {p.name: info(p) for p in sorted(libraries.glob('*.lib'))}
    selected = {item[0] for item in COHORT.values()}
    payloads = {str(key[1]): raw for key, raw, _ in resources.pe_resources((out / 'resource-product.exe').read_bytes())
                if key[0] == 5 and key[1] in selected}
    assert set(payloads) == set(report['resources'])
    for key, item in report['resources'].items():
        raw = safe_file(out, item['file']).read_bytes()
        assert raw == payloads[key] and item['payload'] == info(out / item['file']) and item['parsed'] == resources.dialog(raw)
    assert len(report['files']) < 10000 and sum(row['bytes'] for row in report['files'].values()) < 2 * 1024**3
    captures = 0
    for case in CASES:
        pair = []
        for mode in ('legacy', 'native'):
            folder = out / mode / 'cases' / case['name']
            observed = json.loads((folder / 'observation.json').read_text(encoding='utf-8'))
            validate_observation(observed, case, report['environment'])
            assert not (folder / 'host.stdout').read_bytes() and not (folder / 'host.stderr').read_bytes()
            assert observed['result'] == json.loads((folder / 'host-result.json').read_text(encoding='utf-8'))
            capture_sequence = 0
            for name, metadata in observed['snapshots'].items():
                left, top, right, bottom = metadata['rect']
                width, height = right - left, bottom - top
                assert 80 <= width <= 2048 and 60 <= height <= 2048 and metadata['stable_samples'] == first.CAPTURE_SAMPLES
                raw = (folder / (name + '.rgb')).read_bytes()
                assert len(raw) == width * height * 3 and raw == (folder / (name + '.repeat.rgb')).read_bytes()
                assert metadata['raw'] == info(folder / (name + '.rgb'))
                trace = json.loads((folder / (name + '.samples.json')).read_text(encoding='utf-8'))
                assert trace['idle_seconds'] == first.CAPTURE_IDLE_SECONDS and trace['interval_seconds'] == first.CAPTURE_INTERVAL_SECONDS
                state = {key: value for key, value in metadata.items() if key not in ('raw', 'stable_samples')}
                assert trace['metadata_before_idle'] == state and len(trace['samples']) == first.CAPTURE_SAMPLES
                for index, extension in enumerate(('.sample-0.rgb', '.repeat.rgb', '.rgb')):
                    sample = trace['samples'][index]
                    assert sample['index'] == index and sample['file'] == name + extension
                    assert sample['metadata_before'] == sample['metadata_after'] == state
                    assert sample['gdi_completion'] == first.GDI_COMPLETION
                    first.verify_capture_record(folder, sample, capture_sequence, width, height, raw)
                    capture_sequence += 1
                    assert sample['raw'] == info(folder / sample['file']) == metadata['raw']
                    assert (folder / sample['file']).read_bytes() == raw
                with Image.open(folder / (name + '.png')) as image:
                    image.load()
                    assert image.mode == 'RGB' and image.size == (width, height) and image.tobytes() == raw
                captures += 1
            assert {p.name for p in folder.glob('p41-ui-*.bin')} == {f'p41-ui-{i:06d}.bin' for i in range(capture_sequence)}
            pair.append(observed)
        assert pair[0] == pair[1], ('exact legacy/native state differs', case['name'])
        for name in snapshot_names(case):
            for ext in ('.rgb', '.repeat.rgb', '.sample-0.rgb', '.samples.json', '.png'):
                rel = 'cases/' + case['name'] + '/' + name + ext
                assert (out / 'legacy' / rel).read_bytes() == (out / 'native' / rel).read_bytes(), ('whole-dialog pixels differ', case['name'], name)
    assert captures == 2 * sum(len(snapshot_names(case)) for case in CASES)
    return {'status': 'PASS', 'scope': SCOPE, 'dialogs': len(COHORT), 'cases': len(CASES), 'comparison': 'EXACT',
            'captured_dialogs': captures, 'raw_stable_images': first.CAPTURE_SAMPLES * captures}


def native(out, arch, product, product_sha):
    assert os.name == 'nt' and os.environ.get('GITHUB_ACTIONS') == 'true'
    assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted' and os.environ.get('RUNNER_ARCH', '').upper() == arch.upper()
    out, product = out.resolve(), product.resolve()
    assert not out.exists() and info(product) == first.RESOURCE_PRODUCTS[arch] and info(product)['sha256'] == product_sha
    out.mkdir(parents=True)
    report = {'schema': SCHEMA, 'scope': SCOPE, 'status': 'RUNNING', 'arch': arch, 'cases': CASES, 'case_failures': []}
    environment = None
    try:
        report['source'] = source_gate()
        shutil.copyfile(product, out / 'resource-product.exe')
        report['resource_product'] = info(out / 'resource-product.exe')
        report['resources'] = resource_evidence(product, out, arch)
        snapshot = out / 'legacy-source'
        report['legacy_snapshot'] = frozen_sources(snapshot)
        executables = {}
        executables['native'], report['native_imports'] = build_native(out / 'native', arch, snapshot)
        executables['legacy'], report['restored_libraries'] = build_legacy(out / 'legacy', arch, snapshot)
        report['executables'] = {mode: info(exe) for mode, exe in executables.items()}
        report['manifests'] = {mode: manifest_contract(exe) for mode, exe in executables.items()}
        assert report['manifests']['legacy'] == report['manifests']['native'], 'identical embedded startup manifest'
        environment = prepare_environment(out)
        report['environment'] = environment
        default = Path(environment['default_directory'])
        database = Path(environment['selected_directory']) / 'JPEGsnoop_db.dat'
        import P41ShellCacheControl as shell_control
        report['shell_cache_control'] = shell_control.prepare(sys.modules[__name__], executables,
            out / 'resource-product.exe', out / 'shell-cache-control', environment, 'settings-browse-accept-cancel')
        for case in CASES:
            pair = []
            for mode in ('legacy', 'native'):
                try:
                    assert not default.exists(), 'unexpected pre-case default directory'
                    assert registry_snapshot() == environment['registry_before']
                    assert info(executables[mode]) == report['executables'][mode]
                    observed = run_case(executables[mode], out / 'resource-product.exe', out / mode / 'cases' / case['name'], case, environment)
                    created = default.exists()
                    assert not created or (default.is_dir() and not any(default.iterdir()))
                    observed['side_effects'] = {'default_directory_created': created,
                                               'registry_unchanged': registry_snapshot() == environment['registry_before'],
                                               'fixture_unchanged': info(database) == environment['database']}
                    save(out / mode / 'cases' / case['name'] / 'observation.json', observed)
                    validate_observation(observed, case, environment)
                    pair.append(observed)
                except Exception:
                    report['case_failures'].append({'case': case['name'], 'lane': mode, 'error': traceback.format_exc()})
                finally:
                    # This exact directory was absent before the session; only
                    # empty test-created data can be removed by rmdir.
                    if default.exists():
                        default.rmdir()
            if len(pair) == 2 and pair[0] != pair[1]:
                report['case_failures'].append({'case': case['name'], 'error': 'exact legacy/native state differs'})
        for name, frozen in report['legacy_snapshot'].items():
            assert info(snapshot / name) == {'bytes': frozen['bytes'], 'sha256': frozen['sha256']}, ('legacy source changed', name)
        report['readonly_snapshot_checked'] = True
        assert report['executables'] == {mode: info(exe) for mode, exe in executables.items()}
        report['registry_after'] = registry_snapshot()
        assert report['registry_after'] == environment['registry_before']
        assert info(database) == environment['database']
        assert not report['case_failures'], report['case_failures']
        report['status'] = 'PASS'
    except Exception:
        report['status'] = 'FAIL'
        report['error'] = traceback.format_exc()
        raise
    finally:
        cleanup_error = None
        try:
            if environment:
                default = Path(environment['default_directory'])
                if default.exists():
                    default.rmdir()
                root = Path(environment['fixture_root'])
                selected = Path(environment['selected_directory'])
                database = selected / 'JPEGsnoop_db.dat'
                # Remove exactly the authored file and directories, never an
                # unexpected descendant or pre-existing application directory.
                assert info(database) == environment['database']
                database.unlink()
                selected.rmdir()
                root.rmdir()
                report['environment_restored'] = True
        except Exception:
            cleanup_error = traceback.format_exc()
            report['status'] = 'FAIL'
            report['cleanup_error'] = cleanup_error
        finally:
            report['files'] = inventory(out)
            save(out / 'p41-more-report.json', report)
        if cleanup_error:
            raise AssertionError(('owned fixture cleanup incomplete', cleanup_error))
    try:
        return verify(out)
    except Exception:
        report['status'] = 'FAIL'
        report['error'] = traceback.format_exc()
        save(out / 'p41-more-report.json', report)
        raise


def cross(folders):
    assert len(folders) == 2
    results = [verify(Path(folder)) for folder in folders]
    assert results[0] == results[1]
    reports = [json.loads((Path(folder) / 'p41-more-report.json').read_text(encoding='utf-8')) for folder in folders]
    assert {row['arch'] for row in reports} == {'x64', 'ARM64'}
    assert reports[0]['resources'] == reports[1]['resources'] and reports[0]['source'] == reports[1]['source']
    assert reports[0]['legacy_snapshot'] == reports[1]['legacy_snapshot']
    return {**results[0], 'architectures': ['x64', 'ARM64'],
            'cross_scope': 'Independent full raw replay of each same-host pair; same five resource payloads and prescribed models/callback effects.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-only', action='store_true')
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--native', action='store_true')
    parser.add_argument('--arch', choices=tuple(first.MACHINES))
    parser.add_argument('--out', type=Path)
    parser.add_argument('--resource-product', type=Path)
    parser.add_argument('--resource-sha256')
    parser.add_argument('--verify', type=Path)
    parser.add_argument('--cross', nargs=2, type=Path)
    args = parser.parse_args()
    if args.source_only:
        result = source_gate()
    elif args.self_test:
        assert len(CASES) == 77 and len(COHORT) == 5
        assert sum(1 for row in CASES if row['dialog'] == 'settings') == 35
        assert all(len(snapshot_names(row)) == len(set(snapshot_names(row))) for row in CASES)
        result = {'scope': 'Offline cohort/evidence schema only; no native execution claim.',
                  'dialogs': len(COHORT), 'cases': len(CASES),
                  'captures_per_lane': sum(len(snapshot_names(row)) for row in CASES)}
    elif args.verify:
        result = verify(args.verify)
    elif args.cross:
        result = cross(args.cross)
    else:
        assert args.native and args.arch and args.out and args.resource_product and args.resource_sha256
        result = native(args.out, args.arch, args.resource_product, args.resource_sha256)
    if args.out and not args.native:
        args.out.mkdir(parents=True, exist_ok=True)
        save(args.out / 'comparison.json', result)
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == '__main__':
    main()
