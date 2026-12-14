"""P1.4c2a: adopt precisely the qualified Release flags and replay pinned evidence."""
import argparse,collections,json,os,re,shutil,subprocess,sys,time,traceback
from pathlib import Path
import P14NativeResourceActualTiming as resource_stage
import P14StableCpp23Trial as trial
import P14SignatureCacheArmCompact as compact
import P14Cpp23CacheFullRegression as full
import P14SignatureTimingIsolation as iso
import P14SignatureCacheStableControl as stable
import P14StableCpp23Timing as xt
import P14Cpp23Timing as at
from P13OfflineTailTrial import db_gate
from P14DebugQualification import smoke
from P13NetworkPEDiagnosis import save,sha
from P13NetworkDefinitionTiming import replay
import P14LtcgTrial as experiment
PIN='d09822cc028c88e6fefc94e254a0f86593aecce8'
BASE=experiment.BASE
CAP=experiment.CAP
QUALIFIED={'x64':4591616,'ARM64':5405184}
def load(p):return experiment.load(p)
def gate(root):
    paths=__import__('P11DependencyBaseline').PRODUCTION_PATHS
    rows=trial.git(root,'ls-tree','-r','-z',PIN,'--',*paths).split(b'\0')
    old={r.split(b'\t',1)[1].decode():r.split(b'\t',1)[0] for r in rows if r}
    new=trial.tree(root)
    assert len(old)==len(new)==137 and old.keys()==new.keys()
    assert {k for k in old if old[k]!=new[k]}=={trial.FILE}
    a,b=(trial.git(root,'show',v+':'+trial.FILE) for v in (PIN,'HEAD'))
    assert experiment.patch(a)==b
    return {'changed':[trial.FILE],'unchanged':136,'old_project':sha(a),'new_project':sha(b)}
def same_effective(a,b):
    for key in ('compiler','harness_compiler'):
        compact.same(a[key],b[key],'Release')
    for key in ('link','harness_link'):
        assert a[key]==b[key],key
    assert a['dlls']==b['dlls'] and a['variants']==b['variants']==compact.VARIANTS
    for key in ('bytes','machine','resources','sections','map_symbols_sha256'):
        assert a['pe'][key]==b['pe'][key],key
def verify(q,old,arch):
    assert q['status']=='PASS' and old['status']=='PASS_EXPERIMENT'
    assert q['architecture']==old['architecture']==arch
    assert q['source']['new_project']==old['candidate_project_sha256']
    assert q['source']['old_project']==old['source']['new_project']
    assert q['candidate_project_sha256']==q['source']['new_project']
    for label in 'CD':same_effective(q['builds'][label],old['builds'][label])
    a,b=(q['builds'][k] for k in 'CD')
    experiment.gl_commands(a['compiler'],b['compiler'])
    experiment.gl_commands(a['harness_compiler'],b['harness_compiler'])
    assert a['dlls']==b['dlls'] and a['pe']['resources']==b['pe']['resources'] and len(a['pe']['resources'])==129
    assert q['runtime']['C']==q['runtime']['D'] and q['db']['status']=='PASS_PARITY_ONLY'
    assert q['smoke']==old['smoke']
    assert q['size']==old['size']=={'reference':BASE[arch],'candidate':QUALIFIED[arch],'cap':CAP[arch]}
    assert q['size_pass'] and old['size_pass']
def native(out,arch,name,prior,retained):
    root=Path(__file__).resolve().parents[1];out=out.resolve();prior=prior.resolve();out.mkdir(parents=True,exist_ok=True)
    source=gate(root);project=root/trial.FILE;new=project.read_bytes();old=trial.git(root,'show',PIN+':'+trial.FILE)
    assert sha(new)==source['new_project'] and experiment.patch(old)==new
    retained=retained.resolve();qualified=load(retained/'ltcg.json')
    oracle=xt if arch=='x64' else at
    oracle.checked_prior(prior,arch)
    result={'status':'RUNNING','architecture':arch,'source':source,'builds':{},'candidate_project_sha256':sha(new)}
    save(out/'ltcg.json',result)
    products={};exes={};snaps={}
    generate=trial.generate
    def harness_generate(base,work,arch):
        p=generate(base,work,arch)
        # Generated harness lives outside repository root; only resource-tool
        # source paths need rebasing. Keep actual native resource task both sides.
        raw=p.read_text(encoding='utf-8')
        anchor=r'$(MSBuildProjectDirectory)\source'
        assert anchor in raw
        raw=raw.replace(anchor,str(base/'source'))
        p.write_text(raw,encoding='utf-8')
        app=work/'NativeBatchApp.cpp'
        app.write_text(compact.cache.app_patch(app.read_text(encoding='utf-8-sig')),encoding='utf-8-sig')
        return p
    try:
        trial.generate=harness_generate
        for label,data in (('C',old),('D',new)):
            enabled=label=='D';project.write_bytes(data);f=out/label
            start=time.perf_counter()
            snaps[label]=trial.snapshot(root,arch,name,out,label)
            seconds=time.perf_counter()-start
            pe=snaps[label][0]
            compiler=trial.capture(root/arch/'Release','candidate','Release',f/'product-compiler')
            link=experiment.linker(root/arch/'Release',f,enabled)
            named=f/(name+'.exe');shutil.copyfile(f/'product.exe',named);products[label]=named
            h,hc=trial.harness_build(root,arch,'Release','candidate',f,out/'harness-work')
            hlink=experiment.linker(out/'harness-work'/'obj',f/'harness-compiler',enabled)
            dest=f/'variants.bin'
            cp=subprocess.run([str(h),'--signature-variants',str(dest)],capture_output=True,timeout=300)
            assert cp.returncode==0 and dest.stat().st_size==compact.cache.QUERY_COUNT and sha(dest.read_bytes())==compact.VARIANTS
            exes[label]=h
            result['builds'][label]={'pe':pe,'dlls':trial.imports(named,f),'compiler':compiler,'harness_compiler':hc,'link':link,'harness_link':hlink,'sha256':sha(h.read_bytes()),'variants':sha(dest.read_bytes()),'build_seconds_including_snapshot':seconds}
            save(out/'ltcg.json',result)
    finally:
        trial.generate=generate;project.write_bytes(new);assert project.read_bytes()==new;gate(root)
    a,b=(result['builds'][k] for k in 'CD')
    experiment.gl_commands(a['compiler'],b['compiler']);experiment.gl_commands(a['harness_compiler'],b['harness_compiler'])
    assert a['dlls']==b['dlls'] and a['pe']['resources']==b['pe']['resources'] and len(a['pe']['resources'])==129
    result['pe_delta']=trial.compare(snaps['C'],snaps['D'])
    result['size']={'reference':a['pe']['bytes'],'candidate':b['pe']['bytes'],'cap':CAP[arch]}
    result['size_pass']=a['pe']['bytes']==BASE[arch] and b['pe']['bytes']<=CAP[arch] and 10*b['pe']['bytes']<=11*a['pe']['bytes']
    result['smoke']=smoke({'reference':exes['C'],'candidate':exes['D']},out/'smoke')
    profiles={k:trial.runtime(products[k],root,out/('runtime-'+k)) for k in 'CD'}
    assert profiles['C']==profiles['D'];result['runtime']=profiles
    result['db']=db_gate(products['C'],products['D'],root,out,arch)
    assert result['db']['status']=='PASS_PARITY_ONLY'
    save(out/'ltcg.json',result)
    f=out/'regression';f.mkdir()
    common=['--reference-exe',exes['C'],'--candidate-exe',exes['D'],'--arch',arch]
    save(f/'provenance.json',{'reference_commit':PIN,'candidate_commit':PIN,'comparison':'LTCG committed Release /GL /LTCG','note':'Historical release labels are harness aliases; only optimization flags differ'})
    def run(script,args):
        rc=subprocess.run([sys.executable,str(root/'tests'/script),*map(str,args)],cwd=root).returncode
        return rc
    assert run('P12HistoricalBaseline.py',common+['--root',out/'extract','--report',f/'historical.json','--provenance',f/'provenance.json'])==0
    assert run('P12HistoricalRepair.py',common+['--root',out/'repair','--report',f/'repair.json'])==0
    full.historical(f,prior,result['builds'],'CD')
    full.historical(f,retained/'regression',result['builds'],'CD')
    result['status']='PASS'
    save(out/'ltcg.json',result)
    verify(result,qualified,arch)
    print('LTCG adoption native '+json.dumps({'arch':arch,'status':'PASS','size':result['size'],'source':source}),flush=True)

def cross(root,out):
    cur=Path(__file__).resolve().parents[1];source=gate(cur)
    old=load(root/'retained-cross'/'comparison.json')
    replayed=load(root/'replayed'/'comparison.json')
    assert old==replayed and old['status']=='PASS_EXPERIMENT' and old['decision']=='INTEGRATION_TRIAL_ELIGIBLE' and not old['errors']
    assert old['batch_invocations']==4248 and old['signature_invocations']==1352
    result={'status':'REVIEW','source':source,'retained_batch_invocations':4248,'retained_signature_invocations':1352,'architectures':{},'errors':[]}
    for arch in ('x64','ARM64'):
        try:
            f=root/arch;q=load(f/'ltcg.json')
            prior=root/'retained'/arch;previous=load(prior/'ltcg.json')
            assert q['source']==source and old['architectures'][arch]['eligible']
            verify(q,previous,arch)
            full.historical(f/'regression',root/'retained'/('prior-'+arch),q['builds'],'CD')
            full.historical(f/'regression',prior/'regression',q['builds'],'CD')
            assert (f/'C'/'variants.bin').read_bytes()==(f/'D'/'variants.bin').read_bytes()
            assert sha((f/'D'/'variants.bin').read_bytes())==compact.VARIANTS
            result['architectures'][arch]={'size':q['size'],'historical':7,'repair':33,'variants':compact.VARIANTS,'runtime':'PASS','local_db':'PASS_PARITY_ONLY','qualified_command_and_map_parity':True,'retained_timing':old['architectures'][arch]}
        except Exception:result['errors'].append(arch+' '+traceback.format_exc())
    result['status']='PASS' if not result['errors'] else 'REVIEW'
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('LTCG adoption cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS'
if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--arch',choices=('x64','ARM64'),required=True);p.add_argument('--name',required=True);p.add_argument('--prior',type=Path,required=True);p.add_argument('--retained',type=Path,required=True)
        a=p.parse_args();native(a.out,a.arch,a.name,a.prior,a.retained)
