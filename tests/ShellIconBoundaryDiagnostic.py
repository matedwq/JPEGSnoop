#!/usr/bin/env python3
"""One fixed diagnostic-only x64 ABBA; never a release or pixel-gate waiver."""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import itertools
import json
import math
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
import P7CaretEnvironment as caret_environment

ui = ordinary.ui
ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'tests/shell_icon_boundary/plan.json'
HEADER = ROOT / 'tests/ShellIconBoundaryObserver.h'
SCOPE = 'DIAGNOSTIC_ONLY_SHELL_ICON_BOUNDARY'
SCHEMA = 'jpeg-snoop-shell-icon-original-prefix-v4'
BASE_COMMIT = '0f83ffd4680fe9a2d3a77abad282a4c228295698'
BASE_TREE = '24ecbe4562467533f2b4671c4c00a2a0949f6533'
OWNER_IDENTITY = {'bytes':20132,'sha256':'49a6dc9567da06d00ebe9b14a8a2699bcb601d4776d8e6da66f28179bd09dc9f'}
PASSIVE_SCHEMA = 'shell-icon-passive-ui-state-v1'
# Exact common scene body uses the same helpers as its current source.
decode = ordinary.decode
verify_surface = ordinary.verify_surface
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



DIB_SCHEMA = 'borrowed-color-dib-snapshot-v1'
DIB_POLICY = {
    'schema':DIB_SCHEMA,'color_only':True,'snapshots':['before_API_chain','after_API_chain'],
    'read_api':'ReadProcessMemory_GetCurrentProcess_only','raw_order':'rcImage_logical_top_down_exact_unconverted_bytes',
    'new_GdiFlush_per_reached_snapshot':1,'flush_scope':'calling_UI_thread_only',
    'supported_depth':32,'supported_compression':[0,3],'BI_BITFIELDS_RGB_masks':[16711680,65280,255],
    'maximum_storage_extent_bytes':67108864,'maximum_icon_bytes':16384,'maximum_rows':64,
    'partial_read':'retain_reported_bytes_and_error_UNAVAILABLE_no_retry',
    'metadata_endpoints_are_not_atomicity':True,'cache_origin_or_writer_proved':False,
    'no_new_Opens_RPC_input_waits_or_initialization':True}
DIB_FILES = {'before':'borrowed-color-before.bits','after':'borrowed-color-after.bits'}
DIB_PARENT = 'd26d6bb8d16bb2ec6d5cb09a343c682278b90324'
DIB_PARENT_TREE = '2989ef606e20c3127072d8d6d4844a6c51f42e49'


PREFIX_LABEL = 'A0'
PREFIX_STATE_NAMES = ('frame-before','open-1-initial','open-2-initial','frame-after')
PREFIX_MODIFIED_FILES = tuple(name for name in NEW_FILES if name != 'tests/ShellIconBoundaryObserver.h')
PREFIX_HEADER_IDENTITY = {'bytes':47572,'sha256':'66d542dbbb615ca27861ad6f59f1d92a425c3feaef4b17d627452e57c7159157'}
PREFIX_POLICY = {
    'label':'A0','role':'A','executable':'same_instrumented_A_as_A1_and_A2_RPC_dormant',
    'preparation_only':True,'ordinary_Open_Cancel':2,'states':list(PREFIX_STATE_NAMES),
    'samples_per_state':3,'full_RGB_samples':12,'full_BGRX_samples':12,
    'source_RPC':0,'GetPixel_points':0,'borrowed_color_snapshots':0,
    'source_directory_files':['attachment.json'],'one_deadline_starts_before_A0':True,
    'stop_before_A1_unless_clean_exit_and_actual_join':True,
    'main_order_unchanged':[list(row) for row in ORDER],
    'all_five_common_state_pairs':10,'common_state_comparisons':40,
    'main_post_RPC_pairs':6,'distinct_scene_comparisons':46,
    'qualification_claim':False,'causal_claim':False,'automatic_retry':False}

def finite_monotonic(value):
    assert type(value) is float and math.isfinite(value), 'finite exact float monotonic value required'
    return value


def verify_phase_deadline(record):
    """Admit the producer's exact addition, not a rounded subtraction."""
    started=finite_monotonic(record['started_monotonic'])
    deadline=finite_monotonic(record['deadline_monotonic'])
    finished=finite_monotonic(record['finished_monotonic'])
    assert started<deadline and deadline==started+PHASE_SECONDS, 'exact producer deadline relation'
    assert started<=finished<=deadline, 'actual phase finished within original bound'
    difference=deadline-started
    return {'schema':'original-prefix-exact-deadline-v1','seconds':PHASE_SECONDS,
        'started_repr':repr(started),'deadline_repr':repr(deadline),'finished_repr':repr(finished),
        'started_hex':started.hex(),'deadline_hex':deadline.hex(),'finished_hex':finished.hex(),
        'original_subtraction_repr':repr(difference),'original_subtraction_hex':difference.hex(),
        'original_subtraction_predicate':difference==PHASE_SECONDS,
        'exact_producer_addition':True,'finite_float_values':True,'finished_within_deadline':True,
        'old_failed_run_preserved':49945961907,'old_verdict_promoted':False}


def verify_prefix_contract(report,expected_exe,profile,expected_data,source_inventory):
    """Real A0 admission: ordinary Open/Cancel only and a positively joined process."""
    assert report['schema']==SCHEMA and report['scope']==SCOPE
    assert report['label']=='A0' and report['role']=='A'
    assert report['mode']=='shell-icon-original-prefix-A0' and report['preparation_only'] is True
    assert report['observer_additions'] is True and report['never_release_product'] is True
    assert report['status']=='OBSERVED_PREFIX_DIAGNOSTIC_ONLY'
    assert report['exe']==expected_exe and report['exit_code']==0
    assert not report.get('error') and not report.get('cleanup_error')
    assert not report.get('forced_owned_exit') and not report.get('unproved_launch')
    assert report['launch_attempted'] is True
    process=report['process']
    assert set(process)=={'pid','creation_filetime'} and all(type(x) is int and x>0 for x in process.values())
    assert report['dead']=={'identity':process,'wait':'WAIT_OBJECT_0','exit_code':0}
    assert report['profile_before']==profile
    assert report['data_before']==report['data_after']==expected_data
    assert list(report['states'])==list(PREFIX_STATE_NAMES)
    assert all(len(report['states'][name]['samples'])==3 for name in PREFIX_STATE_NAMES)
    assert report['source_rpc'] is None and report['getpixel_calls']==0
    assert type(report['getpixel_calls']) is int and report['source_pixel_reads']==0
    assert type(report['source_pixel_reads']) is int
    assert source_inventory=={'attachment.json':report['attachment']}
    started=finite_monotonic(report['started_monotonic'])
    finished=finite_monotonic(report['finished_monotonic'])
    deadline=finite_monotonic(report['phase_deadline_monotonic'])
    assert started<=finished<=deadline
    actions=report['actions'];assert len(actions)==2
    previous=started
    for index,action in enumerate(actions,1):
        assert type(action['index']) is int and action['index']==index
        assert action['command']==0xe101 and action['cancel']==2
        assert type(action['source_rpc_count_before']) is int and action['source_rpc_count_before']==0
        assert action['is_window_after'] is False
        first=finite_monotonic(action['started_monotonic'])
        last=finite_monotonic(action['finished_monotonic'])
        assert previous<=first<=last<=finished
        previous=last
    return {'schema':'original-prefix-admission-v1','label':'A0','role':'A',
        'process':process,'ordinary_Open_Cancel':2,'states':4,'full_RGB_samples':12,
        'full_BGRX_samples':12,'source_RPC':0,'GetPixel_points':0,'borrowed_color_snapshots':0,
        'attachment_only':True,'joined_exit_zero':True,'qualification_claim':False}


def verify_prefix_completion(phase,prefix_report,primary_reports,complete=True):
    """Prefix joins before any primary launch; the primary order is not replaced."""
    assert type(complete) is bool
    assert phase['preparation_order']==[['A0','A']] and phase['order']==[list(x) for x in ORDER]
    receipt=phase['preparation']
    assert receipt['label']=='A0' and receipt['role']=='A'
    assert receipt['process']==prefix_report['process']
    assert receipt['finished_monotonic']==prefix_report['finished_monotonic']
    assert prefix_report['status']=='OBSERVED_PREFIX_DIAGNOSTIC_ONLY'
    assert prefix_report['exit_code']==0 and not prefix_report.get('forced_owned_exit')
    assert not prefix_report.get('unproved_launch') and not prefix_report.get('error') and not prefix_report.get('cleanup_error')
    assert prefix_report['dead']=={'identity':prefix_report['process'],'wait':'WAIT_OBJECT_0','exit_code':0}
    started=finite_monotonic(phase['started_monotonic'])
    deadline=finite_monotonic(phase['deadline_monotonic'])
    assert started<deadline and deadline==started+PHASE_SECONDS
    first=finite_monotonic(prefix_report['started_monotonic'])
    previous=finite_monotonic(prefix_report['finished_monotonic'])
    assert started<=first<=previous<=deadline
    assert prefix_report['phase_deadline_monotonic']==deadline
    assert len(primary_reports)==(len(ORDER) if complete else 0)
    identities={(prefix_report['process']['pid'],prefix_report['process']['creation_filetime'])}
    for expected,report in zip(ORDER,primary_reports):
        assert (report['label'],report['role'])==expected
        first=finite_monotonic(report['started_monotonic'])
        last=finite_monotonic(report['finished_monotonic'])
        assert previous<=first<=last<=deadline
        assert report['phase_deadline_monotonic']==deadline
        identity=report['process'];token=(identity['pid'],identity['creation_filetime'])
        assert token not in identities
        identities.add(token);previous=last
    return {'schema':'original-prefix-before-primary-v1','prefix_joined_before_A1':True,
        'primary_order':[list(x) for x in ORDER],'primary_reports_checked':len(primary_reports),
        'same_single_deadline':True,'no_retry':True,'qualification_claim':False}



def dib_integer(value,lower=0,upper=2**64-1):
    assert type(value) is int and lower<=value<=upper
    return value


def dib_metadata(record,source):
    """Validate literal API metadata without treating every object as a DIB."""
    assert set(record)=={'started_tick_ms','finished_tick_ms','facts'}
    for key in ('started_tick_ms','finished_tick_ms'):dib_integer(record[key])
    assert source['started_tick_ms']<=record['started_tick_ms']<=record['finished_tick_ms']<=source['finished_tick_ms']
    f=record['facts']
    assert set(f)=={'owner_pid','owner_thread','list','image_count','size_result','width','height','image_result',
        'color_bitmap','mask_bitmap_metadata_only','rect','getobject_called','getobject_return','getobject_last_error',
        'sizeof_BITMAP','sizeof_DIBSECTION','bitmap','dib','failure'}
    for key in ('owner_pid','owner_thread','list','color_bitmap','mask_bitmap_metadata_only','getobject_last_error'):
        dib_integer(f[key])
    for key in ('image_count','size_result','width','height','image_result','getobject_return'):
        dib_integer(f[key],-2**31,2**31-1)
    assert f['sizeof_BITMAP']==32 and f['sizeof_DIBSECTION']==104
    assert type(f['getobject_called']) is bool and isinstance(f['failure'],str)
    assert len(f['rect'])==4
    for value in f['rect']:dib_integer(value,-2**31,2**31-1)
    if not f['getobject_called']:
        assert f['getobject_return']==0 and f['bitmap'] is None and f['dib'] is None
    if f['getobject_return']>=32:
        b=f['bitmap'];assert set(b)=={'type','width','height','stride','planes','bits_per_pixel','bits_pointer'}
        for key in ('type','width','height','stride'):dib_integer(b[key],-2**31,2**31-1)
        for key in ('planes','bits_per_pixel'):dib_integer(b[key],0,65535)
        dib_integer(b['bits_pointer'])
    else:assert f['bitmap'] is None
    if f['getobject_return']==104:
        h=f['dib'];assert set(h)=={'header_size','width','height','planes','bits_per_pixel','compression','size_image',
            'x_pels_per_meter','y_pels_per_meter','clr_used','clr_important','masks',
            'section_metadata_only','section_offset_metadata_only'}
        for key in ('width','height','x_pels_per_meter','y_pels_per_meter'):dib_integer(h[key],-2**31,2**31-1)
        for key in ('header_size','compression','size_image','clr_used','clr_important','section_offset_metadata_only'):
            dib_integer(h[key],0,2**32-1)
        for key in ('planes','bits_per_pixel'):dib_integer(h[key],0,65535)
        dib_integer(h['section_metadata_only'])
        assert len(h['masks'])==3
        for value in h['masks']:dib_integer(value,0,2**32-1)
    else:assert f['dib'] is None
    return f


def dib_layout(f,source):
    assert f['failure']==''
    assert f['owner_pid']==source['pid'] and f['owner_thread']==source['thread']
    assert f['list']==source['borrowed_list']>0
    assert 0<=source['image_index']<f['image_count']<=4096
    assert f['size_result']!=0 and f['image_result']!=0
    assert f['color_bitmap']==source['borrowed_color_bitmap']>0 and f['rect']==source['borrowed_rect']
    width,height=source['icon_width'],source['icon_height']
    assert f['width']==width and f['height']==height and 0<width<=64 and 0<height<=64
    assert f['getobject_called'] is True and f['getobject_return']==104
    b,h=f['bitmap'],f['dib']
    assert b['type']==0 and b['width']>0 and b['height']>0 and b['bits_pointer']>0
    assert h['header_size']==40 and h['width']==b['width'] and abs(h['height'])==b['height']
    assert b['planes']==h['planes']==1 and b['bits_per_pixel']==h['bits_per_pixel']==32
    assert h['compression']==0 or h['compression']==3 and h['masks']==[16711680,65280,255]
    assert b['stride']>0 and b['stride']%4==0 and b['stride']>=b['width']*4
    storage=b['stride']*b['height']
    assert storage<=67108864 and h['size_image'] in (0,storage)
    left,top,right,bottom=f['rect']
    assert 0<=left<right<=b['width'] and 0<=top<bottom<=b['height']
    assert right-left==width and bottom-top==height
    assert b['bits_pointer']+storage<=2**64-1
    assert width*height*4<=16384
    return storage


def verify_dib_snapshot(row,source,side,read_file):
    """Real retained-byte verifier; synthetic fixtures use this same function."""
    assert side in DIB_FILES
    assert set(row)=={'schema','stage','status','reason','started_tick_ms','finished_tick_ms','self_process_only',
        'process_id','thread_id','flush','metadata_before','metadata_after','metadata_endpoints_equal',
        'storage_extent_bytes','icon_width','icon_height','row_order','rows','bytes_retained','file',
        'file_write_attempted','file_write_succeeded','file_write_error','fourth_byte_is_not_interpreted_as_alpha',
        'atomic_snapshot_proved','cache_origin_or_writer_proved'}
    assert row['schema']==DIB_SCHEMA and row['self_process_only'] is True
    assert row['process_id']==source['pid'] and row['thread_id']==source['thread']
    assert row['atomic_snapshot_proved'] is False and row['cache_origin_or_writer_proved'] is False
    assert row['fourth_byte_is_not_interpreted_as_alpha'] is True
    assert row['row_order']==DIB_POLICY['raw_order']
    for key in ('started_tick_ms','finished_tick_ms','storage_extent_bytes','icon_width','icon_height','bytes_retained'):
        dib_integer(row[key])
    for key in ('metadata_endpoints_equal','file_write_attempted','file_write_succeeded'):assert type(row[key]) is bool
    assert isinstance(row['reason'],str) and row['reason'] and isinstance(row['file_write_error'],str)
    flush=row['flush'];assert set(flush)=={'called','api_success','last_error','started_tick_ms','finished_tick_ms','scope'}
    assert type(flush['called']) is type(flush['api_success']) is bool
    assert flush['scope']=='calling_UI_thread_only'
    for key in ('last_error','started_tick_ms','finished_tick_ms'):dib_integer(flush[key])
    assert isinstance(row['rows'],list) and len(row['rows'])<=64
    if row['status']=='NOT_REACHED':
        assert row['stage']=='not_reached' and row['reason']=='existing_API_chain_did_not_reach_snapshot'
        assert row['started_tick_ms']==row['finished_tick_ms']==row['storage_extent_bytes']==0
        assert row['icon_width']==row['icon_height']==row['bytes_retained']==0
        assert row['metadata_before'] is row['metadata_after'] is None
        assert not row['rows'] and row['file'] is None and row['file_write_error']==''
        assert not any(row[key] for key in ('metadata_endpoints_equal','file_write_attempted','file_write_succeeded'))
        assert flush=={'called':False,'api_success':False,'last_error':0,'started_tick_ms':0,'finished_tick_ms':0,
            'scope':'calling_UI_thread_only'}
        return {'status':row['status'],'reason':row['reason'],'available':False,'file':None},None
    assert row['status'] in ('AVAILABLE','UNAVAILABLE')
    assert row['stage']==side+'_API_chain'
    assert source['started_tick_ms']<=row['started_tick_ms']<=row['finished_tick_ms']<=source['finished_tick_ms']
    assert row['icon_width']==source['icon_width'] and row['icon_height']==source['icon_height']
    limit=source['started_tick_ms']+1800
    if flush['called']:
        assert row['started_tick_ms']<=flush['started_tick_ms']<limit
        assert flush['started_tick_ms']<=flush['finished_tick_ms']<=row['finished_tick_ms']
    else:
        assert not flush['api_success'] and flush['started_tick_ms']==flush['finished_tick_ms']==flush['last_error']==0
    before=after=None
    if row['metadata_before'] is not None:
        assert flush['called'] and flush['api_success']
        before=dib_metadata(row['metadata_before'],source)
        assert flush['finished_tick_ms']<=row['metadata_before']['started_tick_ms']
    if row['metadata_after'] is not None:
        assert before is not None
        after=dib_metadata(row['metadata_after'],source)
    assert row['metadata_endpoints_equal']==(before is not None and after is not None and before==after)
    previous=row['metadata_before']['finished_tick_ms'] if before is not None else row['started_tick_ms']
    retained=0;storage=None
    if row['rows'] or row['status']=='AVAILABLE':
        assert before is not None
        storage=dib_layout(before,source)
        assert row['storage_extent_bytes']==storage
    failed=False
    for index,item in enumerate(row['rows']):
        assert set(item)=={'logical_y','storage_y','address','requested_bytes','bytes_read','api_success','last_error',
            'started_tick_ms','finished_tick_ms'}
        for key in set(item)-{'api_success'}:dib_integer(item[key])
        assert type(item['api_success']) is bool
        assert item['logical_y']==index<row['icon_height'] and not failed
        b,h=before['bitmap'],before['dib'];left,top,_,_=before['rect']
        y=top+index if h['height']<0 else b['height']-1-(top+index)
        offset=y*b['stride']+left*4
        assert item['storage_y']==y and item['address']==b['bits_pointer']+offset
        assert item['requested_bytes']==row['icon_width']*4<=256
        assert 0<=offset<=storage and item['requested_bytes']<=storage-offset
        assert item['bytes_read']<=item['requested_bytes']
        assert previous<=item['started_tick_ms']<limit
        assert item['started_tick_ms']<=item['finished_tick_ms']<=row['finished_tick_ms']
        previous=item['finished_tick_ms'];retained+=item['bytes_read']
        failed=not item['api_success'] or item['bytes_read']!=item['requested_bytes']
        if failed:
            assert index==len(row['rows'])-1 and row['status']=='UNAVAILABLE' and after is None
            assert row['reason']=='borrowed_RPM_failed_or_partial'
    if after is not None:
        assert not failed and len(row['rows'])==row['icon_height']
        assert previous<=row['metadata_after']['started_tick_ms']
        assert row['metadata_after']['finished_tick_ms']<=row['finished_tick_ms']
    assert row['bytes_retained']==retained<=16384
    raw=None;identity=None
    if row['rows']:
        assert row['file_write_attempted'] is True and row['file']==DIB_FILES[side]
        # Evidence-write failure is retained by the producer and blocks replay;
        # it cannot turn a partial or unread zero buffer into valid pixels.
        assert row['file_write_succeeded'] is True and row['file_write_error']=='','borrowed payload write failed'
        raw=read_file(row['file']);assert len(raw)==retained
        identity=ui.digest(raw)
    else:
        assert row['file'] is None and not row['file_write_attempted'] and not row['file_write_succeeded']
        assert row['file_write_error']==''
    if row['status']=='AVAILABLE':
        assert row['reason']=='complete_observed_endpoints_only' and before is not None and after is not None
        assert dib_layout(after,source)==storage and row['metadata_endpoints_equal'] is True
        assert flush['api_success'] and not failed and len(row['rows'])==row['icon_height']
        assert retained==row['icon_width']*row['icon_height']*4 and raw is not None
        assert row['finished_tick_ms']<limit
    else:assert row['reason']!='complete_observed_endpoints_only'
    return {'status':row['status'],'reason':row['reason'],'available':row['status']=='AVAILABLE',
        'file':row['file'],'file_identity':identity,'bytes_retained':retained,
        'new_UI_thread_flush':flush,'metadata_before':row['metadata_before'],'metadata_after':row['metadata_after'],
        'metadata_endpoints_equal':row['metadata_endpoints_equal'],'read_calls':len(row['rows']),
        'read_failures':[item for item in row['rows'] if not item['api_success'] or item['bytes_read']!=item['requested_bytes']],
        'fourth_byte_is_not_interpreted_as_alpha':True,'atomic_snapshot_proved':False,
        'cache_origin_or_writer_proved':False},raw


def verify_borrowed_color(folder,source):
    packet=source['borrowed_color_dib']
    assert set(packet)=={'before','after','new_UI_thread_flush_calls','API_chain_started_tick_ms',
        'API_chain_finished_tick_ms','atomic_snapshot_proved','cache_origin_or_writer_proved'}
    assert packet['atomic_snapshot_proved'] is False and packet['cache_origin_or_writer_proved'] is False
    for key in ('new_UI_thread_flush_calls','API_chain_started_tick_ms','API_chain_finished_tick_ms'):dib_integer(packet[key])
    facts={};payloads={}
    for side in ('before','after'):
        facts[side],payloads[side]=verify_dib_snapshot(packet[side],source,side,lambda name:(folder/name).read_bytes())
    assert packet['new_UI_thread_flush_calls']==sum(int(packet[side]['flush']['called']) for side in ('before','after'))<=2
    assert source['borrowed_bitmap_pixels_read'] is any(packet[side]['bytes_retained']>0 for side in ('before','after'))
    started,finished=packet['API_chain_started_tick_ms'],packet['API_chain_finished_tick_ms']
    if started:
        assert source['started_tick_ms']<=packet['before']['finished_tick_ms']<=started<=source['finished_tick_ms']
        assert packet['before']['status']!='NOT_REACHED'
    else:assert finished==0 and packet['after']['status']=='NOT_REACHED'
    if finished:
        assert started<=finished<=packet['after']['started_tick_ms']<=source['finished_tick_ms']
        assert packet['after']['status']!='NOT_REACHED'
    if source['status']=='OBSERVED_API_DERIVED_ICON':
        assert started>0 and finished>=started and packet['new_UI_thread_flush_calls']==2
    facts['available_both']=all(facts[side]['available'] for side in ('before','after'))
    facts['endpoint_metadata_equal']=packet['before']['metadata_after'] is not None and packet['after']['metadata_before'] is not None and (
        packet['before']['metadata_after']['facts']==packet['after']['metadata_before']['facts'])
    facts['atomic_snapshot_proved']=False;facts['cache_origin_or_writer_proved']=False
    facts['new_UI_thread_flush_calls']=packet['new_UI_thread_flush_calls']
    if facts['available_both']:
        facts['before_to_after']=representation_difference(payloads['before'],payloads['after'],source['icon_width'],source['icon_height'])
    if source['status']=='OBSERVED_API_DERIVED_ICON':
        owned=(folder/'owned-color.bgrx').read_bytes()
        for side in ('before','after'):
            if facts[side]['available']:
                facts[side+'_to_API_derived_owned']=representation_difference(payloads[side],owned,source['icon_width'],source['icon_height'])
    return facts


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
    assert p['schema'] == SCHEMA
    assert p['baseline_remote_equivalent_descriptive_only'] == BASE_COMMIT and p['baseline_tree'] == BASE_TREE
    assert len(p['baseline_files']) == 877 and p['caret_owner'] == OWNER_IDENTITY
    assert p['caret_policy'] == 'one_current_owner_whole_A0_then_ABBA_phase_persisted-and-runtime'
    assert p['passive_ui_state'] == {'schema':PASSIVE_SCHEMA,'wm_queryuistate':0x129,'spi_getkeyboardcues':0x100a,
        'per_state':['before','after'],'rpc':['before','after'],'no_setters':True,'deadline':'remaining_existing_phase_or_RPC'}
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
    assert p['registry_baseline'] == 'literal_host_entry_ComDlg32_each_process_one_explicit_A0_prefix_no_navigation'
    assert p['observer_representation'] == 'API_DERIVED_NOT_CACHE_SOURCE_TRUTH'
    assert p['borrowed_color_dib'] == DIB_POLICY
    assert p['borrowed_color_stdout'] == {'packets':11,'roles':4,'pairs':6,'tuple_prefix_limit':64,
        'packet_payload_bytes':131072,'total_encoded_bytes':1048576,'payload_identity_before_JSON_parse':True,
        'full_raw_and_replay_retained':True,'large_lists':'explicit_fixed_prefix_and_complete_count_digest_no_hidden_omission'}
    assert p['support_revision'] == {'parent':DIB_PARENT,'parent_tree':DIB_PARENT_TREE,
        'modified_existing_paths':list(PREFIX_MODIFIED_FILES),'tracked_files':883}
    assert p['original_prefix'] == PREFIX_POLICY
    assert p['unchanged_observer_header'] == PREFIX_HEADER_IDENTITY
    assert info(HEADER) == PREFIX_HEADER_IDENTITY
    assert p['deadline_verification'] == 'finite_exact_float_deadline_equals_started_plus_180_and_started_lt_deadline_and_started_le_finished_le_deadline'
    assert p['original_prefix_stdout'] == {'packets':12,'prefix_summaries':1,'prefix_roles':1,'common_pairs':10,
        'inherited_packets_unchanged':11,'packet_payload_bytes':131072,'total_encoded_bytes':1048576,
        'combined_encoded_bytes':2097152,'original_A0_Open2_PNG_bytes':65536,'phase_raw_bytes':65536,
        'full_raw_and_replay_retained':True,'large_lists':'same_explicit_fixed_prefix_and_complete_count_digest'}
    assert p['fpu_policy'] == 'passive_metadata_only_no_change_filter_or_cause'
    assert p['missing_variation'] == 'INCONCLUSIVE_NO_VARIATION_NO_RETRY'
    assert p['new_files'] == list(NEW_FILES)
    assert p['artifact_limits'] == {'files':512,'bytes':512*1024*1024,'file_bytes':64*1024*1024}
    return p


def freeze(require_tracked=True):
    p = check_plan(load(PLAN))
    actual = tracked()
    assert actual['tests/P7CaretEnvironment.py'] == OWNER_IDENTITY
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
    assert os.environ.get('GITHUB_REF_NAME') == 'P7_Shell_Original_Prefix_Observation'
    assert git('rev-parse','HEAD^').decode().strip() == DIB_PARENT
    assert git('rev-parse',DIB_PARENT+'^{tree}').decode().strip() == DIB_PARENT_TREE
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



def verify_passive_packet(record,targets,process,clock,deadline):
    """Validate API transport and attribution; no state value selects a frame."""
    assert record['schema']==PASSIVE_SCHEMA and record['clock']==clock
    assert record['status']=='COMPLETE_PASSIVE_READ' and 'error' not in record
    assert record['process']==process and record['no_setters'] is True
    assert record['zero_ui_state_is_valid'] is True and record['deadline']==deadline
    assert type(record['started']) in (int,float) and type(record['finished']) in (int,float)
    assert record['started']<=record['finished']<deadline
    assert [row['name'] for row in record['queries']]==[row['name'] for row in targets]
    prior=record['started']
    scale=1000 if clock=='monotonic_seconds' else 1
    for row,target in zip(record['queries'],targets):
        assert 'error' not in row
        assert row['hwnd']==target['hwnd'] and row['class']==target['class'] and row['id']==target['id']
        for side in ('before','after'):
            identity=row[side]
            assert identity['hwnd']==target['hwnd']
            assert identity['is_window_before'] is True and identity['is_window_after'] is True
            assert type(identity['thread']) is int and identity['thread']>0 and identity['pid']==process['pid']
        assert row['before']['thread']==row['after']['thread']
        assert prior<=row['started']<=row['call_started']<=row['call_finished']<=row['finished']<=record['finished']
        assert type(row['timeout_ms']) is int and 0<row['timeout_ms']<=(deadline-row['call_started'])*scale
        assert row['message']==0x129 and row['wparam']==row['lparam']==0 and row['send_flags']==2
        assert type(row['transport_result']) is int and row['transport_result']!=0 and row['transport_succeeded'] is True
        result=row['result'];assert type(result) is int and 0<=result<2**64
        assert row['hide_focus'] is bool(result&1) and row['hide_accelerators'] is bool(result&2)
        assert row['active'] is bool(result&4) and row['unknown_bits']==result&~7
        assert type(row['last_error']) is int
        prior=row['finished']
    spi=record['keyboard_cues']
    assert spi['action']==0x100a and spi['ui_param']==spi['flags']==0
    assert prior<=spi['started']<=spi['finished']<=record['finished']
    assert type(spi['api_result']) is int and spi['api_result']!=0 and spi['success'] is True
    assert type(spi['value']) is int and -(2**31)<=spi['value']<2**31
    assert spi['value_valid'] is True and spi['value_is_true'] is bool(spi['value'])
    assert type(spi['last_error']) is int
    return record


def passive_targets(frame,window,metadata):
    targets=[{'name':'frame','hwnd':frame}]
    if window!=frame:
        assert metadata['window']['hwnd']==window and metadata['owner_hwnd']==frame
        targets.append({'name':'dialog','hwnd':window})
        for name,kind,identifier in [('filename-label','Static',1090),('open-button','Button',1)]:
            matches=[row for row in metadata['children'] if row['class']==kind and row['id']==identifier and row['visible']]
            assert len(matches)==1,('passive query target metadata',name,len(matches))
            targets.append({'name':name,'hwnd':matches[0]['hwnd']})
    return targets


class DiagnosticProbe(ordinary.ExternalProbe):
    def __init__(self,*args,deadline,**kwargs):
        self.phase_deadline=deadline
        super().__init__(*args,**kwargs)
        self.get_pixel=self.g.api(self.gdi,'GetPixel',self.W.DWORD,self.W.HDC,self.C.c_int,self.C.c_int)
        self.system_parameters=self.g.api(self.gui_thread_library,'SystemParametersInfoW',self.W.BOOL,
            self.W.UINT,self.W.UINT,self.W.LPVOID,self.W.UINT)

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


    def passive_state(self,frame,window,name,side,metadata):
        C,W,g=self.C,self.W,self.g
        record={'schema':PASSIVE_SCHEMA,'clock':'monotonic_seconds','status':'FAIL_PASSIVE_READ',
            'process':self.report['process'],'no_setters':True,'zero_ui_state_is_valid':True,
            'state':name,'boundary':side,'sequence':self.sequence,'frame_hwnd':frame,'target_hwnd':window,
            'started':time.monotonic(),'deadline':self.phase_deadline,'queries':[],'keyboard_cues':None}
        self.report.setdefault('passive_ui_state',[]).append(record)
        try:
            self.alive()
            for target in passive_targets(frame,window,metadata):
                handle=target['hwnd']
                row={**target,'started':time.monotonic(),'before':self.metadata_identity(handle)}
                record['queries'].append(row)
                self.own(handle)
                buffer=C.create_unicode_buffer(1024);C.set_last_error(0)
                count=int(g.klass(handle,buffer,len(buffer)))
                row['class_read']={'result':count,'last_error':C.get_last_error()}
                assert 0<count<len(buffer)
                row['class']=buffer.value;row['id']=int(g.controlid(handle))
                self.alive()
                row['call_started']=time.monotonic()
                remaining=self.phase_deadline-row['call_started']
                timeout=int(remaining*1000);assert timeout>0,'remaining passive query phase budget'
                value=g.P();C.set_last_error(0)
                returned=int(g.send(handle,0x129,0,0,2,timeout,C.byref(value)))
                error=C.get_last_error()
                result=int(value.value)
                row.update(call_finished=time.monotonic(),timeout_ms=timeout,message=0x129,wparam=0,lparam=0,
                    send_flags=2,transport_result=returned,transport_succeeded=bool(returned),
                    last_error=error,result=result,hide_focus=bool(result&1),
                    hide_accelerators=bool(result&2),active=bool(result&4),unknown_bits=result&~7)
                row['after']=self.metadata_identity(handle)
                row['finished']=time.monotonic()
                # Zero message result is valid; only the separate transport can fail.
                assert returned,('WM_QUERYUISTATE transport failed',target['name'],error)
                self.alive()
            spi={'action':0x100a,'ui_param':0,'flags':0,'started':time.monotonic()}
            record['keyboard_cues']=spi
            self.alive()
            value=W.BOOL();C.set_last_error(0)
            returned=int(self.system_parameters(0x100a,0,C.byref(value),0))
            error=C.get_last_error()
            spi.update(finished=time.monotonic(),api_result=returned,success=bool(returned),
                last_error=error,value=int(value.value),value_valid=bool(returned),
                value_is_true=bool(value.value) if returned else None)
            assert returned,('SPI_GETKEYBOARDCUES failed',error)
            self.alive()
            record['status']='COMPLETE_PASSIVE_READ'
        except BaseException:
            record['error']=traceback.format_exc()
            raise
        finally:
            record['finished']=time.monotonic()
            save(self.folder/'report.json',self.report)

    def capture_with_passive(self,frame,window,name,metadata=None):
        self.passive_state(frame,window,name,'before',metadata)
        super().capture(window,name)
        self.passive_state(frame,window,name,'after',metadata)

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
            p.capture_with_passive(frame,frame,'frame-before')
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
                p.capture_with_passive(frame,window,f'open-{index}-initial',metadata)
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
                    p.capture_with_passive(frame,window,'open-2-after-diagnostic',metadata)
                p.press(window,2)
                g.wait(lambda:not g.iswindow(window) and g.enabled(frame),'ordinary Cancel completed',
                       min(10,max(.01,deadline-time.monotonic())))
                action.update(cancel=2,is_window_after=bool(g.iswindow(window)),finished_monotonic=time.monotonic())
                assert action['is_window_after'] is False
                save(folder/'report.json',report)
            p.capture_with_passive(frame,frame,'frame-after')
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


def prefix_observation(out,executable,baseline,deadline,profile):
    import ctypes as C
    import P122RuntimeBaseline as g
    label,role='A0','A'
    folder=out/'preparation'/label
    folder.mkdir(parents=True)
    for name in ('records','bgrx','source'): (folder/name).mkdir()
    work=out/'workspace';registry=shell.Registry()
    report={'schema':SCHEMA,'scope':SCOPE,'status':'FAIL','label':label,'role':role,
        'mode':'shell-icon-original-prefix-A0','preparation_only':True,
        'getpixel_calls':0,'source_pixel_reads':0,'observer_additions':True,'never_release_product':True,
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
            p.capture_with_passive(frame,frame,'frame-before')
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
                p.capture_with_passive(frame,window,f'open-{index}-initial',metadata)
                basis=toolbar_basis(metadata,report['states'][f'open-{index}-initial']['state'])
                try:
                    shell.assert_input_folder(report['states'][f'open-{index}-initial']['state'],work/'inputs')
                except AssertionError as error:
                    report['environment_inconclusive']={'reason':'ordinary_initial_folder_differs',
                        'open_index':index,'state':f'open-{index}-initial','expected_inputs':str(work/'inputs')}
                    raise AssertionError('prefix initial folder differs; no navigation, relaunch or primary launch') from error
                p.press(window,2)
                g.wait(lambda:not g.iswindow(window) and g.enabled(frame),'ordinary Cancel completed',
                       min(10,max(.01,deadline-time.monotonic())))
                action.update(cancel=2,is_window_after=bool(g.iswindow(window)),finished_monotonic=time.monotonic())
                assert action['is_window_after'] is False
                save(folder/'report.json',report)
            p.capture_with_passive(frame,frame,'frame-after')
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
        assert len(report['states'])==4 and p.sequence==12
        assert not (folder/'getpixel-before-source.json').exists()
        assert {path.name for path in (folder/'source').iterdir()}=={'attachment.json'}
        report['status']='OBSERVED_PREFIX_DIAGNOSTIC_ONLY'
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
        'started_monotonic':started,'deadline_monotonic':deadline,'results':[],'failures':[],
        'preparation_order':[['A0','A']],'preparation':None}
    try:
        assert type(old_blink) is int and old_blink==caret_environment.INFINITE, 'actual prelaunch owned caret interval'
        assert g.setcursor(0,0)
        # One fixed original-only process; any exception exits before A1.
        prefix=prefix_observation(out,out/built['roles']['A']['exe_path'],baseline,deadline,profile)
        prefix_folder=out/'preparation/A0'
        source_inventory={path.name:info(path) for path in (prefix_folder/'source').iterdir() if path.is_file()}
        result['prefix_admission']=verify_prefix_contract(prefix,built['roles']['A']['exe'],profile,
            load(out/'environment/data-before.json'),source_inventory)
        result['preparation']={'label':'A0','role':'A','report':info(prefix_folder/'report.json'),
            'process':prefix['process'],'finished_monotonic':prefix['finished_monotonic']}
        assert load(prefix_folder/'report.json')==prefix
        result['prefix_before_primary']=verify_prefix_completion(result,prefix,[],complete=False)
        g.erase(g.REG)
        assert seed_profile(work)==profile
        save(out/'phase.json',result)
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
        result['prefix_completed_cohort']=verify_prefix_completion(result,prefix,
            [load(out/'observations'/label/'report.json') for label,_ in ORDER])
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
        try:
            result['deadline_validation']=verify_phase_deadline(result)
        except Exception:
            result['deadline_validation_error']=traceback.format_exc()
            result.setdefault('error',result['deadline_validation_error'])
            result['status']='FAIL_FIXED_DIAGNOSTIC_PHASE'
        save(out/'phase.json',result)
        assert 'deadline_validation_error' not in result, 'exact phase deadline validation failed'
        assert result['caret_restored'] and result['cursor_restored']
        assert result['caret_before']==result['caret_end']==caret_environment.INFINITE, 'actual phase boundary getters'



def caret_context():
    return {'scope':SCOPE,'schema':SCHEMA,'binding':binding(),'base_commit':BASE_COMMIT,
        'phase':'one_fixed_original_A0_then_ABBA_observer_phase','order':[list(row) for row in ORDER],
        'preparation_order':[['A0','A']],'single_deadline_includes_preparation':True,
        'ordinary_full_18_mode_qualification':False,'policy':'persisted-and-runtime'}


def diagnostic_runner_proof(out,result):
    assert result['launch_attempted'] is True and result['runner_joined'] is True
    identity=result['runner_identity']
    cleanup=shell.desktop_cleanup(out/'desktop.jsonl',identity)
    assert result['desktop_cleanup']==cleanup and result['desktop']==info(out/'desktop.jsonl')
    proof={'state':'DRAINED','launch_attempted':True,'joined':True,
        'runner_identity':identity,'runner_dead':result['runner_dead'],
        'runner_return_code':result['runner_return_code'],'desktop':result['desktop'],
        'desktop_cleanup':cleanup,'outer_forced_runner_exit':result.get('outer_forced_runner_exit',False)}
    caret_environment.validate_runner_proof(proof)
    return proof


class DiagnosticCaretGate:
    """One actual held runner; a failed or uncertain launch cannot authorize writes."""
    def __init__(self,out,registry,result):
        self.out,self.registry,self.result=out,registry,result
        self.sid=registry.sid
        self.safe=True
        self.process=None
        self.attempted=False

    def proof(self):
        assert self.safe, 'actual diagnostic descendant drain is unproved'
        if not self.attempted:
            assert self.process is None and not self.result.get('launch_attempted')
            return {'state':'NO_LAUNCH_ATTEMPTED'}
        return diagnostic_runner_proof(self.out,self.result)

    def launch(self,command,log):
        assert self.safe and not self.attempted and self.process is None
        # A journal-write failure is still a proved no-launch operation.
        self.result['launch_attempted']=False
        save(self.out/'native.json',self.result)
        self.safe=False
        self.attempted=True
        self.result['launch_attempted']=True
        self.process=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT)
        self.result['runner_identity']=self.registry.process(self.process)
        save(self.out/'native.json',self.result)
        return self.process

    def drain(self):
        try:
            if self.process is not None:
                if self.process.poll() is None:
                    self.process.kill()
                    self.process.wait(timeout=15)
                    self.result['outer_forced_runner_exit']=True
                dead=self.registry.dead(self.process)
                self.result['runner_dead']=dead
                assert dead['identity']==self.result['runner_identity'] and dead['wait']=='WAIT_OBJECT_0'
                if 'runner_return_code' in self.result:
                    assert dead['exit_code']==self.result['runner_return_code']
                else:
                    self.result['runner_return_code']=dead['exit_code']
                self.result['runner_joined']=True
                self.result['desktop_cleanup']=shell.desktop_cleanup(
                    self.out/'desktop.jsonl',self.result['runner_identity'])
                self.result['desktop']=info(self.out/'desktop.jsonl')
                diagnostic_runner_proof(self.out,self.result)
                self.safe=True
            elif self.attempted:
                self.result['unproved_launch']=True
                raise AssertionError('attempted runner launch has no held process handle')
            else:
                assert self.safe
        except BaseException:
            self.safe=False
            self.result['cleanup_proof_error']=traceback.format_exc()
            raise
        finally:
            save(self.out/'native.json',self.result)


def native(out):
    freeze();bound=binding(True)
    assert not out.exists();out.mkdir(parents=True)
    result={'scope':SCOPE,'status':'FAIL_DIAGNOSTIC_EXECUTION','binding':bound,
            'release_ready':False,'never_release_product':True,'out_path':str(out)}
    gate=None;profile_created=False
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
        gate=DiagnosticCaretGate(out,registry,result)
        assert gate.sid==baseline['sid']
        result['caret_context']=caret_context()
        with caret_environment.CaretEnvironmentOwner(env/'caret','persisted-and-runtime',
                gate,result['caret_context']) as owner:
            owner.apply()
            owner.boundary('before-phase')
            try:
                with (out/'controller.log').open('xb') as log:
                    process=gate.launch(command,log)
                    result['runner_return_code']=process.wait(timeout=210)
                if result['runner_return_code']==2 and load(out/'phase.json')['status']=='ENVIRONMENT_INCONCLUSIVE':
                    result['status']='ENVIRONMENT_INCONCLUSIVE'
                    result['environment_inconclusive']=load(out/'phase.json')['environment_inconclusive']
                    shell.desktop_cleanup(out/'desktop.jsonl',result['runner_identity'])
                else:
                    assert result['runner_return_code']==0
                    shell.desktop_cleanup(out/'desktop.jsonl',result['runner_identity'],successful=True)
                    result['status']='COMPLETE_FIXED_DIAGNOSTIC_EXECUTION'
            finally:
                gate.drain()
                owner.boundary('after-phase')
    except EnvironmentInconclusive:
        result['status']='ENVIRONMENT_INCONCLUSIVE'
        result['error']=traceback.format_exc()
    except Exception:
        result['status']='FAIL_DIAGNOSTIC_EXECUTION'
        result['error']=traceback.format_exc()
    finally:
        safe=gate is None or gate.safe
        caret_path=out/'environment/caret/owner.json'
        if caret_path.exists():
            result['caret_owner']=info(caret_path)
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
    for directory in ('environment','workspace','observations','preparation'):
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
    if result.get('launch_attempted'):
        assert result['caret_context']==caret_context()
        assert result['caret_owner']==info(out/'environment/caret/owner.json')
        proof=diagnostic_runner_proof(out,result)
        receipt=caret_environment.verify_receipt(out/'environment/caret','persisted-and-runtime',caret_context(),proof)
        assert receipt['sid']==host['sid']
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


def verify_diagnostic_caret(report):
    """Current generic getter contract plus the one diagnostic initial frame."""
    preparations = report['external_capture_environment']
    assert preparations, 'missing actual per-capture caret preparations'
    for row in preparations:
        assert type(row['caret_before']) is int and type(row['caret_after']) is int
        assert row['caret_before'] == row['caret_after'] == caret_environment.INFINITE
        assert row['set_succeeded'] is True and row['focus_preserved'] is True
    initial = report.get('external_environment_preparation', [])
    assert report['schema'] == SCHEMA and report['scope'] == SCOPE
    assert (report['label'], report['role']) in ORDER
    assert report['mode'] == 'shell-icon-boundary-' + report['label']
    assert len(initial) == 1
    row = initial[0]
    state = report['states']['frame-before']
    assert len(state['samples']) == 3
    pids = set()
    for sample in state['samples']:
        match = re.fullmatch(r'records/p7-desktop-(\d{6})\.bin', sample['file'])
        assert match
        scene = report['desktop_capture_scenes'][str(int(match[1]))]
        pids.add(scene['before']['process_pid'])
        assert scene['before']['process_pid'] == scene['after']['process_pid']
    assert type(row['pid']) is int and row['pid'] > 0 and pids == {row['pid']} == {report['process']['pid']}
    assert row['window_class'] == state['state']['window']['class']
    assert row['phase'] == 'ordinary_initial_focus_only'
    assert row['ordinary_pane_cycle'] is True and row['focus_preserved'] is True
    assert type(row['caret_before']) is int and type(row['caret_after']) is int
    assert row['caret_before'] == row['caret_after'] == caret_environment.INFINITE


def verify_diagnostic_scenes(folder, report):
    """Bind every retained RGB surface to the observed isolated desktop."""
    verify_diagnostic_caret(report)
    captures = {}
    def visit(value):
        if isinstance(value, dict):
            name = value.get('file')
            if isinstance(name, str) and name.startswith('records/p7-desktop-'):
                match = re.fullmatch(r'records/p7-desktop-(\d{6})\.bin', name)
                assert match and 'raw' in value
                sequence = str(int(match[1]))
                assert sequence not in captures or captures[sequence] == value
                captures[sequence] = value
            for item in value.values(): visit(item)
        elif isinstance(value, list):
            for item in value: visit(item)
    visit(report)
    stable = {sample['file'] for state in report['states'].values() for sample in state['samples']}
    repainted = set(stable)
    for attempts in report.get('common_dialog_readiness', {}).values():
        stable.update(sample['file'] for sample in attempts[-3:])
        repainted.update(sample['file'] for sample in attempts)
    scenes = report['desktop_capture_scenes']
    preparations = report['external_capture_environment']
    environment = {str(row['sequence']): row for row in preparations}
    assert len(environment) == len(preparations), 'exactly one caret preparation per actual surface'
    assert captures and scenes.keys() == captures.keys() == environment.keys()
    assert {path.name for path in (folder / 'records').iterdir()} == {
        Path(sample['file']).name for sample in captures.values()}
    for sequence, sample in captures.items():
        raw = (folder / sample['file']).read_bytes()
        decode(raw)
        assert ui.digest(raw) == sample['raw']
        scene = scenes[sequence]
        preparation = environment[sequence]
        assert preparation['pid'] == scene['before']['process_pid']
        assert preparation['target_hwnd'] == scene['before']['target_hwnd']
        expected_phase = 'static_after_redraw' if sample['file'] in repainted else 'live_without_redraw'
        assert preparation['phase'] == expected_phase
        assert preparation['set_succeeded'] and preparation['caret_after'] == 0xffffffff
        assert preparation['focus_preserved']
        if sample['file'] in stable: assert scene['before'] == scene['after']
        for side in ('before', 'after'):
            observed = scene[side]
            assert observed['caret_interval'] == 0xffffffff
            pid, target = observed['process_pid'], observed['target_hwnd']
            assert isinstance(pid, int) and pid > 0 and isinstance(target, int) and target > 0
            assert pid == scene['before']['process_pid'] and target == scene['before']['target_hwnd']
            windows = observed['visible_windows']
            assert windows and len({row['hwnd'] for row in windows}) == len(windows)
            assert all(row['pid'] == pid and row['thread'] > 0 for row in windows)
            targets = [row for row in windows if row['hwnd'] == target]
            assert len(targets) == 1 and targets[0]['minimized'] == observed['observed_minimized']
            foreground = observed['foreground']
            assert (observed['observed_minimized'] and not foreground['hwnd']) or foreground.get('pid') == pid
            state = sample.get(side)
            if state is not None:
                verify_surface(raw, state)
                assert targets[0]['rect'] == state['window']['rect']
                assert targets[0]['class'] == state['window']['class']


def verify_captures(folder,report,complete=True):
    from PIL import Image
    verify_diagnostic_scenes(folder,report)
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
    verify_external_passive(folder,report,names)
    return surfaces


def verify_prefix_caret(report):
    """Current generic getter contract plus the one diagnostic initial frame."""
    preparations = report['external_capture_environment']
    assert preparations, 'missing actual per-capture caret preparations'
    for row in preparations:
        assert type(row['caret_before']) is int and type(row['caret_after']) is int
        assert row['caret_before'] == row['caret_after'] == caret_environment.INFINITE
        assert row['set_succeeded'] is True and row['focus_preserved'] is True
    initial = report.get('external_environment_preparation', [])
    assert report['schema'] == SCHEMA and report['scope'] == SCOPE
    assert report['label']=='A0' and report['role']=='A' and report['preparation_only'] is True
    assert report['mode'] == 'shell-icon-original-prefix-A0'
    assert len(initial) == 1
    row = initial[0]
    state = report['states']['frame-before']
    assert len(state['samples']) == 3
    pids = set()
    for sample in state['samples']:
        match = re.fullmatch(r'records/p7-desktop-(\d{6})\.bin', sample['file'])
        assert match
        scene = report['desktop_capture_scenes'][str(int(match[1]))]
        pids.add(scene['before']['process_pid'])
        assert scene['before']['process_pid'] == scene['after']['process_pid']
    assert type(row['pid']) is int and row['pid'] > 0 and pids == {row['pid']} == {report['process']['pid']}
    assert row['window_class'] == state['state']['window']['class']
    assert row['phase'] == 'ordinary_initial_focus_only'
    assert row['ordinary_pane_cycle'] is True and row['focus_preserved'] is True
    assert type(row['caret_before']) is int and type(row['caret_after']) is int
    assert row['caret_before'] == row['caret_after'] == caret_environment.INFINITE



def verify_prefix_scenes(folder, report):
    """Bind every retained RGB surface to the observed isolated desktop."""
    verify_prefix_caret(report)
    captures = {}
    def visit(value):
        if isinstance(value, dict):
            name = value.get('file')
            if isinstance(name, str) and name.startswith('records/p7-desktop-'):
                match = re.fullmatch(r'records/p7-desktop-(\d{6})\.bin', name)
                assert match and 'raw' in value
                sequence = str(int(match[1]))
                assert sequence not in captures or captures[sequence] == value
                captures[sequence] = value
            for item in value.values(): visit(item)
        elif isinstance(value, list):
            for item in value: visit(item)
    visit(report)
    stable = {sample['file'] for state in report['states'].values() for sample in state['samples']}
    repainted = set(stable)
    for attempts in report.get('common_dialog_readiness', {}).values():
        stable.update(sample['file'] for sample in attempts[-3:])
        repainted.update(sample['file'] for sample in attempts)
    scenes = report['desktop_capture_scenes']
    preparations = report['external_capture_environment']
    environment = {str(row['sequence']): row for row in preparations}
    assert len(environment) == len(preparations), 'exactly one caret preparation per actual surface'
    assert captures and scenes.keys() == captures.keys() == environment.keys()
    assert {path.name for path in (folder / 'records').iterdir()} == {
        Path(sample['file']).name for sample in captures.values()}
    for sequence, sample in captures.items():
        raw = (folder / sample['file']).read_bytes()
        decode(raw)
        assert ui.digest(raw) == sample['raw']
        scene = scenes[sequence]
        preparation = environment[sequence]
        assert preparation['pid'] == scene['before']['process_pid']
        assert preparation['target_hwnd'] == scene['before']['target_hwnd']
        expected_phase = 'static_after_redraw' if sample['file'] in repainted else 'live_without_redraw'
        assert preparation['phase'] == expected_phase
        assert preparation['set_succeeded'] and preparation['caret_after'] == 0xffffffff
        assert preparation['focus_preserved']
        if sample['file'] in stable: assert scene['before'] == scene['after']
        for side in ('before', 'after'):
            observed = scene[side]
            assert observed['caret_interval'] == 0xffffffff
            pid, target = observed['process_pid'], observed['target_hwnd']
            assert isinstance(pid, int) and pid > 0 and isinstance(target, int) and target > 0
            assert pid == scene['before']['process_pid'] and target == scene['before']['target_hwnd']
            windows = observed['visible_windows']
            assert windows and len({row['hwnd'] for row in windows}) == len(windows)
            assert all(row['pid'] == pid and row['thread'] > 0 for row in windows)
            targets = [row for row in windows if row['hwnd'] == target]
            assert len(targets) == 1 and targets[0]['minimized'] == observed['observed_minimized']
            foreground = observed['foreground']
            assert (observed['observed_minimized'] and not foreground['hwnd']) or foreground.get('pid') == pid
            state = sample.get(side)
            if state is not None:
                verify_surface(raw, state)
                assert targets[0]['rect'] == state['window']['rect']
                assert targets[0]['class'] == state['window']['class']



def verify_prefix_captures(folder,report,complete=True):
    from PIL import Image
    verify_prefix_scenes(folder,report)
    names=list(report['states'])
    assert names==list(PREFIX_STATE_NAMES[:len(names)]) and (len(names)==4 if complete else 0<len(names)<=3)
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
    verify_external_passive(folder,report,names)
    return surfaces



def verify_prefix(out,built,host,profile,expected_data):
    folder=out/'preparation/A0'
    report=load(folder/'report.json')
    source_inventory={path.name:info(path) for path in (folder/'source').iterdir() if path.is_file()}
    assert {path.name for path in (folder/'source').iterdir()}==set(source_inventory)
    facts=verify_prefix_contract(report,built['roles']['A']['exe'],profile,expected_data,source_inventory)
    assert (folder/'stdout.bin').read_bytes()==(folder/'stderr.bin').read_bytes()==b''
    assert not (folder/'getpixel-before-source.json').exists()
    _,restored=verify_restoration(folder/'registry-start',host,report['registry_start'])
    attachment=load(folder/'source/attachment.json')
    assert report['attachment']==info(folder/'source/attachment.json')
    assert attachment['schema']=='shell-icon-boundary-attachment-v1'
    assert attachment['pid']==report['process']['pid'] and attachment['creation_filetime']==report['process']['creation_filetime']
    assert attachment['request_message']==MESSAGE and attachment['observer_additions'] is True
    assert attachment['never_release_product'] is True
    raw=verify_prefix_captures(folder,report)
    assert attachment['frame_hwnd']==report['desktop_capture_scenes']['0']['before']['target_hwnd']
    for index,action in enumerate(report['actions'],1):
        name=f'open-{index}-initial'
        shell.assert_input_folder(report['states'][name]['state'],report['cwd'])
        for sequence in range(index*3,(index+1)*3):
            assert report['desktop_capture_scenes'][str(sequence)]['before']['target_hwnd']==action['hwnd']
        verify_open_metadata(folder,report,index)
    assert report['states']['frame-before']['state']==report['states']['frame-after']['state']
    assert raw['frame-before']==raw['frame-after']
    facts.update(report=info(folder/'report.json'),attachment=report['attachment'],
        passive_UI_state=report['passive_ui_state'],source_inventory=source_inventory,
        original_source_read=False,process_history_factor_only=True)
    return {'report':report,'raw':raw,'restored':restored,'facts':facts}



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



def expected_passive_targets(folder,report,name):
    attachment=load(folder/'source/attachment.json')
    frame=attachment['frame_hwnd']
    if name in ('frame-before','frame-after'):
        state=report['states'][name]['state']['window']
        return [{'name':'frame','hwnd':frame,'class':state['class'],'id':state['id']}]
    index=1 if name=='open-1-initial' else 2
    path=folder/f'metadata-readiness-open-{index}.json'
    readiness=load(path)
    action=report['actions'][index-1]
    assert info(path)==action['metadata_readiness']
    metadata=verify_metadata_readiness(readiness,report['process'],frame,action['hwnd'],report['phase_deadline_monotonic'])
    facts={row['hwnd']:row for row in [metadata['frame'],metadata['window'],*metadata['children']]}
    return [{**target,'class':facts[target['hwnd']]['class'],'id':facts[target['hwnd']]['id']}
        for target in passive_targets(frame,action['hwnd'],metadata)]


def verify_external_passive(folder,report,names):
    rows=report['passive_ui_state']
    assert [(row['state'],row['boundary']) for row in rows]==[(name,side) for name in names for side in ('before','after')]
    attachment=load(folder/'source/attachment.json')
    previous=report['started_monotonic']
    for ordinal,name in enumerate(names):
        targets=expected_passive_targets(folder,report,name)
        before,after=rows[ordinal*2:ordinal*2+2]
        for side,record,sequence in [('before',before,ordinal*3),('after',after,ordinal*3+3)]:
            assert record['state']==name and record['boundary']==side and record['sequence']==sequence
            assert record['frame_hwnd']==attachment['frame_hwnd']
            target=targets[0]['hwnd'] if len(targets)==1 else targets[1]['hwnd']
            assert record['target_hwnd']==target
            verify_passive_packet(record,targets,report['process'],'monotonic_seconds',report['phase_deadline_monotonic'])
            assert all(row['before']['thread']==row['after']['thread']==attachment['thread'] for row in record['queries'])
        first=report['desktop_capture_times'][str(ordinal*3)]
        last=report['desktop_capture_times'][str(ordinal*3+2)]
        assert previous<=before['started']<=before['finished']<=first['started_monotonic']
        assert last['finished_monotonic']<=after['started']<=after['finished']<=report['finished_monotonic']
        for index in range(ordinal*3,ordinal*3+3):
            scene=report['desktop_capture_scenes'][str(index)]
            assert scene['before']['target_hwnd']==scene['after']['target_hwnd']==before['target_hwnd']
        previous=after['finished']
    return rows


def verify_rpc_passive(folder,report,source):
    targets=expected_passive_targets(folder,report,'open-2-initial')
    previous=source['started_tick_ms']
    for name in ('passive_before','passive_after'):
        row=source[name]
        verify_passive_packet(row,targets,report['process'],'GetTickCount64_ms',source['started_tick_ms']+1800)
        assert previous<=row['started']<=row['finished']<=source['finished_tick_ms']
        assert all(query['before']['thread']==query['after']['thread']==source['thread'] for query in row['queries'])
        previous=row['finished']
    return {name:source[name] for name in ('passive_before','passive_after')}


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
    assert source['schema']=='shell-icon-boundary-source-borrowed-color-v3'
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
    verify_rpc_passive(folder,report,source)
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
    required={'attachment.json','source.json','owned-color.bgrx','owned-mask.bits','render-black.bgrx','render-white.bgrx'}
    allowed=required|set(DIB_FILES.values())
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
        assert required<=set(source_files) and source['reason']=='complete'
        assert source['finished_tick_ms']-source['started_tick_ms']<1800
        assert source['representation']=='API_DERIVED_NOT_CACHE_SOURCE_TRUTH'
        assert type(source['borrowed_bitmap_pixels_read']) is bool and source['geticon_flags']==1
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
    dib_facts=verify_borrowed_color(folder/'source',source)
    expected_dib={row['file'] for row in source['borrowed_color_dib'].values()
        if isinstance(row,dict) and row.get('file_write_attempted') is True}
    assert set(source_files)&set(DIB_FILES.values())==expected_dib
    return source,readback,source_files,dib_facts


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
    source,readback,source_files,dib_facts=verify_source(folder,report)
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
        'FPU_is_metadata_only':True,'capture_samples':15,'ordinary_Open_Cancel':2,
        'passive_UI_state':report['passive_ui_state'],
        'passive_RPC_UI_state':{name:source[name] for name in ('passive_before','passive_after')},
        'passive_values_are_not_causal_proof_or_selection_criteria':True,
        'borrowed_color_dib':dib_facts}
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
    assert type(phase_record['caret_before']) is int and type(phase_record['caret_end']) is int
    assert phase_record['caret_before']==phase_record['caret_end']==caret_environment.INFINITE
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


def compare_all_common_states(records):
    """All ten pairs, four complete common scenes; no A0 source image is invented."""
    expected=['A0',*[label for label,_ in ORDER]]
    assert list(records)==expected
    pairs=[]
    for one,two in itertools.combinations(expected,2):
        left,right=records[one],records[two]
        pair={'first':one,'second':two,'states':{},
            'folder_view_registry_start_equal':all(left['restored']['trees'][key]==right['restored']['trees'][key] for key in shell.VIEWS),
            'source_RPC_in_protocol_for_first':one!='A0','source_RPC_in_protocol_for_second':two!='A0',
            'classification':'literal_observation_only','qualification_claim':False,'causal_claim':False}
        for name in PREFIX_STATE_NAMES:
            a,b=left['report']['states'][name]['state'],right['report']['states'][name]['state']
            pair['states'][name]={'controls_equal':ui.contract(a,left['report']['role']=='A')==ui.contract(b,right['report']['role']=='A'),
                'full_RGB':pixel_difference(left['raw'][name][20:],right['raw'][name][20:],1024,768)}
        pairs.append(pair)
    assert len(pairs)==10 and sum(len(row['states']) for row in pairs)==40
    return pairs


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
            if native_record['environment_inconclusive']['reason']!='prior_JPEGsnoop_CommonDialog_history':
                profile=load(out/'environment/accepted-profile.json')
                data=load(out/'environment/data-before.json')
                phase_record=load(out/'phase.json')
                result['deadline_validation']=verify_phase_deadline(phase_record)
                assert phase_record['deadline_validation']==result['deadline_validation']
                prefix=verify_prefix(out,built,host,profile,data)
                prefix_report=prefix['report']
                assert phase_record['preparation']=={'label':'A0','role':'A',
                    'report':info(out/'preparation/A0/report.json'),'process':prefix_report['process'],
                    'finished_monotonic':prefix_report['finished_monotonic']}
                assert phase_record['prefix_before_primary']==verify_prefix_completion(
                    phase_record,prefix_report,[],complete=False)
                assert all(prefix_report['finished_monotonic']<=load(out/'observations'/label/'report.json')['started_monotonic']
                    for label,_ in ORDER if (out/'observations'/label/'report.json').is_file())
                result['preparation']=prefix['facts']
                result['environment']['primary_product_launches']=result['environment']['product_launches']
                result['environment']['product_launches']+=1
                result['environment']['retained_surfaces_total']+=12
            else:
                assert not (out/'preparation').exists()
            result['status']='ENVIRONMENT_INCONCLUSIVE'
            return result
        assert native_record['runner_return_code']==0
        desktop=shell.desktop_cleanup(out/'desktop.jsonl',native_record['runner_identity'],successful=True)
        phase_record=load(out/'phase.json')
        assert phase_record['binding']==binding() and phase_record['status']=='COMPLETE_FIXED_DIAGNOSTIC_PHASE'
        assert phase_record['order']==[list(row) for row in ORDER] and phase_record['failures']==[]
        result['deadline_validation']=verify_phase_deadline(phase_record)
        assert phase_record['deadline_validation']==result['deadline_validation']
        assert 'deadline_validation_error' not in phase_record
        assert phase_record['caret_restored'] and phase_record['cursor_restored']
        assert type(phase_record['caret_before']) is int and type(phase_record['caret_end']) is int
        assert phase_record['caret_before']==phase_record['caret_end']==caret_environment.INFINITE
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
        assert {path.name for path in (out/'preparation').iterdir()}=={'A0'}
        prefix=verify_prefix(out,built,host,profile,data)
        prefix_report=prefix['report']
        assert phase_record['preparation']=={'label':'A0','role':'A',
            'report':info(out/'preparation/A0/report.json'),'process':prefix_report['process'],
            'finished_monotonic':prefix_report['finished_monotonic']}
        assert prefix_report['external_capture']['desktop']==desktop['created']
        assert PureWindowsPath(prefix_report['cwd'])==PureWindowsPath(native_record['out_path'])/'workspace/inputs'
        assert phase_record['prefix_admission']==verify_prefix_contract(prefix_report,built['roles']['A']['exe'],profile,data,
            prefix['facts']['source_inventory'])
        assert phase_record['prefix_before_primary']==verify_prefix_completion(phase_record,prefix_report,[],complete=False)
        records={};previous=prefix_report['finished_monotonic']
        identities={tuple(prefix_report['process'].values())}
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
        result['prefix_completed_cohort']=verify_prefix_completion(phase_record,prefix_report,
            [row['report'] for row in records.values()])
        assert phase_record['prefix_completed_cohort']==result['prefix_completed_cohort']
        result['preparation']=prefix['facts']
        result['preparation_counts']={'launches':1,'ordinary_Open_Cancel':2,'states':4,
            'full_RGB_samples':12,'full_BGRX_samples':12,'source_RPC':0,'GetPixel_points':0,
            'passive_external_packets':8,'passive_WM_QUERYUISTATE':20,'passive_SPI_GETKEYBOARDCUES':8}
        result['total_counts']={'launches':5,'ordinary_Open_Cancel':10,'states':24,
            'full_RGB_samples':72,'full_BGRX_samples':72,'source_RPC':4,'GetPixel_points':1040,
            'passive_external_packets':48,'passive_RPC_packets':8,'passive_WM_QUERYUISTATE':164,
            'passive_SPI_GETKEYBOARDCUES':56,'caret_owner_applications':1,'caret_owner_boundaries':2}
        result['common_pairs']=compare_all_common_states({'A0':prefix,**records})
        result['comparison_counts']={'all_five_common_state_pairs':10,'common_state_comparisons':40,
            'main_post_RPC_pairs':6,'distinct_scene_comparisons':46,'legacy_main_pair_records_preserved':6}
        assert len({json.dumps(row['report']['profile_after'],sort_keys=True) for row in records.values()})==1
        result['roles']={label:row['facts'] for label,row in records.items()}
        result['counts']={'launches':4,'ordinary_Open_Cancel':8,'states':20,'full_RGB_samples':60,
            'full_BGRX_samples':60,'source_RPC':4,'GetPixel_points':4*260,
            'passive_external_packets':40,'passive_RPC_packets':8,'passive_WM_QUERYUISTATE':144,
            'passive_SPI_GETKEYBOARDCUES':48,'caret_owner_applications':1,'caret_owner_boundaries':2}
        result['borrowed_color_counts']={'reached_snapshots':sum(row['source']['borrowed_color_dib'][side]['status']!='NOT_REACHED'
            for row in records.values() for side in ('before','after')),
            'available_snapshots':sum(row['facts']['borrowed_color_dib'][side]['available'] for row in records.values() for side in ('before','after')),
            'new_UI_thread_flush_calls':sum(row['source']['borrowed_color_dib']['new_UI_thread_flush_calls'] for row in records.values())}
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
            pair['borrowed_color_dib']={}
            for side in ('before','after'):
                lf,rf=left['facts']['borrowed_color_dib'][side],right['facts']['borrowed_color_dib'][side]
                current={'first_status':lf['status'],'second_status':rf['status'],
                    'first_reason':lf['reason'],'second_reason':rf['reason'],
                    'atomic_snapshot_proved':False,'cache_origin_or_writer_proved':False}
                if lf['available'] and rf['available'] and (a['icon_width'],a['icon_height'])==(b['icon_width'],b['icon_height']):
                    first=(out/'observations'/one/'source'/DIB_FILES[side]).read_bytes()
                    second=(out/'observations'/two/'source'/DIB_FILES[side]).read_bytes()
                    current['literal_whole_icon']=representation_difference(first,second,a['icon_width'],a['icon_height'])
                pair['borrowed_color_dib'][side]=current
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
        elif not all(row['facts']['borrowed_color_dib']['available_both'] for row in records.values()):
            status='INCONCLUSIVE_BORROWED_COLOR_DIB_UNAVAILABLE'
        else:status='OBSERVED_VARIATION_CAUSE_UNRESOLVED'
        result.update(status=status,complete_fixed_cohort=True,source_cache_bytes_observed=False,
            source_scope='actual breadcrumb list/index -> optional bounded color DIBSECTION snapshots and unchanged API-derived owned icon',
            jpeg_icon_scope='descriptive_only_no_causal_attribution',
            prior_strict_failures_preserved=True,independent_full_raw_replay=True,
            borrowed_color_atomic_snapshot_proved=False,borrowed_color_cache_origin_or_writer_proved=False)
        assert sum(row['facts']['capture_samples'] for row in records.values())==60
    except Exception:
        result['error']=traceback.format_exc()
    return result



def compact_dib_projection(value,path='$',omissions=None):
    """Bound printed tuples explicitly; full replay/raw files stay mandatory."""
    if omissions is None:omissions=[]
    if isinstance(value,dict):
        result={}
        for key,item in value.items():
            here=path+'.'+key
            if key=='changed_pixels' and isinstance(item,list) and len(item)>64:
                canonical=json.dumps(item,sort_keys=True,separators=(',',':')).encode()
                omissions.append({'path':here,'stored_tuple_count':len(item),'printed_prefix_count':64,
                    'original_list_canonical_json':ui.digest(canonical),
                    'all_changed_pixel_count':value.get('pixels'),
                    'all_changed_coordinates_and_RGB_sha256':value.get('all_changed_coordinates_and_RGB_sha256'),
                    'complete_retained_replay_is_required':True})
                result[key]=item[:64]
                result['stdout_changed_pixels_complete']=False
            else:result[key]=compact_dib_projection(item,here,omissions)
        return result
    if isinstance(value,list):return [compact_dib_projection(item,path+'['+str(index)+']',omissions) for index,item in enumerate(value)]
    return value


def compact_dib_packets(out,report,report_identity):
    packets=[]
    common={'schema':'borrowed-color-dib-stdout-v1','scope':SCOPE,'release_ready':False,
        'projection_not_literal_source_json':True,'full_replay_identity':report_identity,
        'raw_sources_and_full_comparisons_retained':True,'atomic_snapshot_proved':False,
        'cache_origin_or_writer_proved':False}
    packets.append(('summary',{**common,'status':report['status'],'error':report.get('error'),
        'counts':report.get('counts'),'borrowed_color_counts':report.get('borrowed_color_counts'),
        'executables':report.get('executables'),'complete_fixed_cohort':report.get('complete_fixed_cohort',False)}))
    for label,role in ORDER:
        path=out/'observations'/label/'source/source.json'
        row={**common,'label':label,'role':role,'replay_status':report['status']}
        if not path.is_file():
            row.update(source_packet_available=False,reason='source_packet_missing')
        else:
            raw=path.read_bytes()
            row['source_packet_identity']=ui.digest(raw)
            assert len(raw)<=65536,'source packet exceeds sealed source cap'
            try:
                source=json.loads(raw)
                row.update(source_packet_available=True,source_status=source['status'],source_reason=source['reason'],
                    process={'pid':source['pid'],'creation_filetime':source['creation_filetime'],'thread':source['thread']},
                    borrowed_color_dib=source['borrowed_color_dib'],
                    FPU_before=source['fpu_before'],FPU_after=source['fpu_after'])
                role_fact=report.get('roles',{}).get(label,{})
                verified=role_fact.get('borrowed_color_dib',{})
                row['verified_comparisons']={key:verified[key] for key in (
                    'available_both','endpoint_metadata_equal','before_to_after',
                    'before_to_API_derived_owned','after_to_API_derived_owned') if key in verified}
                row['whole_scene_observer_effect']={key:role_fact[key] for key in (
                    'observer_changed_controls','observer_changed_full_RGB','GetPixel_vs_BitBlt') if key in role_fact}
                row['role_record_validated_before_final_replay_outcome']=label in report.get('roles',{})
            except (KeyError,ValueError,TypeError) as error:
                row.update(source_packet_available=False,reason='source_packet_not_decodable_for_projection',error=str(error))
        packets.append(('role_'+label,row))
    actual=report.get('pairs',[])
    if actual:
        assert [(row['first'],row['second']) for row in actual]==list(itertools.combinations([name for name,_ in ORDER],2))
    for first,second in itertools.combinations([name for name,_ in ORDER],2):
        matches=[row for row in actual if row['first']==first and row['second']==second]
        row={**common,'first':first,'second':second,'comparison_available':len(matches)==1}
        if matches:
            pair=matches[0]
            row['facts']={key:pair[key] for key in ('states','derived_representations','borrowed_color_dib',
                'owned_masks','folder_view_registry_start_equal','source_representation_is_not_cache_truth') if key in pair}
        else:row['reason']='complete_pair_comparison_not_reached'
        packets.append(('pair_'+first+'_'+second,row))
    result=[]
    for kind,value in packets:
        omitted=[];projected=compact_dib_projection(value,omissions=omitted)
        projected['stdout_projection']={'changed_tuple_prefix_limit':64,'omissions':omitted,
            'no_unreported_truncation':True}
        body=json.dumps(projected,sort_keys=True,separators=(',',':'))
        raw=body.encode()
        assert len(raw)<=131072,('compact DIB packet cap',kind,len(raw))
        result.append(json.dumps({'event':'borrowed_color_dib_facts','kind':kind,
            'packet_identity':ui.digest(raw),'packet_json':body},sort_keys=True,separators=(',',':')))
    assert sum(len(line.encode())+1 for line in result)<=1048576,'complete compact DIB stdout cap'
    return result


def emit_compact_dib(out,report,report_path):
    # Hash the exact Python-emitted packet string before downstream JSON parsing;
    # original FILETIME integers remain authoritative in retained raw JSON.
    for line in compact_dib_packets(out,report,info(report_path)):print(line)


def compact_prefix_packets(out,report,report_identity):
    """Separate additive readout; the inherited eleven packets remain literal."""
    common={'schema':'original-prefix-stdout-v1','scope':SCOPE,'release_ready':False,
        'never_release_product':True,'projection_not_literal_source_json':True,
        'full_replay_identity':report_identity,'raw_sources_and_full_comparisons_retained':True,
        'qualification_claim':False,'causal_claim':False}
    phase_path=out/'phase.json'
    phase={'available':phase_path.is_file()}
    if phase_path.is_file():
        raw=phase_path.read_bytes();assert len(raw)<=65536,'phase stdout raw cap'
        phase.update(identity=ui.digest(raw),encoding='base64',original_bytes=base64.b64encode(raw).decode('ascii'))
    packets=[('prefix_summary',{**common,'status':report['status'],'error':report.get('error'),
        'phase':phase,'deadline_validation':report.get('deadline_validation'),
        'preparation_counts':report.get('preparation_counts'),'main_counts':report.get('counts'),
        'total_counts':report.get('total_counts'),'comparison_counts':report.get('comparison_counts'),
        'prefix_completed_cohort':report.get('prefix_completed_cohort'),
        'old_native_and_linux_FAIL_preserved':49945961907})]
    path=out/'preparation/A0/report.json'
    row={**common,'label':'A0','role':'A','preparation_only':True,'report_available':path.is_file(),
        'replay_status':report['status'],'role_record_validated':bool(report.get('preparation'))}
    if path.is_file():
        raw=path.read_bytes();row['raw_report_identity']=ui.digest(raw)
        value=json.loads(raw)
        selected=('schema','scope','label','role','mode','status','error','cleanup_error','environment_inconclusive',
            'exe','cwd','preparation_only','source_rpc','getpixel_calls','source_pixel_reads','launch_attempted',
            'process','started_monotonic','phase_deadline_monotonic','finished_monotonic','exit_code','dead',
            'forced_owned_exit','unproved_launch','attachment','actions','external_capture',
            'external_environment_preparation','external_capture_environment','passive_ui_state')
        row['report_projection']={key:value[key] for key in selected if key in value}
        row['report_projection_fields']=list(selected)
        row['states']={name:{'state':{'window':record['state']['window'],
                'child_count':len(record['state']['children']),'full_state_identity':ui.digest(
                    json.dumps(record['state'],sort_keys=True,separators=(',',':')).encode())},
                'samples':[{'file':sample['file'],'raw':sample['raw'],
                    'before_full_state_identity':ui.digest(json.dumps(sample['before'],sort_keys=True,separators=(',',':')).encode()),
                    'after_full_state_identity':ui.digest(json.dumps(sample['after'],sort_keys=True,separators=(',',':')).encode()),
                    'retained_report_sample_path':['states',name,'samples',index]}
                    for index,sample in enumerate(record['samples'])]}
            for name,record in value.get('states',{}).items()}
        row['sample_projection']={'fields':['file','raw','before_full_state_identity','after_full_state_identity','retained_report_sample_path'],
            'full_before_after_retained_in':'preparation/A0/report.json',
            'state_identity_serialization':'Python json.dumps(sort_keys=True,separators=(comma,colon)).encode(UTF-8)'}
        row['full_control_trees_in_retained_report_not_duplicated_in_stdout']=True
        facts=report.get('preparation')
        row['verified_facts']=None if facts is None else {key:item for key,item in facts.items() if key!='passive_UI_state'}
        if facts is not None:
            assert facts['passive_UI_state']==value['passive_ui_state']
            row['verified_facts_projection']={'omitted_duplicate_field':'passive_UI_state',
                'printed_once_at':['report_projection','passive_ui_state'],
                'retained_replay_path':['preparation','passive_UI_state'],
                'canonical_identity':ui.digest(json.dumps(facts['passive_UI_state'],sort_keys=True,separators=(',',':')).encode())}
        png=out/'preparation/A0/open-2-initial.png'
        row['original_Open2_PNG']={'available':png.is_file()}
        if png.is_file():
            png_raw=png.read_bytes();assert len(png_raw)<=65536,'A0 original PNG stdout cap'
            row['original_Open2_PNG'].update(identity=ui.digest(png_raw),encoding='base64',
                original_bytes=base64.b64encode(png_raw).decode('ascii'),
                no_reencoding_crop_or_image_change=True)
    else:
        row['reason']='prefix_report_missing_or_launch_not_reached'
    packets.append(('prefix_A0',row))
    expected=list(itertools.combinations(['A0',*[label for label,_ in ORDER]],2))
    pairs=report.get('common_pairs',[])
    if pairs:
        assert [(item['first'],item['second']) for item in pairs]==expected
    for first,second in expected:
        match=[item for item in pairs if (item['first'],item['second'])==(first,second)]
        row={**common,'first':first,'second':second,'comparison_available':len(match)==1}
        if match:
            assert list(match[0]['states'])==list(PREFIX_STATE_NAMES)
            row['facts']=match[0]
        else:
            row['reason']='complete_common_comparison_not_reached'
        packets.append(('common_'+first+'_'+second,row))
    lines=[]
    for kind,value in packets:
        omissions=[];projected=compact_dib_projection(value,omissions=omissions)
        projected['stdout_projection']={'changed_tuple_prefix_limit':64,'omissions':omissions,
            'no_unreported_truncation':True}
        body=json.dumps(projected,sort_keys=True,separators=(',',':'));raw=body.encode()
        assert len(raw)<=131072,('original-prefix packet cap',kind,len(raw))
        lines.append(json.dumps({'event':'original_prefix_facts','kind':kind,
            'packet_identity':ui.digest(raw),'packet_json':body},sort_keys=True,separators=(',',':')))
    assert len(lines)==12 and sum(len(line.encode())+1 for line in lines)<=1048576
    return lines


def emit_compact_prefix(out,report,report_path):
    for line in compact_prefix_packets(out,report,info(report_path)):print(line)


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
        report_path=out/'artifact/replay-native.json'
        save(report_path,report)
        evidence_out=out/'artifact'
    else:
        report=replay(out)
        report_path=args.report.resolve() if args.report else out/'replay-linux.json'
        save(report_path,report)
        evidence_out=out
    print(json.dumps({'scope':SCOPE,'status':report['status'],'release_ready':False,
                      'counts':report.get('counts'),'error':report.get('error')},indent=2))
    try:
        emit_compact_dib(evidence_out,report,report_path)
        emit_compact_prefix(evidence_out,report,report_path)
    except Exception:
        error=traceback.format_exc();raw=error.encode()
        print(json.dumps({'event':'borrowed_color_dib_stdout_error','error_identity':ui.digest(raw),
            'error_prefix':error[:2048],'error_prefix_complete':len(error)<=2048,'release_ready':False}))
        return 1
    if args.operation=='replay' and (out/'replay-native.json').exists():
        assert report==load(out/'replay-native.json'),'independent replay differs from native saved result'
    return 1 if report['status'].startswith('FAIL') else (2 if report['status']=='ENVIRONMENT_INCONCLUSIVE' else 0)


if __name__=='__main__':raise SystemExit(main())
