"""Preserve P1.4a4a qualification and sole AMD64 size failure."""
import json,sys
from pathlib import Path
from P14Cpp20Trial import CHANGED
from P13NetworkDefinitionTiming import checked_prior,replay,subruns,INVOCATIONS,PRIOR_RUN,CASES,sha
PIN='4554100de2631ae1f1521ab1c39b63e35e815a0a'
BASE='564b44cd4e4b4f9e7b6c1f3adc5d60c139a2bb8f'
def main(root,out):
    lanes={};result={'status':'PASS_EVIDENCE_ONLY','qualification':'AMD64_SIZE_REVIEW_RETAINED','lanes':{},'checks':{}}
    def load(arch,name):return json.loads((root/arch/name).read_text(encoding='utf-8-sig'))
    for arch in ('x64','ARM64'):
        t=load(arch,'trial.json')
        assert t['architecture']==arch and t['status']==('FAIL' if arch=='x64' else 'PASS')
        assert t['errors']==({'size':'REVIEW_SIZE_GROWTH'} if arch=='x64' else {})
        assert t['pe']['size_delta']==(12800 if arch=='x64' else -4608)
        assert t['pe']['resource_count']==129 and t['pe']['comparison']['exact_resources']
        assert t['pe']['reference_dlls']==t['pe']['candidate_dlls']
        assert t['runtime']['reference']==t['runtime']['candidate']
        assert t['local_db']['status']=='PASS_PARITY_ONLY'
        assert t['source']=={'changed':CHANGED,'unchanged':126,'standard':'stdcpp20','configurations':['Release|x64','Release|ARM64']}
        p=load(arch,'provenance.json');assert p['reference_commit']==BASE and p['candidate_commit']==PIN
        for name in ('historical.json','repair.json'):
            q=load(arch,name);assert q['status']=='PASS' and q['architecture']==arch
        sig=load(arch,'signature-table.json')
        assert sig['status']=='PASS' and sig['rows']==3347 and sig['exact_lookups_per_run']==6694
        assert sig['sha256']=='ff186d28ce58a866f087265e20f1ad7bf3adffbedccb698dd0f8d4e41d3bab7b'
        integrity=load(arch,'integrity-parity.json')
        assert integrity['status']=='PASS' and integrity['cases']==126 and not integrity['differences']
        assert integrity['semantic_sha256']=='62d3900e8ca51f09fbfb5c9dfaecda61ea4c8dbf7c538086e02a630c741a5c5b'
        prior=checked_prior(root/('prior-'+arch),arch)
        reviewed=set()
        lane=replay(load(arch,'timing-control.json'),arch,lambda r,w:subruns(arch,r,w),INVOCATIONS[arch],reviewed)
        assert lane['prior_run']==PRIOR_RUN[arch] and lane['prior_report_sha256']==sha((root/('prior-'+arch)/'timing-control.json').read_bytes())
        for label,_,_,_ in CASES:
            for field in ('inputs','files'):assert lane['cases'][label][field]==prior['cases'][label][field]
        lanes[arch]=lane
        result['lanes'][arch]={'invocations':INVOCATIONS[arch],'reviewed':sorted(reviewed),'timing_sha256':sha((root/arch/'timing-control.json').read_bytes()),'cases':{k:{'status':v['status'],'ratio':v['candidate_over_reference']} for k,v in lane['cases'].items()}}
    for label,_,_,_ in CASES:
        for field in ('inputs','files'):result['checks'][label+'-'+field]=lanes['x64']['cases'][label][field]==lanes['ARM64']['cases'][label][field]
    assert len(result['checks'])==16 and all(result['checks'].values())
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Retained P1.4a4a '+json.dumps(result),flush=True)
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
