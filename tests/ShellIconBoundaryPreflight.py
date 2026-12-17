#!/usr/bin/env python3
"""Small portable controls for the diagnostic; never Windows or release evidence."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import traceback
from unittest.mock import patch

sys.dont_write_bytecode = True
import ShellIconBoundaryDiagnostic as diagnostic
from P7ShellEnvironmentPreflight import MemoryRegistry, tree, value

OBSERVER_SHA256 = '66d542dbbb615ca27861ad6f59f1d92a425c3feaef4b17d627452e57c7159157'


def approved_observer(raw):
    # The reviewed C++ owns only extracted icons/bitmaps/private DCs. This pin
    # binds that source review, including caps/one-shot/cleanup, not a runtime test.
    assert hashlib.sha256(raw).hexdigest() == OBSERVER_SHA256


def metadata_fixture():
    """Small retained-readback fixture; it invokes no collector or Win32 API."""
    def node(hwnd,kind,text,parent,rect,enabled=True,identifier=0):
        identity={'hwnd':hwnd,'is_window_before':True,'thread':11,'pid':22,'pid_error':0,'is_window_after':True}
        length=len(text.encode('utf-16-le'))//2
        return {'hwnd':hwnd,'before':identity,'after':copy.deepcopy(identity),'read_error':None,
            'metadata':{'hwnd':hwnd,'pid':22,'thread':11,'class':kind,'id':identifier,'text':text,
                'visible':True,'enabled':enabled,'parent':parent,'rect':rect},
            'reads':{'class':{'result':len(kind),'last_error':0},
                'text_length':{'okay':True,'result':length,'last_error':0,'timeout_ms':4900},
                'text':{'okay':True,'result':length,'last_error':0,'timeout_ms':4900},
                'rect':{'result':True,'last_error':0}}}
    return {'frame':node(100,'JPEGsnoopFixture','JPEGsnoop',0,[40,40,940,740],False),
        'window':node(200,'#32770','Open Image / Video file',100,[158,135,783,615]),
        'children':[node(201,'Breadcrumb Parent','',200,[310,176,480,210]),
            node(202,'ToolbarWindow32',r'Address: C:\owned\inputs',201,[310,176,480,210],identifier=1001)],
        'owner_hwnd':100,'relations':[],'enumerated_hwnds':[201,202],
        'enumeration_overflow':False,'enumeration_result':1}


def readiness_fixture(probes):
    rows=[];previous=None;stable=0
    for index,original in enumerate(probes):
        row=copy.deepcopy(original)
        outcome=diagnostic.classify_metadata_probe(row,22,100,200)
        snapshot=outcome['snapshot']
        stable=stable+1 if snapshot is not None and snapshot==previous else int(snapshot is not None)
        previous=snapshot
        row.update(ordinal=index,poll_seconds_before=0 if index==0 else .1,
            started_monotonic=1+index*.2,finished_monotonic=1.01+index*.2,
            outcome=outcome,consecutive_complete=stable)
        rows.append(row)
    return {'schema':'shell-icon-metadata-readiness-v1','policy':dict(diagnostic.METADATA_READINESS),
        'process':{'pid':22,'creation_filetime':123},'frame_hwnd':100,'dialog_hwnd':200,
        'phase_deadline_monotonic':180,'started_monotonic':1,'deadline_monotonic':6,
        'status':'READY_METADATA','probes':rows,'accepted_snapshot':previous,
        'finished_monotonic':rows[-1]['finished_monotonic']+.01}



def continuation_controls(scratch,positive,rejected,result):
    """Synthetic new-boundary checks only; the preceding 63 cases are unchanged."""
    import inspect
    from types import SimpleNamespace
    assert len(result['checks'])==63
    result['historical_case_count']=63
    result['new_controls_scope']='synthetic_owner_adapter_initial_getters_passive_API_receipts_no_Win32'
    def literal_contract():
        current=inspect.getsource(diagnostic.ordinary.verify_scenes)
        local=inspect.getsource(diagnostic.verify_diagnostic_scenes)
        assert current.split('    captures = {}',1)[1]==local.split('    captures = {}',1)[1]
        current=inspect.getsource(diagnostic.ordinary.verify_caret_observations)
        local=inspect.getsource(diagnostic.verify_diagnostic_caret)
        assert current.split("    preparations = ",1)[1].split("    initial = ",1)[0]== \
               local.split("    preparations = ",1)[1].split("    initial = ",1)[0]
        assert diagnostic.info(diagnostic.ROOT/'tests/P7CaretEnvironment.py')==diagnostic.OWNER_IDENTITY
        assert diagnostic.caret_environment.VALUE=='CursorBlinkRate'
        assert diagnostic.caret_environment.KEY==r'Control Panel\Desktop'
    positive('current-literal-generic-scene-and-pre-set-caret-contract',literal_contract)
    report={'schema':diagnostic.SCHEMA,'scope':diagnostic.SCOPE,'label':'A1','role':'A',
        'mode':'shell-icon-boundary-A1','process':{'pid':22,'creation_filetime':123},
        'states':{'frame-before':{'state':{'window':{'class':'SyntheticFrame'}},
            'samples':[{'file':f'records/p7-desktop-{i:06d}.bin'} for i in range(3)]}},
        'desktop_capture_scenes':{str(i):{'before':{'process_pid':22},'after':{'process_pid':22}} for i in range(3)},
        'external_capture_environment':[{'caret_before':0xffffffff,'caret_after':0xffffffff,
            'set_succeeded':True,'focus_preserved':True} for _ in range(3)],
        'external_environment_preparation':[{'pid':22,'window_class':'SyntheticFrame',
            'phase':'ordinary_initial_focus_only','ordinary_pane_cycle':True,'focus_preserved':True,
            'caret_before':0xffffffff,'caret_after':0xffffffff}]}
    positive('one-diagnostic-initial-frame-with-current-getter-contract',lambda:diagnostic.verify_diagnostic_caret(report))
    for name in ('pre-set-reset','bool-getter','initial-reset','missing-initial','detached-pid',
                 'wrong-class','false-pane','false-success','fake-ordinary-mode'):
        changed=copy.deepcopy(report)
        if name=='pre-set-reset':changed['external_capture_environment'][0]['caret_before']=530
        elif name=='bool-getter':changed['external_capture_environment'][0]['caret_before']=True
        elif name=='initial-reset':changed['external_environment_preparation'][0]['caret_before']=530
        elif name=='missing-initial':changed['external_environment_preparation']=[]
        elif name=='detached-pid':changed['external_environment_preparation'][0]['pid']=23
        elif name=='wrong-class':changed['external_environment_preparation'][0]['window_class']='Other'
        elif name=='false-pane':changed['external_environment_preparation'][0]['ordinary_pane_cycle']=False
        elif name=='false-success':changed['external_capture_environment'][0]['set_succeeded']=False
        else:changed['mode']='document'
        rejected('diagnostic-initial-'+name,lambda changed=changed:diagnostic.verify_diagnostic_caret(changed))
    targets=[{'name':'frame','hwnd':100,'class':'SyntheticFrame','id':0}]
    identity={'hwnd':100,'is_window_before':True,'is_window_after':True,'thread':11,'pid':22,'pid_error':0}
    packet={'schema':diagnostic.PASSIVE_SCHEMA,'clock':'monotonic_seconds','status':'COMPLETE_PASSIVE_READ',
        'process':report['process'],'no_setters':True,'zero_ui_state_is_valid':True,'deadline':180,
        'started':1.,'finished':1.5,
        'queries':[{**targets[0],'before':identity,'after':copy.deepcopy(identity),'started':1.1,
            'call_started':1.2,'call_finished':1.3,'finished':1.4,'timeout_ms':100,
            'message':0x129,'wparam':0,'lparam':0,'send_flags':2,'transport_result':1,'transport_succeeded':True,
            'last_error':0,'result':0,'hide_focus':False,'hide_accelerators':False,'active':False,'unknown_bits':0}],
        'keyboard_cues':{'action':0x100a,'ui_param':0,'flags':0,'started':1.41,'finished':1.45,
            'api_result':1,'success':True,'last_error':0,'value':0,'value_valid':True,'value_is_true':False}}
    verify=lambda row:diagnostic.verify_passive_packet(row,targets,report['process'],'monotonic_seconds',180)
    positive('zero-UI-state-and-FALSE-keyboard-cues-are-successful-readbacks',lambda:verify(packet))
    unknown=copy.deepcopy(packet);unknown['queries'][0].update(result=8,unknown_bits=8)
    positive('unknown-UI-state-bits-remain-descriptive-not-filtered',lambda:verify(unknown))
    for name in ('transport-zero','foreign-window','missing-target','wrong-message','spi-failure',
                 'spi-output-invalid','late-completion','timeout-beyond-remaining','bool-result'):
        changed=copy.deepcopy(packet)
        if name=='transport-zero':changed['queries'][0].update(transport_result=0,transport_succeeded=False)
        elif name=='foreign-window':changed['queries'][0]['after']['pid']=99
        elif name=='missing-target':changed['queries']=[]
        elif name=='wrong-message':changed['queries'][0]['message']=0x128
        elif name=='spi-failure':changed['keyboard_cues'].update(api_result=0,success=False)
        elif name=='spi-output-invalid':changed['keyboard_cues']['value_valid']=False
        elif name=='late-completion':changed['finished']=181
        elif name=='timeout-beyond-remaining':changed['queries'][0]['timeout_ms']=180000
        else:changed['queries'][0]['result']=True
        rejected('passive-'+name,lambda changed=changed:verify(changed))

    folder=scratch/'new-caret-owner';folder.mkdir()
    runner={'pid':1000,'creation_filetime':100000000}
    name='JPEGsnoopNativeUi_1000_123'
    values={'input_before':'Default','created':name,'input_active':name,
        'observer_exit':'0','owned_processes_remaining':'0','owned_cleanup_processes_remaining':'0',
        'owned_cleanup_error':'0','owned_cleanup_terminated':'0','input_restored':'Default','cleanup_error':'0'}
    desktop=folder/'desktop.jsonl'
    desktop.write_text(''.join(json.dumps({key:value})+'\n' for key,value in values.items()),encoding='utf-8')
    class Held:
        def poll(self):return 0
        def wait(self,timeout):assert timeout==210;return 0
    held=Held()
    class Registry:
        sid='S-1-5-21-123'
        def process(self,process):assert process is held;return copy.deepcopy(runner)
        def dead(self,process):
            assert process is held
            return {'identity':copy.deepcopy(runner),'wait':'WAIT_OBJECT_0','exit_code':0}
    registry=Registry();native={}
    gate=diagnostic.DiagnosticCaretGate(folder,registry,native)
    positive('known-before-attempt-initial-quiescence',lambda:
        diagnostic.caret_environment.validate_runner_proof(gate.proof(),allow_initial=True))
    class MemoryCaret:
        snapshot=diagnostic.caret_environment.Win32.snapshot
        def __init__(self):
            self.value={'present':False};self.interval=530;self.calls=[]
        def read_value(self):return copy.deepcopy(self.value)
        def runtime(self):return self.interval
        def write_value(self,value):self.calls.append(('raw',copy.deepcopy(value)));self.value=copy.deepcopy(value)
        def set_runtime(self,value):
            self.calls.append(('runtime',value));self.interval=value
            return {'requested':value,'set_succeeded':True,'last_error_on_failure':None,'readback':value}
    memory=MemoryCaret();context={'scope':'SYNTHETIC_DIAGNOSTIC_OWNER_NO_RUNTIME'}
    def one_owner():
        with patch.object(diagnostic.caret_environment,'Win32',return_value=memory):
            with diagnostic.caret_environment.CaretEnvironmentOwner(folder/'caret','persisted-and-runtime',gate,context) as owner:
                owner.apply();owner.boundary('before-phase')
                with patch.object(diagnostic.subprocess,'Popen',return_value=held):
                    process=gate.launch(['synthetic-no-execution'],None)
                native['runner_return_code']=process.wait(timeout=210)
                gate.drain();owner.boundary('after-phase')
        assert memory.calls==[('raw',diagnostic.caret_environment.TARGET),('runtime',0xffffffff),
                              ('runtime',530),('raw',{'present':False})]
        receipt=diagnostic.caret_environment.verify_receipt(folder/'caret','persisted-and-runtime',context,gate.proof())
        assert receipt['sid']==registry.sid and receipt['status']=='RESTORED'
    positive('one-owner-two-boundaries-held-handle-drain-exact-restoration',one_owner)
    def prelaunch_journal_failure():
        directory=scratch/'known-prelaunch-save-failure';directory.mkdir()
        before_gate=diagnostic.DiagnosticCaretGate(directory,registry,{})
        before_memory=MemoryCaret()
        try:
            with patch.object(diagnostic.caret_environment,'Win32',return_value=before_memory):
                with diagnostic.caret_environment.CaretEnvironmentOwner(directory/'caret',
                        'persisted-and-runtime',before_gate,context) as owner:
                    owner.apply();owner.boundary('before-phase')
                    try:
                        with patch.object(diagnostic,'save',side_effect=OSError('synthetic prelaunch save failure')), \
                             patch.object(diagnostic.subprocess,'Popen',side_effect=AssertionError('no launch allowed')):
                            before_gate.launch(['never-executed'],None)
                    finally:
                        before_gate.drain()
                        owner.boundary('after-phase')
        except OSError as error:
            assert str(error)=='synthetic prelaunch save failure'
        else:
            raise AssertionError('prelaunch save failure was not propagated')
        assert before_gate.safe is True and before_gate.attempted is False and before_gate.process is None
        assert before_gate.proof()=={'state':'NO_LAUNCH_ATTEMPTED'}
        receipt=diagnostic.load(directory/'caret/owner.json')
        assert receipt['status']=='FAILED_OPERATION_RESTORED' and 'operation_error' in receipt
        assert receipt['cleanup']['proof']=={'state':'NO_LAUNCH_ATTEMPTED'}
        assert receipt['cleanup']['restored'] is True and receipt['cleanup']['errors']==[]
        assert before_memory.interval==530 and before_memory.value=={'present':False}
        assert before_memory.calls==memory.calls
    positive('known-pre-Popen-journal-failure-restores-applied-owner',prelaunch_journal_failure)
    good=diagnostic.load(folder/'caret/owner.json')
    def verify_owner(row):
        diagnostic.save(folder/'caret/owner.json',row)
        return diagnostic.caret_environment.verify_receipt(folder/'caret','persisted-and-runtime',context,gate.proof())
    changed=copy.deepcopy(good);changed['apply']['runtime_set']['set_succeeded']=False
    rejected('failed-prelaunch-setter-not-a-successful-owner',lambda:verify_owner(changed))
    changed=copy.deepcopy(good);changed['cleanup']['after']['runtime']=529
    rejected('forged-restoration-does-not-pass-owner',lambda:verify_owner(changed))
    diagnostic.save(folder/'caret/owner.json',good)
    changed=copy.deepcopy(native);changed['runner_identity']['creation_filetime']+=1
    rejected('detached-held-runner-creation',lambda:diagnostic.diagnostic_runner_proof(folder,changed))
    changed=copy.deepcopy(native);changed['desktop']={'bytes':1,'sha256':'0'*64}
    rejected('stale-desktop-receipt',lambda:diagnostic.diagnostic_runner_proof(folder,changed))
    broken=copy.deepcopy(values);broken['owned_cleanup_processes_remaining']='1'
    desktop.write_text(''.join(json.dumps({key:value})+'\n' for key,value in broken.items()),encoding='utf-8')
    native['desktop']=diagnostic.info(desktop);native['desktop_cleanup']=broken
    rejected('actual-raw-log-nonzero-descendants',gate.proof)
    unknown_folder=scratch/'uncertain-launch';unknown_folder.mkdir()
    unknown_gate=diagnostic.DiagnosticCaretGate(unknown_folder,registry,{})
    def launch_failure():
        with patch.object(diagnostic.subprocess,'Popen',side_effect=OSError('synthetic construction failure')):
            try:unknown_gate.launch(['never-executed'],None)
            except OSError:pass
            else:raise AssertionError('constructor did not fail')
        assert unknown_gate.safe is False and unknown_gate.attempted is True and unknown_gate.process is None
    positive('Popen-constructor-error-retains-unsafe-attempt',launch_failure)
    rejected('uncertain-launch-blocks-owner-proof',unknown_gate.proof)
    rejected('uncertain-launch-blocks-drain',unknown_gate.drain)
    assert unknown_gate.result['unproved_launch'] is True and unknown_gate.safe is False
    result['new_case_count']=len(result['checks'])-63
    assert result['new_case_count']==33
    result['historical_failures_promoted']=False
    result['new_case_runtime_claim']=False


def borrowed_color_controls(scratch,positive,rejected,result):
    """Synthetic DIB records only; no process-memory, GDI or product execution."""
    def qualified_formatters():
        text=diagnostic.HEADER.read_text()
        import re
        assert not re.search(r'(?<!:)\bquoted\(std::wstring\(',text)
    positive('DIB-wide-string-formatter-avoids-known-ADL-overload',qualified_formatters)
    source={'pid':1234,'thread':4321,'started_tick_ms':100,'finished_tick_ms':300,
        'borrowed_list':16,'image_index':0,'borrowed_color_bitmap':32,'borrowed_rect':[1,1,3,3],
        'icon_width':2,'icon_height':2,'status':'OBSERVED_API_DERIVED_ICON'}
    f={'owner_pid':1234,'owner_thread':4321,'list':16,'image_count':4,'size_result':1,'width':2,'height':2,
       'image_result':1,'color_bitmap':32,'mask_bitmap_metadata_only':48,'rect':[1,1,3,3],
       'getobject_called':True,'getobject_return':104,'getobject_last_error':0,'sizeof_BITMAP':32,'sizeof_DIBSECTION':104,
       'bitmap':{'type':0,'width':4,'height':4,'stride':16,'planes':1,'bits_per_pixel':32,'bits_pointer':4096},
       'dib':{'header_size':40,'width':4,'height':-4,'planes':1,'bits_per_pixel':32,'compression':3,'size_image':64,
           'x_pels_per_meter':0,'y_pels_per_meter':0,'clr_used':0,'clr_important':0,'masks':[16711680,65280,255],
           'section_metadata_only':0,'section_offset_metadata_only':0},'failure':''}
    raw=bytes(range(16))
    row={'schema':diagnostic.DIB_SCHEMA,'stage':'before_API_chain','status':'AVAILABLE',
        'reason':'complete_observed_endpoints_only','started_tick_ms':100,'finished_tick_ms':111,
        'self_process_only':True,'process_id':1234,'thread_id':4321,
        'flush':{'called':True,'api_success':True,'last_error':0,'started_tick_ms':100,'finished_tick_ms':101,
            'scope':'calling_UI_thread_only'},
        'metadata_before':{'started_tick_ms':102,'finished_tick_ms':104,'facts':copy.deepcopy(f)},
        'metadata_after':{'started_tick_ms':109,'finished_tick_ms':110,'facts':copy.deepcopy(f)},
        'metadata_endpoints_equal':True,'storage_extent_bytes':64,'icon_width':2,'icon_height':2,
        'row_order':diagnostic.DIB_POLICY['raw_order'],
        'rows':[{'logical_y':y,'storage_y':y+1,'address':4096+20+16*y,'requested_bytes':8,'bytes_read':8,
            'api_success':True,'last_error':0,'started_tick_ms':105+y*2,'finished_tick_ms':106+y*2} for y in range(2)],
        'bytes_retained':16,'file':'borrowed-color-before.bits','file_write_attempted':True,
        'file_write_succeeded':True,'file_write_error':'','fourth_byte_is_not_interpreted_as_alpha':True,
        'atomic_snapshot_proved':False,'cache_origin_or_writer_proved':False}
    def verify(value,payload=raw):
        def read(name):
            assert name=='borrowed-color-before.bits'
            return payload
        return diagnostic.verify_dib_snapshot(value,source,'before',read)
    positive('DIB-supported-bitfields-whole-icon-literal-bytes',lambda:verify(row))
    bottom=copy.deepcopy(row)
    for name in ('metadata_before','metadata_after'):bottom[name]['facts']['dib']['height']=4
    for y,item in enumerate(bottom['rows']):item.update(storage_y=2-y,address=4096+36-16*y)
    positive('DIB-bottom-up-source-address-order',lambda:verify(bottom))
    rgb=copy.deepcopy(row)
    for name in ('metadata_before','metadata_after'):
        rgb[name]['facts']['dib'].update(compression=0,masks=[0,0,0])
    positive('DIB-BI_RGB-without-alpha-inference',lambda:verify(rgb))
    ddb=copy.deepcopy(row)
    ddb.update(status='UNAVAILABLE',reason='borrowed_color_not_DIBSECTION',metadata_after=None,
        metadata_endpoints_equal=False,storage_extent_bytes=0,rows=[],bytes_retained=0,file=None,
        file_write_attempted=False,file_write_succeeded=False)
    ddb['metadata_before']['facts'].update(getobject_return=32,dib=None)
    ddb['metadata_before']['facts']['bitmap']['bits_pointer']=0
    positive('DIB-non-DIB-object-remains-unavailable',lambda:verify(ddb))
    partial=copy.deepcopy(row)
    partial.update(status='UNAVAILABLE',reason='borrowed_RPM_failed_or_partial',metadata_after=None,
        metadata_endpoints_equal=False,bytes_retained=11)
    partial['rows'][-1].update(bytes_read=3,api_success=False,last_error=299)
    observed=positive('DIB-partial-RPM-retains-exact-reported-bytes-and-error',lambda:verify(partial,raw[:11]))
    assert observed[0]['available'] is False and observed[1]==raw[:11]
    zero=copy.deepcopy(partial);zero['rows']=zero['rows'][:1]
    zero['rows'][0].update(bytes_read=0,api_success=False,last_error=5);zero['bytes_retained']=0
    positive('DIB-zero-byte-failure-does-not-export-unread-capacity',lambda:verify(zero,b''))
    changed=copy.deepcopy(row)
    changed['metadata_after']['facts']['mask_bitmap_metadata_only']=49
    changed.update(status='UNAVAILABLE',reason='borrowed_metadata_changed_during_snapshot',metadata_endpoints_equal=False)
    positive('DIB-changed-endpoint-retained-without-atomicity-claim',lambda:verify(changed))
    mutations=[
        ('foreign-process',lambda x:x.update(process_id=1235)),
        ('non-self-reader',lambda x:x.update(self_process_only=False)),
        ('unsupported-depth',lambda x:x['metadata_before']['facts']['bitmap'].update(bits_per_pixel=24)),
        ('unsupported-masks',lambda x:x['metadata_before']['facts']['dib'].update(masks=[255,65280,16711680])),
        ('rectangle-outside-storage',lambda x:x['metadata_before']['facts'].update(rect=[1,1,5,3])),
        ('short-stride',lambda x:x['metadata_before']['facts']['bitmap'].update(stride=12)),
        ('pointer-overflow',lambda x:x['metadata_before']['facts']['bitmap'].update(bits_pointer=2**64-32)),
        ('arbitrary-row-address',lambda x:x['rows'][0].update(address=8192)),
        ('wrong-row-order',lambda x:x['rows'][0].update(logical_y=1)),
        ('bool-byte-count',lambda x:x['rows'][0].update(bytes_read=True)),
        ('false-API-success-promoted',lambda x:x['rows'][0].update(api_success=False)),
        ('partial-read-promoted',lambda x:x['rows'][-1].update(bytes_read=3)),
        ('deadline-expired-call',lambda x:x['rows'][0].update(started_tick_ms=1900)),
        ('missing-flush',lambda x:x['flush'].update(called=False)),
        ('failed-flush',lambda x:x['flush'].update(api_success=False)),
        ('failed-payload-write',lambda x:x.update(file_write_succeeded=False,file_write_error='synthetic')),
        ('forged-atomicity',lambda x:x.update(atomic_snapshot_proved=True)),
        ('forged-cache-writer',lambda x:x.update(cache_origin_or_writer_proved=True)),
    ]
    for name,change in mutations:
        value=copy.deepcopy(row);change(value)
        if value['metadata_before']['facts']!=row['metadata_before']['facts']:
            value['metadata_after']['facts']=copy.deepcopy(value['metadata_before']['facts'])
        rejected('DIB-'+name,lambda value=value:verify(value))
    outside=copy.deepcopy(f);basis=copy.deepcopy(source)
    outside.update(width=4,rect=[1,1,5,3]);basis.update(icon_width=4,borrowed_rect=[1,1,5,3])
    rejected('DIB-actual-layout-rectangle-exceeds-bitmap',lambda:diagnostic.dib_layout(outside,basis))
    oversized=copy.deepcopy(f);oversized['bitmap'].update(height=16777217)
    oversized['dib'].update(height=-16777217,size_image=0)
    rejected('DIB-actual-storage-extent-cap',lambda:diagnostic.dib_layout(oversized,source))
    promoted=copy.deepcopy(ddb);promoted.update(status='AVAILABLE',reason='complete_observed_endpoints_only')
    rejected('DIB-non-DIB-record-cannot-be-promoted',lambda:verify(promoted))
    rejected('DIB-payload-byte-count-mismatch',lambda:verify(row,raw[:-1]))
    forged=copy.deepcopy(changed);forged['metadata_endpoints_equal']=True
    rejected('DIB-forged-stable-endpoint-flag',lambda:verify(forged))
    extra=copy.deepcopy(partial);extra['rows'].append(copy.deepcopy(row['rows'][-1]))
    rejected('DIB-no-later-row-after-failed-read',lambda:verify(extra,raw[:11]))
    plan=copy.deepcopy(diagnostic.load(diagnostic.PLAN));plan['borrowed_color_dib']['maximum_icon_bytes']=32768
    rejected('DIB-plan-byte-cap-cannot-expand',lambda:diagnostic.check_plan(plan))
    tuples=[{'point':[index,0],'before':[0,0,0],'after':[1,0,0]} for index in range(65)]
    omitted=[]
    projected=positive('DIB-stdout-prefix-explicit-full-list-identity',lambda:diagnostic.compact_dib_projection({
        'changed_pixels':tuples,'pixels':65,'all_changed_coordinates_and_RGB_sha256':'a'*64},omissions=omitted))
    assert projected['changed_pixels']==tuples[:64] and projected['stdout_changed_pixels_complete'] is False
    assert omitted[0]['stored_tuple_count']==65 and omitted[0]['printed_prefix_count']==64
    assert omitted[0]['original_list_canonical_json']==diagnostic.ui.digest(json.dumps(tuples,sort_keys=True,separators=(',',':')).encode())
    empty=scratch/'dib-missing-source';empty.mkdir()
    packets=positive('DIB-stdout-missing-role-and-pair-facts-never-invented',lambda:diagnostic.compact_dib_packets(
        empty,{'status':'FAIL_DIAGNOSTIC_REPLAY','error':'synthetic failure'}, {'bytes':1,'sha256':'0'*64}))
    parsed=[json.loads(json.loads(line)['packet_json']) for line in packets]
    assert len(parsed)==11 and all(not value['source_packet_available'] for value in parsed[1:5])
    assert all(not value['comparison_available'] for value in parsed[5:])
    result['borrowed_color_fixture']={'synthetic':True,'Win32_calls':0,'memory_reads':0,
        'literal_payload':diagnostic.ui.digest(raw),'read_failure_fixture':observed[0],
        'stdout_packets':len(packets),'old_96_cases_unchanged':True}


def original_prefix_controls(scratch,positive,rejected,result):
    """Small real-validator counterexamples; no process, capture or Win32 calls."""
    import math
    assert len(result['checks'])==131
    before=len(result['checks'])
    rounded={'started_monotonic':851.0317475,'deadline_monotonic':1031.0317475000002,
             'finished_monotonic':915.6039886}
    retained=positive('prefix-deadline-exact-retained-addition-not-rounded-subtraction',
        lambda:diagnostic.verify_phase_deadline(rounded))
    assert retained['original_subtraction_predicate'] is False
    assert retained['old_verdict_promoted'] is False
    assert retained['deadline_hex']=='0x1.01c20826aa8ecp+10'
    boundary={'started_monotonic':100.0,'deadline_monotonic':280.0,'finished_monotonic':280.0}
    positive('prefix-deadline-finish-at-exact-boundary',lambda:diagnostic.verify_phase_deadline(boundary))
    phase_bad=[
        ('one-ULP-wrong-deadline',{**rounded,'deadline_monotonic':math.nextafter(rounded['deadline_monotonic'],math.inf)}),
        ('NaN-finish',{**boundary,'finished_monotonic':math.nan}),
        ('infinite-equal-times',{key:math.inf for key in boundary}),
        ('finite-addition-without-representable-budget',{key:1e300 for key in boundary}),
        ('integer-start',{**boundary,'started_monotonic':100}),
        ('boolean-finish',{'started_monotonic':0.0,'deadline_monotonic':180.0,'finished_monotonic':True}),
        ('string-deadline',{**boundary,'deadline_monotonic':'280.0'}),
        ('finish-before-start',{**boundary,'finished_monotonic':math.nextafter(100.0,-math.inf)}),
        ('finish-after-deadline',{**boundary,'finished_monotonic':math.nextafter(280.0,math.inf)}),
    ]
    for name,record in phase_bad:
        rejected('prefix-deadline-'+name,lambda record=record:diagnostic.verify_phase_deadline(record))

    # Metadata fixtures exercise the admission helper actually used before A1
    # and in replay. They do not pretend to contain twelve real desktop captures.
    exe=diagnostic.ui.digest(b'synthetic original executable identity only')
    profile={'synthetic_profile_before':'unchanged'}
    data={'synthetic-input.bin':diagnostic.ui.digest(b'synthetic unchanged input')}
    process={'pid':1000,'creation_filetime':134419149735041445}
    attachment=diagnostic.ui.digest(b'synthetic inactive observer attachment')
    prefix={'schema':diagnostic.SCHEMA,'scope':diagnostic.SCOPE,'label':'A0','role':'A',
        'mode':'shell-icon-original-prefix-A0','preparation_only':True,
        'observer_additions':True,'never_release_product':True,
        'status':'OBSERVED_PREFIX_DIAGNOSTIC_ONLY','exe':exe,'exit_code':0,
        'launch_attempted':True,'process':process,
        'dead':{'identity':copy.deepcopy(process),'wait':'WAIT_OBJECT_0','exit_code':0},
        'profile_before':profile,'data_before':copy.deepcopy(data),'data_after':copy.deepcopy(data),
        'states':{name:{'samples':[{'file':f'{name}-{i}.bin'} for i in range(3)]}
                  for name in diagnostic.PREFIX_STATE_NAMES},
        'source_rpc':None,'getpixel_calls':0,'source_pixel_reads':0,'attachment':attachment,
        'started_monotonic':101.0,'finished_monotonic':110.0,'phase_deadline_monotonic':280.0,
        'actions':[{'index':i,'command':0xe101,'cancel':2,'source_rpc_count_before':0,
                    'is_window_after':False,'started_monotonic':100.0+i*2,'finished_monotonic':101.0+i*2}
                   for i in (1,2)]}
    inventory={'attachment.json':attachment}
    verify=lambda row,files:diagnostic.verify_prefix_contract(row,exe,profile,data,files)
    admission=positive('prefix-original-no-RPC-two-Open-admission',lambda:verify(prefix,inventory))
    assert admission['qualification_claim'] is False and admission['joined_exit_zero'] is True
    mutations=[
        ('native-instead-of-original',lambda row,files:row.update(role='B')),
        ('explicit-extra-RPC',lambda row,files:row.update(source_rpc={'returned':1})),
        ('GetPixel-without-RPC-declaration',lambda row,files:row.update(getpixel_calls=1)),
        ('DIB-read-without-RPC-declaration',lambda row,files:row.update(source_pixel_reads=1)),
        ('extra-source-payload-even-with-zero-counters',
            lambda row,files:files.update({'source.json':diagnostic.ui.digest(b'undeclared observer payload')})),
        ('invented-post-RPC-state',
            lambda row,files:row['states'].update({'open-2-after-diagnostic':copy.deepcopy(row['states']['frame-after'])})),
        ('unjoined-process',lambda row,files:row['dead'].update(wait='WAIT_TIMEOUT')),
        ('detached-creation-low-bit',
            lambda row,files:row['dead']['identity'].update(creation_filetime=process['creation_filetime']+1)),
        ('forced-exit',lambda row,files:row.update(forced_owned_exit=True)),
        ('unattempted-launch-claim',lambda row,files:row.update(launch_attempted=False)),
        ('reversed-Open-actions',lambda row,files:row['actions'].reverse()),
        ('changed-input-bytes',lambda row,files:row['data_after'].update({'synthetic-input.bin':diagnostic.ui.digest(b'changed')})),
        ('hidden-prior-RPC-count',lambda row,files:row['actions'][1].update(source_rpc_count_before=1)),
        ('extra-third-Open',lambda row,files:row['actions'].append(copy.deepcopy(row['actions'][1]))),
    ]
    for name,mutate in mutations:
        changed=copy.deepcopy(prefix);files=copy.deepcopy(inventory);mutate(changed,files)
        rejected('prefix-contract-'+name,lambda changed=changed,files=files:verify(changed,files))

    phase={'started_monotonic':100.0,'deadline_monotonic':280.0,'finished_monotonic':130.0,
        'preparation_order':[['A0','A']],'order':[list(item) for item in diagnostic.ORDER],
        'preparation':{'label':'A0','role':'A','process':copy.deepcopy(process),'finished_monotonic':110.0}}
    primary=[{'label':label,'role':role,'process':{'pid':2000+index,
                  'creation_filetime':134419149735041545+index},
              'started_monotonic':111.0+index*5,'finished_monotonic':115.0+index*5,
              'phase_deadline_monotonic':280.0}
             for index,(label,role) in enumerate(diagnostic.ORDER)]
    prelaunch=positive('prefix-joined-before-any-primary-launch',
        lambda:diagnostic.verify_prefix_completion(phase,prefix,[],complete=False))
    completed=positive('prefix-one-deadline-complete-unchanged-primary-order',
        lambda:diagnostic.verify_prefix_completion(phase,prefix,primary))
    assert prelaunch['primary_reports_checked']==0 and completed['primary_reports_checked']==4
    sequence_mutations=[
        ('missing-original-A0',lambda record,rows:record.update(preparation_order=[])),
        ('missing-fourth-primary',lambda record,rows:rows.pop()),
        ('changed-primary-order',lambda record,rows:rows.__setitem__(slice(1,3),list(reversed(rows[1:3])))),
        ('A1-before-A0-join',lambda record,rows:rows[0].update(started_monotonic=109.0)),
        ('reset-budget-at-A1',lambda record,rows:rows[0].update(phase_deadline_monotonic=291.0)),
        ('reused-prefix-process',lambda record,rows:rows[0].update(process=copy.deepcopy(process))),
        ('detached-prefix-receipt',
            lambda record,rows:record['preparation']['process'].update(creation_filetime=process['creation_filetime']+1)),
    ]
    for name,mutate in sequence_mutations:
        changed=copy.deepcopy(phase);rows=copy.deepcopy(primary);mutate(changed,rows)
        rejected('prefix-order-'+name,
            lambda changed=changed,rows=rows:diagnostic.verify_prefix_completion(changed,prefix,rows))
    rejected('prefix-prelaunch-admission-after-a-primary-already-started',
        lambda:diagnostic.verify_prefix_completion(phase,prefix,primary[:1],complete=False))
    assert len(result['checks'])-before==36
    result['original_prefix_controls']={'synthetic_only':True,'prior_case_count':131,
        'new_case_count':36,'accepted':5,'expected_rejection':31,'product_or_Win32_calls':0,
        'retained_deadline_fixture':retained,'prefix_admission_fixture':admission,
        'prelaunch_fixture':prelaunch,'completed_sequence_fixture':completed,
        'old_failed_run_promoted':False}


def original_prefix_output_control(scratch,positive,rejected,result):
    """One synthetic stdout-size regression through the actual packet emitter."""
    import base64
    import itertools
    import struct
    import zlib
    assert len(result['checks'])==167
    def project_retained_fixture():
        directory=scratch/'prefix-output'
        folder=directory/'preparation/A0';folder.mkdir(parents=True)
        process={'pid':1000,'creation_filetime':134419149735041445}
        window={'class':'SyntheticFrame','text':'synthetic retained output fixture',
                'rect':[40,40,940,740],'visible':True,'enabled':True,'id':0,'dpi':96}
        children=[{'class':'Static','id':100+index,'text':('synthetic full control tree '+str(index)+' ')*20,
                   'rect':[50,50+index,300,60+index],'visible':True,'enabled':True,'dpi':96}
                  for index in range(50)]
        states={}
        for ordinal,name in enumerate(diagnostic.PREFIX_STATE_NAMES):
            state={'window':copy.deepcopy(window),'children':copy.deepcopy(children)}
            state['window']['text']=name
            states[name]={'state':state,'samples':[
                {'file':f'records/p7-desktop-{ordinal*3+index:06d}.bin',
                 'raw':diagnostic.ui.digest(('synthetic surface '+name+' '+str(index)).encode()),
                 'before':copy.deepcopy(state),'after':copy.deepcopy(state)} for index in range(3)]}
        passive=[]
        for ordinal,name in enumerate(diagnostic.PREFIX_STATE_NAMES):
            targets=[('frame',100,'SyntheticFrame',0)]
            if name.startswith('open-'):
                targets.extend([('dialog',200,'#32770',0),('filename',210,'Static',1090),('accept',220,'Button',1)])
            for side in ('before','after'):
                queries=[]
                for target,hwnd,kind,identifier in targets:
                    identity={'hwnd':hwnd,'is_window_before':True,'is_window_after':True,
                              'thread':1001,'pid':1000,'pid_error':0}
                    queries.append({'name':target,'hwnd':hwnd,'class':kind,'id':identifier,
                        'before':identity,'after':copy.deepcopy(identity),
                        'started':101.0,'call_started':101.1,'call_finished':101.2,'finished':101.3,
                        'class_read':{'result':len(kind),'last_error':0},'timeout_ms':1000,
                        'message':0x129,'wparam':0,'lparam':0,'send_flags':2,'transport_result':1,
                        'transport_succeeded':True,'last_error':0,'result':0,
                        'hide_focus':False,'hide_accelerators':False,'active':False,'unknown_bits':0})
                passive.append({'schema':diagnostic.PASSIVE_SCHEMA,'clock':'monotonic_seconds',
                    'status':'COMPLETE_PASSIVE_READ','process':process,'no_setters':True,
                    'zero_ui_state_is_valid':True,'state':name,'boundary':side,
                    'sequence':ordinal*3+(3 if side=='after' else 0),'frame_hwnd':100,
                    'target_hwnd':200 if name.startswith('open-') else 100,
                    'started':101.0,'finished':101.6,'deadline':280.0,'queries':queries,
                    'keyboard_cues':{'action':0x100a,'ui_param':0,'flags':0,'started':101.4,'finished':101.5,
                        'api_result':1,'success':True,'last_error':0,'value':0,'value_valid':True,'value_is_true':False}})
        assert len(passive)==8 and sum(len(row['queries']) for row in passive)==20
        value={'schema':diagnostic.SCHEMA,'scope':diagnostic.SCOPE,'label':'A0','role':'A',
            'mode':'shell-icon-original-prefix-A0','status':'SYNTHETIC_OUTPUT_FIXTURE_NOT_RUNTIME',
            'preparation_only':True,'process':process,'source_rpc':None,'getpixel_calls':0,'source_pixel_reads':0,
            'started_monotonic':101.0,'finished_monotonic':110.0,'phase_deadline_monotonic':280.0,
            'exit_code':0,'dead':{'identity':process,'wait':'WAIT_OBJECT_0','exit_code':0},
            'states':states,'passive_ui_state':passive,
            'actions':[{'index':index,'command':0xe101,'cancel':2,'source_rpc_count_before':0,
                'metadata_readiness_file':f'metadata-readiness-open-{index}.json',
                'metadata_readiness':diagnostic.ui.digest(b'synthetic retained metadata')}
                for index in (1,2)],
            'external_environment_preparation':[{'phase':'ordinary_initial_focus_only','pid':1000,
                'window_class':'SyntheticFrame','caret_before':0xffffffff,'caret_after':0xffffffff,
                'ordinary_pane_cycle':True,'focus_preserved':True}],
            'external_capture_environment':[{'sequence':index,'pid':1000,'target_hwnd':100,
                'phase':'static_after_redraw','caret_before':0xffffffff,'caret_after':0xffffffff,
                'set_succeeded':True,'focus_preserved':True} for index in range(12)]}
        diagnostic.save(folder/'report.json',value)
        original_report=(folder/'report.json').read_bytes()
        assert len(original_report)>131072  # Whole trees cannot fit the stdout packet.
        phase={'synthetic_only':True,'started_monotonic':100.0,
               'deadline_monotonic':280.0,'finished_monotonic':130.0}
        diagnostic.save(directory/'phase.json',phase)
        phase_bytes=(directory/'phase.json').read_bytes()
        def chunk(kind,data):
            return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
        # A valid 1024x768 RGB PNG with an explicit synthetic text chunk fills
        # the declared 64-KiB readout cap. No real screenshot is claimed.
        png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',1024,768,8,2,0,0,0))
        png+=chunk(b'IDAT',zlib.compress((b'\0'+b'\x01\x02\x03'*1024)*768))
        end=chunk(b'IEND',b'');keyword=b'SyntheticFixture\0'
        padding=65536-len(png)-len(end)-12-len(keyword)
        assert padding>0
        png+=chunk(b'tEXt',keyword+b'x'*padding)+end
        assert len(png)==65536
        (folder/'open-2-initial.png').write_bytes(png)
        pairs=[{'first':one,'second':two,'states':{name:{'controls_equal':True,
                    'full_RGB':{'pixels':0,'changed_pixels':[]}} for name in diagnostic.PREFIX_STATE_NAMES}}
               for one,two in itertools.combinations(['A0',*[name for name,_ in diagnostic.ORDER]],2)]
        report={'status':'SYNTHETIC_OUTPUT_FIXTURE_NOT_RUNTIME',
            'preparation':{'synthetic_only':True,'passive_UI_state':copy.deepcopy(passive)},
            'common_pairs':pairs}
        lines=diagnostic.compact_prefix_packets(directory,report,diagnostic.ui.digest(b'synthetic replay identity'))
        assert len(lines)==12 and sum(len(line.encode())+1 for line in lines)<=1048576
        decoded={}
        for line in lines:
            envelope=json.loads(line);body=envelope['packet_json'].encode()
            assert envelope['event']=='original_prefix_facts'
            assert len(body)<=131072 and envelope['packet_identity']==diagnostic.ui.digest(body)
            assert envelope['kind'] not in decoded
            decoded[envelope['kind']]=json.loads(body)
        summary=decoded['prefix_summary'];row=decoded['prefix_A0']
        assert base64.b64decode(summary['phase']['original_bytes'],validate=True)==phase_bytes
        assert summary['phase']['identity']==diagnostic.ui.digest(phase_bytes)
        assert row['raw_report_identity']==diagnostic.ui.digest(original_report)
        assert set(row['states'])==set(diagnostic.PREFIX_STATE_NAMES)
        expected_fields={'file','raw','before_full_state_identity','after_full_state_identity','retained_report_sample_path'}
        canonical=lambda item:diagnostic.ui.digest(json.dumps(item,sort_keys=True,separators=(',',':')).encode())
        samples=[]
        for name in diagnostic.PREFIX_STATE_NAMES:
            shown=row['states'][name];original=states[name]
            assert shown['state']['child_count']==50 and 'children' not in shown['state']
            assert shown['state']['full_state_identity']==canonical(original['state'])
            assert len(shown['samples'])==3
            for index,(sample,old) in enumerate(zip(shown['samples'],original['samples'])):
                assert set(sample)==expected_fields and sample['file']==old['file'] and sample['raw']==old['raw']
                assert sample['before_full_state_identity']==canonical(old['before'])
                assert sample['after_full_state_identity']==canonical(old['after'])
                assert sample['retained_report_sample_path']==['states',name,'samples',index]
                samples.append(sample['file'])
        assert len(samples)==len(set(samples))==12
        assert row['sample_projection']['full_before_after_retained_in']=='preparation/A0/report.json'
        assert set(row['sample_projection']['fields'])==expected_fields
        assert row['full_control_trees_in_retained_report_not_duplicated_in_stdout'] is True
        assert row['report_projection']['passive_ui_state']==passive
        assert 'passive_UI_state' not in row['verified_facts']
        declared=row['verified_facts_projection']
        assert declared['omitted_duplicate_field']=='passive_UI_state'
        assert declared['printed_once_at']==['report_projection','passive_ui_state']
        assert declared['retained_replay_path']==['preparation','passive_UI_state']
        assert declared['canonical_identity']==canonical(passive)
        picture=row['original_Open2_PNG']
        assert picture['identity']==diagnostic.ui.digest(png)
        assert picture['no_reencoding_crop_or_image_change'] is True
        assert base64.b64decode(picture['original_bytes'],validate=True)==png
        for pair in pairs:
            printed=decoded['common_'+pair['first']+'_'+pair['second']]
            assert printed['comparison_available'] is True and printed['facts']==pair
        assert all(packet['stdout_projection']['no_unreported_truncation'] is True for packet in decoded.values())
        assert (folder/'report.json').read_bytes()==original_report
        assert (folder/'open-2-initial.png').read_bytes()==png
        return {'synthetic_only':True,'actual_emitter_calls':1,'packets':len(lines),'samples_bound':len(samples),
            'PNG_bytes':len(png),'retained_report_bytes':len(original_report),
            'packet_body_max_bytes':max(len(json.loads(line)['packet_json'].encode()) for line in lines),
            'encoded_total_bytes':sum(len(line.encode())+1 for line in lines),
            'passive_packets_printed_once':8,'product_or_Win32_calls':0}
    result['original_prefix_output_control']=positive(
        'prefix-stdout-full-tree-projection-passive-dedup-and-64KiB-PNG',project_retained_fixture)
    assert len(result['checks'])==168


def run(report_path):
    report_path = report_path.resolve()
    assert not report_path.exists(), 'preflight must not overwrite retained evidence'
    report_path.parent.mkdir(parents=True, exist_ok=True)
    checks = []
    result = {'status': 'FAIL_PORTABLE_PROTOCOL', 'release_ready': False,
              'scope': 'SHELL_ICON_BOUNDARY_PORTABLE_CONTROLS_ONLY',
              'windows_ui_or_registry_calls': 0, 'product_launches': 0, 'compiler_runs': 0,
              'header_runtime_ownership': 'NOT_RUN_SOURCE_REVIEW_BOUND_ONLY',
              'checks': checks}

    def positive(name, function):
        returned = function()
        checks.append({'case': name, 'result': 'PASS'})
        return returned

    def rejected(name, function):
        try:
            function()
        except AssertionError as error:
            checks.append({'case': name, 'result': 'REJECTED', 'reason': str(error)})
        else:
            raise AssertionError(('negative control accepted', name))

    try:
        plan = positive('actual-source-plan-binding', lambda: diagnostic.freeze(require_tracked=False))
        result['inputs'] = {name: diagnostic.info(diagnostic.ROOT / name) for name in diagnostic.NEW_FILES}
        header = diagnostic.HEADER.read_bytes()
        positive('reviewed-observer-one-shot-caps-and-resource-contract', lambda: approved_observer(header))
        rejected('unreviewed-observer-byte-change', lambda: approved_observer(header + b'\n'))
        for key, replacement in (
                ('request_message', diagnostic.MESSAGE + 1), ('source_rpc_per_launch', 2),
                ('source_observer_limit_ms', 1801), ('release_ready', True),
                ('order', [['A1', 'A'], ['A2', 'A'], ['B1', 'B'], ['B2', 'B']])):
            changed = copy.deepcopy(plan); changed[key] = replacement
            rejected('plan-' + key, lambda changed=changed: diagnostic.check_plan(changed))
        for key, field in (('source_limits', 'icon_edge'), ('artifact_limits', 'file_bytes')):
            changed = copy.deepcopy(plan); changed[key][field] += 1
            rejected('plan-' + field + '-cap', lambda changed=changed: diagnostic.check_plan(changed))
        for field in ('seconds','maximum_probes','children'):
            changed=copy.deepcopy(plan);changed['metadata_readiness'][field]+=1
            rejected('plan-metadata-'+field,lambda changed=changed:diagnostic.check_plan(changed))
        positive('actual-existing-message-namespace', lambda: diagnostic.message_inventory(
            plan['baseline_files'], lambda name: (diagnostic.ROOT / name).read_bytes()))
        for index, expression in enumerate(('WM_APP + 0x6d3', 'WM_USER + 0x82d3', '0x86d3')):
            rejected('rpc-collision-' + str(index), lambda expression=expression:
                     diagnostic.message_inventory({'source/owned.h': {}}, lambda name: expression.encode()))

        with tempfile.TemporaryDirectory(prefix='shell-icon-preflight-', dir=report_path.parent) as scratch:
            scratch = Path(scratch)
            # Only the three prospective failure boundaries: bounded metadata,
            # metadata-derived pixel coordinates, and hidden-button geometry.
            good=metadata_fixture();journal=readiness_fixture([good,good,good])
            verify=lambda record:diagnostic.verify_metadata_readiness(record,{'pid':22,'creation_filetime':123},100,200,180)
            snapshot=positive('three-literal-complete-metadata-observations',lambda:verify(journal))
            vanished=copy.deepcopy(good)
            vanished['children'][1]['after'].update(is_window_before=False,is_window_after=False,thread=0,pid=0)
            vanished['children'][1]['read_error']='rect_failed'
            with_partial=readiness_fixture([good,vanished,good,good,good])
            positive('vanished-child-retained-before-three-new-complete-observations',lambda:verify(with_partial))
            assert with_partial['probes'][1]['outcome']['status']=='PARTIAL_METADATA'
            assert with_partial['probes'][1]['children'][1]['after']['is_window_after'] is False
            changed=copy.deepcopy(vanished);changed['children'][1]['before']['pid']=99
            rejected('known-foreign-child-never-hidden-by-later-disappearance',lambda:
                diagnostic.classify_metadata_probe(changed,22,100,200))
            changed=copy.deepcopy(good);changed['owner_hwnd']=999
            identity=copy.deepcopy(good['frame']['before']);identity.update(hwnd=999,pid=99)
            changed['relations']=[{'hwnd':999,'identity':identity}]
            rejected('live-foreign-modal-owner',lambda:diagnostic.classify_metadata_probe(changed,22,100,200))
            changed=copy.deepcopy(good);changed['enumeration_overflow']=True
            rejected('metadata-child-cap-before-complete-classification',lambda:
                diagnostic.classify_metadata_probe(changed,22,100,200))
            changed=readiness_fixture([good,good])
            rejected('only-two-complete-observations',lambda:verify(changed))
            changed=copy.deepcopy(journal);changed['probes'][1]['children'][1]['metadata']['rect'][0]+=1
            rejected('changed-metadata-cannot-reuse-stability-claim',lambda:verify(changed))
            changed=copy.deepcopy(journal);changed['probes']*=17
            rejected('more-than-fifty-metadata-probes',lambda:verify(changed))
            projection=lambda row:{key:row[key] for key in ('id','class','text','rect','visible','enabled')}
            state={'window':projection(snapshot['window']),
                'children':[dict(projection(row),parent_index=(-1 if index==0 else 0))
                            for index,row in enumerate(snapshot['children'])]}
            basis=diagnostic.toolbar_basis(snapshot,state)
            pixel={'method':'GetPixel_same_screen_DC','basis':basis,'available':True,
                'points':[{'point':list(point),'colorref':0x030201,'rgb':[1,2,3]}
                          for point in diagnostic.getpixel_points(basis['toolbar_rect'])]}
            positive('all-260-points-bound-to-actual-toolbar-rectangle',lambda:diagnostic.verify_pixel_points(pixel,basis))
            assert pixel['points'][0]['point']==[312,184] and pixel['points'][-1]['point']==[312,202]
            changed=copy.deepcopy(pixel);changed['points'][0]['point']=[202,140]
            rejected('old-absolute-GetPixel-point',lambda:diagnostic.verify_pixel_points(changed,basis))
            changed=copy.deepcopy(state);changed['children'][0]['class']='Unrelated Parent'
            rejected('toolbar-with-wrong-parent-class',lambda:diagnostic.toolbar_basis(snapshot,changed))
            changed=copy.deepcopy(state);changed['children'].append(copy.deepcopy(changed['children'][1]))
            rejected('two-visible-address-toolbar-candidates',lambda:diagnostic.toolbar_basis(snapshot,changed))
            rejected('relative-points-outside-actual-small-toolbar',lambda:diagnostic.getpixel_points([310,176,326,192]))
            visible={'index':0,'button_read_result':1,'button_available':True,'image':0,'command':100,
                'state':4,'style':0,'hidden':False,'rect_query_called':True,'rect_result':1,'rect_client':[0,0,24,34]}
            hidden={**visible,'index':1,'image':-1,'state':12,'hidden':True,
                'rect_query_called':False,'rect_result':None,'rect_client':None}
            packet={'status':'OBSERVED_API_DERIVED_ICON','reason':'complete','button_count':2,
                'buttons':[visible,hidden],'selected_button':0,'hot_button':-1,'selected_button_rect_client':[0,0,24,34]}
            positive('hidden-callback-row-retained-without-rectangle-query',lambda:diagnostic.verify_button_metadata(packet))
            failed_read={'status':'UNAVAILABLE','reason':'button_read_failed','button_count':2,
                'buttons':[visible,{'index':1,'button_read_result':0,'button_available':False}]}
            positive('unavailable-partial-button-read-retains-failing-row',lambda:diagnostic.verify_button_metadata(failed_read))
            failed_rect={'status':'UNAVAILABLE','reason':'button_rect_failed','button_count':2,
                'buttons':[visible,{**visible,'index':1,'rect_result':0,'rect_client':None}]}
            positive('visible-rectangle-failure-remains-unavailable',lambda:diagnostic.verify_button_metadata(failed_rect))
            for name,changed in (
                    ('hidden-rectangle-query',copy.deepcopy(packet)),
                    ('visible-rectangle-failure-claimed-observed',copy.deepcopy(failed_rect)),
                    ('incomplete-observed-button-list',copy.deepcopy(packet)),
                    ('hidden-image-cannot-be-selected-visible',copy.deepcopy(packet)),
                    ('failed-read-cannot-claim-nonzero-return',copy.deepcopy(failed_read))):
                if name=='hidden-rectangle-query':changed['buttons'][1]['rect_query_called']=True
                elif name=='visible-rectangle-failure-claimed-observed':changed['status']='OBSERVED_API_DERIVED_ICON'
                elif name=='incomplete-observed-button-list':changed['buttons'].pop()
                elif name=='hidden-image-cannot-be-selected-visible':changed['buttons'][0].update(state=12,hidden=True,rect_query_called=False,rect_result=None,rect_client=None)
                else:changed['buttons'][1]['button_read_result']=1
                rejected(name,lambda changed=changed:diagnostic.verify_button_metadata(changed))
            for role, legacy in (('A', True), ('B', False)):
                name, _, anchor, _, _ = diagnostic.additions(legacy)
                raw = (diagnostic.git('show', diagnostic.ui.PIN + ':' + name) if legacy
                       else (diagnostic.ROOT / name).read_bytes())
                folder = scratch / ('source-' + role)
                source = folder / name; source.parent.mkdir(parents=True)
                (folder / 'tests').mkdir(exist_ok=True)
                source.write_bytes(raw)
                record = positive('exact-body-reversible-Attach-' + role,
                                  lambda: diagnostic.add_observer(folder, legacy))
                restored = source.read_bytes().replace(record['include'].encode(), b'', 1)
                restored = restored.replace(record['insertion'].encode(), b'', 1)
                assert restored == raw and record['before'] == diagnostic.ui.digest(raw)
                # An ambiguous anchor must fail before either source/header write.
                bad = raw + b'\n' + anchor.encode(); source.write_bytes(bad)
                rejected('ambiguous-Attach-anchor-' + role,
                         lambda: diagnostic.add_observer(folder, legacy))
                assert source.read_bytes() == bad

            first = bytes((0x11, 0x22, 0x33, 0x00, 0xa0, 0xb0, 0xc0, 0xff))
            assert diagnostic.bgrx_rgb(first, 2, 1) == bytes((0x33, 0x22, 0x11, 0xc0, 0xb0, 0xa0))
            reserved = first[:3] + b'\x7f' + first[4:]
            difference = positive('reserved-only-change-kept-separate-from-RGB',
                                  lambda: diagnostic.representation_difference(first, reserved, 2, 1))
            assert difference['full_raw_equal'] is False and difference['rgb']['pixels'] == 0
            assert difference['first_full_raw'] == diagnostic.ui.digest(first)
            assert difference['second_full_raw'] == diagnostic.ui.digest(reserved)
            assert difference['reserved_fourth_bytes_differ'] == 1
            assert difference['fourth_byte_is_not_interpreted_as_alpha'] is True
            changed_rgb = bytes((first[0] + 1,)) + first[1:]
            difference = positive('one-BGR-channel-change-is-one-RGB-pixel',
                                  lambda: diagnostic.representation_difference(first, changed_rgb, 2, 1))
            assert difference['rgb']['pixels'] == 1 and difference['reserved_fourth_bytes_differ'] == 0
            assert difference['rgb']['maximum_channel_difference'] == 1
            assert difference['rgb']['changed_pixels'] == [
                {'point': [0, 0], 'before': [0x33, 0x22, 0x11], 'after': [0x33, 0x22, 0x12]}]
            result['reserved_only_fixture'] = diagnostic.representation_difference(first, reserved, 2, 1)
            rejected('truncated-BGRX-input', lambda: diagnostic.representation_difference(first, first[:-1], 2, 1))

            # Exercise the actual restore proof verifier on a memory registry;
            # no Win32 registry object or Windows API is instantiated.
            restored_dir = scratch / 'restoration'; restored_dir.mkdir()
            registry = MemoryRegistry(tree([value('State', 3, b'observed')]))
            before = registry.packet(); target = copy.deepcopy(before)
            target['trees'][diagnostic.shell.COMMON] = tree([value('State', 3, b'host')])
            diagnostic.save(restored_dir / 'before.json', before)
            registry.restore(target['trees'][diagnostic.shell.COMMON], restored_dir / 'restore.json',
                             before['trees'][diagnostic.shell.COMMON])
            after = registry.packet(); diagnostic.save(restored_dir / 'after.json', after)

            def restoration():
                identities = {name: diagnostic.info(restored_dir / (name + '.json'))
                              for name in ('before', 'after', 'restore')}
                return diagnostic.verify_restoration(restored_dir, target, identities)

            positive('literal-host-restore-and-readonly-view-proof', restoration)
            changed = copy.deepcopy(after)
            changed['trees'][diagnostic.shell.VIEWS[0]] = tree(root=diagnostic.shell.VIEWS[0])
            diagnostic.save(restored_dir / 'after.json', changed)
            rejected('readonly-view-change-despite-updated-file-hash', restoration)
            diagnostic.save(restored_dir / 'after.json', after)
            journal = diagnostic.load(restored_dir / 'restore.json')
            changed = copy.deepcopy(journal); changed['restored'] = False
            diagnostic.save(restored_dir / 'restore.json', changed)
            rejected('unfinished-registry-restore-is-not-cleanup-proof', restoration)
            diagnostic.save(restored_dir / 'restore.json', journal)

            bundle = scratch / 'bundle'; bundle.mkdir()
            (bundle / 'owned.bin').write_bytes(b'owned evidence')
            fake_binding = {'fixture': 'portable-only-no-CI-admission'}
            inventory = {'owned.bin': diagnostic.info(bundle / 'owned.bin')}
            seal = {'schema': diagnostic.SCHEMA, 'scope': diagnostic.SCOPE,
                    'release_ready': False, 'never_release_product': True,
                    'binding': fake_binding, 'plan': diagnostic.info(diagnostic.PLAN),
                    'support': result['inputs'], 'files': inventory, 'limits': plan['artifact_limits']}

            def verify_bundle(record, location=bundle):
                diagnostic.save(location / 'sealed.json', record)
                # Only CI identity/source setup is isolated. The path, symlink,
                # limits, content hashes and inventory checks are the real body.
                with patch.object(diagnostic, 'freeze', return_value=plan), \
                     patch.object(diagnostic, 'binding', return_value=fake_binding):
                    return diagnostic.verify_seal(location)

            positive('bounded-real-sealed-file-roundtrip', lambda: verify_bundle(seal))
            for bad_path in ('../outside.bin', '/absolute.bin', 'C:/outside.bin', 'C:relative.bin', 'x\\owned.bin'):
                changed = copy.deepcopy(seal); changed['files'] = {bad_path: inventory['owned.bin']}
                rejected('artifact-path-' + bad_path, lambda changed=changed: verify_bundle(changed))
            for name, changed_files in (
                    ('per-file-limit', {'owned.bin': {**inventory['owned.bin'], 'bytes': plan['artifact_limits']['file_bytes'] + 1}}),
                    ('file-count-limit', {str(index): {'bytes': 0, 'sha256': '0' * 64}
                                          for index in range(plan['artifact_limits']['files'] + 1)}),
                    ('total-byte-limit', {str(index): {'bytes': plan['artifact_limits']['file_bytes'], 'sha256': '0' * 64}
                                         for index in range(plan['artifact_limits']['bytes'] // plan['artifact_limits']['file_bytes'] + 1)})):
                changed = copy.deepcopy(seal); changed['files'] = changed_files
                rejected('artifact-' + name, lambda changed=changed: verify_bundle(changed))
            # Model only the filesystem's symlink predicate, so the real parent
            # traversal guard is tested without requiring Windows link privilege.
            # No data reader or path-normalization implementation is replaced.
            class MarkedLinkPath(type(bundle)):
                def is_symlink(self):
                    return self.name == 'marked-link' or super().is_symlink()
            (bundle / 'marked-link').mkdir()
            (bundle / 'marked-link/file.bin').write_bytes(b'owned evidence')
            modeled = MarkedLinkPath(bundle)
            assert (modeled / 'marked-link/file.bin').parent.is_symlink()
            changed = copy.deepcopy(seal); changed['files'] = {'marked-link/file.bin': inventory['owned.bin']}
            rejected('artifact-parent-symlink-metadata', lambda: verify_bundle(changed, modeled))
            (bundle / 'marked-link/file.bin').unlink(); (bundle / 'marked-link').rmdir()
            changed = copy.deepcopy(seal); changed['files']['owned.bin']['sha256'] = '0' * 64
            rejected('artifact-tampered-byte-identity', lambda: verify_bundle(changed))

            env = scratch / 'unavailable-environment'; (env / 'environment').mkdir(parents=True)
            history_tree = tree(children=[{'path': 'LastVisitedPidlMRU', 'values': [
                value('0', 3, 'JPEGsnoop.exe\0'.encode('utf-16-le') + b'\x00\xff')]}])
            host = MemoryRegistry(history_tree).packet()
            history = diagnostic.prior_jpegsnoop_history(host)
            diagnostic.save(env / 'environment/prior-app-history.json', history)
            environment = {'environment_inconclusive': {'reason': 'prior_JPEGsnoop_CommonDialog_history'}}
            outcome = positive('environment-inconclusive-retains-proved-reason', lambda:
                               diagnostic.verify_environment_outcome(env, environment, host, {}))
            assert outcome == {'reason': environment['environment_inconclusive']['reason'],
                               'product_launches': 0, 'capture_samples': 0}
            result['environment_fixture'] = outcome
            changed = {**environment, 'launch_attempted': True}
            rejected('prior-history-cannot-explain-an-already-launched-product', lambda:
                     diagnostic.verify_environment_outcome(env, changed, host, {}))
            changed = {'environment_inconclusive': {'reason': 'arbitrary-controller-failure'}}
            rejected('unknown-failure-cannot-be-relabelled-environment', lambda:
                     diagnostic.verify_environment_outcome(env, changed, host, {}))
            diagnostic.save(env / 'environment/prior-app-history.json', [])
            rejected('environment-reason-without-matching-retained-history', lambda:
                     diagnostic.verify_environment_outcome(env, environment, host, {}))

            continuation_controls(scratch,positive,rejected,result)
            borrowed_color_controls(scratch,positive,rejected,result)
            original_prefix_controls(scratch,positive,rejected,result)
            original_prefix_output_control(scratch,positive,rejected,result)

        assert {name: diagnostic.info(diagnostic.ROOT / name) for name in diagnostic.NEW_FILES} == result['inputs']
        result['status'] = 'PASS_PORTABLE_PROTOCOL_ONLY'
    except Exception:
        result['error'] = traceback.format_exc()
    result['case_count'] = len(checks)
    diagnostic.save(report_path, result)
    print(json.dumps({'status': result['status'], 'cases': len(checks), 'report': str(report_path)}))
    return 0 if result['status'] == 'PASS_PORTABLE_PROTOCOL_ONLY' else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True)
    raise SystemExit(run(parser.parse_args().report))
