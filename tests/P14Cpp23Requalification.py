"""P1.4b2a independent fresh/retained timing and historical replay."""
import json,sys,traceback
from pathlib import Path
from P13UpdateStubTrial import git,tree
from P14Cpp23Timing import checked_prior,subruns,INVOCATIONS,PRIOR_RUN
from P14Cpp23AMD64Timing import subruns as fresh_subruns,INVOCATIONS as FRESH
from P13NetworkDefinitionTiming import replay,CASES,sha
from P12HistoricalBaseline import compare_rows
from P14Cpp23Cross import main as functional_cross
PIN='45cf0c833ea638b997c17d7d8d7d32a0d7a338d3'
BASE='43dadb6032c2340740bf54ed5c82c4dd43ab46ba'
B2='a27f94209c4fdfcd0e6b50bdc85e5425d946d725'
REVIEWED={'repair0-w1-24-input','repair0-w4-24-input'}
def main(root,out):
    current=Path(__file__).resolve().parents[1]
    pinned=current/'_b1'
    assert git(pinned,'rev-parse','HEAD').decode().strip()==PIN
    assert tree(current)==tree(pinned) and len(tree(current))==135
    b2=current/'_b2'
    assert git(b2,'rev-parse','HEAD').decode().strip()==B2 and tree(current)==tree(b2)
    for path in ('tests/P14Cpp23Trial.py','tests/P14Cpp23Integrity.py','tests/P14Cpp23Cross.py','tests/P14Cpp23Timing.py','tests/P12HistoricalBaseline.py','tests/P12HistoricalRepair.py','tests/SignatureTableParity.py','tests/Generate_Windows_Native_Batch.py','tests/WindowsNativeBatchEntry.inl','tests/WindowsNativeBatchDriver.inl','tests/P12HistoricalTimingControl.py','tests/P13UrlCleanupArmTiming.py'):
        assert git(current,'show','HEAD:'+path)==git(b2,'show','HEAD:'+path),path
    revision=git(current,'rev-parse','HEAD').decode().strip()
    result={'status':'FAIL','errors':{},'checks':{},'lanes':{},'production_blobs_identical':135}
    def load(path):return json.loads(path.read_text(encoding='utf-8-sig'))
    def check(key,fn):
        try:fn()
        except Exception:result['errors'][key]=traceback.format_exc()
    check('functional',lambda:functional_cross(root,out.parent/'functional-cross.json'))
    for lane_name,arch,commit,fresh,reviewed in (('old-x64','x64',B2,False,REVIEWED),('ARM64','ARM64',B2,False,set()),('x64','x64',revision,True,set())):
        def lane():
            folder=root/lane_name;prior=root/'release'/arch;old=checked_prior(prior,arch)
            q=load(folder/'cpp23-trial.json')
            assert q['status']=='PASS' and q['architecture']==arch
            pinned_b1=load(root/'b1-prior'/arch/'cpp23-trial.json')
            assert pinned_b1['status']=='PASS' and pinned_b1['architecture']==arch
            for k in ('source','language','release_comparison','debug_comparison'):
                # toolset may be serviced; actual current language evidence is retained
                if k=='language':assert q[k]['mode']==pinned_b1[k]['mode']
                else:assert q[k]==pinned_b1[k],k
            for k in ('release_smoke','debug_smoke','idct'):
                assert q[k]==pinned_b1[k],k
            assert q['integrity']['semantic_sha256']==pinned_b1['integrity']['semantic_sha256']
            assert q['local_db']==pinned_b1['local_db']
            t=load(folder/'timing-control.json')
            assert t['comparison']=='C++20 versus C++23'
            schedule=fresh_subruns if fresh else subruns
            count=FRESH[arch] if fresh else INVOCATIONS[arch]
            t=replay(t,arch,lambda r,w:schedule(arch,r,w),count,reviewed)
            assert t['prior_run']==PRIOR_RUN[arch] and t['prior_report_sha256']==sha((prior/'timing-control.json').read_bytes())
            for label,_,_,_ in CASES:
                for field in ('inputs','files'):
                    assert t['cases'][label][field]==old['cases'][label][field]
            h=load(folder/'historical.json');hp=load(prior/'historical.json')
            rp=load(folder/'repair.json');rp0=load(prior/'repair.json')
            provenance=load(folder/'provenance.json')
            assert provenance['reference_commit']==BASE and provenance['candidate_commit']==commit
            assert h['provenance']==provenance and h['architecture']==rp['architecture']==arch
            assert h['status']==rp['status']=='PASS' and h['inputs_unchanged'] and rp['inputs_unchanged']
            assert len(h['comparisons'])==7 and len(rp['comparisons'])==33
            assert all(v['status']=='PASS' for obj in (h,rp) for v in obj['comparisons'].values())
            assert h['inputs']==hp['inputs'] and h['known_objects']==hp['known_objects']
            assert rp['inputs']==rp0['inputs'] and rp['reference_pixel_sha256']==rp0['reference_pixel_sha256']
            assert set(h['runs'])==set(hp['runs']) and set(rp['runs'])==set(rp0['runs'])
            # Historical labels are aliases; old candidate is qualified C++20.
            for label,v in h['runs'].items():
                target=hp['runs'][label.replace('1.8.6.6','1.8.6.8')]
                assert v['status']=='PASS' and not v['truth_failures']
                assert compare_rows(v['originals'],target['originals'])['status']=='PASS'
            for label,v in rp['runs'].items():
                target=rp0['runs'][label.replace('1.8.6.6','1.8.6.8')]
                assert v['status']=='PASS'
                for field in ('files','originals','repairs','output_inventory','repeat_inventory'):
                    if field in target:assert v[field]==target[field],(label,field)
            for label in ('1.8.6.6','1.8.6.8'):
                assert h['harnesses'][label]['sha256']==rp['harnesses'][label]==t['harnesses'][label]
            sig=load(folder/'signature-table.json')
            assert sig['status']=='PASS' and sig['rows']==3347 and sig['exact_lookups_per_run']==6694
            assert sig['sha256']=='ff186d28ce58a866f087265e20f1ad7bf3adffbedccb698dd0f8d4e41d3bab7b'
            result['lanes'][lane_name]={'status':t['status'],'reviewed':sorted(reviewed),'invocations':t['invocations'],'size_delta':q['release_pe']['delta_bytes'],'mode':q['language']['mode'],'compiler':q['language']['evidence'],'historical':7,'repair':33,'signature_ratio':sig['candidate_over_reference'],'timing_sha256':sha((folder/'timing-control.json').read_bytes()),'cases':{k:{'status':v['status'],'ratio':v['candidate_over_reference'],'block_ratio':v['median_block_ratio'],'spread':v['same_binary_median_spread']} for k,v in t['cases'].items()}}
        check(lane_name,lane)
    def cross():
        x=load(root/'x64'/'timing-control.json');y=load(root/'ARM64'/'timing-control.json');z=load(root/'old-x64'/'timing-control.json')
        for label,_,_,_ in CASES:
            for field in ('inputs','files'):result['checks'][label+'-'+field]=x['cases'][label][field]==y['cases'][label][field]==z['cases'][label][field]
        assert len(result['checks'])==16 and all(result['checks'].values())
        assert sum(v['invocations'] for v in result['lanes'].values())==6120
        assert result['lanes']['old-x64']['status']=='REVIEW' and result['lanes']['x64']['status']==result['lanes']['ARM64']['status']=='PASS'
    check('cross',cross)
    result['status']='PASS' if not result['errors'] else 'FAIL'
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,indent=2))
    print('C++23 timing requalification '+json.dumps(result),flush=True)
    assert result['status']=='PASS'
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
