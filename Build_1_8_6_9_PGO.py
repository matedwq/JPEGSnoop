"""P1.4c3d candidate Release driver, native isolated Windows CI only.
PGO and explicit LTCG are distinct modes. No automatic fallback or publish.
Use the qualified product pipeline rather than an independent linker recipe.
"""
import argparse, os, shutil, subprocess, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'tests'))
import P14PgoPipeline as pgo
from P13NetworkPEDiagnosis import save
from P11DependencyBaseline import PRODUCTION_PATHS

NAMES={'x64':'JPEGsnoop-1.8.6.8','ARM64':'JPEGsnoop-1.8.6.8-ARM64'}
ADMISSION_RUN=49290371732

def admission(folder):
    q=pgo.load(folder/'comparison.json')
    assert q['status']=='PASS_EXPERIMENT' and q['decision']=='INTEGRATION_TRIAL_ELIGIBLE'
    assert not q['errors'] and q['source']==pgo.gate(ROOT)
    assert q['retained_invocations']==7184 and q['new_gui_invocations']==1152
    assert set(q['architectures'])==set(NAMES)
    assert all(v['eligible'] and v['size_pass'] and v['speed_pass'] for v in q['architectures'].values())
    return pgo.fileinfo(folder/'comparison.json')

def clean():
    assert not pgo.trial.git(ROOT,'status','--porcelain','--untracked-files=no','--',*PRODUCTION_PATHS)
    return pgo.gate(ROOT)

def host(arch):
    assert os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true'
    assert os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted', 'Isolated native GUI training host required'
    assert os.environ.get('RUNNER_ARCH','').upper()==arch.upper()
    assert not os.environ.get('VCPROFILE_PATH'), 'Unset inherited VCPROFILE_PATH'
    for tool in ('msbuild','cl.exe','link.exe','pgomgr','dumpbin.exe'):
        assert shutil.which(tool),tool

def build_product(root,arch,name,out):
    assert root==ROOT and name==NAMES[arch]
    source=clean()
    project=root/pgo.trial.FILE; raw=project.read_bytes()
    assert pgo.sha(raw)==source['new_project']
    obj=root/arch/'Release'; exe=obj/(name+'.exe')
    try:
        return pgo.pipeline(root,project,raw,exe,obj,out,arch,
            lambda e,f:pgo.product_training(e,root,f),
            lambda e,f:pgo.product_check(e,root,f))
    finally:
        assert project.read_bytes()==raw
        clean()

def ltcg(arch,out):
    obj=ROOT/arch/'Release'; exe=obj/(NAMES[arch]+'.exe')
    cmd=['msbuild',str(ROOT/pgo.trial.FILE),'/nologo','/m','/p:Configuration=Release','/p:Platform='+arch,'/verbosity:minimal','/t:Rebuild']
    pgo.run(cmd,ROOT,out/'ltcg-build.log')
    pgo.commands(obj,out,'reference')
    assert exe.is_file()
    info=pgo.fileinfo(exe)
    assert info['bytes']==pgo.adoption.QUALIFIED[arch]
    pe=pgo.trial.detailed_pe(exe)
    dlls=pgo.trial.imports(exe,out)
    assert pe['machine']==pgo.MACHINE[arch] and len(pe['resources'])==129
    assert not any('pgort' in n.lower() for n in dlls)
    check=pgo.product_check(exe,ROOT,out/'check')
    return exe,{'pe':pe,'dlls':dlls,'holdout':check,'file':info}

def package(exe,out,arch,mode,source,admit,proof):
    assert pgo.machine(exe)==pgo.MACHINE[arch]
    info=pgo.fileinfo(exe)
    assert info['bytes']<=pgo.adoption.CAP[arch]
    assert 10*info['bytes']<=11*pgo.adoption.QUALIFIED[arch]
    dest=out/'release';dest.mkdir()
    final=dest/(NAMES[arch]+'.exe')
    shutil.copyfile(exe,final)
    assert pgo.fileinfo(final)==info and list(dest.iterdir())==[final]
    report={'status':'PASS_BUILD_TRIAL','architecture':arch,'mode':mode,'source':source,
            'admission_run':ADMISSION_RUN,'admission':admit,'file':info,'name':final.name,'proof':proof}
    save(out/'release-build.json',report)
    print('Release integration '+__import__('json').dumps(report,default=str)[:1000],flush=True)
    return report

def main():
    assert __debug__, 'Do not disable build assertions'
    a=argparse.ArgumentParser()
    a.add_argument('--arch',choices=tuple(NAMES),required=True)
    a.add_argument('--mode',choices=('PGO','LTCG'),default='PGO')
    a.add_argument('--out',type=Path,required=True)
    a.add_argument('--admission',type=Path,required=True)
    a.add_argument('--qualify',action='store_true')
    a.add_argument('--prior',type=Path)
    args=a.parse_args()
    assert not args.qualify or (args.mode=='PGO' and args.prior is not None)
    host(args.arch);source=clean();admit=admission(args.admission)
    out=pgo.init_report_dir(args.out)
    # Caller restores qualified WebP dependencies and initializes native MSVC.
    if args.mode=='LTCG':
        exe,proof=ltcg(args.arch,out)
    elif args.qualify:
        pgo.native(out,args.arch,NAMES[args.arch],args.prior,product_builder=build_product)
        q=pgo.load(out/'pgo.json')
        assert q['status']=='PASS_EXPERIMENT' and q['size_pass']
        exe=out/'product'/'optimized'/(NAMES[args.arch]+'.exe')
        proof={'pipeline':pgo.fileinfo(out/'product'/'pipeline.json'),'profile_usage':q['product']['profile_usage']}
    else:
        _,exe,q=build_product(ROOT,args.arch,NAMES[args.arch],out/'product')
        proof={'pipeline':pgo.fileinfo(out/'product'/'pipeline.json'),'profile_usage':q['profile_usage']}
    assert clean()==source
    package(exe,out,args.arch,args.mode,source,admit,proof)

if __name__=='__main__':main()
