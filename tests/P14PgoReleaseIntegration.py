"""P1.4c3d: cross-verify fresh native builds, explicit LTCG and EXE-only packages."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import Build_1_8_6_9_PGO as release
import P14PgoPipeline as pgo
from P13NetworkPEDiagnosis import save

def verify_package(folder,arch,mode,admit):
    q=pgo.load(folder/'release-build.json')
    assert q['status']=='PASS_BUILD_TRIAL' and q['architecture']==arch and q['mode']==mode
    assert q['source']==pgo.gate(ROOT) and q['admission_run']==release.ADMISSION_RUN and q['admission']==admit
    assert q['name']==release.NAMES[arch]+'.exe'
    f=folder/'release'/q['name']
    assert list(f.parent.iterdir())==[f] and pgo.fileinfo(f)==q['file']
    assert pgo.machine(f)==pgo.MACHINE[arch]
    assert q['file']['bytes']<=pgo.adoption.CAP[arch]
    return q

def main(root,out):
    admit=release.admission(root/'admission')
    replay=out.parent/'fresh-pipelines.json'
    pgo.cross(root,replay,fresh_both=True)
    full=pgo.load(replay)
    assert full['status']=='PASS_EXPERIMENT' and full['decision']=='TIMING_TRIAL_ELIGIBLE'
    assert full['fresh_both'] and not full['errors'] and full['retained_ARM64_run'] is None
    result={'status':'PASS_BUILD_TRIAL','source':full['source'],'admission':admit,'admission_run':release.ADMISSION_RUN,
            'decision':'FRESH_TIMING_REQUIRED','architectures':{},'errors':[]}
    for arch in release.NAMES:
        f=root/arch;fallback=root/('ltcg-'+arch)
        a=verify_package(f,arch,'PGO',admit);b=verify_package(fallback,arch,'LTCG',admit)
        q=pgo.load(f/'pgo.json');p=q['product']
        assert a['file']=={'sha256':p['optimized']['sha256'],'bytes':p['optimized']['pe']['bytes']}
        assert a['proof']=={'pipeline':pgo.fileinfo(f/'product'/'pipeline.json'),'profile_usage':p['profile_usage']}
        assert b['proof']['file']==b['file'] and b['file']['bytes']==p['reference']['pe']['bytes']
        assert b['proof']['holdout']==p['holdout'] and b['proof']['dlls']==p['reference']['dlls']
        for k in ('machine','resources','bytes'):
            assert b['proof']['pe'][k]==p['reference']['pe'][k]
        assert full['architectures'][arch]['size_pass']
        result['architectures'][arch]={'size':q['size'],'fresh_pipeline':full['architectures'][arch],
            'package':a['file'],'fallback':b['file'],'profile_usage':p['profile_usage']}
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('PGO release integration cross '+__import__('json').dumps(result),flush=True)
if __name__=='__main__':
    assert len(sys.argv)==3
    main(Path(sys.argv[1]),Path(sys.argv[2]))
