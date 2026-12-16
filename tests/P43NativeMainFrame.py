#!/usr/bin/env python3
"""Actual original/native frame owner comparison on one disposable Windows host.

The original is the full frozen application plus one declared test observer.
The native archive is MFC/ATL-free and uses the exact admitted EXE as resource
data only. Stable scenes receive a declared ordinary exposure before the
owner-thread complete desktop read. Held feedback receives no redraw. Neither
capture path crops, masks or allows unequal pixels.
This is a frame/empty-preview component gate, not full frontend qualification.
"""
from __future__ import annotations
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import time
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
PIN = 'a3b71686340c479512bf4e1a47ba5fc873fcc6d7'
RESOURCE_PRODUCTS = {
    'x64': (4528640, 'c42132faf4254a6677b0463b01514bc5d8268a05d6735ab44c0234502df80f25'),
    'ARM64': (5159424, 'ec338fe3eb4b6df133cb4fec18ae211daf63abaddc155861049d2bbc6bc0a44c'),
}
SOURCES = ('source/native_ui/MainFrame.h', 'source/native_ui/MainFrame.cpp',
           'source/native_ui/Dialogs.h', 'source/native_ui/DialogRuntime.h', 'source/native_ui/DialogRuntime.cpp',
           'source/native_ui/NativeMainFrame.vcxproj', 'tests/P43FrameObserver.h',
           'source/native_ui/NativeImageView.vcxproj',
           'source/native_ui/NativeImageView.h', 'source/native_ui/NativeImageView.cpp',
           'source/native_ui/NativeImageModel.h', 'source/native_ui/NativeImageModel.cpp',
           'source/native_ui/NativeImageRenderer.h', 'source/native_ui/NativeImageRenderer.cpp',
           'source/native_forensic/PreviewSnapshot.h', 'source/native_forensic/Geometry.h', 'source/native_forensic/Raster32.h',
           'tests/P43NativeMainFrameHost.cpp', 'tests/P43NativeMainFrame.py',
           'tests/P41UiCapture.h', 'tests/NativeUiDesktopRunner.cpp', '.github/workflows/native-main-frame.yml')


def info(path):
    raw = Path(path).read_bytes()
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def save(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')


def drag_input_contract(proof, binding):
    """Validate retained process-local identities before comparing role facts."""
    roles = binding['role_hwnds']
    assert roles and len(set(roles.values())) == len(roles)
    assert all(type(value) is int and value > 0 for value in roles.values())
    assert type(binding['process_id']) is int and binding['process_id'] > 0
    assert type(binding['thread_id']) is int and binding['thread_id'] > 0
    assert binding['target_role'] in ('toolbar', 'floating_frame')
    assert proof['owner_thread_id'] == proof['hit_thread_id'] == binding['thread_id']
    assert proof['hit_process_id'] == binding['process_id']
    names = {value: name for name, value in roles.items()}
    actual = {}
    for key in ('hit', 'active', 'focus', 'capture', 'menu_owner', 'move_size', 'caret'):
        value = proof[key + '_hwnd']
        assert type(value) is int and value >= 0
        assert value == 0 or value in names, (key, value, roles)
        actual[key] = names[value] if value else None
    assert actual['hit'] == binding['target_role']
    assert proof['capture_hwnd'] == 0 and proof['left_button_down'] is False
    assert proof['target_visible'] is True and proof['target_enabled'] is True
    assert len(proof['pointer']) == 2 and all(type(value) is int for value in proof['pointer'])
    return {'pointer': proof['pointer'], 'windows': actual, 'gui_flags': proof['gui_flags'],
            'left_button_down': proof['left_button_down'],
            'target_rect': proof['target_rect'], 'target_client': proof['target_client'],
            'target_visible': proof['target_visible'], 'target_enabled': proof['target_enabled']}


def verify_drag_preparations(report):
    preparations, drags = report['drag_preparations'], report['physical_drags']
    assert len(preparations) == len(drags) == 12
    assert type(report['observed_process_id']) is int and report['observed_process_id'] > 0
    assert type(report['observed_thread_id']) is int and report['observed_thread_id'] > 0
    contracts = []
    for index, (preparation, drag) in enumerate(zip(preparations, drags, strict=True)):
        assert preparation['index'] == drag['preparation_index'] == index
        for key in ('start', 'target', 'cancelled', 'tracker_name'):
            assert preparation[key] == drag[key]
        binding = preparation['binding']
        assert binding['process_id'] == report['observed_process_id']
        assert binding['thread_id'] == report['observed_thread_id']
        before = drag_input_contract(preparation['before'], binding)
        after = drag_input_contract(preparation['after'], binding)
        assert before == after and before['pointer'] == drag['start']
        sample, times = preparation['sample'], preparation['timestamps_ns']
        assert preparation['pointer_settle_ms'] == 350
        assert preparation['owner_presentation_barrier'] is True
        assert preparation['redraw'] is False
        assert times['pointer_set'] <= times['settle_started'] <= times['settle_completed'] <= times['presentation_started'] <= times['presentation_completed'] <= times['before_facts_started'] <= times['before_facts_completed'] <= sample['started_ns'] <= sample['completed_ns'] <= times['after_facts_started'] <= times['after_facts_completed']
        assert times['settle_completed'] - times['settle_started'] >= 350000000
        presentation = drag['presentation_timestamps_ns']
        assert times['after_facts_completed'] <= presentation['button_down_started'] <= presentation['button_down_completed'] <= presentation['initial_started']
        assert sample['gui_before']['flags'] == sample['gui_after']['flags'] == before['gui_flags']
        scene = sample['scene_before']['visible_windows_in_z_order']
        assert any(row['role'] == binding['target_role'] or
                   binding['target_role'] == 'toolbar' and row['role'] == 'frame' for row in scene)
        contracts.append(before)
    return contracts


def run(command, log, timeout=600, cwd=None):
    result = subprocess.run([str(x) for x in command], capture_output=True, timeout=timeout, cwd=cwd)
    Path(log).parent.mkdir(parents=True, exist_ok=True)
    Path(log).write_bytes(result.stdout + result.stderr)
    assert result.returncode == 0, (result.returncode, str(log), command)
    return (result.stdout + result.stderr).decode('utf-8', errors='replace')


def build_legacy(folder, arch):
    snapshot = folder/'source'; snapshot.mkdir(parents=True)
    archive = subprocess.check_output(['git', '-C', str(ROOT), 'archive', PIN])
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        frozen = {member.name: {'bytes': member.size, 'sha256': hashlib.sha256(tar.extractfile(member).read()).hexdigest()}
                  for member in tar.getmembers() if member.isfile()}
        tar.extractall(snapshot, filter='data')
    actual = {p.relative_to(snapshot).as_posix(): info(p) for p in snapshot.rglob('*') if p.is_file()}
    assert actual == frozen
    save(folder/'original-source.json', {'pin': PIN, 'files': frozen})
    app = snapshot/'source/JPEGsnoop.cpp'
    original = app.read_text(encoding='utf-8-sig')
    anchor = 'BOOL CJPEGsnoopApp::InitInstance()'
    assert original.count(anchor) == 1
    include = '#define P43_FRAME_LEGACY\n#include "' + (ROOT/'tests/P43FrameObserver.h').as_posix() + '"\n'
    text = original.replace(anchor, include + anchor)
    anchor = '\tif (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopApp::InitInstance() End"));'
    assert text.count(anchor) == 1
    insertion = '\n\tp43::AttachLegacy(m_pMainWnd);'
    text = text.replace(anchor, anchor + insertion)
    assert text.replace(include, '').replace(insertion, '') == original
    app.write_text(text, encoding='utf-8-sig')
    shutil.copyfile(app, folder/'observed-JPEGsnoop.cpp')
    run(['pwsh', '-NoProfile', '-File', snapshot/'Restore_WebP.ps1', '-Platform', arch], folder/'restore-webp.log', 900)
    framework = Path(os.environ['VCToolsInstallDir'])/'atlmfc/src/mfc'
    references = {}
    reference_names = {'winsplit.cpp', 'appdata.cpp', 'afxglobals.cpp', 'barcore.cpp', 'bartool.cpp',
                 'winfrm.cpp', 'winfrm2.cpp', 'viewrich.cpp', 'dlgfr.cpp', 'bardock.cpp', 'dockcont.cpp',
                 'winmini.cpp', 'oledata.cpp', '../../include/afxcmn.h', 'dlgfile.cpp', 'filelist.cpp',
                 'filecore.cpp', 'doccore.cpp', 'winutil.cpp', 'docrich.cpp', 'wingdi.cpp', 'wingdi2.cpp',
                 'appui1.cpp', 'appui2.cpp', 'docmgr.cpp', 'docsingl.cpp', 'doctempl.cpp', 'wincore.cpp',
                 '../../include/afxadv.h', '../../include/afxpriv.h', '../../include/afxres.h',
                 '../../include/afxwin1.inl', '../../include/afxwin2.inl', '../../include/afxrich.h'}
    # Locate the exact installed implementation rather than assuming which
    # SDK compilation unit owns its shared tracking brush.
    for path in framework.rglob('*.cpp'):
        source = path.read_text(encoding='utf-8-sig', errors='replace')
        if any(name in source for name in ('CDC::GetHalftoneBrush(', 'CDC::DrawDragRect(',
                                           'CWinApp::OnOpenRecentFile(', 'CWnd::GetSafeOwner_(',
                                           'CCommonDialog::PreModal(', 'CCommonDialog::PostModal(',
                                           'CDialog::DoModal(', '_AfxResolveShortcut(')):
            reference_names.add(path.relative_to(framework).as_posix())
    for name in sorted(reference_names):
        path = framework/name
        if not path.is_file(): continue
        lines = path.read_text(encoding='utf-8-sig', errors='replace').splitlines()
        matches = [i for i, line in enumerate(lines) if any(word in line for word in
                   ('clrBtnDkShadow', 'clrWindowFrame', 'COLOR_3DDKSHADOW', 'TBSTYLE_TRANSPARENT',
                    'hIconSm', 'SM_CXSMICON', 'DrawGripper', 'DrawNCGripper',
                    'DrawNonThemedGripper', 'DrawThemedGripper', 'm_cyTopBorder', 'RP_GRIPPER', 'OnDrawSplitter',
                    'OnEditFindReplace', 'OnFindNext', 'FindText(', 'OnEditRepeat', 'OnEditReplace', 'AdjustDialogPosition',
                    'CFindReplaceDialog::Create', 'OnInitDialog', 'OnUpdateEditPaste', 'CanPaste(', 'OnEditPaste', 'FindTextSimple',
                    'StartDrag', 'ToggleDocking', 'FloatControlBar', 'DockControlBar', 'StartResize', 'CanDock',
                    'CalcFixedLayout', 'CalcDynamicLayout', 'SizeToolBar', 'WrapToolBar', 'OnNcHitTest',
                    'OnNcLButtonDblClk', 'OnLButtonDblClk', 'EndDrag', 'Move(CPoint', 'OnBarStyleChange',
                    'DrawFocusRect', 'OnSelChange', 'CMiniDockFrameWnd::Create', 'CalcBorders',
                    'ReplaceSel(', 'OnUpdateEditUndo', 'cfRichTextFormat', 'cfFileName', '_AfxAdjustRectangle',
                    'CalcSize(', 'm_nMRUWidth', 'nWidth = 0', 'm_bLayoutQuery', 'OnLButtonDown', 'OnTimer',
                    'AfxGetFileTitle', 'GetDisplayName', 'GetFileTitle', 'UpdateMenu', 'm_bVistaStyle',
                    'ApplyOFNToShellDialog', 'OnInitDone', 'm_pIFileDialog', 'm_pIFileDialogCustomize',
                    '_AfxAbbreviateName', 'AFX_ABBREV_FILENAME_LEN', 'CRecentFileList(', 'SaveModified', 'DoFileSave',
                    'IsModified', 'OnSaveDocument', 'DrawDragRect', 'GetHalftoneBrush', 'AFX_IDP_ASK_TO_SAVE',
                    'CRichEditDoc::Serialize', 'CRichEditView::Stream', 'DoPromptFileName', 'OpenDocumentFile',
                    'DoMessageBox', 'AfxComparePath', 'OnUpdateNeedFind', 'AFX_IDS_SAVEFILE',
                    '_SetButton', 'RecalcLayout', 'OnGetMinMaxInfo', 'CalcMinTrackSize',
                    'OnSetMessageString', 'OnPopMessageString', 'm_nIDTracking', 'GetStreamFormat',
                    'PreTranslateMessage', 'CalcWindowRect', 'OnWindowPosChanging', 'OnOpenRecentFile',
                    '_AfxResolveShortcut', '_AfxAppendFilterSuffix', 'CRichEditDoc::DeleteContents', 'GetSafeOwner_',
                    'CCommonDialog::PreModal', 'CCommonDialog::PostModal', 'CDialog::DoModal'))]
        after = 120 if name in ('viewrich.cpp', 'dlgfr.cpp', 'bardock.cpp', 'dockcont.cpp', 'winmini.cpp',
                               'bartool.cpp', 'barcore.cpp', 'winfrm2.cpp', 'dlgfile.cpp', 'filelist.cpp',
                               'doccore.cpp', 'docrich.cpp', 'wingdi.cpp', 'wingdi2.cpp', 'filecore.cpp',
                               'appui1.cpp', 'appui2.cpp', 'docmgr.cpp', 'docsingl.cpp', 'doctempl.cpp',
                               'dlgcomm.cpp', 'dlgcore.cpp') else 35
        selected = sorted({j for i in matches for j in range(max(0, i-10), min(len(lines), i+after))})
        references[name] = {'file': info(path), 'lines': [[j+1, lines[j]] for j in selected]}
    save(folder/'framework-behavior.json', references)
    product = folder/'product'; product.mkdir()
    command = ['msbuild', snapshot/'JPEGsnoop.vcxproj', '/m:2', '/p:Configuration=Release', '/p:Platform='+arch,
               '/p:OutDir='+str(product)+os.sep, '/p:IntDir='+str(folder/'objects')+os.sep,
               '/p:TargetName=P43OriginalFrame', '/v:normal']
    run(command, folder/'build.log', 1200, snapshot)
    exe = product/'P43OriginalFrame.exe'; assert exe.is_file()
    # Only the observer inclusion/attach changed actual product source.
    for name, digest in frozen.items():
        if name != 'source/JPEGsnoop.cpp': assert info(snapshot/name) == digest, name
    return exe, {'pin': PIN, 'exe': info(exe), 'source_manifest': info(folder/'original-source.json'),
                 'observer_app': info(folder/'observed-JPEGsnoop.cpp'), 'command': [str(x) for x in command]}


def build_native(folder, arch):
    folder.mkdir(parents=True)
    command = ['msbuild', ROOT/'source/native_ui/NativeMainFrame.vcxproj', '/m:2',
               '/p:Configuration=Release', '/p:Platform='+arch, '/p:OutDir='+str(folder)+os.sep,
               '/p:IntDir='+str(folder/'objects')+os.sep, '/v:normal']
    output = run(command, folder/'build.log', 900)
    assert not re.search(r'[/\\](?:atlmfc|afx\w*)[/\\.]', output, re.I), 'framework header in native frame build'
    library = folder/'JpegsnoopNativeMainFrame.lib'
    symbols = run(['dumpbin', '/nologo', '/symbols', library], folder/'symbols.txt')
    assert not re.search(r'\b(?:CWnd|CFrameWnd|CRichEditView|CToolBar|CStatusBar|CSplitterWnd|CWinApp|ATL|MFC)\b', symbols)
    image_command = ['msbuild', ROOT/'source/native_ui/NativeImageView.vcxproj', '/m:2',
                     '/p:Configuration=Release', '/p:Platform='+arch, '/p:OutDir='+str(folder)+os.sep,
                     '/p:IntDir='+str(folder/'image-objects')+os.sep, '/v:normal']
    image_output = run(image_command, folder/'image-build.log', 600)
    assert not re.search(r'[/\\](?:atlmfc|afx\w*)[/\\.]', image_output, re.I), 'framework header in actual image component'
    image_library = folder/'JpegsnoopNativeImageView.lib'
    project = folder/'NativeFrameHost.vcxproj'
    project.write_text(rf'''<?xml version="1.0" encoding="utf-8"?>
<Project DefaultTargets="Build" xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
<ItemGroup Label="ProjectConfigurations"><ProjectConfiguration Include="Release|{arch}"><Configuration>Release</Configuration><Platform>{arch}</Platform></ProjectConfiguration></ItemGroup>
<PropertyGroup Label="Globals"><ProjectGuid>{{7A411ADB-99B6-4EAB-AECF-DBEC0ABCD743}}</ProjectGuid><WindowsTargetPlatformVersion>10.0</WindowsTargetPlatformVersion></PropertyGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.Default.props" />
<PropertyGroup Label="Configuration"><ConfigurationType>Application</ConfigurationType><PlatformToolset>v145</PlatformToolset><UseOfMfc>false</UseOfMfc><UseOfAtl>false</UseOfAtl><UseDebugLibraries>false</UseDebugLibraries><CharacterSet>Unicode</CharacterSet></PropertyGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.props" />
<PropertyGroup><OutDir>$(ProjectDir)</OutDir><IntDir>$(ProjectDir)host-objects\</IntDir><TargetName>P43NativeFrame</TargetName></PropertyGroup>
<ItemDefinitionGroup><ClCompile><PrecompiledHeader>NotUsing</PrecompiledHeader><RuntimeLibrary>MultiThreaded</RuntimeLibrary><LanguageStandard>stdcpp23</LanguageStandard><Optimization>MaxSpeed</Optimization><ExceptionHandling>Sync</ExceptionHandling><WarningLevel>Level4</WarningLevel><TreatWarningAsError>true</TreatWarningAsError><PreprocessorDefinitions>NDEBUG;UNICODE;_UNICODE;NOMINMAX;%(PreprocessorDefinitions)</PreprocessorDefinitions><AdditionalOptions>/utf-8 /permissive- /Zc:__cplusplus %(AdditionalOptions)</AdditionalOptions></ClCompile><Link><SubSystem>Console</SubSystem><AdditionalDependencies>{escape(str(library))};{escape(str(image_library))};Comctl32.lib;User32.lib;Gdi32.lib;Shell32.lib;Comdlg32.lib;Uxtheme.lib;Ole32.lib;%(AdditionalDependencies)</AdditionalDependencies></Link><Manifest><EnableDpiAwareness>true</EnableDpiAwareness><AdditionalManifestFiles>{escape(str(ROOT/'res/JPEGsnoop.manifest'))};%(AdditionalManifestFiles)</AdditionalManifestFiles></Manifest></ItemDefinitionGroup>
<ItemGroup><ClCompile Include="{escape(str(ROOT/'tests/P43NativeMainFrameHost.cpp'))}" /></ItemGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.targets" />
</Project>''', encoding='utf-8')
    run(['msbuild', project, '/m:2', '/p:Configuration=Release', '/p:Platform='+arch, '/v:normal'], folder/'host-build.log', 600)
    exe = folder/'P43NativeFrame.exe'
    imports = run(['dumpbin', '/nologo', '/imports', exe], folder/'imports.txt')
    libraries = sorted(set(re.findall(r'^\s+([\w.\-]+\.dll)\s*$', imports, re.M | re.I)))
    assert libraries and not re.search(r'(?:mfc|atl|msvcp|vcruntime|ucrtbase|api-ms-win-crt)', '\n'.join(libraries), re.I), libraries
    return exe, {'exe': info(exe), 'library': info(library), 'image_library': info(image_library),
                 'imports': libraries, 'command': [str(x) for x in command], 'image_command': [str(x) for x in image_command]}


def owned_observe(original, native, resources, folder, arch):
    executable = folder/'NativeUiDesktopRunner.exe'
    command = ['cl', '/nologo', '/std:c++latest', '/EHsc', '/MT', '/W4', '/WX', '/utf-8', '/permissive-',
               ROOT/'tests/NativeUiDesktopRunner.cpp', 'user32.lib',
               '/Fo'+str(folder/'desktop.obj'), '/Fe'+str(executable), '/link', '/SUBSYSTEM:CONSOLE']
    run(command, folder/'desktop-build.log', 180)
    evidence = folder/'desktop.jsonl'
    run([executable, evidence, '420', '--', sys.executable, Path(__file__).resolve(),
         '--observe-pair', original, native, '--resources', resources, '--arch', arch, '--out', folder],
        folder/'desktop-observe.log', 450)
    fields = {}
    for line in evidence.read_text(encoding='utf-8').splitlines(): fields.update(json.loads(line))
    assert fields['station'] == 'WinSta0' and int(fields['session']) != 0
    assert int(fields['station_flags']) & 1 and fields['input_before'] not in ('Winlogon', 'ScreenSaver')
    assert fields['input_active'] == fields['created']
    assert fields['input_restored'] == fields['input_before']
    for key in ('cleanup_error', 'observer_exit', 'owned_processes_remaining'): assert fields[key] == '0', fields
    assert fields['kill_owned_descendants_on_close'] == '1'
    return {'executable': info(executable), 'evidence': info(evidence), 'fields': fields}


def observe(exe, arguments, folder, arch, diagnostics=False):
    import ctypes as C
    from ctypes import wintypes as W
    import winreg
    from PIL import Image
    import P122RuntimeBaseline as g

    folder.mkdir(parents=True); records = folder/'records'; records.mkdir()
    db = folder/'db'; db.mkdir(); g.seed_database(ROOT, db)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, g.REG): pass
    except FileNotFoundError: pass
    else: raise AssertionError('refuse to alter an existing product profile')
    process = None; handle = None; created = False; sequence = 0
    kernel = C.WinDLL('kernel32', use_last_error=True)
    close = g.api(kernel, 'CloseHandle', W.BOOL, W.HANDLE)
    open_process = g.api(kernel, 'OpenProcess', W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
    allocate = g.api(kernel, 'VirtualAllocEx', C.c_void_p, W.HANDLE, C.c_void_p, C.c_size_t, W.DWORD, W.DWORD)
    release = g.api(kernel, 'VirtualFreeEx', W.BOOL, W.HANDLE, C.c_void_p, C.c_size_t, W.DWORD)
    write = g.api(kernel, 'WriteProcessMemory', W.BOOL, W.HANDLE, C.c_void_p, C.c_void_p, C.c_size_t, C.POINTER(C.c_size_t))
    read = g.api(kernel, 'ReadProcessMemory', W.BOOL, W.HANDLE, C.c_void_p, C.c_void_p, C.c_size_t, C.POINTER(C.c_size_t))
    get_long = g.api(g.U, 'GetWindowLongPtrW', C.c_ssize_t, W.HWND, C.c_int)
    parent = g.api(g.U, 'GetParent', W.HWND, W.HWND)
    system_menu = g.api(g.U, 'GetSystemMenu', W.HMENU, W.HWND, W.BOOL)
    get_object = g.api(g.G, 'GetObjectW', C.c_int, W.HANDLE, C.c_int, C.c_void_p)
    origin = g.api(g.U, 'ClientToScreen', W.BOOL, W.HWND, C.POINTER(W.POINT))
    get_blink = g.api(g.U, 'GetCaretBlinkTime', W.UINT)
    set_blink = g.api(g.U, 'SetCaretBlinkTime', W.BOOL, W.UINT)
    redraw = g.api(g.U, 'RedrawWindow', W.BOOL, W.HWND, C.c_void_p, W.HANDLE, W.UINT)
    open_clipboard = g.api(g.U, 'OpenClipboard', W.BOOL, W.HWND)
    close_clipboard = g.api(g.U, 'CloseClipboard', W.BOOL)
    empty_clipboard = g.api(g.U, 'EmptyClipboard', W.BOOL)
    get_clipboard = g.api(g.U, 'GetClipboardData', W.HANDLE, W.UINT)
    global_lock = g.api(kernel, 'GlobalLock', C.c_void_p, W.HGLOBAL)
    global_unlock = g.api(kernel, 'GlobalUnlock', W.BOOL, W.HGLOBAL)
    global_size = g.api(kernel, 'GlobalSize', C.c_size_t, W.HGLOBAL)
    class GuiThreadInfo(C.Structure):
        _fields_ = [('size', W.DWORD), ('flags', W.DWORD), ('active', W.HWND), ('focus', W.HWND),
                    ('capture', W.HWND), ('menu_owner', W.HWND), ('move_size', W.HWND), ('caret', W.HWND),
                    ('caret_rect', W.RECT)]
    gui_info = g.api(g.U, 'GetGUIThreadInfo', W.BOOL, W.DWORD, C.POINTER(GuiThreadInfo))
    async_key = g.api(g.U, 'GetAsyncKeyState', C.c_short, C.c_int)
    old_blink = get_blink()
    old_cursor = W.POINT(); assert g.getcursor(C.byref(old_cursor))
    report = {'status': 'FAIL', 'arch': arch, 'states': {}, 'exe': info(exe),
              'caret_environment': {'original_interval_ms': old_blink, 'requested_interval_ms': 0xffffffff},
              'captures': 'GUI_THREAD_GetDC_NULL_BitBlt_CAPTUREBLT_OWNER_DWM_COMPLETE_RGB_NO_MASKS',
              'selected_capture': {'source': 'GetDC(NULL)', 'raster_operation': 'SRCCOPY|CAPTUREBLT',
                  'completion': 'owner GUI thread GdiFlush and DwmFlush',
                  'stable_state_redraw_flags': 0x585, 'held_drag_redraw': False,
                  'stable_state_prepaint_settle_ms': 350, 'stable_state_postpaint_settle_ms': 350,
                  'physical_tracking': 'single target move with initial and target owner presentation barriers',
                  'tracking_preparatory_complete_reads': ['initial-held', 'target-held'],
                  'before_button_down': {'pointer_settle_ms': 350,
                      'owner_presentation_barrier': True, 'redraw': False,
                      'complete_desktop_reads_per_drag': 1, 'physical_drags': 12},
                  'prelaunch_infinite_interval': True,
                  'caret_setup': 'controller infinite applied after route/focus completion before every observation series'}}

    def remote(window, message, first, size, initial=b''):
        assert 0 < size <= 16384 and len(initial) <= size
        memory = allocate(handle, None, size, 0x3000, 4); assert memory
        try:
            buffer = C.create_string_buffer(initial.ljust(size, b'\0'), size)
            transferred = C.c_size_t()
            assert write(handle, memory, buffer, size, C.byref(transferred)) and transferred.value == size
            result = g.message(window, message, first, memory)
            assert read(handle, memory, buffer, size, C.byref(transferred)) and transferred.value == size
            return result, buffer.raw
        finally: assert release(handle, memory, 0, 0x8000)

    def facts(window):
        point = W.POINT(); assert origin(window, C.byref(point))
        row = {'id': g.controlid(window), 'class': g.txt(g.klass, window), 'text': g.txt(g.title, window),
               'rect': g.coords(g.rect, window), 'client': g.coords(g.client, window), 'origin': [point.x, point.y],
               'style': get_long(window, -16) & 0xffffffff, 'exstyle': get_long(window, -20) & 0xffffffff,
               'visible': bool(g.visible(window)), 'enabled': bool(g.enabled(window)), 'dpi': g.dpi(window),
               'dialog_code': g.message(window, 0x87)}
        if row['style'] & 0x00080000 and not row['style'] & 0x40000000:
            actual_system_menu = system_menu(window, False)
            row['system_menu'] = g.menurows(actual_system_menu) if actual_system_menu else []
        font = g.message(window, 0x31)
        if font:
            font_bytes = C.create_string_buffer(92)
            assert get_object(font, 92, font_bytes) == 92
            row['font_hex'] = font_bytes.raw.hex()
        if row['class'] == 'Button': row['check'] = g.message(window, 0xf0)
        if row['class'] == 'Edit':
            row['text'] = g.child_text(window)
            selection = g.message(window, 0xb0)
            row['edit_selection'] = [selection & 0xffff, (selection >> 16) & 0xffff]
            row['edit_limit'] = g.message(window, 0xd5)
        if row['class'] == 'ToolbarWindow32':
            buttons = []
            for index in range(g.message(window, 0x418)):
                ok, raw = remote(window, 0x417, index, 32); assert ok
                image, command, state, style, data, string = struct.unpack('<iiBB6xQQ', raw)
                ok, rectangle = remote(window, 0x41d, index, 16); assert ok
                buttons.append([image, command, state, style, data, string, *struct.unpack('<4i', rectangle)])
            row['toolbar'] = {'buttons': buttons, 'size': g.message(window, 0x43a), 'padding': g.message(window, 0x456),
                              'style': g.message(window, 0x439), 'rows': g.message(window, 0x428)}
        if row['class'] == 'msctls_statusbar32':
            count = g.message(window, 0x406)
            _, raw = remote(window, 0x406, count, count * 4)
            row['status'] = {'parts': list(struct.unpack('<'+'i'*count, raw)), 'panes': []}
            _, raw = remote(window, 0x407, 0, 12)
            row['status']['borders'] = list(struct.unpack('<3i', raw))
            for index in range(count):
                length = g.message(window, 0x40c, index)
                _, raw = remote(window, 0x40d, index, ((length & 0xffff)+1)*2)
                ok, rectangle = remote(window, 0x40a, index, 16); assert ok
                row['status']['panes'].append({'text': raw.decode('utf-16-le').split('\0', 1)[0],
                    'flags': length >> 16, 'rect': list(struct.unpack('<4i', rectangle))})
        if row['class'] == 'RICHEDIT50W':
            mask, raw = remote(window, 0x43a, 0, 92, struct.pack('<I', 92))
            _, selection = remote(window, 0x434, 0, 8)
            rectangle = W.RECT(); g.message(window, 0xb2, 0, C.addressof(rectangle))
            row['rich_edit'] = {'format_hex': raw.hex(), 'mask': mask, 'events': g.message(window, 0x43b),
                               'selection': list(struct.unpack('<2i', selection)),
                               'text_rect': [rectangle.left, rectangle.top, rectangle.right, rectangle.bottom],
                               'line_count': g.message(window, 0xba), 'first_line': g.message(window, 0xce),
                               'modified': bool(g.message(window, 0xb8))}
            length = g.message(window, 0xe); assert 0 <= length < 65536
            text_buffer = C.create_unicode_buffer(length+1)
            g.message(window, 0xd, length+1, C.addressof(text_buffer))
            row['rich_edit']['text'] = text_buffer.value
        return row

    def windows(frame):
        children = list(dict.fromkeys(window for top in g.owned(process.pid)
                                      for window in g.collect(g.enumchild, top)))
        def unique(predicate):
            matches = [window for window in children if predicate(window)]
            assert len(matches) == 1, matches
            return matches[0]
        result = {'frame': frame,
                  'log': unique(lambda window: g.txt(g.klass, window) == 'RICHEDIT50W'),
                  'image': unique(lambda window: g.controlid(window) == 0xe910),
                  'toolbar': unique(lambda window: g.controlid(window) == 0xe800),
                  'status': unique(lambda window: g.controlid(window) == 0xe801)}
        result['splitter'] = parent(result['log'])
        for name, identifier in [('dock_top', 0xe81b), ('dock_bottom', 0xe81e), ('dock_left', 0xe81c), ('dock_right', 0xe81d)]:
            result[name] = unique(lambda window: g.controlid(window) == identifier)
        floating = g.getancestor(result['toolbar'], 2)
        if floating != frame:
            result['floating_frame'] = floating
            result['dock_float'] = parent(result['toolbar'])
        return result

    def thread_facts(frame):
        gui = GuiThreadInfo(); gui.size = C.sizeof(gui)
        assert gui_info(g.pidof(frame, None), C.byref(gui))
        return {'flags': gui.flags, 'owner_blink_ms': g.message(frame, 0x8547) & 0xffffffff,
            'controller_blink_ms': get_blink(),
            'caret': {'class': g.txt(g.klass, gui.caret), 'id': g.controlid(gui.caret),
                      'rect': [gui.caret_rect.left, gui.caret_rect.top, gui.caret_rect.right, gui.caret_rect.bottom]}
                     if gui.caret else None}

    def prepare_environment(frame, phase):
        # RichEdit restores its stored interval on a real return of focus.
        # Establish the same global test environment only after that route
        # has completed; preserve the focused window and the actual caret.
        focused = g.message(frame, 0x8544)
        before = thread_facts(frame)
        started = time.perf_counter_ns()
        setter_succeeded = bool(set_blink(0xffffffff))
        immediate_readback = get_blink()
        after = thread_facts(frame)
        focus_preserved = g.message(frame, 0x8544) == focused
        report.setdefault('capture_environment_preparations', []).append({
            'phase': phase, 'started_ns': started, 'completed_ns': time.perf_counter_ns(),
            'before': before, 'after': after, 'focus_preserved': focus_preserved,
            'setter_succeeded': setter_succeeded, 'controller_immediate_readback_ms': immediate_readback})
        assert setter_succeeded and immediate_readback == 0xffffffff
        assert focus_preserved
        assert after['owner_blink_ms'] == after['controller_blink_ms'] == 0xffffffff

    def capture_screen(frame, mode=5):
        nonlocal sequence
        started = time.perf_counter_ns()
        before = thread_facts(frame)
        scene_before = scene_facts(frame)
        assert g.message(frame, 0x8546, mode, sequence) == 1, 'complete active owned desktop capture'
        after = thread_facts(frame)
        scene_after = scene_facts(frame)
        path = records/f'p43-screen-{sequence:06d}.bin'; sequence += 1
        raw = path.read_bytes()
        width, height, flags = struct.unpack_from('<III', raw, 8)
        assert raw[:8] == b'P43DSK01' and flags == (7 | (mode << 8)) and len(raw) == 20+width*height*3
        return {'record': path.relative_to(folder).as_posix(), 'fingerprint': info(path),
                'rgb_sha256': hashlib.sha256(raw[20:]).hexdigest(), 'dimensions': [width, height],
                'gui_before': before, 'gui_after': after,
                'scene_before': scene_before, 'scene_after': scene_after,
                'capture_mode': mode, 'started_ns': started, 'completed_ns': time.perf_counter_ns()}

    def scene_facts(frame):
        items = windows(frame)
        top = g.owned(process.pid)
        foreground = g.foreground()
        assert foreground in top, 'foreground belongs to the observed process'
        def role(window):
            if window == frame: return 'frame'
            if window == items.get('floating_frame'): return 'floating_frame'
            return g.txt(g.klass, window)
        return {'foreground_owned': True, 'foreground_role': role(foreground),
                'foreground_rect': g.coords(g.rect, foreground),
                'visible_windows_in_z_order': [
                    {'role': role(window), 'text': g.txt(g.title, window),
                     'rect': g.coords(g.rect, window), 'client': g.coords(g.client, window),
                     'enabled': bool(g.enabled(window)), 'dpi': g.dpi(window)}
                    for window in top if g.visible(window)]}

    def capture_tracking(frame, name):
        samples = []
        time.sleep(.35)
        prepare_environment(frame, 'held-' + name)
        for _ in range(3):
            samples.append(capture_screen(frame)); time.sleep(.15)
        report.setdefault('tracking_surfaces', {})[name] = {
            'samples': samples, 'repeatable': len({sample['rgb_sha256'] for sample in samples}) == 1}
        save(folder/'report.json', report)

    def capture_desktop(frame, name):
        record = {'samples': []}
        for index in range(3):
            sample = capture_screen(frame)
            record['samples'].append(sample)
            if index == 0:
                raw = (folder/sample['record']).read_bytes()
                Image.frombytes('RGB', tuple(sample['dimensions']), raw[20:]).save(folder/(name+'.png'))
            time.sleep(.15)
        record['repeatable'] = len({sample['rgb_sha256'] for sample in record['samples']}) == 1
        return record

    def dialogs():
        return [window for window in g.owned(process.pid) if g.visible(window) and g.txt(g.klass, window) == '#32770']

    def clipboard_text():
        g.wait(lambda: open_clipboard(None), 'owned fixture clipboard open', 5)
        try:
            memory = get_clipboard(13); assert memory
            size = global_size(memory); assert 0 < size <= 65536 and size % 2 == 0
            pointer = global_lock(memory); assert pointer
            try: raw = C.string_at(pointer, size)
            finally: global_unlock(memory)
            return raw.decode('utf-16-le').split('\0', 1)[0]
        finally: assert close_clipboard()

    def snapshot(frame, name, capture=True, clipboard=False):
        # SendMessage bypasses the application's message queue. Queue the same
        # harmless input barrier to both owners so their normal idle command
        # updates finish before collecting toolbar state or pixels.
        assert g.post(frame, 0, 0, 0)
        time.sleep(.35)
        if capture:
            # A fixed exposure of every visible owned surface removes old
            # partial invalidation history. The real WM_PAINT/WM_NCPAINT run
            # normally; the following read still takes the complete desktop.
            for top in g.owned(process.pid):
                if g.visible(top): assert redraw(top, None, None, 0x585)
            assert g.message(frame, 0x8548) == 1, 'owner completes ordinary full exposure'
            # Themed controls may finish a transition after their paint
            # handler returns. Use one fixed exposure interval for every
            # stable scene, before the environment and all three raw reads.
            time.sleep(.35)
        # Deferred resize/idle work and the actual exposure precede the
        # environment readback. They may recreate the RichEdit caret.
        prepare_environment(frame, name)
        items = windows(frame)
        focused = g.message(frame, 0x8544)
        record = {'windows': {label: facts(window) for label, window in items.items()},
                  'menu': g.menurows(g.menu(frame)), 'focus': next((label for label, window in items.items() if window == focused), None),
                  'toolbar_parent': next((label for label, window in items.items() if window == parent(items['toolbar'])), None),
                  'samples': [], 'dialogs': []}
        record['gui_thread'] = thread_facts(frame)
        if capture:
            for dialog in dialogs():
                children = g.collect(g.enumchild, dialog)
                related = {'window': facts(dialog), 'children': [facts(window) for window in children],
                           'focus': next((position for position, window in enumerate(children) if window == focused), None)}
                record['dialogs'].append(related)
            # One complete actual desktop contains the frame, every visible
            # owned popup, all nonclient pixels, shadows and the real caret.
            # Hidden floating owners retain their full contracts above.
            record.update(capture_desktop(frame, name))
        if clipboard: record['clipboard_text'] = clipboard_text()
        report['states'][name] = record; save(folder/'report.json', report)

    def mouse_buttons(flags):
        events = (g.INPUT * len(flags))()
        for index, flag in enumerate(flags):
            events[index].type = 0
            events[index].payload.mouse = g.MOUSEINPUT(0, 0, 0, flag, 0, 0)
        assert g.sendinput(len(events), events, C.sizeof(g.INPUT)) == len(events)

    def double_click(window, point):
        assert g.setcursor(*point)
        hit = g.window_at(W.POINT(*point))
        assert hit == window, ('physical double-click owner', g.txt(g.klass, hit), g.txt(g.klass, window))
        mouse_buttons((2, 4)); time.sleep(.06); mouse_buttons((2, 4))
        time.sleep(.35)
        assert g.setcursor(0, 0)

    def drag_toolbar(frame, toolbar, window, start, target, cancel=False, tracker_name=None):
        assert g.setcursor(*start)
        pointer_set = time.perf_counter_ns()
        assert g.window_at(W.POINT(*start)) == window, 'drag begins on the actual toolbar/caption'
        thread = g.pidof(toolbar, None)
        roles = windows(frame)
        target_role = next(name for name, handle in roles.items() if handle == window)
        preparation = {'index': len(report.setdefault('drag_preparations', [])),
            'start': start, 'target': target, 'cancelled': cancel, 'tracker_name': tracker_name,
            'pointer_settle_ms': 350, 'owner_presentation_barrier': False, 'redraw': False,
            'binding': {'process_id': process.pid, 'thread_id': thread,
                        'target_role': target_role, 'role_hwnds': roles},
            'timestamps_ns': {'pointer_set': pointer_set}}
        report['drag_preparations'].append(preparation)
        timing = preparation['timestamps_ns']

        def input_facts():
            point = W.POINT(); assert g.getcursor(C.byref(point))
            hit = g.window_at(point)
            hit_process = W.DWORD()
            hit_thread = g.pidof(hit, C.byref(hit_process))
            state = GuiThreadInfo(); state.size = C.sizeof(state)
            assert gui_info(thread, C.byref(state))
            return {'pointer': [point.x, point.y], 'owner_thread_id': thread,
                'hit_hwnd': int(hit or 0), 'hit_thread_id': hit_thread,
                'hit_process_id': hit_process.value, 'gui_flags': state.flags,
                **{key + '_hwnd': int(getattr(state, key) or 0) for key in
                   ('active', 'focus', 'capture', 'menu_owner', 'move_size', 'caret')},
                'left_button_down': bool(async_key(1) & 0x8000),
                'target_rect': g.coords(g.rect, window), 'target_client': g.coords(g.client, window),
                'target_visible': bool(g.visible(window)), 'target_enabled': bool(g.enabled(window))}

        # Let pointer-triggered ordinary owner presentation finish before the
        # desktop becomes locked by the real drag. Never redraw while held.
        timing['settle_started'] = time.perf_counter_ns(); time.sleep(.35)
        timing['settle_completed'] = time.perf_counter_ns()
        timing['presentation_started'] = time.perf_counter_ns()
        preparation['owner_presentation_barrier'] = g.message(frame, 0x8548) == 1
        timing['presentation_completed'] = time.perf_counter_ns()
        timing['before_facts_started'] = time.perf_counter_ns()
        preparation['before'] = input_facts()
        timing['before_facts_completed'] = time.perf_counter_ns()
        preparation['sample'] = capture_screen(frame)
        timing['after_facts_started'] = time.perf_counter_ns()
        preparation['after'] = input_facts()
        timing['after_facts_completed'] = time.perf_counter_ns()
        save(folder/'report.json', report)
        assert preparation['owner_presentation_barrier']
        assert drag_input_contract(preparation['before'], preparation['binding']) == drag_input_contract(
            preparation['after'], preparation['binding'])
        assert preparation['after']['pointer'] == start

        def captured():
            state = GuiThreadInfo(); state.size = C.sizeof(state)
            assert gui_info(thread, C.byref(state))
            return state.capture == toolbar
        down = False
        try:
            down_started = time.perf_counter_ns()
            mouse_buttons((2,)); down = True
            down_completed = time.perf_counter_ns()
            g.wait(captured, 'real toolbar drag capture', 5)
            initial_started = time.perf_counter_ns()
            assert g.message(frame, 0x8548) == 1, 'owner presents initial held tracking outline'
            initial_completed = time.perf_counter_ns()
            if tracker_name:
                report.setdefault('tracking_preparatory_surfaces', {}).setdefault(tracker_name, {})['initial-held'] = capture_screen(frame)
            # One deliberate physical move preserves the same real drag,
            # target, capture and release. The bounded original A/A experiment
            # retained unstable intermediate XOR trails with four moves.
            move_started = time.perf_counter_ns()
            assert g.setcursor(*target); time.sleep(.09)
            assert g.message(frame, 0x8548) == 1, 'owner presents physical target tracking outline'
            move_completed = time.perf_counter_ns()
            cursor = W.POINT(); assert g.getcursor(C.byref(cursor))
            assert [cursor.x, cursor.y] == target and captured()
            if tracker_name:
                report['tracking_preparatory_surfaces'][tracker_name]['target-held'] = capture_screen(frame)
            if tracker_name: capture_tracking(frame, tracker_name)
            if cancel:
                g.keyboard(frame, [(0x1b, 0, 0), (0x1b, 0, 2)])
            mouse_buttons((4,)); down = False
            g.wait(lambda: not captured(), 'toolbar drag capture released', 5)
            time.sleep(.35)
            report.setdefault('physical_drags', []).append({'start': start, 'target': target, 'cancelled': cancel,
                'tracker_name': tracker_name,
                'preparation_index': preparation['index'],
                'capture_owner': 'toolbar', 'capture_released': True,
                'physical_target_moves': 1, 'owner_gdi_dwm_barrier_before_first_move': True,
                'owner_gdi_dwm_barrier_after_each_move': True,
                'presentation_timestamps_ns': {'button_down_started': down_started,
                    'button_down_completed': down_completed, 'initial_started': initial_started,
                    'initial_completed': initial_completed, 'target_started': move_started,
                    'target_completed': move_completed}})
        finally:
            if down: mouse_buttons((4,))
            assert g.setcursor(0, 0)

    def toolbar_grip(toolbar):
        bounds = g.coords(g.rect, toolbar)
        vertical = g.controlid(parent(toolbar)) in (0xe81c, 0xe81d)
        return [(bounds[0]+bounds[2])//2, bounds[1]+5] if vertical else [bounds[0]+5, (bounds[1]+bounds[3])//2]

    def floating_caption(toolbar):
        floating = g.getancestor(toolbar, 2)
        bounds = g.coords(g.rect, floating)
        point = [bounds[0]+(bounds[2]-bounds[0])//3, bounds[1]+12]
        assert g.message(floating, 0x84, 0, (point[0]&0xffff)|((point[1]&0xffff)<<16)) == 2
        return floating, point

    def resize_toolbar(frame, toolbar, edge, distance, cancel=False, tracker_name=None):
        floating = g.getancestor(toolbar, 2)
        bounds = g.coords(g.rect, floating)
        if edge in (10, 11):
            start = [bounds[0]+2 if edge == 10 else bounds[2]-2, (bounds[1]+bounds[3])//2]
            target = [start[0]+distance, start[1]]
        else:
            start = [(bounds[0]+bounds[2])//2, bounds[1]+2 if edge == 12 else bounds[3]-2]
            target = [start[0], start[1]+distance]
        actual = g.message(floating, 0x84, 0, (start[0]&0xffff)|((start[1]&0xffff)<<16))
        assert actual == edge, ('real floating resize border', edge, actual, start, bounds)
        drag_toolbar(frame, toolbar, floating, start, target, cancel, tracker_name)
        if cancel: assert g.coords(g.rect, floating) == bounds
        else: assert g.coords(g.rect, floating) != bounds

    def diagnose_capture(frame):
        # This separate original A/A experiment diagnoses the capture itself.
        # It never declares product qualification or filters any RGB pixels.
        report['capture_diagnostics'] = []
        controls = windows(frame)
        find = None
        for control in ('empty-rich-edit', 'find-edit'):
            if control == 'find-edit':
                # The actual inherited Find handler requires searchable log
                # text. Use the existing declared document AppendToLog fixture.
                assert g.message(frame, 0x8543, 1) == 1
                g.message(frame, 0x111, 0xe124)
                find = g.wait(lambda: next((window for window in dialogs()
                    if g.txt(g.title, window) == 'Find'), None), 'diagnostic real Find')
                edit = g.getdlgitem(find, 1152); assert edit
            for environment in ('default-both', 'infinite-controller', 'infinite-owner'):
                for source, api_name in enumerate(('GetDCEx_LOCKWINDOWUPDATE_CAPTUREBLT',
                                                   'GetDC_NULL_CAPTUREBLT', 'GetDC_NULL_SRCCOPY')):
                    for dwm in (False, True):
                        for force_redraw in (False, True):
                            assert set_blink(old_blink)
                            assert g.message(frame, 0x8547, 1, old_blink) == old_blink
                            if environment != 'default-both': assert set_blink(0xffffffff)
                            if environment == 'infinite-owner':
                                assert g.message(frame, 0x8547, 1, 0xffffffff) == 0xffffffff
                            # Apply the same ordinary focus transition before
                            # each fixed-duration observation, then leave the
                            # real system caret entirely to Windows.
                            if find:
                                g.message(find, 0x28, g.getdlgitem(find, 2), 1)
                                assert g.message(frame, 0x8544) == g.getdlgitem(find, 2)
                                g.message(find, 0x28, edit, 1)
                                assert g.message(frame, 0x8544) == edit
                            else:
                                g.message(frame, 0x111, 0xe150)
                                assert g.message(frame, 0x8544) == controls['image']
                                g.message(frame, 0x111, 0xe151)
                                assert g.message(frame, 0x8544) == controls['log']
                            assert g.post(frame, 0, 0, 0)
                            time.sleep(.12)
                            case = {'control': control, 'blink_environment': environment,
                                    'source_api': api_name, 'owner_dwm_flush': dwm,
                                    'forced_redraw_each_read': force_redraw,
                                    'environment_readback': thread_facts(frame), 'samples': []}
                            mode = source | (4 if dwm else 0)
                            for _ in range(16):
                                if force_redraw:
                                    assert redraw(find or frame, None, None, 0x185)
                                case['samples'].append(capture_screen(frame, mode))
                                time.sleep(.13)
                            case['full_rgb_states'] = sorted({sample['rgb_sha256'] for sample in case['samples']})
                            report['capture_diagnostics'].append(case)
                            save(folder/'report.json', report)
        if find:
            g.message(find, 0x111, 2, g.getdlgitem(find, 2))
            g.wait(lambda: not g.iswindow(find), 'diagnostic Find closed')
        assert g.message(frame, 0x8547, 1, old_blink) == old_blink
        g.message(frame, 0x10)
        assert process.wait(timeout=20) == 0
        assert info(exe) == report['exe']
        report['status'] = 'DIAGNOSTIC_OBSERVED'

    try:
        assert set_blink(0xffffffff), 'set deterministic hosted desktop caret interval'
        report['caret_environment']['controller_readback_after_set_ms'] = get_blink()
        assert g.setcursor(0, 0)
        # Each real process starts with the same empty fixture clipboard. The
        # original exits after Copy and may leave rendered OLE data behind;
        # carrying that into only the native run changes real command state.
        assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
        g.wait(lambda: open_clipboard(None), 'empty fixture clipboard owner', 5)
        try: assert empty_clipboard()
        finally: assert close_clipboard()
        report['clipboard_fixture'] = 'EMPTY_BEFORE_EACH_PROCESS'
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG): created = True
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG+r'\General') as key:
            for name, value in [('EulaAccepted', 1), ('UpdateAuto', 0), ('DbSubmitNet', 0)]:
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
            winreg.SetValueEx(key, 'UserDbPath', 0, winreg.REG_SZ, str(db)+os.sep)
        environment = dict(os.environ, P43_CAPTURE_DIRECTORY=str(records))
        if diagnostics: environment['P43_CAPTURE_DIAGNOSTICS'] = '1'
        process = subprocess.Popen([str(exe), *[str(x) for x in arguments]], cwd=folder, env=environment,
                                   stdout=(folder/'stdout.log').open('wb'), stderr=(folder/'stderr.log').open('wb'))
        def find_frame():
            assert process.poll() is None, ('frame exited', process.returncode)
            return next((window for window in g.owned(process.pid) if g.visible(window) and g.menu(window) and
                         [row['text'] for row in g.menurows(g.menu(window))] == g.ROOTS), None)
        frame = g.wait(find_frame, 'P43 real frame', 45)
        report['observed_process_id'] = process.pid
        report['observed_thread_id'] = g.pidof(frame, None)
        handle = open_process(0x438, False, process.pid); assert handle
        g.activate(frame, report)
        report['caret_environment']['actual_after_activation'] = thread_facts(frame)
        if diagnostics:
            assert g.move(frame, None, 40, 40, 900, 700, 0x14)
            diagnose_capture(frame)
            return report
        # Use actual pane commands and verify both focused HWNDs. The subsequent
        # snapshot establishes the global interval after the real focus route,
        # because returning to RichEdit restores its cached system interval.
        controls = windows(frame)
        g.message(frame, 0x111, 0xe150)
        assert g.message(frame, 0x8544) == controls['image']
        g.message(frame, 0x111, 0xe151)
        assert g.message(frame, 0x8544) == controls['log']
        report['caret_environment']['actual_after_ready_focus'] = thread_facts(frame)
        snapshot(frame, 'startup', False)
        assert g.move(frame, None, 40, 40, 900, 700, 0x14)
        snapshot(frame, 'normalized')
        for index in range(g.count(g.menu(frame))):
            popup = g.submenu(g.menu(frame), index)
            if popup: g.message(frame, 0x117, popup, index)
        snapshot(frame, 'menu-updated')
        for name, command in [('toolbar', 0xe800), ('status', 0xe801)]:
            g.message(frame, 0x111, command); snapshot(frame, name+'-hidden')
            g.message(frame, 0x111, command); snapshot(frame, name+'-restored')
        assert g.move(frame, None, 40, 40, 700, 540, 0x14); snapshot(frame, 'resized-small')
        assert g.move(frame, None, 40, 40, 900, 700, 0x14); snapshot(frame, 'resized-restored')
        controls = windows(frame)
        assert g.message(frame, 0x8543, 1) == 1
        snapshot(frame, 'colored-log')
        g.message(controls['log'], 0xb1, 10, 28)
        snapshot(frame, 'log-selection')
        g.message(frame, 0x111, 0xe150); snapshot(frame, 'next-pane')
        g.message(frame, 0x111, 0xe151); snapshot(frame, 'previous-pane')
        g.message(frame, 0x111, 0xe12a); snapshot(frame, 'select-all')
        # Actual splitter drag messages, addressed to each implementation.
        log_rect = g.coords(g.rect, controls['log'])
        y = log_rect[3]-log_rect[1]+5
        g.message(controls['splitter'], 0x201, 1, (y << 16) | 250)
        g.message(controls['splitter'], 0x200, 1, ((y-80) << 16) | 250)
        g.message(controls['splitter'], 0x202, 0, ((y-80) << 16) | 250)
        snapshot(frame, 'splitter-drag')
        assert g.message(frame, 0x8543, 2) == 1
        snapshot(frame, 'scrolling-log')
        g.message(controls['log'], 0x115, 3, 0); snapshot(frame, 'page-down')
        assert g.message(frame, 0x8543, 3) == 1
        snapshot(frame, 'batch-start')
        g.message(frame, 0x111, 0xe800); snapshot(frame, 'batch-blocked-command')
        assert g.message(frame, 0x8543, 4) == 1
        snapshot(frame, 'batch-end')
        # Reachable CRichEditView keyboard/menu command contracts.
        assert g.message(frame, 0x8545, controls['log']) == 1
        g.message(controls['log'], 0xb1, 0, 8)
        g.message(frame, 0x111, 0xe122)
        assert clipboard_text() == 'JPEGsnoo'
        snapshot(frame, 'clipboard-copy', clipboard=True)
        g.message(frame, 0x111, 0xe123)
        snapshot(frame, 'clipboard-cut-readonly', clipboard=True)
        g.message(frame, 0x111, 0xe125)
        snapshot(frame, 'clipboard-paste-readonly', clipboard=True)
        g.message(controls['log'], 0xb1, 0, 0)
        g.message(frame, 0x111, 0xe124)
        find = g.wait(lambda: next((window for window in dialogs() if g.txt(g.title, window) == 'Find'), None), 'modeless Find')
        snapshot(frame, 'find-open')
        edit = g.getdlgitem(find, 1152); assert edit and g.txt(g.klass, edit) == 'Edit'
        search = C.create_unicode_buffer('marker')
        assert g.message(edit, 0xc, 0, C.addressof(search))
        before = remote(controls['log'], 0x434, 0, 8)[1]
        assert g.post(find, 0x111, 1, g.getdlgitem(find, 1))
        g.wait(lambda: remote(controls['log'], 0x434, 0, 8)[1] != before, 'first real Find result')
        snapshot(frame, 'find-first')
        before = remote(controls['log'], 0x434, 0, 8)[1]
        assert g.post(find, 0x111, 1, g.getdlgitem(find, 1))
        g.wait(lambda: remote(controls['log'], 0x434, 0, 8)[1] != before, 'next real Find result')
        snapshot(frame, 'find-next')
        assert g.post(find, 0x111, 2, g.getdlgitem(find, 2))
        g.wait(lambda: not g.iswindow(find), 'Find closed')
        g.message(frame, 0x111, 0xe128)
        snapshot(frame, 'find-repeat')
        # Ctrl+H remains in the original accelerator table even though the
        # log is read-only. Record the real inherited response in each owner.
        g.message(frame, 0x111, 0xe129)
        snapshot(frame, 'replace-command-readonly')
        replace = g.wait(lambda: next((window for window in dialogs() if g.txt(g.title, window) == 'Replace'), None), 'modeless Replace')
        replacement = C.create_unicode_buffer('token')
        assert g.message(g.getdlgitem(replace, 1153), 0xc, 0, C.addressof(replacement))
        assert g.post(replace, 0x111, 1024, g.getdlgitem(replace, 1024))
        g.wait(lambda: 'token' in facts(controls['log'])['rich_edit']['text'], 'real Replace current result')
        snapshot(frame, 'replace-current')
        assert g.post(replace, 0x111, 1025, g.getdlgitem(replace, 1025))
        g.wait(lambda: 'marker' not in facts(controls['log'])['rich_edit']['text'].lower(), 'real Replace All result')
        snapshot(frame, 'replace-all')
        for dialog in dialogs(): g.post(dialog, 0x10, 0, 0)
        g.wait(lambda: not dialogs(), 'modeless command dialogs closed')
        g.message(frame, 0x111, 0xe12b)
        snapshot(frame, 'replace-undo')
        # This owner-component fixture uses the public append path, which
        # clears the GUI document's modified flag in the actual original.
        # Full document save/close prompts belong to the P44 product cohort.
        assert g.message(frame, 0x8543, 1) == 1
        snapshot(frame, 'append-after-replace')
        g.activate(frame, report)
        toolbar = windows(frame)['toolbar']
        bounds = g.coords(g.rect, toolbar)
        double_click(toolbar, [bounds[0]+5, (bounds[1]+bounds[3])//2])
        g.wait(lambda: g.getancestor(toolbar, 2) != frame, 'toolbar floating after physical gripper double-click')
        snapshot(frame, 'toolbar-floating')
        floating = g.getancestor(toolbar, 2)
        floating, point = floating_caption(toolbar)
        double_click(floating, point)
        g.wait(lambda: g.getancestor(toolbar, 2) == frame, 'toolbar redocked after physical caption double-click')
        snapshot(frame, 'toolbar-redocked')
        drag_toolbar(frame, toolbar, toolbar, toolbar_grip(toolbar), [370, 300], tracker_name='floating-drag')
        g.wait(lambda: g.getancestor(toolbar, 2) != frame, 'toolbar floats after real drag')
        snapshot(frame, 'toolbar-drag-floating')
        floating, point = floating_caption(toolbar)
        drag_toolbar(frame, toolbar, floating, point, [50, 300], tracker_name='left-dock-drag')
        g.wait(lambda: g.controlid(parent(toolbar)) == 0xe81c, 'toolbar docks left')
        snapshot(frame, 'toolbar-docked-left')
        drag_toolbar(frame, toolbar, toolbar, toolbar_grip(toolbar), [400, 710])
        g.wait(lambda: g.controlid(parent(toolbar)) == 0xe81e, 'toolbar docks bottom')
        snapshot(frame, 'toolbar-docked-bottom')
        drag_toolbar(frame, toolbar, toolbar, toolbar_grip(toolbar), [930, 320])
        g.wait(lambda: g.controlid(parent(toolbar)) == 0xe81d, 'toolbar docks right')
        snapshot(frame, 'toolbar-docked-right')
        drag_toolbar(frame, toolbar, toolbar, toolbar_grip(toolbar), [400, 93])
        g.wait(lambda: g.controlid(parent(toolbar)) == 0xe81b, 'toolbar docks top')
        snapshot(frame, 'toolbar-docked-top')
        before = g.coords(g.rect, toolbar)
        drag_toolbar(frame, toolbar, toolbar, toolbar_grip(toolbar), [400, 420], cancel=True)
        assert g.coords(g.rect, toolbar) == before
        snapshot(frame, 'toolbar-drag-cancelled')
        drag_toolbar(frame, toolbar, toolbar, toolbar_grip(toolbar), [370, 300])
        g.wait(lambda: g.getancestor(toolbar, 2) != frame, 'floating resize owner')
        snapshot(frame, 'toolbar-resize-start')
        for name, edge, distance in [('right', 11, -80), ('bottom', 15, -40), ('left', 10, 40), ('top', 12, 40)]:
            resize_toolbar(frame, toolbar, edge, distance, tracker_name='floating-resize' if name == 'right' else None)
            snapshot(frame, 'toolbar-resize-'+name)
        resize_toolbar(frame, toolbar, 11, -20, cancel=True)
        snapshot(frame, 'toolbar-resize-cancelled')
        floating = g.getancestor(toolbar, 2)
        g.message(frame, 0x111, 0xe800)
        g.wait(lambda: not g.visible(floating) and not g.visible(toolbar), 'floating toolbar hidden')
        snapshot(frame, 'toolbar-floating-hidden')
        g.message(frame, 0x111, 0xe800)
        g.wait(lambda: g.visible(floating) and g.visible(toolbar), 'floating toolbar restored')
        snapshot(frame, 'toolbar-floating-restored')
        g.post(floating, 0x112, 0xf060, 0)
        g.wait(lambda: not g.visible(floating) and not g.visible(toolbar), 'floating toolbar close hides bar')
        snapshot(frame, 'toolbar-floating-closed')
        g.message(frame, 0x111, 0xe800)
        g.wait(lambda: g.visible(floating) and g.visible(toolbar), 'closed floating toolbar restored')
        floating, point = floating_caption(toolbar)
        double_click(floating, point)
        g.wait(lambda: parent(toolbar) == windows(frame)['dock_top'], 'floating toolbar retains its MRU dock')
        snapshot(frame, 'toolbar-mru-redocked')
        g.message(frame, 0x10)
        assert process.wait(timeout=20) == 0
        assert info(exe) == report['exe']
        report['status'] = 'OBSERVED'
    except Exception as error:
        report['error'] = repr(error); raise
    finally:
        if handle: assert close(handle)
        if process is not None and process.poll() is None: process.kill(); process.wait(timeout=20)
        if created: g.erase(g.REG)
        assert set_blink(old_blink)
        assert g.setcursor(old_cursor.x, old_cursor.y)
        report['host_caret_restored'] = get_blink() == old_blink
        save(folder/'report.json', report)
    return report


def compare(original_folder, native_folder, out, original_repeat=False, require_match=True):
    original = json.loads((original_folder/'report.json').read_text())
    native = json.loads((native_folder/'report.json').read_text())
    assert original['status'] == native['status'] == 'OBSERVED'
    assert original['arch'] == native['arch']
    capture_method = 'GUI_THREAD_GetDC_NULL_BitBlt_CAPTUREBLT_OWNER_DWM_COMPLETE_RGB_NO_MASKS'
    assert original['captures'] == native['captures'] == capture_method
    assert original['selected_capture'] == native['selected_capture']
    assert original['selected_capture']['before_button_down'] == {
        'pointer_settle_ms': 350, 'owner_presentation_barrier': True, 'redraw': False,
        'complete_desktop_reads_per_drag': 1, 'physical_drags': 12}
    assert set(original['states']) == set(native['states'])
    assert len(original['physical_drags']) == len(native['physical_drags']) == 12
    for first, second in zip(original['physical_drags'], native['physical_drags'], strict=True):
        for record in (first, second):
            assert record['physical_target_moves'] == 1
            assert record['owner_gdi_dwm_barrier_before_first_move'] and record['owner_gdi_dwm_barrier_after_each_move']
            timestamps = record['presentation_timestamps_ns']
            assert timestamps['initial_started'] <= timestamps['initial_completed'] <= timestamps['target_started'] <= timestamps['target_completed']
        assert {key: value for key, value in first.items() if key != 'presentation_timestamps_ns'} == {
            key: value for key, value in second.items() if key != 'presentation_timestamps_ns'}
    input_contracts = [verify_drag_preparations(report) for report in (original, native)]
    for report in (original, native):
        named_drags = [row for row in report['physical_drags'] if row['tracker_name'] is not None]
        assert len(named_drags) == 3 and {row['tracker_name'] for row in named_drags} == {
            'floating-drag', 'left-dock-drag', 'floating-resize'}
        for drag in named_drags:
            name = drag['tracker_name']
            initial = report['tracking_preparatory_surfaces'][name]['initial-held']
            target = report['tracking_preparatory_surfaces'][name]['target-held']
            final = report['tracking_surfaces'][name]['samples'][0]
            times = drag['presentation_timestamps_ns']
            assert times['initial_completed'] <= initial['started_ns'] <= initial['completed_ns'] <= times['target_started'] <= times['target_completed'] <= target['started_ns'] <= target['completed_ns'] <= final['started_ns']
        samples = [sample for state in report['states'].values() for sample in state['samples']]
        samples += [sample for track in report['tracking_surfaces'].values() for sample in track['samples']]
        samples += [sample for preparation in report['tracking_preparatory_surfaces'].values() for sample in preparation.values()]
        samples += [preparation['sample'] for preparation in report['drag_preparations']]
        assert len(samples) == 174 and len({sample['record'] for sample in samples}) == 174
        phases = set(report['states']) | {'held-' + name for name in report.get('tracking_surfaces', {})}
        preparations = report['capture_environment_preparations']
        assert len(preparations) == len(phases) and {row['phase'] for row in preparations} == phases
        for row in preparations:
            assert row['focus_preserved'] and row['completed_ns'] >= row['started_ns']
            assert row['setter_succeeded'] and row['controller_immediate_readback_ms'] == 0xffffffff
            assert row['after']['owner_blink_ms'] == row['after']['controller_blink_ms'] == 0xffffffff
    differences = []
    counts = {'states': 0, 'complete_desktop_pairs': 0, 'preparatory_desktop_pairs': 0,
              'pre_down_desktop_pairs': 0, 'all_complete_desktop_pairs': 0,
              'window_contracts': 0, 'dialog_contracts': 0}

    def desktop_record(sample, folder):
        path = folder/sample['record']; assert info(path) == sample['fingerprint']
        raw = path.read_bytes()
        width, height, flags = struct.unpack_from('<III', raw, 8)
        assert raw[:8] == b'P43DSK01' and flags == (7 | (5 << 8)) and len(raw) == 20+width*height*3
        assert sample['capture_mode'] == 5 and sample['completed_ns'] >= sample['started_ns']
        assert sample['dimensions'] == [width, height]
        assert hashlib.sha256(raw[20:]).hexdigest() == sample['rgb_sha256']
        return raw

    def compare_surface(name, left, right, preparatory=False, pre_down=False):
        assert not pre_down or preparatory
        for role, record, folder in [('original', left, original_folder), ('native', right, native_folder)]:
            assert len(record['samples']) == (1 if preparatory else 3)
            first = record['samples'][0]
            first_raw = desktop_record(first, folder)
            repeatable = True
            previous_completed = first['started_ns']
            for sample in record['samples']:
                raw = desktop_record(sample, folder)
                repeatable = repeatable and raw == first_raw
                assert sample['started_ns'] >= previous_completed
                previous_completed = sample['completed_ns']
                for prefix in ('gui', 'scene'):
                    before, after = sample[prefix+'_before'], sample[prefix+'_after']
                    if before != after:
                        differences.append([name, role, prefix+'-changed-during-read', before, after])
                    if before != first[prefix+'_before']:
                        differences.append([name, role, prefix+'-changed-between-reads'])
                for when in ('gui_before', 'gui_after'):
                    if any(sample[when][key] != 0xffffffff for key in ('owner_blink_ms', 'controller_blink_ms')):
                        differences.append([name, role, 'actual-caret-interval', when, sample[when]])
                assert sample['scene_before']['foreground_owned']
            if not preparatory:
                if not repeatable: differences.append([name, role, 'desktop-capture-not-repeatable'])
                if record['repeatable'] != repeatable:
                    differences.append([name, role, 'recorded-repeatability-disagrees-with-full-raw-bytes'])
        a, b = left['samples'][0], right['samples'][0]
        for field in ('gui_before', 'scene_before'):
            if a[field] != b[field]: differences.append([name, field, a[field], b[field]])
        a_raw, b_raw = desktop_record(a, original_folder), desktop_record(b, native_folder)
        if a_raw != b_raw:
            changed = sum(a_raw[index:index+3] != b_raw[index:index+3]
                          for index in range(20, min(len(a_raw), len(b_raw)), 3))
            differences.append([name, 'complete-desktop-pixels', changed, a['rgb_sha256'], b['rgb_sha256']])
        counts['pre_down_desktop_pairs' if pre_down else
               'preparatory_desktop_pairs' if preparatory else 'complete_desktop_pairs'] += 1
        counts['all_complete_desktop_pairs'] += 1

    for index, (left, right) in enumerate(zip(original['drag_preparations'], native['drag_preparations'], strict=True)):
        name = 'drag-' + str(index).zfill(2) + ':before-down'
        if input_contracts[0][index] != input_contracts[1][index]:
            differences.append([name, 'input-contract', input_contracts[0][index], input_contracts[1][index]])
        assert set(left['binding']['role_hwnds']) == set(right['binding']['role_hwnds'])
        compare_surface(name, {'samples': [left['sample']]}, {'samples': [right['sample']]},
                        preparatory=True, pre_down=True)

    left_tracks, right_tracks = original.get('tracking_surfaces', {}), native.get('tracking_surfaces', {})
    if set(left_tracks) != set(right_tracks):
        differences.append(['tracking-surface-roles', sorted(left_tracks), sorted(right_tracks)])
    for name, left in left_tracks.items():
        if name in right_tracks: compare_surface(name, left, right_tracks[name])
    left_preparations = original['tracking_preparatory_surfaces']
    right_preparations = native['tracking_preparatory_surfaces']
    assert set(left_preparations) == set(right_preparations) == set(left_tracks) == {
        'floating-drag', 'left-dock-drag', 'floating-resize'}
    for name in left_preparations:
        assert set(left_preparations[name]) == set(right_preparations[name]) == {'initial-held', 'target-held'}
        for stage in ('initial-held', 'target-held'):
            compare_surface(name + ':' + stage, {'samples': [left_preparations[name][stage]]},
                {'samples': [right_preparations[name][stage]]}, preparatory=True)
    for name, left in original['states'].items():
        right = native['states'][name]
        if name == 'startup':
            # CW_USEDEFAULT placement belongs to this host's window cascade.
            # Check its initial dimensions, then compare the complete visible
            # scene after the same explicit placement in both processes.
            for key in ['frame', 'log']:
                a, b = left['windows'][key]['rect'], right['windows'][key]['rect']
                if [a[2]-a[0], a[3]-a[1]] != [b[2]-b[0], b[3]-b[1]]:
                    differences.append([name, key, 'startup-size', a, b])
            continue
        counts['states'] += 1
        for key in ['menu', 'focus', 'clipboard_text', 'toolbar_parent', 'gui_thread']:
            if left.get(key) != right.get(key): differences.append([name, key, left.get(key), right.get(key)])
        if set(left['windows']) != set(right['windows']):
            differences.append([name, 'window-roles', sorted(left['windows']), sorted(right['windows'])])
        for label, a in left['windows'].items():
            if label not in right['windows']: continue
            b = right['windows'][label]
            # Only replaced framework owner class identities have an explicit
            # mapping. Actual shared Windows control classes remain identical.
            if label in ['toolbar', 'status', 'log']:
                assert a['class'] == b['class']
            else:
                assert a['class'].startswith('Afx'), (label, a['class'])
                if original_repeat: assert b['class'].startswith('Afx'), (label, b['class'])
                else:
                    expected = {'frame': 'JPEGsnoop.Native.MainFrame', 'splitter': 'JPEGsnoop.Native.Splitter',
                                'floating_frame': 'JPEGsnoop.Native.ToolFrame',
                                'image': 'JPEGsnoop.NativeImageView'}.get(label, 'JPEGsnoop.Native.DockBar')
                    assert b['class'] == expected, (label, b['class'])
            for key in set(a) | set(b):
                if key != 'class' and a.get(key) != b.get(key):
                    differences.append([name, label, key, a.get(key), b.get(key)])
            counts['window_contracts'] += 1
        left_dialogs, right_dialogs = left.get('dialogs', []), right.get('dialogs', [])
        if len(left_dialogs) != len(right_dialogs):
            differences.append([name, 'dialog-count', len(left_dialogs), len(right_dialogs)])
        for index, (a, b) in enumerate(zip(left_dialogs, right_dialogs)):
            for field in ('window', 'children', 'focus'):
                if a[field] != b[field]: differences.append([name, 'dialog-'+str(index), field, a[field], b[field]])
            counts['dialog_contracts'] += 1+len(a['children'])
        compare_surface(name, left, right)
    assert counts == {'states': 49, 'complete_desktop_pairs': 52, 'preparatory_desktop_pairs': 6,
                      'pre_down_desktop_pairs': 12, 'all_complete_desktop_pairs': 70,
                      'window_contracts': 512, 'dialog_contracts': 81}
    result = {'status': 'PASS' if not differences else 'FAIL',
              'scope': 'FRAME_EMPTY_PREVIEW_COMPONENT_ONLY_FULL_APPLICATION_PENDING',
              'comparison': 'EXACT_RAW_COMPLETE_DESKTOP_RGB_AND_CONTROL_CONTRACTS',
              'capture_method': capture_method, 'original_repeat_control': original_repeat,
              'arch': original['arch'], 'counts': counts, 'differences': differences}
    save(out, result)
    if require_match: assert not differences, ('frame parity mismatches', len(differences), str(out))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--resources', type=Path)
    parser.add_argument('--arch', choices=RESOURCE_PRODUCTS)
    parser.add_argument('--replay', type=Path)
    parser.add_argument('--observe-pair', nargs=2, type=Path)
    parser.add_argument('--diagnose-existing', action='store_true')
    parser.add_argument('--observe-diagnostics', type=Path)
    args = parser.parse_args()
    if args.replay:
        compare(args.replay/'original-ui', args.replay/'original-repeat-ui',
                args.out.with_name('original-repeat.json'), original_repeat=True)
        compare(args.replay/'original-ui', args.replay/'native-ui', args.out)
        return
    assert os.name == 'nt' and args.arch and args.resources
    assert os.environ.get('GITHUB_ACTIONS') == 'true' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    assert os.environ['RUNNER_ARCH'].upper() == args.arch.upper()
    resources = args.resources.resolve()
    identity = info(resources)
    assert (identity['bytes'], identity['sha256']) == RESOURCE_PRODUCTS[args.arch]
    if args.observe_diagnostics:
        original = args.observe_diagnostics.resolve()
        first = observe(original, [], args.out.resolve()/'original-a', args.arch, diagnostics=True)
        second = observe(original, [], args.out.resolve()/'original-b', args.arch, diagnostics=True)
        summary = {'status': 'DIAGNOSTIC_ONLY_NOT_QUALIFICATION', 'arch': args.arch, 'cases': []}
        assert len(first['capture_diagnostics']) == len(second['capture_diagnostics']) == 72
        for a, b in zip(first['capture_diagnostics'], second['capture_diagnostics']):
            keys = ('control', 'blink_environment', 'source_api', 'owner_dwm_flush', 'forced_redraw_each_read')
            assert all(a[key] == b[key] for key in keys)
            summary['cases'].append({**{key: a[key] for key in keys},
                'a_readback': a['environment_readback'], 'b_readback': b['environment_readback'],
                'a_full_rgb_states': a['full_rgb_states'], 'b_full_rgb_states': b['full_rgb_states'],
                'whole_rgb_state_sets_equal': a['full_rgb_states'] == b['full_rgb_states']})
        save(args.out.resolve()/'matrix-summary.json', summary)
        return
    if args.diagnose_existing:
        out = args.out.resolve()
        original = out/'original/product/P43OriginalFrame.exe'
        executable = out/'NativeUiDesktopRunner.exe'
        assert original.is_file() and executable.is_file()
        evidence = out/'capture-diagnostics-desktop.jsonl'
        run([executable, evidence, '600', '--', sys.executable, Path(__file__).resolve(),
             '--observe-diagnostics', original, '--resources', resources, '--arch', args.arch,
             '--out', out/'capture-diagnostics'], out/'capture-diagnostics.log', 630)
        fields = {}
        for line in evidence.read_text(encoding='utf-8').splitlines(): fields.update(json.loads(line))
        assert fields['input_active'] == fields['created'] and fields['input_restored'] == fields['input_before']
        assert all(fields[key] == '0' for key in ('cleanup_error', 'observer_exit', 'owned_processes_remaining'))
        assert fields['kill_owned_descendants_on_close'] == '1'
        return
    if args.observe_pair:
        original, native = [path.resolve() for path in args.observe_pair]
        observe(original, [], args.out.resolve()/'original-ui', args.arch)
        observe(original, [], args.out.resolve()/'original-repeat-ui', args.arch)
        observe(native, [resources], args.out.resolve()/'native-ui', args.arch)
        return
    out = args.out.resolve(); out.mkdir(parents=True, exist_ok=False)
    report = {'status': 'FAIL', 'arch': args.arch, 'resources': identity,
              'sources': {name: info(ROOT/name) for name in SOURCES}, 'original_pin': PIN}
    try:
        native, report['native_build'] = build_native(out/'native', args.arch)
        original, report['original_build'] = build_legacy(out/'original', args.arch)
        report['owned_desktop'] = owned_observe(original, native, resources, out, args.arch)
        report['original_repeat'] = compare(out/'original-ui', out/'original-repeat-ui',
            out/'original-repeat.json', original_repeat=True, require_match=False)
        report['comparison'] = compare(out/'original-ui', out/'native-ui', out/'comparison.json', require_match=False)
        assert report['original_repeat']['status'] == report['comparison']['status'] == 'PASS', 'exact UI comparison failed'
        assert info(resources) == identity
        report['status'] = 'PASS'
    except Exception as error:
        report['error'] = repr(error); raise
    finally: save(out/'report.json', report)


if __name__ == '__main__': main()
