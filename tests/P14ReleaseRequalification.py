"""Requalify AMD64 without discarding previous review; retain pinned ARM64."""
import json,sys
from pathlib import Path
from P14Cpp20Trial import CHANGED
from P13NetworkDefinitionTiming import checked_prior,replay,subruns,INVOCATIONS,PRIOR_RUN,CASES,sha
from P14AMD64Timing import subruns as fresh_subruns,INVOCATIONS as FRESH
from P13UpdateStubTrial import git,tree
PIN='8bd29bb9ed3cee2dd584ba738230ce01ec2bd345'
BASE='564b44cd4e4b4f9e7b6c1f3adc5d60c139a2bb8f'
def main(root,out):
    current=Path(__file__).resolve().parents[1]
    pinned=current/'_pinned'
    assert git(pinned,'rev-parse','HEAD').decode().strip()==PIN
    assert len(tree(current))==135 and tree(current)==tree(pinned)
    revision=git(current,'rev-parse','HEAD').decode().strip()
    # All fixture and harness sources unchanged from the qualified ARM64 run.
    for path in ('tests/Generate_Windows_Native_Batch.py','tests/WindowsNativeBatchEntry.inl','tests/WindowsNativeBatchDriver.inl','tests/P14LegacyYccParity.py','tests/P14Cpp20Trial.py','tests/P14IntegrityParity.py','tests/P14IntegrityProbe.cpp','tests/SignatureTableParity.py','tests/P12HistoricalBaseline.py','tests/P12HistoricalRepair.py','tests/P13NetworkDefinitionTiming.py'):
        assert git(current,'show','HEAD:'+path)==git(pinned,'show','HEAD:'+path),path
    result={'status':'FAIL','errors':{},'checks':{},'lanes':{},'production_blobs_identical':135,'retained_run':49004137911}
    def load(lane,name):return json.loads((root/lane/name).read_text(encoding='utf-8-sig'))
    lanes={}
    def validate(lane,arch,commit,new=False,reviewed=()):
        prior=checked_prior(root/('prior-'+arch),arch)
        count=FRESH[arch] if new else INVOCATIONS[arch]
        schedule=fresh_subruns if new else subruns
        t=replay(load(lane,'timing-control.json'),arch,lambda r,w:schedule(arch,r,w),count,set(reviewed))
        assert t['prior_run']==PRIOR_RUN[arch] and t['prior_report_sha256']==sha((root/('prior-'+arch)/'timing-control.json').read_bytes())
        for label,_,_,_ in CASES:
            for field in ('inputs','files'):assert t['cases'][label][field]==prior['cases'][label][field]
        for name in ('trial.json','historical.json','repair.json'):
            r=load(lane,name);assert r['status']=='PASS' and r['architecture']==arch,(name,r['status'])
        p=load(lane,'provenance.json');assert p['reference_commit']==BASE and p['candidate_commit']==commit
        q=load(lane,'trial.json')
        assert q['source']=={'changed':CHANGED,'unchanged':125,'standard':'stdcpp20','configurations':['Release|x64','Release|ARM64']}
        assert q['pe']['resource_count']==129 and q['pe']['size_delta']==(-296960 if arch=='x64' else -6144)
        assert q['pe']['comparison']['exact_resources'] and q['pe']['reference_dlls']==q['pe']['candidate_dlls']
        assert q['runtime']['reference']==q['runtime']['candidate'] and q['local_db']['status']=='PASS_PARITY_ONLY'
        assert q['local_db']['db001_status']==('PASS' if arch=='x64' else 'FAIL_MISSING_PERSISTED_ENTRY')
        sig=load(lane,'signature-table.json')
        assert sig['status']=='PASS' and sig['rows']==3347 and sig['exact_lookups_per_run']==6694
        assert sig['sha256']=='ff186d28ce58a866f087265e20f1ad7bf3adffbedccb698dd0f8d4e41d3bab7b'
        integrity=load(lane,'integrity-parity.json')
        assert integrity['status']=='PASS' and integrity['cases']==126 and not integrity['differences']
        assert integrity['semantic_sha256']=='62d3900e8ca51f09fbfb5c9dfaecda61ea4c8dbf7c538086e02a630c741a5c5b'
        idct=load(lane,'idct-parity.json')
        assert idct['status']=='PASS' and idct['words']==12288 and idct['sha256']=='efb79ecdbb84fc5be5af9904843bbbe5d34a699a357ff7f98be503a4c5db344f'
        pixels=load(lane,'legacy-ycc-parity.json')
        assert pixels['status']=='PASS' and pixels['cases']==48 and len(pixels['files'])==48 and not pixels['differences']
        result['lanes'][lane]={'status':t['status'],'invocations':count,'size_delta':q['pe']['size_delta'],'timing_sha256':sha((root/lane/'timing-control.json').read_bytes()),'reviewed':list(reviewed),'cases':{k:{'status':v['status'],'ratio':v['candidate_over_reference']} for k,v in t['cases'].items()}}
        return t
    for lane,arch,commit,new,reviewed in [('old-x64','x64',PIN,False,('repair0-w16-24-input',)),('ARM64','ARM64',PIN,False,()),('x64','x64',revision,True,())]:
        try:lanes[lane]=validate(lane,arch,commit,new,reviewed)
        except Exception as e:result['errors'][lane]=repr(e)
    # Even when fresh timing needs review, compare the original functional
    # pixel reports independently; never mask a real cross-architecture difference.
    try:
        result['checks']['original_ycc_48']=load('old-x64','legacy-ycc-parity.json')['files']==load('ARM64','legacy-ycc-parity.json')['files']
        result['checks']['fresh_ycc_48']=load('x64','legacy-ycc-parity.json')['files']==load('ARM64','legacy-ycc-parity.json')['files']
        for label,_,_,_ in CASES:
            for field in ('inputs','files'):
                result['checks'][label+'-'+field]=all(load(l,'timing-control.json')['cases'][label][field]==load('ARM64','timing-control.json')['cases'][label][field] for l in ('old-x64','x64'))
        assert len(result['checks'])==18 and all(result['checks'].values())
    except Exception as e:result['errors']['cross']=repr(e)
    result['status']='PASS' if not result['errors'] else 'FAIL'
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Release requalification '+json.dumps(result),flush=True)
    assert result['status']=='PASS'
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
