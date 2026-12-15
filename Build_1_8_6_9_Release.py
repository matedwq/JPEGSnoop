"""P1.4c3d4: standard development Release entry point.
Default PGO on both native architectures, explicit LTCG only.
Fresh builds are not automatically timing-qualified; stage the exact approved
image separately. No publish, no silent fallback, no production source edits.
"""
import argparse,copy,json,shutil,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'tests'))
import Build_1_8_6_9_PGO as pipeline
import P14PgoReleasePerformance as fresh
import P14PgoPipeline as pgo
from P13NetworkPEDiagnosis import save
FINAL_RUN=49439570082
SELECTION={'x64':'PGO','ARM64':'PGO'}
def validate(q,source):
    assert q['source']==source and q['status']=='PASS_EXPERIMENT' and not q['errors']
    assert q['decision']=='ADOPTION_TRIAL_ELIGIBLE' and q['selection']==SELECTION
    assert q['qualified_run']==fresh.RUN and q['retained_run']==49328418542
    assert q['retained_invocations']==7904 and q['new_mixed_invocations']==1728
    assert set(q['architectures'])==set(SELECTION)
    for arch,a in q['architectures'].items():
        assert a['eligible'] and a['size_pass'] and a['speed_pass']
        assert a['package']==fresh.PACKAGES[arch] and a['hashes']['product']['D']==a['package']['sha256']
        assert a['size']==dict(zip(('reference','candidate'),fresh.perf.SIZES[arch]))
        for k,n in (('batch',8),('signature',2),('mixed',3),('gui',2)):
            assert len(a[k])==n and all(v['status']=='PASS' for v in a[k].values())
    return q
def approval(folder):
    return validate(pgo.load(folder/'comparison.json'),pgo.gate(ROOT))
def select_mode(arch,requested):
    assert arch in SELECTION and requested in ('PGO','LTCG',None)
    return SELECTION[arch] if requested is None else requested
def preflight(folder):
    q=approval(folder)
    for arch in SELECTION:
        assert select_mode(arch,None)=='PGO' and select_mode(arch,'LTCG')=='LTCG'
    for change in ('decision','errors','selection','retained_invocations','package','status'):
        bad=copy.deepcopy(q)
        if change=='package':bad['architectures']['x64']['package']['sha256']='0'*64
        else:bad[change]=None if change!='errors' else ['error']
        try:validate(bad,q['source'])
        except (AssertionError,TypeError,KeyError):pass
        else:raise AssertionError('Bad approval accepted: '+change)
    print('Release adoption preflight PASS: default, explicit LTCG and six rejected approvals',flush=True)
def main():
    assert __debug__
    a=argparse.ArgumentParser()
    a.add_argument('--arch',choices=tuple(SELECTION),required=True)
    a.add_argument('--mode',choices=('PGO','LTCG'))
    for k in ('out','admission','final','qualified','verdict'):
        a.add_argument('--'+k,type=Path,required=True)
    a.add_argument('--qualify',action='store_true')
    a.add_argument('--prior',type=Path)
    v=a.parse_args();mode=select_mode(v.arch,v.mode)
    assert not v.qualify or (mode=='PGO' and v.prior is not None)
    pipeline.host(v.arch);source=pipeline.clean();preflight(v.final)
    q=approval(v.final);row=q['architectures'][v.arch]
    old,images,hashes=fresh.qualified(v.qualified,v.verdict,v.arch)
    assert row['hashes']==hashes and old['source']==source
    final_info=pgo.fileinfo(v.final/'comparison.json')
    cmd=[sys.executable,str(ROOT/'Build_1_8_6_9_PGO.py'),'--arch',v.arch,'--mode',mode,
         '--out',str(v.out.resolve()),'--admission',str(v.admission.resolve())]
    if v.qualify:cmd+=['--qualify','--prior',str(v.prior.resolve())]
    subprocess.run(cmd,cwd=ROOT,check=True)
    out=v.out.resolve();built=pgo.load(out/'release-build.json')
    assert built['mode']==mode and built['architecture']==v.arch and built['source']==source
    assert pgo.fileinfo(out/'release'/built['name'])==built['file']
    assert built['file']['bytes']==row['size']['candidate' if mode=='PGO' else 'reference']
    report={'status':'PASS_ADOPTION_BUILD','source':source,'architecture':v.arch,'mode':mode,
            'requested_mode':v.mode,'default_mode':SELECTION[v.arch],'final_run':FINAL_RUN,
            'final_verdict':final_info,'fresh_build':built['file'],'fresh_timing_qualified':False,
            'selection':None}
    if mode=='PGO':
        # Exact independently timed image, not the freshly linked one.
        dest=out/'adopted';dest.mkdir()
        exe=dest/(pipeline.NAMES[v.arch]+'.exe')
        shutil.copyfile(images['product']['D'],exe)
        assert pgo.fileinfo(exe)==row['package'] and pgo.machine(exe)==pgo.MACHINE[v.arch]
        assert list(dest.iterdir())==[exe]
        # Execute the staged image on the native host; compare actual outputs.
        check=pgo.product_check(exe,ROOT,out/'adopted-check')
        assert check==old['product']['holdout']
        assert pgo.fileinfo(exe)==row['package']
        report['selection']={'file':row['package'],'name':exe.name,'source_run':fresh.RUN,'holdout':check}
    assert pipeline.clean()==source and pgo.fileinfo(v.final/'comparison.json')==final_info
    save(out/'adoption.json',report)
    print('PGO adopted Release '+json.dumps(report,default=str)[:1800],flush=True)
if __name__=='__main__':main()
