"""P1.4a: independent strict reanalysis of all new and pinned prior observations."""
import json,sys
from pathlib import Path
from P14Cpp20Trial import CHANGED
from P13NetworkDefinitionTiming import checked_prior,replay,subruns,INVOCATIONS,PRIOR_RUN,CASES,sha
BASE='564b44cd4e4b4f9e7b6c1f3adc5d60c139a2bb8f'
def main(root,out):
    result={'status':'FAIL','errors':{},'checks':{},'lanes':{}}
    lanes={}
    def load(arch,name):return json.loads((root/arch/name).read_text(encoding='utf-8-sig'))
    for arch in ('x64','ARM64'):
        try:
            prior=checked_prior(root/('prior-'+arch),arch)
            lane=replay(load(arch,'timing-control.json'),arch,lambda r,w:subruns(arch,r,w),INVOCATIONS[arch],set())
            assert lane['prior_run']==PRIOR_RUN[arch] and lane['prior_report_sha256']==sha((root/('prior-'+arch)/'timing-control.json').read_bytes())
            for label,_,_,_ in CASES:
                for field in ('inputs','files'):assert lane['cases'][label][field]==prior['cases'][label][field]
            lanes[arch]=lane
            for name in ('trial.json','historical.json','repair.json'):
                r=load(arch,name);assert r['status']=='PASS' and r['architecture']==arch,(name,r['status'])
            signature=load(arch,'signature-table.json')
            assert signature['status']=='PASS' and signature['rows']==3347 and signature['exact_lookups_per_run']==6694
            integrity=load(arch,'integrity-parity.json')
            assert integrity['status']=='PASS' and integrity['cases']==126 and not integrity['differences']
            idct=load(arch,'idct-parity.json')
            assert idct['status']=='PASS' and idct['words']==12288 and idct['sha256']=='efb79ecdbb84fc5be5af9904843bbbe5d34a699a357ff7f98be503a4c5db344f'
            pixels=load(arch,'legacy-ycc-parity.json')
            assert pixels['status']=='PASS' and pixels['cases']==48 and len(pixels['files'])==48
            t=load(arch,'trial.json')
            assert t['source']=={'changed':CHANGED,'unchanged':125,'standard':'stdcpp20','configurations':['Release|x64','Release|ARM64']}
            assert t['pe']['resource_count']==129 and t['pe']['size_delta']<=0 and t['pe']['comparison']['exact_resources']
            assert t['local_db']['status']=='PASS_PARITY_ONLY'
            assert load(arch,'provenance.json')['reference_commit']==BASE
            result['lanes'][arch]={'invocations':INVOCATIONS[arch],'size_delta':t['pe']['size_delta']}
        except Exception as e:result['errors'][arch]=repr(e)
    try:
        assert load('x64','provenance.json')==load('ARM64','provenance.json')
        assert load('x64','signature-table.json')['sha256']==load('ARM64','signature-table.json')['sha256']
        assert load('x64','integrity-parity.json')['semantic_sha256']==load('ARM64','integrity-parity.json')['semantic_sha256']
        assert load('x64','legacy-ycc-parity.json')['files']==load('ARM64','legacy-ycc-parity.json')['files']
        for label,_,_,_ in CASES:
            for field in ('inputs','files'):result['checks'][label+'-'+field]=lanes['x64']['cases'][label][field]==lanes['ARM64']['cases'][label][field]
        assert len(result['checks'])==16 and all(result['checks'].values())
    except Exception as e:result['errors']['cross']=repr(e)
    result['status']='PASS' if not result['errors'] else 'FAIL'
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('C++20 cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS'
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
