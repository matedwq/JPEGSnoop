"""Independent cross-architecture checks against retained qualified C++20."""
import json,sys
from pathlib import Path
from P14Cpp23Trial import command_compare,CONFIGS
def main(root,out):
    def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
    replay=load(root/'release-replay.json')
    assert replay['status']=='PASS' and len(replay['checks'])==18 and all(replay['checks'].values())
    oldcross=load(root/'debug-prior-cross'/'comparison.json')
    assert oldcross['status']=='PASS' and len(oldcross['checks'])==5 and all(oldcross['checks'].values())
    result={'status':'FAIL','errors':{},'checks':{}}
    lanes={}
    for arch in ('x64','ARM64'):
        try:
            q=load(root/arch/'cpp23-trial.json')
            assert q['architecture']==arch and q['source']=={'changed':['JPEGsnoop.vcxproj'],'unchanged':134,'standard':'stdcpp23','configurations':CONFIGS}
            prior=load(root/'debug-prior'/arch/'debug-trial.json')
            assert prior['status']=='PASS' and prior['architecture']==arch
            release=load(root/'release'/arch/'legacy-ycc-parity.json')
            for config in ('release','debug'):
                x=config+'-reference';y=config+'-candidate'
                a,b=q['variants'][x],q['variants'][y]
                for kind,ref,cand in [('product',a[x+'-product']['compiler'],b[y+'-product']['compiler']),('harness',a[x+'-harness'],b[y+'-harness'])]:
                    v=command_compare(ref,cand)
                    assert v==q['comparisons'][config][kind] and v['status']=='PASS'
                s=q[config+'_smoke']
                result['checks'][arch+'_'+config+'_ycc']=s['files']==release['files']==prior['smoke']['files']
                result['checks'][arch+'_'+config+'_batch']=s['batch']==prior['smoke']['batch']
                result['checks'][arch+'_'+config+'_signature']=s['signature_sha256']==prior['smoke']['signature_sha256']
            assert q['idct']['words']==12288 and q['idct']['sha256']=='efb79ecdbb84fc5be5af9904843bbbe5d34a699a357ff7f98be503a4c5db344f'
            assert q['integrity']['cases']==126 and q['integrity']['semantic_sha256']=='62d3900e8ca51f09fbfb5c9dfaecda61ea4c8dbf7c538086e02a630c741a5c5b'
            assert q['language']['mode'] in ('23','23preview') and q['language']['if_consteval'] and q['language']['to_underlying']
            lanes[arch]=q
            assert q['status']=='PASS' and not q['errors'],q['errors']
        except Exception as e:result['errors'][arch]=repr(e)
    try:
        for config in ('release','debug'):
            for field in ('files','batch','signature_sha256'):
                result['checks'][config+'_cross_'+field]=lanes['x64'][config+'_smoke'][field]==lanes['ARM64'][config+'_smoke'][field]
        assert len(result['checks'])==18 and all(result['checks'].values())
    except Exception as e:result['errors']['cross']=repr(e)
    result['status']='PASS' if not result['errors'] else 'FAIL'
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,indent=2))
    print('C++23 cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS'
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
