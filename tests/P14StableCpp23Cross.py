"""Replay completed C++23 qualification and compare stable AMD64 trial to its pinned outputs."""
import json,sys,traceback
from pathlib import Path
from P13UpdateStubTrial import git,tree
from P14StableCpp23Trial import command_compare
PIN='d93ac3106984671b2fffb8fb9c44c4a132dc5e47'
def main(root,out):
    def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
    current=Path(__file__).resolve().parents[1]
    pinned=current/'_qualified'
    assert git(pinned,'rev-parse','HEAD').decode().strip()==PIN and tree(current)==tree(pinned) and len(tree(current))==135
    result={'status':'FAIL','errors':{},'checks':{}}
    prior=load(root/'qualified-cross'/'comparison.json')
    assert prior['status']=='PASS' and prior['production_blobs_identical']==135 and len(prior['checks'])==16 and all(prior['checks'].values())
    assert {k:v['invocations'] for k,v in prior['lanes'].items()}=={'old-x64':1872,'ARM64':1584,'x64':2664}
    assert prior['lanes']['old-x64']['status']=='REVIEW' and prior['lanes']['ARM64']['status']==prior['lanes']['x64']['status']=='PASS'
    q=load(root/'stable'/'cpp23-trial.json')
    x=load(root/'prior-x64'/'cpp23-trial.json');y=load(root/'prior-ARM64'/'cpp23-trial.json')
    assert x['status']==y['status']=='PASS' and q['architecture']=='x64'
    for config in ('release','debug'):
        try:
            a,b=q['variants'][config+'-reference'],q['variants'][config+'-candidate']
            for kind in ('product','harness'):
                left=a[config+'-reference-'+kind];right=b[config+'-candidate-'+kind]
                if kind=='product':left,right=left['compiler'],right['compiler']
                check=command_compare(left,right)
                assert check==q['comparisons'][config][kind] and check['status']=='PASS'
            for field in ('files','batch','signature_sha256'):
                key=config+'_'+field
                result['checks'][key]=q[config+'_smoke'][field]==x[config+'_smoke'][field]==y[config+'_smoke'][field]
            assert all(result['checks'][config+'_'+k] for k in ('files','batch','signature_sha256'))
        except Exception:result['errors'][config]=traceback.format_exc()
    try:
        assert q['idct']['sha256']==x['idct']['sha256']==y['idct']['sha256']
        assert q['integrity']['semantic_sha256']==x['integrity']['semantic_sha256']==y['integrity']['semantic_sha256']
        assert q['language']['mode']=='23' and 'MSC_VER=1952 ' in q['language']['evidence']
        assert q['status']=='PASS' and not q['errors'],q['errors']
    except Exception:result['errors']['qualification']=traceback.format_exc()
    result['status']='PASS' if not result['errors'] else 'FAIL'
    result['retained_invocations']=6120
    result['toolset_delta']=q.get('toolset_pe',{}).get('delta_bytes')
    result['stable_vs_qualified_bytes']=q.get('stable_vs_qualified_bytes')
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,indent=2))
    print('Stable AMD64 C++23 trial cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS'
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
