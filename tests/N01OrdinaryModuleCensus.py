"""Observe exact ordinary 1.8.6.9 GUI processes on both native Windows runners."""
import argparse, collections, json, os, shutil
from pathlib import Path
from P7ProductBatch import invoke, info, retain, manifest, desktop_facts, sidecar
from P7ThreeWayProduct import inventory
from N01DependencyCensus import EXES, STABLE, QUALIFIED
from N01ModuleObservation import POLICY, MAX_SAMPLES, CAP, INTERVAL
from N01RouteMatrix import matrix

def save(path,value):path.write_text(json.dumps(value,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def load(path):return json.loads(path.read_bytes())

def fixture_set(root):
    from P12HistoricalMedia import samples
    from P12HistoricalRepair import fixture
    groups=samples()
    jpeg,_pixels=fixture(root/'jpeg')
    # The full historical repair set provides a real JPEG integrity/repair route.
    result={'jpeg':('JPG',root/'jpeg')}
    photos=groups['images'][1]
    specs={'png':('PNG,APNG',('PNG','APNG')), 'webp':('WEBP',('WEBP','WEBP_ANIM')),
           'tiff-dng':('TIFF,DNG',('TIFF','DNG')), 'bmp-gif':('BMP,GIF',('BMP','GIF'))}
    for label,(formats,keys) in specs.items():
        path=root/label;path.mkdir()
        for key in keys:(path/(key.lower()+'.bin')).write_bytes(photos[key])
        result[label]=(formats,path)
    for label in ('raw','heif','jpeg2000'):
        formats,items=groups[label];path=root/label;path.mkdir()
        for key,data in items.items():(path/(key.lower()+'.bin')).write_bytes(data)
        result[label]=(formats,path)
    return result

LABELS=('jpeg','png','webp','tiff-dng','bmp-gif','raw','heif','jpeg2000')
def observations(out,arch):
    report=load(out/'report.json')
    assert report['arch']==arch and report['stable_commit']==STABLE and report['qualified_commit']==QUALIFIED
    _,_,_,_,size,sha=EXES[arch]; expected={'bytes':size,'sha256':sha}
    assert info(out/'published.exe')==expected
    assert set(report['cases'])==set(LABELS)
    results={}
    for label in LABELS:
        pair=report['cases'][label]
        assert set(pair)=={'off','on'}
        raws={}
        for mode in ('off','on'):
            folder=out/'observations'/label/mode
            row=load(folder/'observation.json')
            assert row['status']=='PASS' and row['exit_code']==0 and row['exe']==expected
            assert row['profile_restored'] and row['default_directory_restored']
            assert row['options']['workers']==1 and row['options']['repair'] is (mode=='on')
            assert row['dpi']==96 and row['worker_counts']==[1,1,len(row['inputs'])]
            assert info(folder/'complete-log.txt')==row['complete_log']
            assert pair[mode]['observation']==info(folder/'observation.json')
            assert pair[mode]['desktop']==desktop_facts(sidecar(folder,'.desktop.jsonl'))
            assert pair[mode]['inventory']==inventory(row,out/'blobs')
            for name in ('stdout','stderr'):
                assert info(folder/(name+'.log'))==row['standard_streams'][name]
            for entry in (*row['inputs'].values(),*row['exports'].values(),*row['logs'].values()):
                assert info(out/'blobs'/entry['sha256'])==entry
            observed=row['module_observation']
            assert observed['policy']==POLICY and observed['interval_seconds']==INTERVAL and observed['pid']>0
            samples=observed['samples']; assert 3<=len(samples)<MAX_SAMPLES
            assert [s['stage'] for s in samples[:2]]==['main_frame_ready','before_batch']
            assert samples[-1]['stage']=='completion_notice'
            assert all(s['stage']=='batch_poll' for s in samples[2:-1])
            assert all(0<=s['elapsed_seconds']<=420 for s in samples)
            assert all(a['elapsed_seconds']<=b['elapsed_seconds'] for a,b in zip(samples,samples[1:]))
            for s in samples:
                assert 1<=len(s['modules'])<=CAP and all(e==24 for e in s['transient_snapshot_errors'])
                assert any(m['path'].casefold()==row['paths']['exe'].casefold() for m in s['modules'])
                assert all(set(m)=={'name','path'} and m['name'] and m['path'] for m in s['modules'])
            module_names=sorted({m['name'].casefold() for s in samples for m in s['modules']})
            before=sorted({m['name'].casefold() for s in samples[:2] for m in s['modules']})
            results[label+'/'+mode]={'module_names':module_names,'before_batch':before,
                'new_sampled_names':sorted(set(module_names)-set(before)),'samples':len(samples),
                'original_images':len(pair[mode]['inventory']['images']),'repair_copies':len(pair[mode]['inventory']['repairs'])}
            raws[mode]=(row,pair[mode]['inventory'])
        assert raws['off'][0]['inputs']==raws['on'][0]['inputs']
        assert raws['off'][1]['images'] and raws['off'][1]['images']==raws['on'][1]['images'],('original extraction parity',label)
        assert raws['off'][1]['journals']==raws['on'][1]['journals'],('original occurrence journal parity',label)
        assert not raws['off'][1]['repairs']
    return {'status':'PASS_SCOPED_ORDINARY_MODULE_OBSERVATION','arch':arch,'cases':results,
        'launches':2*len(LABELS),'source_unchanged':True,
        'scope':'Snapshot presence, not complete DLL load trace or per-codec call proof',
        'untested':['PSD/PSB and JPEG XL ordinary module observations; retained harness/source evidence only',
                    'Installed libheif/optional third-party codec variants not supplied to hosted runners',
                    'Rare variants, preview and export dynamic paths beyond the fixed Batch fixtures']}

def native(out,exe,runner,arch):
    assert os.name=='nt' and os.environ.get('RUNNER_ARCH','').upper()==('X64' if arch=='AMD64' else 'ARM64')
    out.mkdir(exist_ok=False);blobs=out/'blobs';blobs.mkdir()
    shutil.copyfile(exe,out/'published.exe'); exe=out/'published.exe'
    _,_,_,_,size,sha=EXES[arch];assert info(exe)=={'bytes':size,'sha256':sha}
    root=out/'fixture-work';root.mkdir()
    fixtures=fixture_set(root)
    assert set(fixtures)==set(LABELS)
    report={'arch':arch,'stable_commit':STABLE,'qualified_commit':QUALIFIED,'cases':{}}
    for label in LABELS:
        formats,source=fixtures[label];before=retain(source,blobs);pair={}
        for mode in ('off','on'):
            folder=out/'observations'/label/mode
            row=invoke(runner,exe,source,out/'owned-work',folder,blobs,
                       workers=1,repair=mode=='on',formats=formats,dependency_census=True)
            assert manifest(source)==before
            pair[mode]={'observation':info(folder/'observation.json'),'desktop':row['desktop'],
                        'inventory':inventory(row,blobs)}
        report['cases'][label]=pair
        save(out/'report.json',report)
    summary=observations(out,arch);save(out/'summary.json',summary)
    print(json.dumps(summary,indent=2))

def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('matrix','native','replay'))
    p.add_argument('--out',type=Path,required=True);p.add_argument('--static',type=Path)
    p.add_argument('--arch',choices=tuple(EXES));p.add_argument('--exe',type=Path);p.add_argument('--runner',type=Path)
    a=p.parse_args()
    if a.mode=='matrix':
        result=matrix(load(a.static));save(a.out,result);print(json.dumps({'status':result['status'],'routes':len(result['rows'])}))
    elif a.mode=='native':native(a.out.resolve(),a.exe.resolve(),a.runner.resolve(),a.arch)
    else:
        for arch in EXES:
            folder=a.out/arch;assert observations(folder,arch)==load(folder/'summary.json')
        print(json.dumps({'status':'PASS_N0_1B_INDEPENDENT_SCOPED_REPLAY','architectures':list(EXES)}))
if __name__=='__main__':main()
