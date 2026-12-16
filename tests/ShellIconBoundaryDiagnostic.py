#!/usr/bin/env python3
"""One fixed diagnostic-only x64 ABBA; never a release or pixel-gate waiver."""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import itertools
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import time
import traceback

import P7OrdinaryProductUi as ordinary
import P7ShellEnvironment as shell

ui = ordinary.ui
ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'tests/shell_icon_boundary/plan.json'
HEADER = ROOT / 'tests/ShellIconBoundaryObserver.h'
SCOPE = 'DIAGNOSTIC_ONLY_SHELL_ICON_BOUNDARY'
SCHEMA = 'jpeg-snoop-shell-icon-boundary-v1'
MESSAGE = 0x86d3
ORDER = (('A1', 'A'), ('B1', 'B'), ('B2', 'B'), ('A2', 'A'))
STATE_NAMES = ('frame-before', 'open-1-initial', 'open-2-initial', 'open-2-after-diagnostic', 'frame-after')
NEW_FILES = (
    '.github/workflows/shell-icon-boundary-diagnostic.yml',
    'docs/SHELL_ICON_BOUNDARY_DIAGNOSTIC.md',
    'tests/ShellIconBoundaryDiagnostic.py',
    'tests/ShellIconBoundaryObserver.h',
    'tests/ShellIconBoundaryPreflight.py',
    'tests/shell_icon_boundary/plan.json',
)
PHASE_SECONDS = 180
GETPIXEL_OFFSET_RECT = (2, 8, 18, 24)
GETPIXEL_OFFSET_BACKGROUND = ((20, 8), (20, 16), (20, 24), (2, 26))
GETPIXEL_BASIS = 'actual_unique_visible_enabled_ToolbarWindow32_id1001_parent_Breadcrumb_Parent_metadata_rectangle_no_pixel_selection'
METADATA_READINESS = {'seconds':5,'poll_seconds':0.1,'consecutive_complete':3,'children':128,'maximum_probes':50}


class EnvironmentInconclusive(RuntimeError):
    """A predeclared unavailable initial fixture; never navigation or a retry."""


def load(path):
    return json.loads(Path(path).read_bytes())


def info(path):
    return ui.info(path)


def save(path, value):
    ui.save(path, value)


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args])


def tracked():
    return {name: info(ROOT / name) for name in git('ls-files', '-z').decode().split('\0') if name}


def check_plan(p):
    assert p['scope'] == SCOPE and p['release_ready'] is False and p['never_release_product'] is True
    assert p['arch'] == 'x64' and p['phase_seconds'] == 180
    assert p['order'] == [list(row) for row in ORDER]
    assert p['launches'] == 4 and p['open_cancel_per_launch'] == 2
    assert p['primary_and_post_surfaces'] == 60 and p['source_rpc_per_launch'] == 1
    assert p['states'] == list(STATE_NAMES) and p['samples_per_state'] == 3
    assert p['request_message'] == MESSAGE and p['source_rpc_timeout_ms'] == 2000
    assert p['source_observer_limit_ms'] == 1800
    assert p['source_limits'] == {'children':128,'buttons':64,'images':4096,'icon_edge':64,'file_bytes':65536}
    assert p['desktop'] == {'origin':[0,0],'extent':[1024,768],'dpi':96}
    assert p['getpixel_toolbar_offset_rect'] == list(GETPIXEL_OFFSET_RECT)
    assert p['getpixel_toolbar_offset_background'] == [list(point) for point in GETPIXEL_OFFSET_BACKGROUND]
    assert p['getpixel_basis'] == GETPIXEL_BASIS and p['metadata_readiness'] == METADATA_READINESS
    assert p['button_geometry_policy'] == 'retain_all_button_metadata_skip_TB_GETITEMRECT_only_for_TBSTATE_HIDDEN_visible_failure_remains_unavailable'
    assert p['original_pin'] == ui.PIN and p['version'] == '1.8.6.9'
    assert p['registry_baseline'] == 'literal_host_entry_ComDlg32_no_navigation_or_warmup'
    assert p['observer_representation'] == 'API_DERIVED_NOT_CACHE_SOURCE_TRUTH'
    assert p['fpu_policy'] == 'passive_metadata_only_no_change_filter_or_cause'
    assert p['missing_variation'] == 'INCONCLUSIVE_NO_VARIATION_NO_RETRY'
    assert p['new_files'] == list(NEW_FILES)
    assert p['artifact_limits'] == {'files':512,'bytes':512*1024*1024,'file_bytes':64*1024*1024}
    return p


def freeze(require_tracked=True):
    p = check_plan(load(PLAN))
    actual = tracked()
    assert {name: actual[name] for name in p['baseline_files']} == p['baseline_files']
    assert set(actual) <= set(p['baseline_files']) | set(NEW_FILES)
    if require_tracked:
        assert set(actual) == set(p['baseline_files']) | set(NEW_FILES)
    assert all((ROOT / name).is_file() for name in NEW_FILES)
    return p


def binding(require_windows=False):
    if require_windows:
        assert os.name == 'nt' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    assert os.environ.get('GITHUB_REPOSITORY') == 'matedwq/JPEGSnoop'
    assert os.environ.get('GITHUB_RUN_ATTEMPT') == '1'
    assert os.environ.get('GITHUB_REF_NAME') == 'P7_Shell_Icon_Boundary_Diagnostic'
    commit = git('rev-parse', 'HEAD').decode().strip()
    assert os.environ['GITHUB_SHA'] == commit
    return {'repository':'matedwq/JPEGSnoop','controller_commit':commit,
            'controller_tree':git('rev-parse','HEAD^{tree}').decode().strip(),
            'run_id':int(os.environ['GITHUB_RUN_ID']),'run_attempt':1,'arch':'x64'}


def message_inventory(manifest, read_bytes):
    result = []
    for name in sorted(manifest):
        if (not name.startswith(('source/', 'tests/')) or not name.endswith(('.h', '.cpp'))
                or name == 'tests/ShellIconBoundaryObserver.h'):
            continue
        raw = read_bytes(name)
        # The frozen legacy tree contains ANSI comments. Message identifiers
        # are ASCII; this one-to-one decoding never rewrites the source bytes.
        assert b'\0' not in raw,('unsupported source encoding in message inventory',name)
        text = raw.decode('latin-1')
        assert not re.search(r'\b(?:0x86d3|34515)\b', text, re.I), ('literal diagnostic RPC already used', name)
        for match in re.finditer(r'\bWM_(APP|USER)\s*\+\s*(0[xX][0-9a-fA-F]+|\d+)', text):
            value = (0x8000 if match[1] == 'APP' else 0x400) + int(match[2], 0)
            assert value != MESSAGE
            result.append({'file':name,'expression':match[0],'message':value})
    # Registered messages are in 0xC000..0xFFFF, outside this fixed WM_APP code.
    return result


def additions(legacy):
    relative = 'source/JPEGsnoop.cpp' if legacy else 'source/native_ui/Application.cpp'
    include = '#include "' + ('../tests/' if legacy else '../../tests/') + 'ShellIconBoundaryObserver.h"'
    anchor = '\tif (DEBUG_EN) m_pAppConfig->DebugLogAdd(_T("CJPEGsnoopApp::InitInstance() End"));' if legacy else \
        '        frame.SetRecentFiles(recent); frame.Show(show);'
    call = '\tshell_icon_boundary::Attach(m_pMainWnd->GetSafeHwnd());' if legacy else \
        '        shell_icon_boundary::Attach(frame.Window());'
    scope = 'BOOL CJPEGsnoopApp::InitInstance()' if legacy else 'namespace jpegsnoop::ui {'
    return relative, include, anchor, call, scope


def add_observer(folder, legacy):
    name, include, anchor, call, scope = additions(legacy)
    path = folder / name
    before = path.read_bytes()
    nl = b'\r\n' if b'\r\n' in before else b'\n'
    inc = include.encode() + nl
    insertion = nl + call.encode()
    assert before.count(scope.encode()) == before.count(anchor.encode()) == 1
    after = before.replace(scope.encode(), inc + scope.encode(), 1).replace(anchor.encode(), anchor.encode()+insertion, 1)
    assert after.replace(inc,b'',1).replace(insertion,b'',1) == before
    path.write_bytes(after)
    target = folder / 'tests/ShellIconBoundaryObserver.h'
    if target.exists():
        assert target.read_bytes() == HEADER.read_bytes()
    else:
        target.write_bytes(HEADER.read_bytes())
    return {'file':name,'before':ui.digest(before),'after':ui.digest(after),
            'include':inc.decode(),'insertion':insertion.decode(),
            'observer_header':info(target),'same_ui_thread_attach_only':True}


def original_bytes():
    result = {}
    archive = git('archive', ui.PIN)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for item in tar.getmembers():
            if item.isfile():
                result[item.name] = tar.extractfile(item).read()
    return result


def expected_version(raw, name):
    if name == 'source/snoop.h':
        old, new = b'#define VERSION_STR _T("1.8.6.8")', b'#define VERSION_STR _T("1.8.6.9")'
        assert raw.count(old) == 1
        return raw.replace(old,new)
    if name == 'source/JPEGsnoop.rc':
        assert raw.count(b'1,8,6,8') == 2 and raw.count(b'1.8.6.8') == 6
        return raw.replace(b'1,8,6,8',b'1,8,6,9').replace(b'1.8.6.8',b'1.8.6.9')
    return raw


def build(out):
    plan = freeze()
    receipt = {'scope':SCOPE,'release_ready':False,'never_release_product':True,
               'binding':binding(True),'plan':info(PLAN),'controller_before':tracked(),'roles':{}}
    save(out/'build.json',receipt)
    for role, revision in [('A',ui.PIN),('B',receipt['binding']['controller_commit'])]:
        folder=out/'build'/role
        snapshot=folder/'source'
        manifest=ui.snapshot_sources(revision,snapshot)
        save(folder/'source-manifest.json',manifest)
        messages=message_inventory(manifest,lambda name:(snapshot/name).read_bytes())
        versions=ordinary.patch_version(snapshot,'1.8.6.9') if role=='A' else {}
        observation=add_observer(snapshot,role=='A')
        save(folder/'observer-additions.json',observation)
        save(folder/'version-only-patch.json',versions)
        ui.run(['pwsh','-NoProfile','-File',snapshot/'Restore_WebP.ps1','-Platform','x64'],folder/'restore.log',1200,snapshot)
        if role=='A':
            configure_command=[]
            product=folder/'product';product.mkdir()
            command=['msbuild',snapshot/'JPEGsnoop.vcxproj','/m:2','/p:Configuration=Release','/p:Platform=x64',
                     '/p:OutDir='+str(product)+os.sep,'/p:IntDir='+str(folder/'objects')+os.sep,
                     '/p:TargetName=JPEGsnoop','/v:normal']
            ui.run(command,folder/'build.log',1200,snapshot)
            executable=product/'JPEGsnoop.exe'
        else:
            configure_command=['cmake','-G','Ninja','-S',snapshot/'source/native_ui','-B',folder/'cmake',
                    '-DCMAKE_BUILD_TYPE=Release','-DJPEGSNOOP_PGO_MODE=OFF']
            ui.run(configure_command,folder/'configure.log',180,snapshot)
            command=['cmake','--build',folder/'cmake','--target','JPEGsnoopNativeGUI','--parallel','3','--verbose']
            ui.run(command,folder/'build.log',1200,snapshot)
            executable=folder/'cmake/product/JPEGsnoop.exe'
        ordinary.verify_version(executable,'1.8.6.9')
        observed={}
        for name, expected in manifest.items():
            raw=(snapshot/name).read_bytes()
            observed[name]=ui.digest(raw)
            if name==observation['file']:
                assert ui.digest(raw)==observation['after']
                raw=raw.replace(observation['include'].encode(),b'',1).replace(observation['insertion'].encode(),b'',1)
                assert ui.digest(raw)==observation['before']
            assert ui.digest(raw)==(versions[name]['after'] if name in versions else expected)
        header_name='tests/ShellIconBoundaryObserver.h'
        observed[header_name]=info(snapshot/header_name)
        save(folder/'observed-source-manifest.json',observed)
        with tarfile.open(folder/'observed-source.tar','w') as archive:
            for name in sorted(observed):archive.add(snapshot/name,arcname=name,recursive=False)
        # Keep a simple, sealed path for all four normal product launches.
        kept=folder/'JPEGsnoop.exe';shutil.copyfile(executable,kept)
        receipt['roles'][role]={'revision':revision,'exe':info(kept),'exe_path':kept.relative_to(out).as_posix(),
            'source_manifest':info(folder/'source-manifest.json'),'source_archive':info(folder/'observed-source.tar'),
            'observed_source_manifest':info(folder/'observed-source-manifest.json'),
            'observer':observation,'versions':versions,'message_inventory':messages,
            'configure_command':[str(x) for x in configure_command],
            'build_command':[str(x) for x in command],'build_log':info(folder/'build.log'),
            'observer_additions':True,'ordinary_release_executable':False,'never_release_product':True}
        save(out/'build.json',receipt)
    runner=out/'build/NativeUiDesktopRunner.exe'
    ui.run(['cl','/nologo','/std:c++latest','/EHsc','/MT','/W4','/WX','/utf-8','/permissive-',
            ROOT/'tests/NativeUiDesktopRunner.cpp','user32.lib','/Fo'+str(out/'build/runner.obj'),
            '/Fe'+str(runner),'/link','/SUBSYSTEM:CONSOLE'],out/'build/runner-build.log',180)
    receipt['runner']=info(runner)
    receipt['runner_build_log']=info(out/'build/runner-build.log')
    assert tracked()==receipt['controller_before']
    receipt['status']='BUILT_DIAGNOSTIC_OBSERVER_PRODUCTS'
    save(out/'build.json',receipt)
    return receipt


def getpixel_points(toolbar_rect):
    assert len(toolbar_rect)==4 and all(type(value) is int for value in toolbar_rect)
    x,y,right,bottom=toolbar_rect
    assert 0<=x<right<=1024 and 0<=y<bottom<=768
    left,top,last,lower=GETPIXEL_OFFSET_RECT
    points=[(x+dx,y+dy) for dy in range(top,lower) for dx in range(left,last)]
    points += [(x+dx,y+dy) for dx,dy in GETPIXEL_OFFSET_BACKGROUND]
    assert len(points)==len(set(points))==260
    assert all(x<=px<right and y<=py<bottom for px,py in points),'GetPixel offsets outside actual toolbar'
    return points


def metadata_identity_status(row,pid):
    """A known foreign HWND is never reclassified as a transient disappearance."""
    assert set(row)=={'hwnd','is_window_before','thread','pid','pid_error','is_window_after'}
    assert all(type(row[name]) is int and row[name]>=0 for name in ('hwnd','thread','pid','pid_error'))
    assert type(row['is_window_before']) is type(row['is_window_after']) is bool
    if row['thread']:
        assert row['pid']==pid,('foreign metadata window',row)
    if not row['hwnd'] or not row['is_window_before'] or not row['is_window_after']:
        return 'DISAPPEARED'
    assert row['thread'] and row['pid']==pid,('live metadata identity unavailable',row)
    return 'LIVE_OWNED'


def classify_metadata_probe(probe,pid,frame,window):
    """Replay the retained API readbacks without consulting or choosing pixels."""
    assert probe['frame']['hwnd']==frame and probe['window']['hwnd']==window
    assert type(probe['enumeration_overflow']) is bool and not probe['enumeration_overflow'],'metadata child cap'
    children=probe['children'];assert len(children)<=METADATA_READINESS['children']
    assert [row['hwnd'] for row in children]==probe['enumerated_hwnds']
    assert len(set(probe['enumerated_hwnds']))==len(children)
    rows=[probe['frame'],probe['window'],*children]
    reasons=[]
    for row in rows:
        assert set(row)=={'hwnd','before','after','metadata','reads','read_error'}
        assert row['before']['hwnd']==row['after']['hwnd']==row['hwnd']
        before=metadata_identity_status(row['before'],pid)
        after=metadata_identity_status(row['after'],pid)
        if before!='LIVE_OWNED' or after!='LIVE_OWNED' or row['before']['thread']!=row['after']['thread']:
            reasons.append({'hwnd':row['hwnd'],'reason':'window_disappeared_or_identity_changed',
                'read_error':row['read_error']})
            continue
        assert row['read_error'] is None,('live metadata API failed',row)
        facts=row['metadata'];reads=row['reads']
        assert set(facts)=={'hwnd','pid','thread','class','id','text','visible','enabled','parent','rect'}
        assert facts['hwnd']==row['hwnd'] and facts['pid']==pid and facts['thread']==row['before']['thread']
        assert set(reads)=={'class','text_length','text','rect'}
        assert 0<reads['class']['result']<1024 and reads['rect']['result'] is True
        assert reads['text_length']['okay'] is True and reads['text']['okay'] is True
        length=reads['text_length']['result'];count=reads['text']['result']
        assert type(length) is int and 0<=length<=4*1024*1024
        assert type(count) is int and 0<=count<=length+1
        assert len(facts['text'].encode('utf-16-le'))//2==count
        assert isinstance(facts['class'],str) and facts['class'] and type(facts['id']) is int
        assert type(facts['parent']) is int and facts['parent']>=0
        assert type(facts['visible']) is type(facts['enabled']) is bool
        assert len(facts['rect'])==4 and all(type(value) is int for value in facts['rect'])
    # Inspect every retained relationship even when another child disappeared.
    for row in probe['relations']:
        assert row['hwnd']==row['identity']['hwnd']
        metadata_identity_status(row['identity'],pid)
    owner=probe['owner_hwnd'];assert type(owner) is int and owner>=0
    if owner!=frame and owner:
        assert owner in {row['hwnd'] for row in probe['relations']}
        identity=next(row['identity'] for row in probe['relations'] if row['hwnd']==owner)
        assert metadata_identity_status(identity,pid)!='LIVE_OWNED',('ordinary Open owner differs',owner,frame)
    if reasons:return {'status':'PARTIAL_METADATA','reasons':reasons,'snapshot':None}
    assert owner==frame,('ordinary Open owner differs',owner,frame)
    frame_facts=probe['frame']['metadata'];window_facts=probe['window']['metadata']
    assert window_facts['class']=='#32770' and window_facts['text']=='Open Image / Video file'
    facts=[row['metadata'] for row in children]
    by_handle={window:window_facts,**{row['hwnd']:row for row in facts}}
    for row in facts:
        if row['parent'] not in by_handle:
            if row['parent']:
                assert row['parent'] in {relation['hwnd'] for relation in probe['relations']}
            reasons.append({'hwnd':row['hwnd'],'reason':'parent_not_in_complete_enumeration'})
    if not frame_facts['visible'] or frame_facts['enabled'] or not window_facts['visible'] or not window_facts['enabled']:
        reasons.append({'hwnd':window,'reason':'modal_visibility_or_enablement_not_ready'})
    toolbar=[index for index,row in enumerate(facts) if row['class']=='ToolbarWindow32' and row['id']==1001
        and row['visible'] and row['enabled'] and by_handle.get(row['parent'],{}).get('class')=='Breadcrumb Parent']
    if len(toolbar)!=1:reasons.append({'hwnd':window,'reason':'unique_breadcrumb_toolbar_not_ready','matches':len(toolbar)})
    if reasons:return {'status':'PARTIAL_METADATA','reasons':reasons,'snapshot':None}
    return {'status':'COMPLETE_METADATA','reasons':[],
        'snapshot':{'frame':frame_facts,'window':window_facts,'children':facts,'owner_hwnd':owner,'toolbar_index':toolbar[0]}}


def verify_metadata_readiness(record,process,frame,window,phase_deadline):
    assert record['schema']=='shell-icon-metadata-readiness-v1' and record['policy']==METADATA_READINESS
    assert record['process']==process and record['frame_hwnd']==frame and record['dialog_hwnd']==window
    assert record['phase_deadline_monotonic']==phase_deadline
    assert record['deadline_monotonic']==min(record['started_monotonic']+5,phase_deadline)
    assert record['status']=='READY_METADATA'
    assert 3<=len(record['probes'])<=50
    previous=None;stable=0;finished=record['started_monotonic']
    for index,probe in enumerate(record['probes']):
        assert probe['ordinal']==index and probe['poll_seconds_before']==(0 if index==0 else .1)
        assert finished<=probe['started_monotonic']<=probe['finished_monotonic']<=record['deadline_monotonic']
        outcome=classify_metadata_probe(probe,process['pid'],frame,window)
        assert probe['outcome']==outcome
        snapshot=outcome['snapshot']
        stable=stable+1 if snapshot is not None and snapshot==previous else int(snapshot is not None)
        previous=snapshot
        assert probe['consecutive_complete']==stable
        if index<len(record['probes'])-1:assert stable<3,'continued metadata probes after readiness'
        finished=probe['finished_monotonic']
    assert stable==3 and record['accepted_snapshot']==previous
    assert finished<=record['finished_monotonic']<=record['deadline_monotonic']
    return previous


def toolbar_basis(snapshot,state):
    rows=snapshot['children'];toolbar=rows[snapshot['toolbar_index']]
    parents={snapshot['window']['hwnd']:-1,**{row['hwnd']:index for index,row in enumerate(rows)}}
    parent_index=parents[toolbar['parent']];assert parent_index>=0
    parent=rows[parent_index]
    candidates=[(index,row) for index,row in enumerate(state['children']) if row['class']=='ToolbarWindow32'
        and row['id']==1001 and row['visible'] and row['enabled'] and 0<=row['parent_index']<len(state['children'])
        and state['children'][row['parent_index']]['class']=='Breadcrumb Parent']
    assert len(candidates)==1,'GetPixel requires the actual unique breadcrumb toolbar'
    index,captured=candidates[0]
    assert index==snapshot['toolbar_index'] and captured['parent_index']==parent_index
    for name in ('class','id','text','rect','visible','enabled'):
        assert captured[name]==toolbar[name],('metadata toolbar differs from full captured state',name)
    assert parent['class']=='Breadcrumb Parent'
    assert state['window']['rect']==snapshot['window']['rect']
    assert state['window']['class']==snapshot['window']['class'] and state['window']['text']==snapshot['window']['text']
    getpixel_points(toolbar['rect'])
    return {'method':GETPIXEL_BASIS,'dialog_hwnd':snapshot['window']['hwnd'],
        'toolbar_hwnd':toolbar['hwnd'],'toolbar_parent_hwnd':parent['hwnd'],
        'pid':toolbar['pid'],'thread':toolbar['thread'],'toolbar_class':toolbar['class'],'toolbar_id':toolbar['id'],
        'toolbar_parent_class':parent['class'],'toolbar_rect':toolbar['rect'],'toolbar_text':toolbar['text'],
        'toolbar_index':index,'toolbar_parent_index':parent_index,
        'offset_rect':list(GETPIXEL_OFFSET_RECT),'offset_background':[list(point) for point in GETPIXEL_OFFSET_BACKGROUND]}


def verify_pixel_points(readback,basis):
    assert readback['method']=='GetPixel_same_screen_DC' and readback['basis']==basis
    assert [row['point'] for row in readback['points']]==[list(point) for point in getpixel_points(basis['toolbar_rect'])]
    for row in readback['points']:
        value=row['colorref'];assert type(value) is int and 0<=value<2**32
        assert row['rgb']==(None if value==0xffffffff else [value&255,(value>>8)&255,(value>>16)&255])
    assert readback['available']==all(row['rgb'] is not None for row in readback['points'])


class DiagnosticProbe(ordinary.ExternalProbe):
    def __init__(self,*args,deadline,**kwargs):
        self.phase_deadline=deadline
        super().__init__(*args,**kwargs)
        self.get_pixel=self.g.api(self.gdi,'GetPixel',self.W.DWORD,self.W.HDC,self.C.c_int,self.C.c_int)

    def alive(self):
        assert time.monotonic()<self.phase_deadline,'fixed diagnostic phase deadline'
        super().alive()

    def own(self,window):
        self.alive()
        return super().own(window)

    def metadata_identity(self,window):
        C,g=self.C,self.g;pid=self.W.DWORD()
        present=bool(g.iswindow(window));C.set_last_error(0)
        thread=int(g.pidof(window,C.byref(pid)));error=C.get_last_error()
        return {'hwnd':int(window or 0),'is_window_before':present,'thread':thread,'pid':int(pid.value),
            'pid_error':error,'is_window_after':bool(g.iswindow(window))}

    def metadata_node(self,node,deadline):
        C,g=self.C,self.g;window=node['hwnd']
        node['before']=self.metadata_identity(window)
        try:
            before=node['before']
            if not (before['is_window_before'] and before['is_window_after'] and before['thread']
                    and before['pid']==self.process.pid):return
            self.alive()
            assert time.monotonic()<deadline,'metadata readiness deadline'
            reads=node['reads'];facts={'hwnd':window,'pid':before['pid'],'thread':before['thread']}
            node['metadata']=facts
            buffer=C.create_unicode_buffer(1024);C.set_last_error(0)
            count=int(g.klass(window,buffer,len(buffer)))
            reads['class']={'result':count,'last_error':C.get_last_error()}
            if not 0<count<len(buffer):node['read_error']='class_failed_or_truncated';return
            facts.update({'class':buffer.value,'id':int(g.controlid(window)),
                'visible':bool(g.visible(window)),'enabled':bool(g.enabled(window)),
                'parent':int(self.parent(window) or 0)})

            def text_message(name,message,first=0,second=0):
                remaining=deadline-time.monotonic()
                assert remaining>0,'metadata readiness deadline'
                timeout=max(1,int(remaining*1000));result=g.P();C.set_last_error(0)
                okay=bool(g.send(window,message,first,second,2,timeout,C.byref(result)))
                reads[name]={'okay':okay,'result':int(result.value),'last_error':C.get_last_error(),
                    'timeout_ms':timeout}
                return okay,int(result.value)

            okay,length=text_message('text_length',0xe)
            if not okay:node['read_error']='text_length_failed';return
            if not 0<=length<=4*1024*1024:node['read_error']='existing_text_length_bound';return
            text=C.create_unicode_buffer(length+2)
            okay,count=text_message('text',0xd,len(text),C.addressof(text))
            if not okay:node['read_error']='text_failed';return
            if not 0<=count<=length+1:node['read_error']='text_result_bound';return
            facts['text']=text.value
            rect=self.W.RECT();C.set_last_error(0)
            result=bool(g.rect(window,C.byref(rect)))
            reads['rect']={'result':result,'last_error':C.get_last_error()}
            if not result:node['read_error']='rect_failed';return
            facts['rect']=[rect.left,rect.top,rect.right,rect.bottom]
        finally:
            node['after']=self.metadata_identity(window)

    def metadata_probe(self,probe,frame,window,deadline):
        def node(handle):
            return {'hwnd':int(handle),'before':None,'after':None,'metadata':None,'reads':{},'read_error':None}
        probe.update(frame=node(frame),window=node(window),children=[],enumerated_hwnds=[],
            enumeration_overflow=False,enumeration_result=None,owner_hwnd=0,relations=[])
        self.metadata_node(probe['frame'],deadline)
        self.metadata_node(probe['window'],deadline)
        probe['owner_hwnd']=int(self.get_window(window,4) or 0)
        if probe['window']['before']['pid']==self.process.pid and probe['window']['before']['thread']:
            @self.g.CB
            def collect(handle,_):
                if len(probe['enumerated_hwnds'])>=METADATA_READINESS['children']:
                    probe['enumeration_overflow']=True
                    probe['first_overflow_hwnd']=int(handle)
                    return False
                probe['enumerated_hwnds'].append(int(handle));return True
            probe['enumeration_result']=int(self.g.enumchild(window,collect,0))
            for handle in probe['enumerated_hwnds']:
                child=node(handle);probe['children'].append(child)
                self.metadata_node(child,deadline)
        known={window,*probe['enumerated_hwnds']}
        relations={child['metadata']['parent'] for child in probe['children']
                   if child['metadata'] and child['metadata'].get('parent') not in known}
        if probe['owner_hwnd']!=frame:relations.add(probe['owner_hwnd'])
        for handle in sorted(relations-{None,0}):
            probe['relations'].append({'hwnd':handle,'identity':self.metadata_identity(handle)})

    def ready_open_metadata(self,frame,window,index,action):
        started=time.monotonic();deadline=min(started+METADATA_READINESS['seconds'],self.phase_deadline)
        path=self.folder/f'metadata-readiness-open-{index}.json'
        record={'schema':'shell-icon-metadata-readiness-v1','policy':dict(METADATA_READINESS),
            'status':'FAIL_METADATA_READINESS','process':self.report['process'],'frame_hwnd':frame,'dialog_hwnd':window,
            'sequence_before_capture':self.sequence,'started_monotonic':started,'deadline_monotonic':deadline,
            'phase_deadline_monotonic':self.phase_deadline,'probes':[],'accepted_snapshot':None}
        previous=None;stable=0
        try:
            for ordinal in range(METADATA_READINESS['maximum_probes']):
                if time.monotonic()>=deadline:break
                if ordinal:
                    if time.monotonic()+METADATA_READINESS['poll_seconds']>=deadline:break
                    time.sleep(METADATA_READINESS['poll_seconds'])
                probe={'ordinal':ordinal,'poll_seconds_before':0 if ordinal==0 else .1,
                    'started_monotonic':time.monotonic()}
                record['probes'].append(probe)
                try:
                    self.metadata_probe(probe,frame,window,deadline)
                    outcome=classify_metadata_probe(probe,self.process.pid,frame,window)
                    probe['outcome']=outcome;snapshot=outcome['snapshot']
                    stable=stable+1 if snapshot is not None and snapshot==previous else int(snapshot is not None)
                    previous=snapshot;probe['consecutive_complete']=stable
                except Exception:
                    probe['error']=traceback.format_exc()
                    raise
                finally:
                    probe['finished_monotonic']=time.monotonic()
                    save(path,record)
                if stable==3:
                    record.update(status='READY_METADATA',accepted_snapshot=snapshot)
                    break
            assert record['status']=='READY_METADATA','bounded ordinary Open metadata did not stabilize'
        except Exception:
            record['error']=traceback.format_exc()
            raise
        finally:
            record['finished_monotonic']=time.monotonic()
            save(path,record)
            action['metadata_readiness_file']=path.name
            action['metadata_readiness']=info(path)
            save(self.folder/'report.json',self.report)
        return verify_metadata_readiness(record,self.report['process'],frame,window,self.phase_deadline)

    def capture_backend_ready(self,window):
        self.own(window)
        thread=self.desktop_name(self.thread_desktop(self.thread_id()))
        active=self.input_desktop(0,False,1);assert active
        try:assert self.desktop_name(active)==thread
        finally:assert self.close_desktop(active)
        assert thread.startswith('JPEGsnoopNativeUi_')
        assert self.surface()=={'method':'BitBlt whole active owned desktop','origin':[0,0],'extent':[1024,768]}
        metadata={'backend':SCOPE,'desktop':thread,'surface':self.surface(),
            'observer_additions':True,'no_product_observer':False,'no_PrintWindow':True,
            'raw_flags':ordinary.FLAGS,'static_postpaint_settle_seconds':.35,
            'source_rpc_not_used_for_capture':True}
        if 'external_capture' in self.report:assert self.report['external_capture']==metadata
        self.report['external_capture']=metadata

    def read_raw_capture(self,window):
        from PIL import Image
        started=time.monotonic()
        self.capture_backend_ready(window)
        assert self.prepared_capture==(self.sequence,window),'only fixed static diagnostic captures'
        before=self.scene(window);C,g=self.C,self.g
        screen=self.get_dc(None);assert screen
        dc=bitmap=previous=None
        try:
            dc=g.compatible(screen);assert dc
            bits=C.c_void_p()
            description=g.BI(C.sizeof(g.BI),1024,-768,1,32,0,0,0,0,0,0)
            bitmap=g.dib(dc,C.byref(description),0,C.byref(bits),None,0);assert bitmap and bits.value
            previous=g.select(dc,bitmap);assert previous and previous!=C.c_void_p(-1).value
            assert self.bitblt(dc,0,0,1024,768,screen,0,0,0x40cc0020) and g.flush()
            bgra=C.string_at(bits,1024*768*4)
            rgb=Image.frombytes('RGB',(1024,768),bgra,'raw','BGRX').tobytes()
        finally:
            if previous and previous!=C.c_void_p(-1).value:g.select(dc,previous)
            if bitmap:assert g.delete(bitmap)
            if dc:assert g.deletedc(dc)
            assert self.release_dc(None,screen)
        after=self.scene(window)
        raw=ordinary.MAGIC+struct.pack('<III',1024,768,ordinary.FLAGS)+rgb
        path=self.folder/'records'/f'p7-desktop-{self.sequence:06d}.bin'
        bgra_path=self.folder/'bgrx'/f'desktop-{self.sequence:06d}.bgrx'
        path.write_bytes(raw);bgra_path.write_bytes(bgra)
        self.report.setdefault('desktop_capture_scenes',{})[str(self.sequence)]={'before':before,'after':after}
        self.report.setdefault('desktop_capture_times',{})[str(self.sequence)]={
            'started_monotonic':started,'finished_monotonic':time.monotonic()}
        self.report.setdefault('desktop_bgrx',{})[str(self.sequence)]={'file':bgra_path.relative_to(self.folder).as_posix(),
            'raw':ui.digest(bgra),'format':'BGRX32_BI_RGB_TOP_DOWN','rgba_not_assumed':True}
        assert before['caret_interval']==after['caret_interval']==0xffffffff
        return path,raw

    def pixel_readback(self,window,basis):
        started=time.monotonic()
        assert basis['dialog_hwnd']==window and basis['pid']==self.process.pid
        toolbar=self.own(basis['toolbar_hwnd'])
        assert self.parent(toolbar)==basis['toolbar_parent_hwnd']
        assert self.g.txt(self.g.klass,toolbar)==basis['toolbar_class']=='ToolbarWindow32'
        assert self.g.txt(self.g.klass,self.parent(toolbar))==basis['toolbar_parent_class']=='Breadcrumb Parent'
        assert self.g.controlid(toolbar)==basis['toolbar_id']==1001 and self.g.visible(toolbar) and self.g.enabled(toolbar)
        assert self.g.coords(self.g.rect,toolbar)==basis['toolbar_rect']
        before=self.scene(window)
        screen=self.get_dc(None);assert screen
        values=[]
        try:
            for x,y in getpixel_points(basis['toolbar_rect']):
                value=int(self.get_pixel(screen,x,y))
                values.append({'point':[x,y],'colorref':value,
                    'rgb':None if value==0xffffffff else [value&255,(value>>8)&255,(value>>16)&255]})
        finally:assert self.release_dc(None,screen)
        after=self.scene(window)
        record={'method':'GetPixel_same_screen_DC','basis':basis,'points':values,'before':before,'after':after,
                'available':all(v['rgb'] is not None for v in values),
                'started_monotonic':started,'finished_monotonic':time.monotonic()}
        save(self.folder/'getpixel-before-source.json',record)
        return record


def seed_profile(work):
    import winreg
    import P122RuntimeBaseline as g
    assert ui.registry_snapshot() is None, 'refuse to replace an unknown JPEGsnoop profile'
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,g.REG+r'\General') as key:
        for name,value in [('EulaAccepted',1),('UpdateAuto',0),('DbSubmitNet',0)]:
            winreg.SetValueEx(key,name,0,winreg.REG_DWORD,value)
        winreg.SetValueEx(key,'UserDbPath',0,winreg.REG_SZ,str(work/'database')+os.sep)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,g.REG+r'\Coach') as key:
        for name in ('DecodeIdct','ReprocessAuto'):winreg.SetValueEx(key,name,0,winreg.REG_DWORD,0)
    return ui.registry_snapshot()


def data_state(work):
    return {'inputs':{p.name:{**info(p),'mtime_ns':p.stat().st_mtime_ns}
                      for p in sorted((work/'inputs').iterdir())},
            'database':info(work/'database/JPEGsnoop_db.dat'),
            'outputs':{p.name:info(p) for p in sorted((work/'outputs').iterdir())}}


def restore_common(registry,target,folder):
    before=registry.packet();shell.validate_packet(before)
    save(folder/'before.json',before)
    registry.restore(target['trees'][shell.COMMON],folder/'restore.json',before['trees'][shell.COMMON])
    after=registry.packet();shell.validate_packet(after)
    save(folder/'after.json',after)
    assert after['trees'][shell.COMMON]==target['trees'][shell.COMMON]
    assert all(after['trees'][name]==before['trees'][name] for name in shell.VIEWS)
    return {'before':info(folder/'before.json'),'restore':info(folder/'restore.json'),'after':info(folder/'after.json')}


def prior_jpegsnoop_history(packet):
    """A known prior JPEGsnoop dialog record is an unavailable fresh fixture."""
    found=[]
    for key in packet['trees'][shell.COMMON]['keys']:
        if not key['path'].casefold().startswith('lastvisited'):
            continue
        for item in key['values']:
            if item['type']!=3:continue
            data=bytes.fromhex(item['hex'])
            # LastVisited PIDL entries start with the UTF-16 executable name.
            prefix='JPEGsnoop.exe\0'.encode('utf-16-le')
            if data[:len(prefix)].lower()==prefix.lower():
                found.append({'key':key['path'],'value':item['name'],'raw':ui.digest(data)})
    return found


def role_observation(out,label,role,executable,baseline,deadline,profile):
    import ctypes as C
    import P122RuntimeBaseline as g
    folder=out/'observations'/label
    folder.mkdir(parents=True)
    for name in ('records','bgrx','source'): (folder/name).mkdir()
    work=out/'workspace';registry=shell.Registry()
    report={'schema':SCHEMA,'scope':SCOPE,'status':'FAIL','label':label,'role':role,
        'mode':'shell-icon-boundary-'+label,'observer_additions':True,'never_release_product':True,
        'states':{},'exe':info(executable),'phase_deadline_monotonic':deadline,
        'started_monotonic':time.monotonic(),'process':None,'actions':[],'source_rpc':None}
    process=None
    try:
        report['registry_start']=restore_common(registry,baseline,folder/'registry-start')
        assert ui.registry_snapshot()==profile
        report['profile_before']=ui.registry_snapshot()
        report['data_before']=data_state(work)
        environment=dict(os.environ,JPEGSNOOP_SHELL_ICON_DIAGNOSTIC=str(folder/'source'))
        with (folder/'stdout.bin').open('xb') as stdout,(folder/'stderr.bin').open('xb') as stderr:
            report['launch_attempted']=True
            save(folder/'report.json',report)
            process=subprocess.Popen([str(executable)],cwd=work/'inputs',env=environment,stdout=stdout,stderr=stderr)
            report['process']=registry.process(process)
            report['cwd']=str(work/'inputs')
            save(folder/'report.json',report)
            p=DiagnosticProbe(process,folder,report,96,deadline=deadline)
            frame=g.wait(p.frame,'actual diagnostic application frame',min(20,max(.01,deadline-time.monotonic())))
            g.wait(lambda:(folder/'source/attachment.json').exists(),'compiled-in observer attached',min(5,max(.01,deadline-time.monotonic())))
            attachment=load(folder/'source/attachment.json')
            assert attachment['pid']==process.pid and attachment['creation_filetime']==report['process']['creation_filetime']
            assert attachment['frame_hwnd']==frame and attachment['request_message']==MESSAGE
            report['attachment']=info(folder/'source/attachment.json')
            report['observed_startup']=p.state(frame)
            g.activate(frame,report)
            assert g.move(frame,None,40,40,900,700,0x14)
            p.prepare_environment(frame)
            p.capture(frame,'frame-before')
            for index in (1,2):
                action={'index':index,'command':0xe101,'started_monotonic':time.monotonic()}
                report['actions'].append(action)
                p.command(frame,0xe101)
                window=g.wait(lambda:p.dialog('Open Image / Video file'),'actual ordinary Open',
                              min(10,max(.01,deadline-time.monotonic())))
                # Retain the modal owner/disablement and every readiness probe
                # before the unchanged strict capture. Never navigate.
                action['hwnd']=window
                action['source_rpc_count_before']=0
                metadata=p.ready_open_metadata(frame,window,index,action)
                p.capture(window,f'open-{index}-initial')
                basis=toolbar_basis(metadata,report['states'][f'open-{index}-initial']['state'])
                try:
                    shell.assert_input_folder(report['states'][f'open-{index}-initial']['state'],work/'inputs')
                except AssertionError as error:
                    report['environment_inconclusive']={'reason':'ordinary_initial_folder_differs',
                        'open_index':index,'state':f'open-{index}-initial','expected_inputs':str(work/'inputs')}
                    raise EnvironmentInconclusive('ordinary initial folder differs; no navigation or relaunch') from error
                if index==2:
                    assert p.sequence==9 and list(report['states'])==list(STATE_NAMES[:3])
                    before_state=p.state(window)
                    assert toolbar_basis(metadata,before_state)==basis
                    p.pixel_readback(window,basis)
                    assert p.state(window)==before_state
                    rpc={'message':MESSAGE,'wparam':1,'lparam':0,'frame_hwnd':frame,'dialog_hwnd':window,
                        'sequence_after_full_triples':p.sequence,'started_monotonic':time.monotonic(),
                        'timeout_ms':2000,'returned':False,'result':None}
                    report['source_rpc']=rpc;save(folder/'report.json',report)
                    result=g.P()
                    okay=g.send(frame,MESSAGE,1,0,2,2000,C.byref(result))
                    rpc.update(returned=bool(okay),result=int(result.value),finished_monotonic=time.monotonic(),
                               last_error=C.get_last_error())
                    save(folder/'report.json',report)
                    assert okay and result.value in (1,2),'bounded fixed observer RPC unavailable'
                    source=load(folder/'source/source.json')
                    assert source['pid']==process.pid and source['creation_filetime']==report['process']['creation_filetime']
                    assert source['request_sequence']==1 and source['request_message']==MESSAGE
                    report['source_packet']=info(folder/'source/source.json')
                    p.capture(window,'open-2-after-diagnostic')
                p.press(window,2)
                g.wait(lambda:not g.iswindow(window) and g.enabled(frame),'ordinary Cancel completed',
                       min(10,max(.01,deadline-time.monotonic())))
                action.update(cancel=2,is_window_after=bool(g.iswindow(window)),finished_monotonic=time.monotonic())
                assert action['is_window_after'] is False
                save(folder/'report.json',report)
            p.capture(frame,'frame-after')
            assert report['states']['frame-before']['state']==report['states']['frame-after']['state']
            first=folder/report['states']['frame-before']['samples'][0]['file']
            last=folder/report['states']['frame-after']['samples'][0]['file']
            assert first.read_bytes()==last.read_bytes(),'ordinary Cancel changed full application frame'
            assert g.post(frame,0x10,0,0)
            report['exit_code']=process.wait(timeout=min(15,max(.01,deadline-time.monotonic())))
            assert report['exit_code']==0
        report['data_after']=data_state(work)
        report['profile_after']=ui.registry_snapshot()
        assert report['data_before']==report['data_after']
        assert not (folder/'stdout.bin').read_bytes() and not (folder/'stderr.bin').read_bytes()
        assert info(executable)==report['exe']
        assert len(report['states'])==5 and p.sequence==15
        report['status']='OBSERVED_DIAGNOSTIC_ONLY'
    except EnvironmentInconclusive:
        report['status']='ENVIRONMENT_INCONCLUSIVE'
        report['error']=traceback.format_exc()
        raise
    except Exception:
        report['error']=traceback.format_exc()
        raise
    finally:
        try:
            if process is not None:
                if process.poll() is None:
                    process.kill();process.wait(timeout=10)
                    report['forced_owned_exit']=True
                report['dead']=registry.dead(process)
                assert report['dead']['identity']==report['process']
            else:
                report['unproved_launch']=report.get('launch_attempted',False)
        except Exception:
            report['status']='FAIL'
            report['cleanup_error']=traceback.format_exc()
            raise
        finally:
            report['finished_monotonic']=time.monotonic()
            save(folder/'report.json',report)
    return report


def phase(out):
    import ctypes as C
    from ctypes import wintypes as W
    import P122RuntimeBaseline as g
    freeze();binding(True)
    built=load(out/'build.json')
    baseline=load(out/'environment/host-before.json');shell.validate_packet(baseline)
    profile=load(out/'environment/accepted-profile.json')
    work=out/'workspace'
    assert data_state(work)==load(out/'environment/data-before.json')
    get_blink=g.api(g.U,'GetCaretBlinkTime',W.UINT)
    set_blink=g.api(g.U,'SetCaretBlinkTime',W.BOOL,W.UINT)
    old_blink=get_blink();old_cursor=W.POINT();assert g.getcursor(C.byref(old_cursor))
    started=time.monotonic();deadline=started+PHASE_SECONDS
    result={'scope':SCOPE,'status':'RUNNING','binding':binding(True),'order':[list(x) for x in ORDER],
        'started_monotonic':started,'deadline_monotonic':deadline,'results':[],'failures':[]}
    try:
        assert g.setcursor(0,0)
        for label,role in ORDER:
            assert time.monotonic()<deadline
            try:
                record=role_observation(out,label,role,out/built['roles'][role]['exe_path'],baseline,deadline,profile)
                result['results'].append({'label':label,'role':role,'report':info(out/'observations'/label/'report.json'),
                                          'process':record['process']})
            except EnvironmentInconclusive:
                result['status']='ENVIRONMENT_INCONCLUSIVE'
                result['environment_inconclusive']={'label':label,'role':role,'reason':'ordinary_initial_folder_differs'}
                raise
            except Exception:
                result['failures'].append({'label':label,'role':role,'error':traceback.format_exc()})
            # Only a proved joined process permits the next planned launch.
            record=load(out/'observations'/label/'report.json')
            assert record.get('dead',{}).get('identity')==record.get('process') and record['process'] is not None
            assert record['dead']['wait']=='WAIT_OBJECT_0'
            g.erase(g.REG)
            assert seed_profile(work)==profile
            save(out/'phase.json',result)
        assert not result['failures']
        result['status']='COMPLETE_FIXED_DIAGNOSTIC_PHASE'
    except Exception:
        if result['status']!='ENVIRONMENT_INCONCLUSIVE':result['status']='FAIL_FIXED_DIAGNOSTIC_PHASE'
        result['error']=traceback.format_exc()
        raise
    finally:
        result['finished_monotonic']=time.monotonic()
        result['caret_end']=get_blink()
        result['caret_restored']=bool(set_blink(old_blink)) and get_blink()==old_blink
        result['caret_before']=old_blink
        result['cursor_restored']=bool(g.setcursor(old_cursor.x,old_cursor.y))
        save(out/'phase.json',result)
        assert result['caret_restored'] and result['cursor_restored']


def native(out):
    freeze();bound=binding(True)
    assert not out.exists();out.mkdir(parents=True)
    result={'scope':SCOPE,'status':'FAIL_DIAGNOSTIC_EXECUTION','binding':bound,
            'release_ready':False,'never_release_product':True,'out_path':str(out)}
    process=None;safe=True;profile_created=False
    registry=None;baseline=None
    try:
        built=build(out)
        import P122RuntimeBaseline as g
        registry=shell.Registry()
        env=out/'environment';env.mkdir()
        result['application_profile_before']=ui.registry_snapshot()
        assert result['application_profile_before'] is None,'unknown existing application profile'
        baseline=registry.packet();shell.validate_packet(baseline)
        save(env/'host-before.json',baseline)
        prior=prior_jpegsnoop_history(baseline)
        save(env/'prior-app-history.json',prior)
        if prior:
            result['environment_inconclusive']={'reason':'prior_JPEGsnoop_CommonDialog_history'}
            raise EnvironmentInconclusive('retained JPEGsnoop last-visited history; no product launch')
        work=out/'workspace';(work/'outputs').mkdir(parents=True)
        fixture=ui.fixtures(work/'inputs')
        (work/'database').mkdir()
        g.seed_database(ROOT,work/'database')
        save(env/'fixture.json',fixture);save(env/'data-before.json',data_state(work))
        default=Path(os.environ['APPDATA'])/'JPEGsnoop'
        default_existed=default.exists()
        default_before={p.relative_to(default).as_posix():info(p) for p in default.rglob('*') if p.is_file()} if default_existed else None
        result['default_directory_before']={'existed':default_existed,'files':default_before}
        profile_created=True
        profile=seed_profile(work);save(env/'accepted-profile.json',profile)
        runner=out/'build/NativeUiDesktopRunner.exe'
        command=[str(runner),str(out/'desktop.jsonl'),'180','--',sys.executable,'-B',str(Path(__file__).resolve()),
                 'observe','--out',str(out)]
        result['runner_command']=command
        with (out/'controller.log').open('xb') as log:
            safe=False
            result['launch_attempted']=True
            save(out/'native.json',result)
            process=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT)
            result['runner_identity']=registry.process(process);save(out/'native.json',result)
            result['runner_return_code']=process.wait(timeout=210)
        if result['runner_return_code']==2 and load(out/'phase.json')['status']=='ENVIRONMENT_INCONCLUSIVE':
            result['status']='ENVIRONMENT_INCONCLUSIVE'
            result['environment_inconclusive']=load(out/'phase.json')['environment_inconclusive']
            shell.desktop_cleanup(out/'desktop.jsonl',result['runner_identity'])
        else:
            assert result['runner_return_code']==0
            shell.desktop_cleanup(out/'desktop.jsonl',result['runner_identity'],successful=True)
            result['status']='COMPLETE_FIXED_DIAGNOSTIC_EXECUTION'
    except EnvironmentInconclusive:
        result['status']='ENVIRONMENT_INCONCLUSIVE'
        result['error']=traceback.format_exc()
    except Exception:
        result['error']=traceback.format_exc()
    finally:
        try:
            if process is not None:
                if process.poll() is None:
                    process.kill();process.wait(timeout=15);result['outer_forced_runner_exit']=True
                result['runner_dead']=registry.dead(process)
                shell.desktop_cleanup(out/'desktop.jsonl',result['runner_identity'])
                assert result['runner_dead']['identity']==result['runner_identity']
                safe=True
                result['desktop']=info(out/'desktop.jsonl')
            elif result.get('launch_attempted'):
                result['unproved_launch']=True
        except Exception:
            safe=False;result['cleanup_proof_error']=traceback.format_exc()
        try:
            assert safe,'registry cleanup blocked: actual owned descendant drain unproved'
            if baseline is not None:
                result['registry_cleanup']=restore_common(registry,baseline,out/'environment/host-cleanup')
                result['host_restored']=True
            if profile_created:
                import P122RuntimeBaseline as g
                result['profile_cleanup_before']=ui.registry_snapshot()
                g.erase(g.REG)
                result['profile_cleanup_after']=ui.registry_snapshot()
                assert result['profile_cleanup_after'] is None
                result['profile_restored']=True
                default=Path(os.environ['APPDATA'])/'JPEGsnoop'
                if not default_existed and default.exists():
                    assert default.is_dir() and not any(default.iterdir())
                    default.rmdir()
                else:
                    actual={p.relative_to(default).as_posix():info(p) for p in default.rglob('*') if p.is_file()} if default.exists() else None
                    assert actual==default_before
                result['default_directory_restored']=default.exists()==default_existed
                result['default_directory_after']={'existed':default.exists(),
                    'files':{p.relative_to(default).as_posix():info(p) for p in default.rglob('*') if p.is_file()} if default.exists() else None}
        except Exception:
            result['status']='FAIL_DIAGNOSTIC_EXECUTION'
            result['cleanup_error']=traceback.format_exc()
        result['controller_after']=tracked()
        save(out/'native.json',result)
        seal(out)
    return result


def retained_paths(out):
    """Explicit evidence bundle; compiler intermediates are not runtime evidence."""
    names={'native.json','build.json','phase.json','desktop.jsonl','controller.log',
           'build/NativeUiDesktopRunner.exe','build/runner-build.log'}
    for role in ('A','B'):
        names.update('build/'+role+'/'+name for name in (
            'JPEGsnoop.exe','source-manifest.json','observed-source-manifest.json','observed-source.tar',
            'observer-additions.json','version-only-patch.json','restore.log','configure.log','build.log'))
    for directory in ('environment','workspace','observations'):
        if (out/directory).exists():
            names.update(path.relative_to(out).as_posix() for path in (out/directory).rglob('*') if path.is_file())
    return [out/name for name in sorted(names) if (out/name).is_file()]


def seal(out):
    plan=check_plan(load(PLAN))
    paths=retained_paths(out)
    limits=plan['artifact_limits']
    assert len(paths)<=limits['files']
    assert sum(path.stat().st_size for path in paths)<=limits['bytes']
    assert all(not path.is_symlink() and path.stat().st_size<=limits['file_bytes'] for path in paths)
    destination=out/'artifact'
    destination.mkdir()
    inventory={}
    for path in paths:
        relative=path.relative_to(out).as_posix()
        target=destination/relative;target.parent.mkdir(parents=True,exist_ok=True)
        # Source and destination remain available until the CI worker is discarded.
        try:os.link(path,target)
        except OSError:shutil.copyfile(path,target)
        inventory[relative]=info(path)
        assert info(target)==inventory[relative]
    record={'schema':SCHEMA,'scope':SCOPE,'release_ready':False,'never_release_product':True,
        'binding':binding(),'plan':info(PLAN),'support':{name:info(ROOT/name) for name in NEW_FILES},
        'files':inventory,'limits':limits}
    save(destination/'sealed.json',record)
    return record


def verify_seal(out):
    record=load(out/'sealed.json');p=freeze()
    assert record['schema']==SCHEMA and record['scope']==SCOPE
    assert record['release_ready'] is False and record['never_release_product'] is True
    assert record['binding']==binding() and record['plan']==info(PLAN)
    assert record['support']=={name:info(ROOT/name) for name in NEW_FILES}
    assert record['limits']==p['artifact_limits']
    files=record['files'];limits=record['limits']
    assert 0<len(files)<=limits['files']
    assert sum(row['bytes'] for row in files.values())<=limits['bytes']
    for name,expected in files.items():
        parts=PurePosixPath(name)
        assert not parts.is_absolute() and '..' not in parts.parts and str(parts)==name and '\\' not in name
        windows=PureWindowsPath(name)
        assert not windows.drive and not windows.root,('artifact path must be relative',name)
        path=out/name
        assert all(not parent.is_symlink() for parent in (path,*path.parents) if parent==out or out in parent.parents)
        assert path.resolve().is_relative_to(out.resolve())
        assert not path.is_symlink() and 0<=expected['bytes']<=limits['file_bytes']
        assert info(path)==expected,('sealed evidence differs',name)
    actual={path.relative_to(out).as_posix() for path in out.rglob('*') if path.is_file()}
    assert actual-set(files)<= {'sealed.json','replay-native.json','replay-linux.json'}
    assert set(files)<=actual
    return record


def verify_build(out):
    row=load(out/'build.json');p=freeze()
    assert row['scope']==SCOPE and row['release_ready'] is False and row['never_release_product'] is True
    assert row['status']=='BUILT_DIAGNOSTIC_OBSERVER_PRODUCTS'
    assert row['binding']==binding() and row['controller_before']==tracked() and row['plan']==info(PLAN)
    assert set(row['roles'])=={'A','B'}
    original=original_bytes()
    reference_manifests={'A':{name:ui.digest(raw) for name,raw in original.items()},'B':tracked()}
    expected_revisions={'A':ui.PIN,'B':binding()['controller_commit']}
    for role in ('A','B'):
        base=out/'build'/role;record=row['roles'][role]
        assert record['revision']==expected_revisions[role]
        assert record['observer_additions'] is True and record['ordinary_release_executable'] is False
        assert record['never_release_product'] is True
        assert record['exe_path']==f'build/{role}/JPEGsnoop.exe'
        assert record['exe']==info(base/'JPEGsnoop.exe')
        raw=(base/'JPEGsnoop.exe').read_bytes()
        pe=struct.unpack_from('<I',raw,0x3c)[0]
        assert raw[:2]==b'MZ' and raw[pe:pe+4]==b'PE\0\0'
        assert struct.unpack_from('<H',raw,pe+4)[0]==0x8664
        ordinary.verify_version(base/'JPEGsnoop.exe','1.8.6.9')
        for field,name in [('source_manifest','source-manifest.json'),('source_archive','observed-source.tar'),
                           ('observed_source_manifest','observed-source-manifest.json'),('build_log','build.log')]:
            assert record[field]==info(base/name)
        manifest=load(base/'source-manifest.json')
        assert manifest==reference_manifests[role]
        observer=load(base/'observer-additions.json')
        assert observer==record['observer']
        name,include,anchor,call,scope=additions(role=='A')
        original_raw=original[name] if role=='A' else (ROOT/name).read_bytes()
        before=expected_version(original_raw,name) if role=='A' else original_raw
        newline=b'\r\n' if b'\r\n' in before else b'\n'
        inc=include.encode()+newline;insertion=newline+call.encode()
        expected=before.replace(scope.encode(),inc+scope.encode(),1).replace(anchor.encode(),anchor.encode()+insertion,1)
        assert observer=={'file':name,'before':ui.digest(before),'after':ui.digest(expected),
            'include':inc.decode(),'insertion':insertion.decode(),'observer_header':info(HEADER),
            'same_ui_thread_attach_only':True}
        versions=load(base/'version-only-patch.json')
        expected_versions={}
        if role=='A':
            for filename in ('source/snoop.h','source/JPEGsnoop.rc'):
                expected_versions[filename]={'before':ui.digest(original[filename]),
                    'after':ui.digest(expected_version(original[filename],filename)),'from':'1.8.6.8','to':'1.8.6.9'}
        assert versions==record['versions']==expected_versions
        observed=load(base/'observed-source-manifest.json')
        assert set(observed)==set(manifest)|{'tests/ShellIconBoundaryObserver.h'}
        with tarfile.open(base/'observed-source.tar','r:') as archive:
            members=archive.getmembers()
            assert len(members)==len(observed) and all(member.isfile() for member in members)
            assert {member.name for member in members}==set(observed)
            for member in members:
                data=archive.extractfile(member).read()
                assert ui.digest(data)==observed[member.name]
                if member.name=='tests/ShellIconBoundaryObserver.h':
                    assert data==HEADER.read_bytes()
                    continue
                baseline=original[member.name] if role=='A' else (ROOT/member.name).read_bytes()
                wanted=expected if member.name==name else (expected_version(baseline,member.name) if role=='A' else baseline)
                assert data==wanted,('undeclared diagnostic source change',role,member.name)
        reader=(lambda filename:original[filename]) if role=='A' else (lambda filename:(ROOT/filename).read_bytes())
        assert record['message_inventory']==message_inventory(manifest,reader)
        command=record['build_command']
        if role=='A':
            assert command[0]=='msbuild' and '/p:Configuration=Release' in command and '/p:Platform=x64' in command
            assert record['configure_command']==[]
        else:
            assert command[:2]==['cmake','--build'] and command[-5:]==['--target','JPEGsnoopNativeGUI','--parallel','3','--verbose']
            configured=record['configure_command']
            assert configured[:4]==['cmake','-G','Ninja','-S'] and configured[-2:]==[
                '-DCMAKE_BUILD_TYPE=Release','-DJPEGSNOOP_PGO_MODE=OFF']
            assert configured[5]=='-B' and len(configured)==9
    assert row['runner']==info(out/'build/NativeUiDesktopRunner.exe')
    assert row['runner_build_log']==info(out/'build/runner-build.log')
    assert {name:row['controller_before'][name] for name in p['baseline_files']}==p['baseline_files']
    return row


def verify_restoration(folder,target,identities):
    for key,name in [('before','before.json'),('after','after.json'),('restore','restore.json')]:
        assert identities[key]==info(folder/name)
    before,after=load(folder/'before.json'),load(folder/'after.json')
    for value in (before,after,target):
        shell.validate_packet(value)
        assert value['sid']==target['sid']
    shell.verify_restore(folder/'restore.json',target['trees'][shell.COMMON],before['trees'][shell.COMMON])
    assert after['trees'][shell.COMMON]==target['trees'][shell.COMMON]
    assert all(after['trees'][name]==before['trees'][name] for name in shell.VIEWS)
    return before,after


def verify_cleanup(out,result):
    assert result['binding']==binding() and result['controller_after']==tracked()
    assert result['release_ready'] is False and result['never_release_product'] is True
    assert result['application_profile_before'] is None
    assert 'cleanup_error' not in result and 'cleanup_proof_error' not in result
    host=load(out/'environment/host-before.json')
    assert result['host_restored'] is True
    verify_restoration(out/'environment/host-cleanup',host,result['registry_cleanup'])
    if result.get('launch_attempted'):
        assert not result.get('unproved_launch') and not result.get('outer_forced_runner_exit')
        assert result['runner_dead']['identity']==result['runner_identity']
        assert result['runner_dead']['wait']=='WAIT_OBJECT_0'
        assert result['runner_dead']['exit_code']==result['runner_return_code']
        assert result['desktop']==info(out/'desktop.jsonl')
        shell.desktop_cleanup(out/'desktop.jsonl',result['runner_identity'],
                              successful=result['status']=='COMPLETE_FIXED_DIAGNOSTIC_EXECUTION')
        assert result['profile_restored'] and result['default_directory_restored']
        assert result['profile_cleanup_after'] is None
        assert result['default_directory_before']==result['default_directory_after']
    return host


def bgrx_rgb(data,width,height):
    from PIL import Image
    assert len(data)==width*height*4
    return Image.frombytes('RGB',(width,height),data,'raw','BGRX').tobytes()


def verify_captures(folder,report,complete=True):
    from PIL import Image
    ordinary.verify_scenes(folder,report)
    names=list(report['states'])
    assert names==list(STATE_NAMES[:len(names)]) and (len(names)==5 if complete else 0<len(names)<=3)
    assert 'common_dialog_readiness' not in report
    count=len(names)*3
    sequences={str(index) for index in range(count)}
    assert set(report['desktop_capture_times'])==set(report['desktop_bgrx'])==sequences
    assert len(report['external_environment_preparation'])==1
    initial=report['external_environment_preparation'][0]
    assert initial['phase']=='ordinary_initial_focus_only' and initial['ordinary_pane_cycle'] and initial['focus_preserved']
    metadata=report['external_capture']
    assert metadata['backend']==SCOPE and metadata['observer_additions'] is True
    assert metadata['no_product_observer'] is False and metadata['no_PrintWindow'] is True
    assert metadata['source_rpc_not_used_for_capture'] is True
    assert metadata['surface']=={'method':'BitBlt whole active owned desktop','origin':[0,0],'extent':[1024,768]}
    assert metadata['raw_flags']==ordinary.FLAGS and metadata['static_postpaint_settle_seconds']==.35
    actual_bgrx={path.name for path in (folder/'bgrx').iterdir()}
    assert actual_bgrx=={f'desktop-{index:06d}.bgrx' for index in range(count)}
    previous=report['started_monotonic'];surfaces={}
    for ordinal,name in enumerate(names):
        record=report['states'][name];samples=record['samples'];assert len(samples)==3
        triples=[]
        for sample_index,sample in enumerate(samples):
            sequence=ordinal*3+sample_index;key=str(sequence)
            assert sample['file']==f'records/p7-desktop-{sequence:06d}.bin'
            raw=(folder/sample['file']).read_bytes()
            for side in ('before','after'):
                assert report['desktop_capture_scenes'][key][side]['process_pid']==report['process']['pid']
            assert ordinary.decode(raw)==(1024,768,ordinary.FLAGS) and ui.digest(raw)==sample['raw']
            assert sample['before']==sample['after']==record['state']
            assert all(row['dpi']==96 for row in [record['state']['window'],*record['state']['children']])
            binary=report['desktop_bgrx'][key]
            assert binary['file']==f'bgrx/desktop-{sequence:06d}.bgrx'
            assert binary['format']=='BGRX32_BI_RGB_TOP_DOWN' and binary['rgba_not_assumed'] is True
            data=(folder/binary['file']).read_bytes()
            assert info(folder/binary['file'])==binary['raw'] and bgrx_rgb(data,1024,768)==raw[20:]
            times=report['desktop_capture_times'][key]
            assert previous<=times['started_monotonic']<=times['finished_monotonic']<=report['finished_monotonic']
            previous=times['finished_monotonic']
            triples.append(raw)
        assert triples[0]==triples[1]==triples[2],('full diagnostic RGB not stable',report['label'],name)
        with Image.open(folder/(name+'.png')) as picture:
            assert picture.mode=='RGB' and picture.size==(1024,768) and picture.tobytes()==triples[0][20:]
        surfaces[name]=triples[0]
    return surfaces


def verify_open_metadata(folder,report,index):
    action=report['actions'][index-1]
    name=f'metadata-readiness-open-{index}.json'
    assert action['metadata_readiness_file']==name and info(folder/name)==action['metadata_readiness']
    record=load(folder/name);attachment=load(folder/'source/attachment.json')
    assert record['sequence_before_capture']==index*3
    snapshot=verify_metadata_readiness(record,report['process'],attachment['frame_hwnd'],action['hwnd'],
        report['phase_deadline_monotonic'])
    assert action['started_monotonic']<=record['started_monotonic']
    assert record['finished_monotonic']<=report['desktop_capture_times'][str(index*3)]['started_monotonic']
    return toolbar_basis(snapshot,report['states'][f'open-{index}-initial']['state'])


def verify_button_metadata(source):
    """Hidden buttons retain metadata; only their undefined rectangle is skipped."""
    reasons=('button_read_failed','button_rect_failed')
    if 'buttons' not in source:
        assert source['status']=='UNAVAILABLE' and source['reason'] not in reasons
        return None
    count=source['button_count'];rows=source['buttons']
    assert type(count) is int and 0<count<=64 and 0<len(rows)<=count
    assert [row['index'] for row in rows]==list(range(len(rows)))
    failure=None
    for index,row in enumerate(rows):
        assert type(row['button_read_result']) is int and type(row['button_available']) is bool
        assert row['button_available']==(row['button_read_result']!=0)
        if not row['button_available']:
            assert set(row)=={'index','button_read_result','button_available'}
            failure='button_read_failed'
        else:
            assert set(row)=={'index','button_read_result','button_available','image','command','state','style',
                'hidden','rect_query_called','rect_result','rect_client'}
            assert all(type(row[name]) is int for name in ('image','command','state','style'))
            assert 0<=row['state']<=255 and 0<=row['style']<=255
            assert type(row['hidden']) is type(row['rect_query_called']) is bool
            assert row['hidden']==bool(row['state']&8) and row['rect_query_called']==(not row['hidden'])
            if row['hidden']:
                assert row['rect_result'] is None and row['rect_client'] is None
            else:
                assert type(row['rect_result']) is int
                if row['rect_result']==0:
                    assert row['rect_client'] is None
                    failure='button_rect_failed'
                else:
                    assert len(row['rect_client'])==4 and all(type(value) is int for value in row['rect_client'])
        if failure:
            assert index==len(rows)-1,'button collection continued after actual API failure'
            assert source['status']=='UNAVAILABLE' and source['reason']==failure
    if failure:return None
    assert len(rows)==count and source['reason'] not in reasons
    visible=[row for row in rows if not row['hidden']]
    normal=[row for row in visible if not row['style']&1 and row['image']>=0]
    callback=any(row['image']==-1 and not row['style']&1 for row in visible)
    if source['status']=='OBSERVED_API_DERIVED_ICON':
        assert not callback and len(normal)==1 and normal[0]['index']==source['selected_button']==0
        button=normal[0]
        assert source['hot_button']!=0 and button['state']&4 and not button['state']&(1|2|8)
        assert source['selected_button_rect_client']==button['rect_client']
        return button
    if source['reason']=='callback_image_unavailable':assert callback
    elif source['reason']=='multiple_image_buttons':assert not callback and len(normal)>1
    elif source['reason']=='first_breadcrumb_image_unavailable':
        assert not callback and len(normal)<=1 and (not normal or normal[0]['index']!=0)
    else:
        assert not callback and len(normal)==1 and normal[0]['index']==0
    return None


def verify_source(folder,report):
    source=load(folder/'source/source.json');attachment=load(folder/'source/attachment.json')
    rpc=report['source_rpc'];process=report['process']
    assert report['attachment']==info(folder/'source/attachment.json')
    assert report['source_packet']==info(folder/'source/source.json')
    assert attachment['schema']=='shell-icon-boundary-attachment-v1'
    assert source['schema']=='shell-icon-boundary-source-v1'
    assert attachment['observer_additions'] is True and attachment['never_release_product'] is True
    assert source['diagnostic_only'] is True and source['never_release_product'] is True
    assert rpc['message']==attachment['request_message']==source['request_message']==MESSAGE
    assert rpc['wparam']==source['request_sequence']==1 and rpc['lparam']==0
    assert rpc['sequence_after_full_triples']==9 and rpc['timeout_ms']==2000 and rpc['returned'] is True
    assert source['status'] in ('OBSERVED_API_DERIVED_ICON','UNAVAILABLE')
    assert rpc['result']==(1 if source['status']=='OBSERVED_API_DERIVED_ICON' else 2)
    for record in (source,attachment):
        assert record['pid']==process['pid'] and record['creation_filetime']==process['creation_filetime']
        assert record['frame_hwnd']==rpc['frame_hwnd'] and record['thread']==attachment['thread']>0
    assert source['started_tick_ms']<=source['finished_tick_ms']
    assert source['fpu_observed'] is True
    for name in ('fpu_before','fpu_after'):
        assert set(source[name])=={'controlfp_s_return','control_word','mxcsr'}
        assert all(type(value) is int for value in source[name].values())
    for index in range(9):
        assert report['desktop_capture_times'][str(index)]['finished_monotonic']<=rpc['started_monotonic']
    assert rpc['finished_monotonic']<=report['desktop_capture_times']['9']['started_monotonic']
    assert rpc['started_monotonic']<=rpc['finished_monotonic']
    for index in (6,7,8,9,10,11):
        for side in ('before','after'):
            scene=report['desktop_capture_scenes'][str(index)][side]
            assert scene['target_hwnd']==rpc['dialog_hwnd']
    for side in ('before','after'):
        assert report['desktop_capture_scenes']['0'][side]['target_hwnd']==rpc['frame_hwnd']
    readback=load(folder/'getpixel-before-source.json')
    assert readback['method']=='GetPixel_same_screen_DC'
    assert readback['before']==readback['after']==report['desktop_capture_scenes']['8']['after']
    assert report['desktop_capture_times']['8']['finished_monotonic']<=readback['started_monotonic']
    assert readback['started_monotonic']<=readback['finished_monotonic']<=rpc['started_monotonic']
    basis=verify_open_metadata(folder,report,2)
    verify_pixel_points(readback,basis)
    source_files={path.name:info(path) for path in (folder/'source').iterdir() if path.is_file()}
    allowed={'attachment.json','source.json','owned-color.bgrx','owned-mask.bits','render-black.bgrx','render-white.bgrx'}
    assert {'attachment.json','source.json'}<=set(source_files)<=allowed
    assert all(row['bytes']<=65536 for row in source_files.values())
    button=verify_button_metadata(source)
    if 'toolbar_hwnd' in source:
        # An early UNAVAILABLE packet must not acquire a fabricated association.
        assert source['dialog_hwnd']==rpc['dialog_hwnd']==basis['dialog_hwnd']
        for key in ('toolbar_hwnd','toolbar_parent_hwnd','toolbar_rect','toolbar_text'):
            assert source[key]==basis[key],('source toolbar differs from external metadata',key)
    else:
        assert source['status']=='UNAVAILABLE' and not any(key in source for key in
            ('toolbar_parent_hwnd','toolbar_rect','toolbar_text','button_count','buttons'))
    if source['status']=='OBSERVED_API_DERIVED_ICON':
        assert set(source_files)==allowed and source['reason']=='complete'
        assert source['finished_tick_ms']-source['started_tick_ms']<1800
        assert source['representation']=='API_DERIVED_NOT_CACHE_SOURCE_TRUTH'
        assert source['borrowed_bitmap_pixels_read'] is False and source['geticon_flags']==1
        assert source['dialog_hwnd']==rpc['dialog_hwnd'] and source['toolbar_hwnd']>0
        assert button is not None
        assert 0<=source['image_index']==button['image']<source['image_count']<=4096
        assert source['image_index']<65536
        width,height=source['icon_width'],source['icon_height'];assert 0<width<=64 and 0<height<=64
        rect=source['borrowed_rect'];assert rect[2]-rect[0]==width and rect[3]-rect[1]==height
        for name,file,depth in [('owned_color','owned-color.bgrx',32),('owned_mask','owned-mask.bits',1)]:
            row=source[name]
            assert row['representation']=='API_DERIVED_OWNED_GETICONINFO_BITMAP' and row['never_selected_in_dc']
            assert row['requested_bits_per_pixel']==depth and row['requested_compression']==0 and row['requested_top_down']
            assert row['query_planes']==1 and row['query_width']==width and abs(row['query_height'])==height
            assert row['stride']==((width*depth+31)//32)*4 and row['rows']==height
            assert row['bytes']==source_files[file]['bytes']==row['stride']*height
            assert row['pixel_format_conversion_declared']==(row['query_bits_per_pixel']!=depth or row['query_compression']!=0)
        for name,file,background in [('black_render','render-black.bgrx',0),('white_render','render-white.bgrx',255)]:
            assert source[name]=={'method':'DrawIconEx_DI_NORMAL_OWNED_HICON','background_bgr':background,
                'initial_destination_fourth_byte':255,'width':width,'height':height,
                'format':'BGRX32_BI_RGB_TOP_DOWN','bytes':width*height*4}
            assert source_files[file]['bytes']==width*height*4
    return source,readback,source_files


def pixel_difference(first,second,width,height):
    """Describe every changed pixel; the full raw inputs remain mandatory."""
    from PIL import Image,ImageChops
    assert len(first)==len(second)==width*height*3
    one=Image.frombytes('RGB',(width,height),first);two=Image.frombytes('RGB',(width,height),second)
    box=ImageChops.difference(one,two).getbbox()
    count=0;maximum=0;changed=[];identity=hashlib.sha256()
    if box:
        for y in range(box[1],box[3]):
            for x in range(box[0],box[2]):
                at=(y*width+x)*3;a,b=first[at:at+3],second[at:at+3]
                if a==b:continue
                count+=1;maximum=max(maximum,max(abs(c-d) for c,d in zip(a,b)))
                identity.update(struct.pack('<II',x,y)+a+b)
                if len(changed)<4096:changed.append({'point':[x,y],'before':list(a),'after':list(b)})
    return {'pixels':count,'bbox':None if box is None else list(box),'maximum_channel_difference':maximum,
            'changed_pixels':changed,'changed_pixels_list_complete':count<=4096,
            'all_changed_coordinates_and_RGB_sha256':identity.hexdigest(),
            'first_full':ui.digest(first),'second_full':ui.digest(second)}


def representation_difference(first,second,width,height):
    assert len(first)==len(second)==width*height*4
    return {'full_raw_equal':first==second,'first_full_raw':ui.digest(first),'second_full_raw':ui.digest(second),
        'rgb':pixel_difference(bgrx_rgb(first,width,height),bgrx_rgb(second,width,height),width,height),
        'reserved_fourth_bytes_differ':sum(a!=b for a,b in zip(first[3::4],second[3::4])),
        'fourth_byte_is_not_interpreted_as_alpha':True}


def verify_role(out,label,role,built,host,profile,expected_data):
    folder=out/'observations'/label;report=load(folder/'report.json')
    assert report['schema']==SCHEMA and report['scope']==SCOPE and report['label']==label and report['role']==role
    assert report['status']=='OBSERVED_DIAGNOSTIC_ONLY'
    assert report['observer_additions'] is True and report['never_release_product'] is True
    assert report['exe']==built['roles'][role]['exe'] and report['exit_code']==0
    assert not report.get('forced_owned_exit') and not report.get('unproved_launch')
    assert report['dead']=={'identity':report['process'],'wait':'WAIT_OBJECT_0','exit_code':0}
    assert set(report['process'])=={'pid','creation_filetime'} and all(type(x) is int and x>0 for x in report['process'].values())
    assert (folder/'stdout.bin').read_bytes()==(folder/'stderr.bin').read_bytes()==b''
    assert report['profile_before']==profile
    assert report['data_before']==report['data_after']==expected_data
    _,restored=verify_restoration(folder/'registry-start',host,report['registry_start'])
    raw=verify_captures(folder,report)
    for name in STATE_NAMES[1:4]:shell.assert_input_folder(report['states'][name]['state'],report['cwd'])
    assert report['states']['frame-before']['state']==report['states']['frame-after']['state']
    assert raw['frame-before']==raw['frame-after']
    assert len(report['actions'])==2
    for index,action in enumerate(report['actions'],1):
        assert action['index']==index and action['command']==0xe101 and action['cancel']==2
        assert action['source_rpc_count_before']==0 and action['is_window_after'] is False
        assert report['started_monotonic']<=action['started_monotonic']<=action['finished_monotonic']<=report['finished_monotonic']
        for sequence in range(index*3,(index+1)*3):
            assert report['desktop_capture_scenes'][str(sequence)]['before']['target_hwnd']==action['hwnd']
        verify_open_metadata(folder,report,index)
        if index==2:assert action['hwnd']==report['source_rpc']['dialog_hwnd']
    assert report['actions'][0]['finished_monotonic']<=report['actions'][1]['started_monotonic']
    source,readback,source_files=verify_source(folder,report)
    surface=raw['open-2-initial'][20:]
    mismatches=[]
    for row in readback['points']:
        x,y=row['point'];expected=list(surface[(y*1024+x)*3:(y*1024+x)*3+3])
        if row['rgb']!=expected:mismatches.append({'point':[x,y],'BitBlt_RGB':expected,'GetPixel_RGB':row['rgb']})
    facts={'process':report['process'],'source_status':source['status'],'source_reason':source['reason'],
        'source_files':source_files,'GetPixel_available':readback['available'],'GetPixel_vs_BitBlt':mismatches,
        'observer_changed_controls':report['states']['open-2-initial']['state']!=report['states']['open-2-after-diagnostic']['state'],
        'observer_changed_full_RGB':pixel_difference(raw['open-2-initial'][20:],raw['open-2-after-diagnostic'][20:],1024,768),
        'FPU_before':source['fpu_before'],'FPU_after':source['fpu_after'],
        'FPU_is_metadata_only':True,'capture_samples':15,'ordinary_Open_Cancel':2}
    return {'report':report,'raw':raw,'source':source,'restored':restored,'facts':facts}


def verify_environment_outcome(out,result,host,built):
    """An unavailable declared fixture is distinct from a controller failure."""
    reason=result['environment_inconclusive']['reason']
    if reason=='prior_JPEGsnoop_CommonDialog_history':
        assert not result.get('launch_attempted') and not (out/'phase.json').exists()
        assert prior_jpegsnoop_history(host)==load(out/'environment/prior-app-history.json')
        assert prior_jpegsnoop_history(host)
        return {'reason':reason,'product_launches':0,'capture_samples':0}
    assert reason=='ordinary_initial_folder_differs' and result['runner_return_code']==2
    phase_record=load(out/'phase.json')
    assert phase_record['binding']==binding() and phase_record['order']==[list(row) for row in ORDER]
    assert phase_record['status']=='ENVIRONMENT_INCONCLUSIVE' and not phase_record['failures']
    assert phase_record['environment_inconclusive']==result['environment_inconclusive']
    assert phase_record['caret_restored'] and phase_record['cursor_restored']
    label=result['environment_inconclusive']['label'];role=dict(ORDER)[label]
    index=[name for name,_ in ORDER].index(label)
    assert len(phase_record['results'])==index
    assert {path.name for path in (out/'observations').iterdir()}=={name for name,_ in ORDER[:index+1]}
    profile=load(out/'environment/accepted-profile.json');data=load(out/'environment/data-before.json')
    prior_samples=0
    for ordinal,(prior_label,prior_role) in enumerate(ORDER[:index]):
        verified=verify_role(out,prior_label,prior_role,built,host,profile,data)
        assert phase_record['results'][ordinal]=={'label':prior_label,'role':prior_role,
            'report':info(out/'observations'/prior_label/'report.json'),'process':verified['report']['process']}
        prior_samples+=15
    report=load(out/'observations'/label/'report.json')
    assert report['status']=='ENVIRONMENT_INCONCLUSIVE' and report['role']==role
    assert report['exe']==built['roles'][role]['exe'] and report['dead']['identity']==report['process']
    assert report['dead']['wait']=='WAIT_OBJECT_0'
    assert report['profile_before']==profile and report['data_before']==data
    assert PureWindowsPath(report['cwd'])==PureWindowsPath(result['out_path'])/'workspace/inputs'
    verify_restoration(out/'observations'/label/'registry-start',host,report['registry_start'])
    raw=verify_captures(out/'observations'/label,report,complete=False)
    environment=report['environment_inconclusive'];name=environment['state']
    assert name==f"open-{environment['open_index']}-initial" and environment['open_index'] in (1,2)
    assert name==list(report['states'])[-1] and environment['expected_inputs']==report['cwd']
    state=report['states'][name]['state']
    for open_index in range(1,environment['open_index']+1):
        verify_open_metadata(out/'observations'/label,report,open_index)
    try:shell.assert_input_folder(state,report['cwd'])
    except AssertionError:pass
    else:raise AssertionError('environment explanation not supported by actual folder')
    assert report['source_rpc'] is None
    return {'reason':reason,'aborted_at':label,'state':name,'product_launches':index+1,
        'retained_surfaces_this_role':len(raw)*3,'retained_surfaces_total':prior_samples+len(raw)*3,
        'no_navigation_or_relaunch':True,'full_diagnostic_cohort_completed':False}


def replay(out):
    result={'schema':SCHEMA,'scope':SCOPE,'status':'FAIL_DIAGNOSTIC_REPLAY',
        'release_ready':False,'never_release_product':True,'binding':binding(),
        'qualification_claim':False,'automatic_retries_authorized':False}
    try:
        sealed=verify_seal(out);built=verify_build(out)
        native_record=load(out/'native.json')
        assert native_record['status'] in ('COMPLETE_FIXED_DIAGNOSTIC_EXECUTION','ENVIRONMENT_INCONCLUSIVE')
        host=verify_cleanup(out,native_record)
        result['sealed']=info(out/'sealed.json')
        result['executables']={role:row['exe'] for role,row in built['roles'].items()}
        if native_record['status']=='ENVIRONMENT_INCONCLUSIVE':
            result['environment']=verify_environment_outcome(out,native_record,host,built)
            result['status']='ENVIRONMENT_INCONCLUSIVE'
            return result
        assert native_record['runner_return_code']==0
        desktop=shell.desktop_cleanup(out/'desktop.jsonl',native_record['runner_identity'],successful=True)
        phase_record=load(out/'phase.json')
        assert phase_record['binding']==binding() and phase_record['status']=='COMPLETE_FIXED_DIAGNOSTIC_PHASE'
        assert phase_record['order']==[list(row) for row in ORDER] and phase_record['failures']==[]
        assert phase_record['deadline_monotonic']-phase_record['started_monotonic']==180
        assert phase_record['started_monotonic']<=phase_record['finished_monotonic']<=phase_record['deadline_monotonic']
        assert phase_record['caret_restored'] and phase_record['cursor_restored']
        assert len(phase_record['results'])==4
        assert {path.name for path in (out/'observations').iterdir()}=={name for name,_ in ORDER}
        profile=load(out/'environment/accepted-profile.json');data=load(out/'environment/data-before.json')
        assert not data['outputs'] and set(data['inputs'])=={'p44-fixture.jpg','p44-concatenated.jpg'}
        assert data['inputs']['p44-fixture.jpg']['sha256']==ui.JPEG_SHA
        fixture=load(out/'environment/fixture.json')
        for key,name in [('jpeg','p44-fixture.jpg'),('concatenated','p44-concatenated.jpg')]:
            assert info(out/'workspace/inputs'/name)==fixture[key]
            assert {k:v for k,v in data['inputs'][name].items() if k!='mtime_ns'}==fixture[key]
        assert data['database']==info(out/'workspace/database/JPEGsnoop_db.dat')
        assert not list((out/'workspace/outputs').glob('*'))
        records={};previous=phase_record['started_monotonic'];identities=set()
        for index,(label,role) in enumerate(ORDER):
            verified=verify_role(out,label,role,built,host,profile,data)
            report=verified['report']
            assert report['external_capture']['desktop']==desktop['created']
            assert PureWindowsPath(report['cwd'])==PureWindowsPath(native_record['out_path'])/'workspace/inputs'
            assert phase_record['results'][index]=={'label':label,'role':role,
                'report':info(out/'observations'/label/'report.json'),'process':report['process']}
            assert previous<=report['started_monotonic']<=report['finished_monotonic']<=phase_record['deadline_monotonic']
            assert report['phase_deadline_monotonic']==phase_record['deadline_monotonic']
            previous=report['finished_monotonic']
            token=tuple(report['process'].values());assert token not in identities;identities.add(token)
            records[label]=verified
        assert len({json.dumps(row['report']['profile_after'],sort_keys=True) for row in records.values()})==1
        result['roles']={label:row['facts'] for label,row in records.items()}
        result['counts']={'launches':4,'ordinary_Open_Cancel':8,'states':20,'full_RGB_samples':60,
            'full_BGRX_samples':60,'source_RPC':4,'GetPixel_points':4*260}
        pairs=[]
        for one,two in itertools.combinations(records,2):
            left,right=records[one],records[two];pair={'first':one,'second':two,'states':{},
                'folder_view_registry_start_equal':all(left['restored']['trees'][key]==right['restored']['trees'][key] for key in shell.VIEWS),
                'derived_representations':{},'source_representation_is_not_cache_truth':True}
            for name in STATE_NAMES:
                a,b=left['report']['states'][name]['state'],right['report']['states'][name]['state']
                pair['states'][name]={'controls_equal':ui.contract(a,left['report']['role']=='A')==ui.contract(b,right['report']['role']=='A'),
                    'full_RGB':pixel_difference(left['raw'][name][20:],right['raw'][name][20:],1024,768)}
            a,b=left['source'],right['source']
            if a['status']==b['status']=='OBSERVED_API_DERIVED_ICON' and (a['icon_width'],a['icon_height'])==(b['icon_width'],b['icon_height']):
                for name in ('owned-color.bgrx','render-black.bgrx','render-white.bgrx'):
                    first=(out/'observations'/one/'source'/name).read_bytes()
                    second=(out/'observations'/two/'source'/name).read_bytes()
                    pair['derived_representations'][name]=representation_difference(first,second,a['icon_width'],a['icon_height'])
                first=(out/'observations'/one/'source/owned-mask.bits').read_bytes()
                second=(out/'observations'/two/'source/owned-mask.bits').read_bytes()
                pair['owned_masks']={'literal_equal':first==second,'first':ui.digest(first),'second':ui.digest(second)}
            pairs.append(pair)
        result['pairs']=pairs
        # No image is excluded from comparison. This diagnostic only localizes
        # an observed difference; it never changes a release comparison result.
        variation=any(pair['states'][name]['full_RGB']['pixels'] for pair in pairs for name in ('open-1-initial','open-2-initial'))
        observer_change=any(row['facts']['observer_changed_controls'] or row['facts']['observer_changed_full_RGB']['pixels'] for row in records.values())
        unavailable=any(row['source']['status']!='OBSERVED_API_DERIVED_ICON' for row in records.values())
        if not variation:status='INCONCLUSIVE_NO_VARIATION_NO_RETRY'
        elif observer_change:status='INCONCLUSIVE_OBSERVER_CHANGED_SCENE'
        elif unavailable:status='INCONCLUSIVE_ACTUAL_IMAGE_UNAVAILABLE'
        else:status='OBSERVED_VARIATION_CAUSE_UNRESOLVED'
        result.update(status=status,complete_fixed_cohort=True,source_cache_bytes_observed=False,
            source_scope='actual breadcrumb list/index -> API-derived owned icon only',
            jpeg_icon_scope='descriptive_only_no_causal_attribution',
            prior_strict_failures_preserved=True,independent_full_raw_replay=True)
        assert sum(row['facts']['capture_samples'] for row in records.values())==60
    except Exception:
        result['error']=traceback.format_exc()
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('operation',choices=('native','observe','replay'))
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--report',type=Path)
    args=parser.parse_args();out=args.out.resolve()
    if args.operation=='observe':
        try:phase(out)
        except EnvironmentInconclusive:return 2
        return 0
    if args.operation=='native':
        native(out)
        report=replay(out/'artifact')
        save(out/'artifact/replay-native.json',report)
    else:
        report=replay(out)
        save(args.report.resolve() if args.report else out/'replay-linux.json',report)
        if (out/'replay-native.json').exists():
            assert report==load(out/'replay-native.json'),'independent replay differs from native saved result'
    print(json.dumps({'scope':SCOPE,'status':report['status'],'release_ready':False,
                      'counts':report.get('counts'),'error':report.get('error')},indent=2))
    return 1 if report['status'].startswith('FAIL') else (2 if report['status']=='ENVIRONMENT_INCONCLUSIVE' else 0)


if __name__=='__main__':raise SystemExit(main())
