"""Replay retained P1.3c5 timing independently of its failed PE assertion."""
import json,sys
from pathlib import Path
from P13NetworkDefinitionTiming import checked_prior,replay,subruns,INVOCATIONS,PRIOR_RUN,REFERENCE_REV,CASES,sha
CANDIDATE='944ad4541fa40c52508d3d7d320396d9c553b46f'
def main(root,out):
    report={'status':'FAIL','checks':{},'errors':{},'lanes':{}}
    lanes={}
    def load(arch,name):return json.loads((root/arch/name).read_text(encoding='utf-8-sig'))
    for arch in ('x64','ARM64'):
        try:
            t=load(arch,'trial.json')
            assert t['architecture']==arch and t['status']=='FAIL' and set(t['errors'])=={'pe'}
            assert 'AssertionError: PE section sizes changed' in t['errors']['pe']
            assert t['source']['deleted_lines']==13 and t['source']['unchanged']==134
            assert t['runtime']['reference']==t['runtime']['candidate']
            assert t['local_db']['status']=='PASS_PARITY_ONLY'
            for name in ('historical.json','repair.json'):
                r=load(arch,name);assert r['status']=='PASS' and r['architecture']==arch
            p=load(arch,'provenance.json');assert p['reference_commit']==REFERENCE_REV and p['candidate_commit']==CANDIDATE
            prior=checked_prior(root/('prior-'+arch),arch)
            lane=replay(load(arch,'timing-control.json'),arch,lambda r,w:subruns(arch,r,w),INVOCATIONS[arch],set())
            assert lane['prior_run']==PRIOR_RUN[arch] and lane['prior_report_sha256']==sha((root/('prior-'+arch)/'timing-control.json').read_bytes())
            assert all(v=='PASS' for v in lane['prior_verdicts'].values())
            for label,_,_,_ in CASES:
                for field in ('inputs','files'):assert lane['cases'][label][field]==prior['cases'][label][field]
            lanes[arch]=lane
            report['lanes'][arch]={'invocations':INVOCATIONS[arch],'timing_sha256':sha((root/arch/'timing-control.json').read_bytes()),'original_trial':'FAIL_PE_RETAINED'}
        except Exception as e:report['errors'][arch]=repr(e)
    try:
        assert load('x64','provenance.json')==load('ARM64','provenance.json')
        for label,_,_,_ in CASES:
            for field in ('inputs','files'):report['checks'][label+'-'+field]=lanes['x64']['cases'][label][field]==lanes['ARM64']['cases'][label][field]
        assert len(report['checks'])==16 and all(report['checks'].values())
    except Exception as e:report['errors']['cross']=repr(e)
    report['status']='PASS_EVIDENCE_ONLY' if not report['errors'] else 'FAIL'
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print('Retained P1.3c5 evidence '+json.dumps(report),flush=True)
    assert report['status']=='PASS_EVIDENCE_ONLY'
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
