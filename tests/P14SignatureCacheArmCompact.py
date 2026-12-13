"""P1.4b5b: compact ARM64 make-only cache with fresh parity and timing."""
import argparse,json,platform,shutil,subprocess,sys
from collections import Counter
from pathlib import Path
import P14StableCpp23Trial as trial
import P14SignatureCompareCacheTrial as cache
from P13NetworkPEDiagnosis import save,sha
from P14Cpp20Trial import checked_checkout
from P14DebugQualification import smoke,run
from P13OfflineTailTrial import db_gate
import P14SignatureTimingIsolation as iso
import P14SignatureCacheStableControl as stable
stable.iso=iso
PIN='fa7367abafcaf80698846003805a9d995a494db3'
VARIANTS='10f88988e48d65c877f642c1d9303a65aa8c4d93473d9bf4980be35899ccfc75'
SIG='ff186d28ce58a866f087265e20f1ad7bf3adffbedccb698dd0f8d4e41d3bab7b'
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def size_patch(raw):
    data=cache.patch(raw)
    nl=b'\r\n' if b'\r\n' in data else b'\n'
    old=cache.BODY.encode('ascii').replace(b'\n',nl)
    compact="bool CDbSigs::SearchSignatureExactInternal(CString strMake, CString strModel, CString strSig)\n{\n    unsigned lastMake=0x10000u;\n    bool makeMatch=false;\n    for(unsigned i=0;i<m_nSigListNum;++i) {\n        const auto& row=m_sSigList[i];\n        const unsigned make=row.fields[0];\n        if(make!=lastMake) {\n            lastMake=make;\n            makeMatch=(kSignatureStrings[make]==strMake);\n        }\n        if(makeMatch && (kSignatureStrings[row.fields[1]]==strModel) &&\n           ((kSignatureStrings[row.fields[3]]==strSig) ||\n            (kSignatureStrings[row.fields[4]]==strSig)))return true;\n    }\n    return false;\n}".encode('ascii')
    replacement=(b'#if defined(_M_ARM64)\n// Cache only make comparisons on ARM64; retain exact CString equality.\n'+compact+b'\n#else\n'+cache.BODY.encode('ascii')+b'\n#endif').replace(b'\n',nl)
    assert data.count(old)==1
    return data.replace(old,replacement)
def gate(base,cur):
    assert trial.git(base,'rev-parse','HEAD').decode().strip()==PIN
    a,b=trial.tree(base),trial.tree(cur)
    assert len(a)==len(b)==135 and a.keys()==b.keys()
    assert {k for k in a if a[k]!=b[k]}=={cache.SOURCE}
    old=trial.git(base,'show','HEAD:'+cache.SOURCE)
    new=trial.git(cur,'show','HEAD:'+cache.SOURCE)
    assert size_patch(old)==new
    for root,data in ((base,old),(cur,new)):
        checked_checkout(cache.SOURCE,data,(root/cache.SOURCE).read_bytes())
    return {'changed':[cache.SOURCE],'unchanged':134,'old_sha256':sha(old),'new_sha256':sha(new)}
def same(a,b,config):
    assert a['config']==b['config']==config and a['mode']==b['mode']=='23'
    assert Counter(map(tuple,a['rows']))==Counter(map(tuple,b['rows']))
def native(base,out,arch,name):
    root=base.resolve();out=out.resolve();cur=Path(__file__).resolve().parents[1]
    out.mkdir(parents=True,exist_ok=True)
    source=gate(root,cur)
    src=root/cache.SOURCE;old=src.read_bytes();new=(cur/cache.SOURCE).read_bytes()
    assert size_patch(old)==new
    project=root/trial.FILE;project_old=project.read_bytes()
    product={};harness={};semantic={};rows={};snaps={}
    result={'status':'RUNNING','architecture':arch,'host':platform.processor(),'source':source,'builds':rows}
    save(out/'integration.json',result)
    original=trial.generate
    def variants(base,work,arch):
        p=original(base,work,arch);app=work/'NativeBatchApp.cpp'
        app.write_text(cache.app_patch(app.read_text(encoding='utf-8-sig')),encoding='utf-8-sig')
        return p
    try:
        # AMD64 uses the previously qualified transient v145 selection; ARM64
        # uses the existing project selection. Same effective project both sides.
        if arch=='x64':project.write_bytes(trial.v145(project_old))
        for label,data in (('reference',old),('candidate',new)):
            src.write_bytes(data)
            for config in ('Release','Debug'):
                key=config.lower()+'-'+label;folder=out/key
                if config=='Release':
                    snaps[label]=trial.snapshot(root,arch,name,out,key)
                    exe=folder/'product.exe'
                else:
                    folder.mkdir()
                    run(['msbuild','JPEGsnoop.sln','/m','/t:Rebuild','/p:Configuration=Debug','/p:Platform='+arch,'/verbosity:minimal'],root,folder/'build.log')
                    files=list((root/arch/'Debug').glob('*.exe'));assert len(files)==1
                    exe=folder/'product.exe';shutil.copyfile(files[0],exe)
                pe=trial.detailed_pe(exe)
                assert pe['machine']=={'x64':0x8664,'ARM64':0xaa64}[arch]
                dlls=trial.imports(exe,folder)
                # Runtime helpers expect the original product filename.
                named=folder/(name+'.exe');shutil.copyfile(exe,named);product[key]=named
                compiler=trial.capture(root/arch/config,'candidate',config,folder/'product-compiler')
                h,hc=trial.harness_build(root,arch,config,'candidate',folder,out/('harness-'+config.lower()))
                harness[key]=h
                rows[key]={'pe':pe,'dlls':dlls,'compiler':compiler,'harness_compiler':hc,
                           'harness_sha256':sha(h.read_bytes()),'source_sha256':sha(data)}
                save(out/'integration.json',result)
            trial.generate=variants
            folder=out/('semantic-'+label);folder.mkdir()
            h,hc=trial.harness_build(root,arch,'Release','candidate',folder,out/'harness-release')
            dest=out/('variants-'+label+'.bin')
            cp=subprocess.run([str(h),'--signature-variants',str(dest)],capture_output=True,timeout=300)
            assert cp.returncode==0 and dest.stat().st_size==cache.QUERY_COUNT and sha(dest.read_bytes())==VARIANTS
            semantic[label]={'sha256':sha(h.read_bytes()),'compiler':hc,'variants':sha(dest.read_bytes())}
            trial.generate=original
    finally:
        trial.generate=original;project.write_bytes(project_old);src.write_bytes(old)
        gate(root,cur)
    result['semantic']=semantic
    assert (out/'variants-reference.bin').read_bytes()==(out/'variants-candidate.bin').read_bytes()
    for config in ('Release','Debug'):
        prefix=config.lower();a,b=(rows[prefix+'-'+label] for label in ('reference','candidate'))
        same(a['compiler'],b['compiler'],config);same(a['harness_compiler'],b['harness_compiler'],config)
        assert a['dlls']==b['dlls'] and a['pe']['resources']==b['pe']['resources']
        result[prefix+'_smoke']=smoke({label:harness[prefix+'-'+label] for label in ('reference','candidate')},out/(prefix+'-smoke'))
        profiles={label:trial.runtime(product[prefix+'-'+label],root,out/(prefix+'-profile-'+label)) for label in ('reference','candidate')}
        assert profiles['reference']==profiles['candidate'];result[prefix+'_runtime']=profiles
        save(out/'integration.json',result)
    result['release_pe']=trial.compare(snaps['reference'],snaps['candidate'])
    result['local_db']=db_gate(product['release-reference'],product['release-candidate'],root,out,arch)
    result['language']=trial.feature_probe(root,'23',out/'language-probe')
    assert 'MSC_VER=1952' in result['language']['evidence']
    result['size']={'reference':rows['release-reference']['pe']['bytes'],'candidate':rows['release-candidate']['pe']['bytes']}
    # A strict comparison against the same-host C binary and historical cap.
    result['size_pass']=result['size']['candidate']<=result['size']['reference'] and result['size']['candidate']<=({'x64':4636672,'ARM64':5448704}[arch])
    # Keep the original 5% timing and same-binary control gates.
    old_mask,system,selected,set_mask=stable.affinity()
    result['affinity']={'original_mask':old_mask,'system_mask':system,'selected_mask':selected}
    result['timing']={}
    exes={'C':harness['release-reference'],'D':harness['release-candidate']}
    try:
        set_mask(selected)
        for kind in ('single','grouped'):
            v=stable.sized(lambda:iso.measure(exes,'external','CD',out/'timing'/kind),kind)
            result['timing'][kind]={k:v[k] for k in ('status','candidate_over_reference','median_block_ratio','same_binary_median_spread','invocations')}
            save(out/'integration.json',result)
    finally:set_mask(old_mask)
    result['timing_pass']=all(x['status']=='PASS' for x in result['timing'].values())
    result['status']='PASS' if result['size_pass'] and result['timing_pass'] else 'REVIEW'
    save(out/'integration.json',result)
    print('Integrated cache '+json.dumps({'status':result['status'],'arch':arch,'size':result['size'],'variants':VARIANTS,'db':result['local_db']['status'],'source':source}),flush=True)
    # A size review must not stop the remaining historical tests.
def cross(root,out):
    out.parent.mkdir(parents=True,exist_ok=True)
    prior=load(root/'prior-size'/'comparison.json')
    assert prior['status']=='REVIEW' and prior['errors']==['ARM64 size review']
    assert prior['architectures']['x64']['size']=={'reference':4605440,'candidate':4605440}
    assert prior['architectures']['ARM64']['size']=={'reference':5448704,'candidate':5449216}
    assert all(v['status']=='PASS' for q in prior['architectures'].values() for v in q['timing'].values())
    assert sum(v['invocations'] for q in prior['architectures'].values() for v in q['timing'].values())==1352
    pinned=load(root/'stable-control'/'comparison.json')
    assert pinned['status']=='PASS' and pinned['fresh']==2028 and pinned['target_lanes']==3 and not pinned['errors']
    assert sum(x['status']=='PASS' for x in pinned['lanes'].values())==3
    assert all(v['status']=='PASS' for x in pinned['lanes'].values() for v in x.get('reports',{}).values())
    cur=Path(__file__).resolve().parents[1]
    source=gate(cur/'_integration_base',cur)
    result={'status':'PASS','source':source,'retained_stable_launches':2028,'architectures':{},'errors':[]}
    for arch in ('x64','ARM64'):
        f=root/arch;q=load(f/'integration.json')
        assert q['architecture']==arch and q['source']==source
        a=(f/'variants-reference.bin').read_bytes();b=(f/'variants-candidate.bin').read_bytes()
        assert a==b and len(a)==cache.QUERY_COUNT and sha(a)==VARIANTS
        for config in ('Release','Debug'):
            prefix=config.lower();x,y=(q['builds'][prefix+'-'+label] for label in ('reference','candidate'))
            same(x['compiler'],y['compiler'],config);same(x['harness_compiler'],y['harness_compiler'],config)
            assert x['dlls']==y['dlls'] and x['pe']['resources']==y['pe']['resources']
            assert y['pe']['machine']=={'x64':0x8664,'ARM64':0xaa64}[arch]
            assert q[prefix+'_smoke']['signature_sha256']==SIG and q[prefix+'_smoke']['ycc_cases']==48
            assert q[prefix+'_runtime']['reference']==q[prefix+'_runtime']['candidate']
        assert q['local_db']['status']=='PASS_PARITY_ONLY' and q['local_db']['reference']==q['local_db']['candidate']
        assert q['language']['mode']=='23' and 'MSC_VER=1952' in q['language']['evidence']
        h=load(f/'historical.json');p=load(f/'repair.json')
        assert h['status']==p['status']=='PASS' and h['inputs_unchanged'] and p['inputs_unchanged']
        assert len(h['comparisons'])==7 and len(p['comparisons'])==33
        assert all(v['status']=='PASS' for o in (h,p) for v in o['comparisons'].values())
        for alias,label in (('1.8.6.6','reference'),('1.8.6.8','candidate')):
            digest=q['builds']['release-'+label]['harness_sha256']
            assert h['harnesses'][alias]['sha256']==p['harnesses'][alias]==digest
        size=q['size'];good=size['candidate']<=size['reference'] and size['candidate']<=({'x64':4636672,'ARM64':5448704}[arch])
        assert q['size_pass']==good
        timings={}
        aff=q['affinity']
        assert aff['original_mask']>0 and aff['original_mask'] & aff['system_mask']==aff['original_mask']
        assert aff['selected_mask']==aff['original_mask'] & -aff['original_mask']
        for kind in ('single','grouped'):
            v=load(f/'timing'/kind/'timing.json')
            x=stable.sized(lambda:iso.replay_report(v,'external','CD'),kind)
            assert list(v['harnesses'].values())==[q['builds']['release-'+label]['harness_sha256'] for label in ('reference','candidate')]
            timings[kind]={k:x[k] for k in ('status','candidate_over_reference','median_block_ratio','same_binary_median_spread','invocations')}
        assert q['timing']==timings and sum(x['invocations'] for x in timings.values())==676
        fast=all(x['status']=='PASS' for x in timings.values())
        assert q['timing_pass']==fast and q['status']==('PASS' if good and fast else 'REVIEW')
        if not good:result['errors'].append(arch+' size review')
        if not fast:result['errors'].append(arch+' timing review')
        result['architectures'][arch]={'status':q['status'],'size':size,'variants':sha(a),'historical':7,'repair':33,'smoke_ycc':96,'local_db':q['local_db']['status'],'timing':timings}
    result['status']='PASS' if not result['errors'] else 'REVIEW'
    save(out,result);print('Integrated cache cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS'
if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser()
        for k in ('base','out'):p.add_argument('--'+k,type=Path,required=True)
        p.add_argument('--arch',choices=('x64','ARM64'),required=True);p.add_argument('--name',required=True)
        a=p.parse_args();native(a.base,a.out,a.arch,a.name)
