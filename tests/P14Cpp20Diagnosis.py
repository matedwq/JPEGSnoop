"""P1.4a3: factorial same-path diagnostic, not a promotion gate."""
import argparse,collections,json,re,shutil,statistics,subprocess,time
from pathlib import Path
from P14Cpp20Trial import source_gate,CHANGED,FILE,compiler_evidence
from P13UpdateStubTrial import git,tree
from P13NetworkPEDiagnosis import snapshot,compare,save,sha
from P11DependencyBaseline import PRODUCTION_PATHS
from P13NetworkDefinitionTiming import CASES,fixture,plan,analyze,aggregate,VERSIONS,BLOCKS,LIMIT,input_manifest,photo_outputs,checked_prior,INVOCATIONS,subruns,PRIOR_RUN
from Generate_Windows_Native_Batch import generate
import WindowsNativeBatchRegression as native
PIN='80f027c3c8aacf07a86f642a52cb26d647a2024c'
BASE='564b44cd4e4b4f9e7b6c1f3adc5d60c139a2bb8f'
PAIRS=(('A','B'),('B','C'),('A','C'))
MODES=tuple(x for x in CASES if x[2]==4)
FAILED={'repair1-w4-24-input','repair1-w4-96-input'}
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))

def stages(lines):
    result={}
    for line in lines:
        prefix=line.split(':',1)[0]
        group='legacy' if prefix.startswith('Legacy stages') else 'extra' if prefix.startswith('Batch stages') else 'main'
        for name,value in re.findall(r'([A-Za-z][A-Za-z /-]*?) ([0-9]+\.[0-9]+) s(?:[,;]|$)',line):
            name=name.strip()
            if name.startswith('worker stages'):name=name.split(':')[-1].strip()
            result[group+'/'+name]=float(value)
    assert 'main/repair' in result and 'main/wall' in result,lines
    return result

def stage_report(blocks):
    vals={v:collections.defaultdict(list) for v in VERSIONS}
    for rows in blocks:
        for row in rows:
            for obs in row['subruns']:
                for k,v in stages(obs['summary']).items():vals[row['version']][k].append(v)
    return {v:{k:statistics.median(x) for k,x in sorted(m.items())} for v,m in vals.items()}

def replay_retained(root,out):
    reports={};result={'status':'PASS_EVIDENCE_ONLY','qualification':'AMD64_REVIEW_RETAINED','lanes':{},'checks':{}}
    for arch in ('x64','ARM64'):
        folder=root/arch;t=load(folder/'trial.json');lane=load(folder/'timing-control.json')
        prior=checked_prior(root/('prior-'+arch),arch)
        assert t['architecture']==lane['architecture']==arch
        assert t['status']==('FAIL' if arch=='x64' else 'PASS')
        assert t['errors']==({'size':'REVIEW_SIZE_GROWTH'} if arch=='x64' else {})
        assert t['pe']['size_delta']==(12800 if arch=='x64' else -5120)
        assert t['pe']['resource_count']==129 and t['pe']['comparison']['exact_resources']
        assert t['pe']['reference_dlls']==t['pe']['candidate_dlls']
        assert t['runtime']['reference']==t['runtime']['candidate'] and t['local_db']['status']=='PASS_PARITY_ONLY'
        p=load(folder/'provenance.json');assert p['reference_commit']==BASE and p['candidate_commit']==PIN
        for name in ('historical.json','repair.json'):
            r=load(folder/name);assert r['status']=='PASS' and r['architecture']==arch
        sig=load(folder/'signature-table.json')
        assert sig['status']=='PASS' and sig['rows']==3347 and sig['exact_lookups_per_run']==6694
        assert sig['sha256']=='ff186d28ce58a866f087265e20f1ad7bf3adffbedccb698dd0f8d4e41d3bab7b'
        assert lane['prior_run']==PRIOR_RUN[arch] and lane['prior_report_sha256']==sha((root/('prior-'+arch)/'timing-control.json').read_bytes())
        assert lane['status']==('REVIEW' if arch=='x64' else 'PASS')
        assert set(lane['cases'])=={x[0] for x in CASES}
        count=0;diagnostics={}
        for label,repair,workers,size in CASES:
            c=lane['cases'][label];n=subruns(arch,repair,workers)
            assert c['subruns_per_observation']==n and len(c['blocks'])==BLOCKS
            for field in ('inputs','files'):assert c[field]==prior['cases'][label][field]
            for i,rows in enumerate([c['warmup']]+c['blocks'],-1):
                assert [r['version'] for r in rows]==list(plan(i))
                for pos,row in enumerate(rows):
                    assert aggregate(row['version'],pos,row['subruns'],n)==row
                    assert all(x['outputs']==size*4 for x in row['subruns'])
                    count+=n
            a=analyze(c['blocks']);assert all(c[k]==v for k,v in a.items())
            assert a['status']==('REVIEW_SLOWDOWN' if arch=='x64' and label in FAILED else 'PASS')
            diagnostics[label]={'status':a['status'],'ratio':a['candidate_over_reference'],'stages':stage_report(c['blocks'])}
        assert count==lane['invocations']==INVOCATIONS[arch]
        reports[arch]=lane
        result['lanes'][arch]={'invocations':count,'size_delta':t['pe']['size_delta'],'cases':diagnostics,'timing_sha256':sha((folder/'timing-control.json').read_bytes())}
    for label,*_ in CASES:
        for field in ('inputs','files'):result['checks'][label+'-'+field]=reports['x64']['cases'][label][field]==reports['ARM64']['cases'][label][field]
    assert len(result['checks'])==16 and all(result['checks'].values())
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('Retained C++20 evidence '+json.dumps(result),flush=True)

def object_inventory(root):
    return {p.relative_to(root).as_posix():{'bytes':p.stat().st_size,'sha256':sha(p.read_bytes())} for p in sorted(root.rglob('*.obj'))}

def main(a):
    current=Path(__file__).resolve().parents[1];base=a.base.resolve();out=a.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    assert git(current,'ls-tree','-r','-z',PIN,'--',*PRODUCTION_PATHS)==git(current,'ls-tree','-r','-z','HEAD','--',*PRODUCTION_PATHS)
    print('Pinned P1.4a2 production tree identity PASS (135 paths)',flush=True)
    source_gate(base)
    old={p:(base/p).read_bytes() for p in CHANGED};new={p:(current/p).read_bytes() for p in CHANGED}
    variants={'A':old,'B':{**new,FILE:old[FILE]},'C':new}
    samples={};objects={};compiler={};exes={}
    harness=out/'work-harness'
    try:
        for label,files in variants.items():
            for p,v in files.items():(base/p).write_bytes(v)
            samples[label]=snapshot(base,'x64','JPEGsnoop-1.8.6.8',out,label)
            compiler[label]=compiler_evidence(base,'x64','20' if label=='C' else '14')
            objects[label]=object_inventory(base/'x64'/'Release')
            assert objects[label]
            integrity=list((base/'x64'/'Release').rglob('JpegIntegrity.obj'))
            assert len(integrity)==1,integrity
            for option,name in (('/symbols','integrity-symbols.txt'),('/disasm','integrity-disassembly.txt')):
                with (out/label/name).open('wb') as log:
                    assert subprocess.run(['dumpbin',option,str(integrity[0])],stdout=log,stderr=subprocess.STDOUT).returncode==0
            if harness.exists():shutil.rmtree(harness)
            project=generate(base,harness,'x64')
            with (out/label/'harness-build.log').open('wb') as log:
                rc=subprocess.run(['msbuild',str(project),'/m','/t:Rebuild','/p:Configuration=Release','/p:Platform=x64','/verbosity:minimal'],stdout=log,stderr=subprocess.STDOUT).returncode
            assert rc==0,('harness build',label,rc)
            exe=harness/'out'/'NativeBatchHarness.exe'
            dest=out/label/'NativeBatchHarness.exe';shutil.copyfile(exe,dest);exes[label]=dest
    finally:
        for p,v in old.items():(base/p).write_bytes(v)
        source_gate(base)
    comparisons={}
    for x,y in PAIRS:
        diff=compare(samples[x],samples[y])
        assert diff['exact_resources']
        counts=lambda rows:dict(collections.Counter(k[1] for k,n in rows for _ in range(n)))
        diff['added_by_module']=counts(diff['added_symbols']);diff['removed_by_module']=counts(diff['removed_symbols'])
        diff['obj_size_deltas']={k:objects[y].get(k,{}).get('bytes',0)-objects[x].get(k,{}).get('bytes',0) for k in sorted(set(objects[x])|set(objects[y]))}
        comparisons[x+y]=diff
    save(out/'build-diagnosis.json',{'status':'DIAGNOSTIC_ONLY','candidate':PIN,'objects':objects,'compiler':compiler,'comparisons':comparisons})
    print('Factorial PE '+json.dumps({k:{'delta_bytes':v['delta_bytes'],'section_deltas':v['section_deltas'],'added_by_module':v['added_by_module'],'removed_by_module':v['removed_by_module'],'largest_obj_deltas':sorted(v['obj_size_deltas'].items(),key=lambda q:abs(q[1]),reverse=True)[:10]} for k,v in comparisons.items()}),flush=True)
    truth=load(a.prior/'timing-control.json');assert truth['architecture']=='x64' and truth['status']=='REVIEW'
    root=a.work.resolve();root.mkdir(parents=True,exist_ok=False)
    short,se,long,le=fixture(root)
    result={'status':'RUNNING','qualification':'DIAGNOSTIC_ONLY','candidate':PIN,'harnesses':{k:sha(v.read_bytes()) for k,v in exes.items()},'pairs':{},'invocations':0}
    def write():save(out/'factorial-timing.json',result)
    write()
    for x,y in PAIRS:
        key=x+y;result['pairs'][key]={};tools=dict(zip(VERSIONS,(exes[x],exes[y])))
        for label,repair,workers,size in MODES:
            source,expected=(short,se) if size==24 else (long,le)
            prior=truth['cases'][label];before=input_manifest(source)
            assert before==prior['inputs']
            c={'blocks':[],'warmup':[],'inputs':before,'files':prior['files']}
            result['pairs'][key][label]=c
            for block in range(-1,BLOCKS):
                rows=[]
                for pos,v in enumerate(plan(block)):
                    dest=root/f'{key}-{label}-{block}-{pos}';metrics={}
                    start=time.perf_counter()
                    outputs,logs,status=native.invoke(tools[v],source,dest,formats='JPG',workers=workers,auto_repair=repair,timeout=300,memory_metrics=metrics,private_limit=LIMIT)
                    elapsed=time.perf_counter()-start
                    assert f'Batch workers: requested {workers}, started {workers}, input files {size}' in status
                    assert photo_outputs(outputs,expected)==prior['files'] and input_manifest(source)==before
                    summary=[s for s in status.splitlines() if s.startswith(('Batch summary:','Batch stages','Legacy stages'))]
                    stages(summary)
                    obs={'version':v,'subrun':0,'seconds':elapsed,'process_seconds':metrics['elapsed_seconds'],'memory':metrics,'summary':summary,'outputs':size*4}
                    rows.append(aggregate(v,pos,[obs],1));result['invocations']+=1
                    shutil.rmtree(dest)
                if block<0:c['warmup']=rows
                else:c['blocks'].append(rows)
                write()
            c.update(analyze(c['blocks']));c['stages']=stage_report(c['blocks'])
            print('Factorial timing '+json.dumps({'pair':key,'case':label,'status':c['status'],'ratio':c['candidate_over_reference'],'block_ratio':c['median_block_ratio'],'control':c['same_binary_median_spread'],'stages':c['stages']}),flush=True);write()
    assert result['invocations']==432
    result['status']='DIAGNOSTIC_COMPLETE';write()
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--replay',type=Path)
    for k in ('base','out','prior','work'):p.add_argument('--'+k,type=Path)
    a=p.parse_args()
    if a.replay:replay_retained(a.replay,a.out)
    else:main(a)
