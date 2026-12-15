"""P1.4c3d4 independent qualification of standard Release entry and exact selection."""
import sys,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import Build_1_8_6_9_Release as release
import P14PgoReleaseIntegration as integration
import P14PgoReleasePerformance as fresh
import P14PgoPipeline as pgo
from P13NetworkPEDiagnosis import save

def main(root,out):
    release.preflight(root/'final')
    final=release.approval(root/'final')
    # Verify all new pipeline evidence with the unmodified integration verifier.
    replay=out.parent/'fresh-build'/'comparison.json'
    replay.parent.mkdir(parents=True,exist_ok=True)
    integration.main(root,replay)
    build=pgo.load(replay)
    assert build['status']=='PASS_BUILD_TRIAL' and not build['errors']
    result={'status':'PASS','decision':'PGO_ADOPTED_BOTH','source':final['source'],
            'final_run':release.FINAL_RUN,'qualified_run':fresh.RUN,
            'final_verdict':pgo.fileinfo(root/'final'/'comparison.json'),
            'fresh_build_verdict':pgo.fileinfo(replay),'selection':release.SELECTION,
            'architectures':{},'errors':[]}
    for arch in release.SELECTION:
        row=final['architectures'][arch]
        old,images,hashes=fresh.qualified(root/('qualified-'+arch),root/'verdict',arch)
        assert row['hashes']==hashes
        folder=root/arch;fallback=root/('ltcg-'+arch)
        a=pgo.load(folder/'adoption.json');b=pgo.load(fallback/'adoption.json')
        for report,mode,requested in ((a,'PGO',None),(b,'LTCG','LTCG')):
            assert report['status']=='PASS_ADOPTION_BUILD' and report['source']==final['source']
            assert report['architecture']==arch and report['mode']==mode and report['requested_mode']==requested
            assert report['default_mode']=='PGO' and report['final_run']==release.FINAL_RUN
            assert report['final_verdict']==result['final_verdict'] and report['fresh_timing_qualified'] is False
        assert a['fresh_build']==build['architectures'][arch]['package']
        assert b['fresh_build']==build['architectures'][arch]['fallback'] and b['selection'] is None
        s=a['selection'];exe=folder/'adopted'/s['name']
        assert s['file']==row['package']==pgo.fileinfo(exe) and pgo.machine(exe)==pgo.MACHINE[arch]
        assert list(exe.parent.iterdir())==[exe] and s['source_run']==fresh.RUN
        assert s['holdout']==old['product']['holdout']
        result['architectures'][arch]={'selected':s['file'],'fresh_build':a['fresh_build'],
               'explicit_ltcg':b['fresh_build'],'fresh_timing_qualified':False}
    save(out,result)
    print('PGO adoption cross '+json.dumps(result),flush=True)
if __name__=='__main__':
    assert len(sys.argv)==3
    main(Path(sys.argv[1]),Path(sys.argv[2]))
