"""P1.4c2: isolated Release /GL + /LTCG experiment, no production edits."""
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
PIN='2bb100d23d4725bf752adec5571ef2ac3caea6a7'
BASE={'x64':4605440,'ARM64':5448704}
CAP={'x64':5065984,'ARM64':5993574}
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def gate(root):
    source=resource_stage.gate(root)
    assert trial.git(root,'diff','--name-only',PIN,'HEAD','--',*__import__('P11DependencyBaseline').PRODUCTION_PATHS)==b''
    return source
def patch(raw):
    pat=rb'<ItemDefinitionGroup Condition="[^"]*Release\|(x64|ARM64)\x27">[\s\S]*?</ItemDefinitionGroup>'
    def edit(m):
        s=m.group()
        assert b'<WholeProgramOptimization>' not in s and b'<LinkTimeCodeGeneration>' not in s
        return s.replace(b'<ClCompile>',b'<ClCompile>\n      <WholeProgramOptimization>true</WholeProgramOptimization>',1).replace(b'<Link>',b'<Link>\n      <LinkTimeCodeGeneration>UseLinkTimeCodeGeneration</LinkTimeCodeGeneration>',1)
    result,n=re.subn(pat,edit,raw)
    assert n==2
    return result
def gl_commands(a,b):
    def norm(q,enabled):
        assert q['mode']=='23' and q['config']=='Release'
        rows=collections.Counter()
        for path,line in q['rows']:
            matches=re.findall(r'(?i)(?<!\S)/GL(?!\S)',line)
            assert len(matches)==int(enabled),(path,line)
            rows[(path,' '.join(re.sub(r'(?i)(?<!\S)/GL(?!\S)','',line).split()))]+=1
        return rows
    assert norm(a,False)==norm(b,True)
def linker(root,folder,enabled):
    rows=[]
    for p in sorted(root.rglob('link.command.1.tlog')):
        raw=p.read_bytes();rows.append(raw.decode('utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig'))
    assert rows
    text='\n'.join(rows);(folder/'link-commands.txt').write_text(text,encoding='utf-8')
    assert bool(re.search(r'(?i)(?<!\S)/LTCG(?::[A-Z]+)?(?!\S)',text))==enabled,text
    return text
def native(out,arch,name,prior):
    root=Path(__file__).resolve().parents[1];out=out.resolve();prior=prior.resolve();out.mkdir(parents=True,exist_ok=True)
    source=gate(root);project=root/trial.FILE;old=project.read_bytes();new=patch(old)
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
            link=linker(root/arch/'Release',f,enabled)
            named=f/(name+'.exe');shutil.copyfile(f/'product.exe',named);products[label]=named
            h,hc=trial.harness_build(root,arch,'Release','candidate',f,out/'harness-work')
            hlink=linker(out/'harness-work'/'obj',f/'harness-compiler',enabled)
            dest=f/'variants.bin'
            cp=subprocess.run([str(h),'--signature-variants',str(dest)],capture_output=True,timeout=300)
            assert cp.returncode==0 and dest.stat().st_size==compact.cache.QUERY_COUNT and sha(dest.read_bytes())==compact.VARIANTS
            exes[label]=h
            result['builds'][label]={'pe':pe,'dlls':trial.imports(named,f),'compiler':compiler,'harness_compiler':hc,'link':link,'harness_link':hlink,'sha256':sha(h.read_bytes()),'variants':sha(dest.read_bytes()),'build_seconds_including_snapshot':seconds}
            save(out/'ltcg.json',result)
    finally:
        trial.generate=generate;project.write_bytes(old);assert project.read_bytes()==old;gate(root)
    a,b=(result['builds'][k] for k in 'CD')
    gl_commands(a['compiler'],b['compiler']);gl_commands(a['harness_compiler'],b['harness_compiler'])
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
    save(f/'provenance.json',{'reference_commit':PIN,'candidate_commit':PIN,'comparison':'LTCG transient /GL /LTCG','note':'Historical release labels are harness aliases; only optimization flags differ'})
    def run(script,args):
        rc=subprocess.run([sys.executable,str(root/'tests'/script),*map(str,args)],cwd=root).returncode
        return rc
    assert run('P12HistoricalBaseline.py',common+['--root',out/'extract','--report',f/'historical.json','--provenance',f/'provenance.json'])==0
    assert run('P12HistoricalRepair.py',common+['--root',out/'repair','--report',f/'repair.json'])==0
    full.historical(f,prior,result['builds'],'CD')
    old_mask,system,selected,set_mask=stable.affinity()
    result['affinity']={'original_mask':old_mask,'system_mask':system,'selected_mask':selected}
    try:
        set_mask(selected)
        for kind in ('single','grouped'):
            stable.sized(lambda:iso.measure(exes,'external','CD',f/'signature'/kind),kind)
    finally:set_mask(old_mask)
    script='P14StableCpp23Timing.py' if arch=='x64' else 'P14Cpp23Timing.py'
    args=common+['--root',out/'batch','--report',f/'timing-control.json','--prior',prior]
    if arch=='x64':args+=['--pair','CD']
    rc=run(script,args)
    t=load(f/'timing-control.json')
    assert rc==0 or (t['status']=='REVIEW' and t['invocations']==oracle.INVOCATIONS[arch])
    result['status']='PASS_EXPERIMENT'
    save(out/'ltcg.json',result)
    print('LTCG native '+json.dumps({'arch':arch,'size':result['size'],'size_pass':result['size_pass'],'batch':t['status'],'invocations':t['invocations']}),flush=True)
def cross(root,out):
    cur=Path(__file__).resolve().parents[1];source=gate(cur)
    prior=load(root/'resource-cross'/'comparison.json')
    assert prior['status']=='PASS_EXPERIMENT' and prior['decision']=='ADOPTION_QUALIFIED' and not prior['errors'] and prior['source']==source
    result={'status':'REVIEW','source':source,'architectures':{},'errors':[],'batch_invocations':0,'signature_invocations':0}
    for arch in ('x64','ARM64'):
        try:
            f=root/arch;q=load(f/'ltcg.json');reg=f/'regression';p=root/('prior-'+arch);oracle=xt if arch=='x64' else at
            assert q['status']=='PASS_EXPERIMENT' and q['source']==source and q['architecture']==arch
            assert q['candidate_project_sha256']==sha(patch(trial.git(cur,'show','HEAD:'+trial.FILE)))
            a,b=(q['builds'][k] for k in 'CD')
            gl_commands(a['compiler'],b['compiler']);gl_commands(a['harness_compiler'],b['harness_compiler'])
            for enabled,row in ((False,a),(True,b)):
                for key in ('link','harness_link'):assert bool(re.search(r'(?i)(?<!\S)/LTCG(?::[A-Z]+)?(?!\S)',row[key]))==enabled
                assert row['variants']==compact.VARIANTS
            assert a['dlls']==b['dlls'] and a['pe']['resources']==b['pe']['resources'] and len(a['pe']['resources'])==129
            assert a['pe']['machine']==b['pe']['machine']=={'x64':0x8664,'ARM64':0xaa64}[arch]
            assert q['runtime']['C']==q['runtime']['D'] and q['db']['status']=='PASS_PARITY_ONLY'
            assert q['smoke']['signature_sha256']==iso.SIG and q['smoke']['ycc_cases']==48
            full.historical(reg,p,q['builds'],'CD')
            truth=oracle.checked_prior(p,arch);t=load(reg/'timing-control.json')
            assert list(t['harnesses'].values())==[a['sha256'],b['sha256']]
            assert t['prior_report_sha256']==sha((p/'timing-control.json').read_bytes())
            reviews={k for k,v in t['cases'].items() if v['status']!='PASS'}
            v=replay(t,arch,lambda r,w:oracle.subruns(arch,r,w),oracle.INVOCATIONS[arch],reviews)
            for k,c in v['cases'].items():
                for field in ('inputs','files'):assert c[field]==truth['cases'][k][field]
            result['batch_invocations']+=v['invocations']
            sig={}
            for kind in ('single','grouped'):
                s=load(reg/'signature'/kind/'timing.json')
                s=stable.sized(lambda:iso.replay_report(s,'external','CD'),kind)
                assert list(s['harnesses'].values())==[a['sha256'],b['sha256']]
                sig[kind]={k:s[k] for k in ('status','candidate_over_reference','median_block_ratio','same_binary_median_spread','invocations')}
                result['signature_invocations']+=s['invocations']
            size=q['size'];assert size=={'reference':a['pe']['bytes'],'candidate':b['pe']['bytes'],'cap':CAP[arch]}
            sizepass=size['reference']==BASE[arch] and size['candidate']<=CAP[arch] and 10*size['candidate']<=11*size['reference']
            assert sizepass==q['size_pass']
            cases={k:{x:c[x] for x in ('status','candidate_over_reference','median_block_ratio','same_binary_median_spread')} for k,c in v['cases'].items()}
            speedpass=v['status']=='PASS' and all(s['status']=='PASS' for s in sig.values())
            benefit=any(c['status']=='PASS' and c['candidate_over_reference']<=.95 and c['median_block_ratio']<=.95 for c in cases.values())
            eligible=sizepass and speedpass and (benefit or size['candidate']<size['reference'])
            result['architectures'][arch]={'size':size,'size_pass':sizepass,'batch':cases,'signature':sig,'historical':7,'repair':33,'benefit_batch':benefit,'eligible':eligible}
        except Exception:result['errors'].append(arch+' '+traceback.format_exc())
    result['status']='PASS_EXPERIMENT' if not result['errors'] and result['batch_invocations']==4248 and result['signature_invocations']==1352 else 'REVIEW'
    result['decision']='INTEGRATION_TRIAL_ELIGIBLE' if result['status']=='PASS_EXPERIMENT' and all(v['eligible'] for v in result['architectures'].values()) else 'RETAIN_OR_REVIEW'
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('LTCG cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS_EXPERIMENT'
if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--arch',choices=('x64','ARM64'),required=True);p.add_argument('--name',required=True);p.add_argument('--prior',type=Path,required=True)
        a=p.parse_args();native(a.out,a.arch,a.name,a.prior)
