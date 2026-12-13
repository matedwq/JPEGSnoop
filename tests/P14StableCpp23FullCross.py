"""Independent full stable toolset regression replay, three mandatory timing pairs."""
import json,sys,traceback
from pathlib import Path
from P13UpdateStubTrial import git,tree
from P14StableCpp23Cross import main as stable_cross
from P14StableCpp23Timing import checked_prior,subruns,INVOCATIONS,PRIOR_RUN,PRIOR_SHA
from P13NetworkDefinitionTiming import replay,CASES,sha
from P12HistoricalBaseline import compare_rows
PIN='bb894c1917043f35dbdbfc06d64b602abc2c8a60'
def main(root,out):
    current=Path(__file__).resolve().parents[1]
    pinned=current/'_b3a'
    assert git(pinned,'rev-parse','HEAD').decode().strip()==PIN and tree(current)==tree(pinned) and len(tree(current))==135
    result={'status':'FAIL','errors':{},'pairs':{},'checks':{}}
    def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
    def record(k,fn):
        try:fn()
        except Exception:result['errors'][k]=traceback.format_exc()
    record('functional',lambda:stable_cross(root,out.parent/'stable-cross.json'))
    old=checked_prior(root/'prior-x64','x64')
    q=load(root/'stable'/'cpp23-trial.json')
    pinned_q=load(root/'b3a'/'cpp23-trial.json')
    for k in ('release_comparison','debug_comparison','release_smoke','debug_smoke','idct'):
        assert q[k]==pinned_q[k],k
    assert q['status']==pinned_q['status']=='PASS' and q['toolset_pe']['delta_bytes']==-31232
    assert q['integrity']['semantic_sha256']==pinned_q['integrity']['semantic_sha256']
    assert q['legacy_v143']['pe']['bytes']==4636672 and q['language']['mode']=='23'
    hashes={}
    for pair in ('AB','BC','AC'):
        def validate():
            folder=root/'stable'/pair
            t=load(folder/'timing-control.json')
            assert t['comparison']==pair and t['prior_run']==PRIOR_RUN['x64'] and t['prior_report_sha256']==PRIOR_SHA
            # Preserve every measurement even if timing requires review.
            review={k for k,v in t['cases'].items() if v['status']!='PASS'}
            assert all(v['slowdown_gate_pass'] for v in t['cases'].values()),'REVIEW_SLOWDOWN'
            t=replay(t,'x64',lambda r,w:subruns('x64',r,w),INVOCATIONS['x64'],review)
            for label,_,_,_ in CASES:
                for field in ('inputs','files'):
                    assert t['cases'][label][field]==old['cases'][label][field]
            h=load(folder/'historical.json');p=load(folder/'repair.json');s=load(folder/'signature-table.json')
            assert h['status']==p['status']==s['status']=='PASS'
            assert len(h['comparisons'])==7 and len(p['comparisons'])==33
            assert all(v['status']=='PASS' for o in (h,p) for v in o['comparisons'].values())
            assert h['inputs_unchanged'] and p['inputs_unchanged']
            refh=load(root/'prior-x64'/'historical.json');refp=load(root/'prior-x64'/'repair.json')
            assert h['inputs']==refh['inputs'] and h['known_objects']==refh['known_objects']
            assert p['inputs']==refp['inputs'] and p['reference_pixel_sha256']==refp['reference_pixel_sha256']
            for k,v in h['runs'].items():
                assert v['status']=='PASS' and compare_rows(v['originals'],refh['runs'][k.replace('1.8.6.6','1.8.6.8')]['originals'])['status']=='PASS'
            for k,v in p['runs'].items():
                target=refp['runs'][k.replace('1.8.6.6','1.8.6.8')]
                assert v['status']=='PASS'
                for field in ('files','originals','repairs','output_inventory','repeat_inventory'):
                    if field in target:assert v[field]==target[field],(k,field)
            assert s['rows']==3347 and s['exact_lookups_per_run']==6694 and s['sha256']=='ff186d28ce58a866f087265e20f1ad7bf3adffbedccb698dd0f8d4e41d3bab7b'
            for alias,label in zip(('1.8.6.6','1.8.6.8'),pair):
                digest=t['harnesses'][alias]
                assert h['harnesses'][alias]['sha256']==p['harnesses'][alias]==digest
                assert hashes.setdefault(label,digest)==digest
            result['pairs'][pair]={'status':t['status'],'invocations':t['invocations'],'reviewed':sorted(review),'signature_ratio':s['candidate_over_reference'],'timing_sha256':sha((folder/'timing-control.json').read_bytes()),'cases':{k:{'status':v['status'],'ratio':v['candidate_over_reference'],'block_ratio':v['median_block_ratio'],'spread':v['same_binary_median_spread']} for k,v in t['cases'].items()}}
            assert t['status']=='PASS',review
        record(pair,validate)
    try:
        assert len(hashes)==3 and hashes['A']==q['legacy_v143']['harness_sha256']
        assert sum(v['invocations'] for v in result['pairs'].values())==7992
        result['checks']['same_harnesses_across_pairs']=True
    except Exception:result['errors']['totals']=traceback.format_exc()
    result['status']='PASS' if not result['errors'] else 'FAIL'
    result['retained_invocations']=6120
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,indent=2))
    print('Stable C++23 full performance '+json.dumps(result),flush=True)
    assert result['status']=='PASS'
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
