"""Compare native Debug outputs to each other and retained qualified Release."""
import json,sys
from pathlib import Path
from P14DebugQualification import compare_commands
def main(root,out):
    def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
    replay=load(root/'release-replay.json')
    assert replay['status']=='PASS' and len(replay['checks'])==18 and all(replay['checks'].values())
    result={'status':'FAIL','checks':{},'errors':{}}
    reports={}
    for arch in ('x64','ARM64'):
        try:
            q=load(root/arch/'debug-trial.json')
            assert q['status']=='PASS' and q['architecture']==arch and not q['errors']
            assert q['source']=={'changed':['JPEGsnoop.vcxproj'],'unchanged':134,'configurations':['Debug|x64','Debug|ARM64'],'release_source_identity':True}
            assert q['release']['bytes']==(4636672 if arch=='x64' else 5448704)
            r=q['release']['comparison'];assert r['delta_bytes']==0 and r['exact_sections'] and r['exact_resources'] and not r['added_symbols'] and not r['removed_symbols']
            for key in ('compiler','harness_compiler'):
                checked=compare_commands(q['debug']['reference'][key],q['debug']['candidate'][key])
                assert checked==q['compiler_parity'][key] and checked['status']=='PASS'
            assert q['runtime']['reference']==q['runtime']['candidate']
            s=q['smoke'];assert s['ycc_cases']==48 and len(s['files'])==48 and s['signature_rows']==3347
            prior=load(root/'release'/arch/'legacy-ycc-parity.json')
            result['checks'][arch+'_debug_release_ycc']=s['files']==prior['files']
            assert result['checks'][arch+'_debug_release_ycc']
            reports[arch]=s
        except Exception as e:result['errors'][arch]=repr(e)
    try:
        for key in ('files','batch','signature_sha256'):result['checks']['cross_'+key]=reports['x64'][key]==reports['ARM64'][key]
        assert len(result['checks'])==5 and all(result['checks'].values())
    except Exception as e:result['errors']['cross']=repr(e)
    result['status']='PASS' if not result['errors'] else 'FAIL'
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,indent=2))
    print('Debug cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS'
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
