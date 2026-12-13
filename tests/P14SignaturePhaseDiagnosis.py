"""P1.4b4b: attribute the reproduced external regression without waiving it."""
import argparse,json,math,statistics,subprocess,sys,time
from pathlib import Path
import P14SignatureTimingIsolation as iso
import P14StableCpp23Trial as trial
from P13NetworkPEDiagnosis import save,sha
from P12HistoricalTimingControl import VERSIONS,BLOCKS,plan,analyze
from P13UrlCleanupArmTiming import aggregate

PIN='65ea6b552be4e6619f2ba66ff3440c3432c86fab'
PHASES=('db_init','open_header','get_entry','serialize','lookup','close')
METRICS=('wall','dump',*PHASES,'dump_residual','outside_dump')
CPP=r'''
#include <string>
static LONGLONG sigPhase[6]{};
static LONGLONG SigTick() {
    LARGE_INTEGER value{};
    if(!QueryPerformanceCounter(&value)) ::ExitProcess(180);
    return value.QuadPart;
}
'''
WRAPPER=r'''
static int ProfileSignatureDb(const wchar_t* path) {
    LARGE_INTEGER frequency{};
    if(!QueryPerformanceFrequency(&frequency) || frequency.QuadPart<=0)return 181;
    const auto begin=SigTick();
    const int result=DumpSignatureDb(path);
    const auto end=SigTick();
    if(result)return result;
    const std::wstring report=std::wstring(path)+L".phase";
    FILE* file=nullptr;
    if(_wfopen_s(&file,report.c_str(),L"wb") || !file)return 182;
    const double hz=static_cast<double>(frequency.QuadPart);
    bool ok=fprintf(file,"%.12f",double(end-begin)/hz)>0;
    for(auto ticks:sigPhase)ok=ok && fprintf(file," %.12f",double(ticks)/hz)>0;
    ok=ok && fprintf(file,"\n")>0;
    return fclose(file)==0 && ok?0:183;
}
'''
def once(text,old,new):
    assert text.count(old)==1,old
    return text.replace(old,new)
def patch(text):
    start=text.index('static int DumpSignatureDb(')
    end=text.index('// Test-only entry: exercise the actual legacy JFIF decoder',start)
    part=text[start:end]
    part=once(part,'    CDbSigs db;','    auto phaseStart=SigTick();\n    CDbSigs db;\n    sigPhase[0]+=SigTick()-phaseStart;\n    phaseStart=SigTick();')
    part=once(part,'    for(unsigned i=0;i<count && ok;++i) {','    sigPhase[1]+=SigTick()-phaseStart;\n    for(unsigned i=0;i<count && ok;++i) {\n        phaseStart=SigTick();')
    part=once(part,'        const unsigned editor=','        sigPhase[2]+=SigTick()-phaseStart;\n        phaseStart=SigTick();\n        const unsigned editor=')
    part=once(part,'        // Check exact signature lookup','        sigPhase[3]+=SigTick()-phaseStart;\n        phaseStart=SigTick();\n        // Check exact signature lookup')
    part=once(part,'        const unsigned found=','        sigPhase[4]+=SigTick()-phaseStart;\n        phaseStart=SigTick();\n        const unsigned found=')
    part=once(part,'    }\n    if(fclose(file)!=0) ok=false;','        sigPhase[3]+=SigTick()-phaseStart;\n    }\n    phaseStart=SigTick();\n    if(fclose(file)!=0) ok=false;\n    sigPhase[5]+=SigTick()-phaseStart;')
    text=text[:start]+CPP+part+WRAPPER+'\n'+text[end:]
    return once(text,'DumpSignatureDb(argv[2]) : argc==4','ProfileSignatureDb(argv[2]) : argc==4')
def preflight():
    iso.preflight()
    src=Path(__file__).with_name('WindowsNativeBatchEntry.inl').read_text(encoding='utf-8-sig')
    s=patch(src)
    assert all('sigPhase[%d]'%i in s for i in range(6))
    assert s.count('SearchSignatureExactInternal')==src.count('SearchSignatureExactInternal')
    print('Signature phase patch preflight PASS',flush=True)
def replay(report,pair):
    assert report['pair']==pair and report['sha256']==iso.SIG
    assert report['invocations']==4*(BLOCKS+1) and len(report['blocks'])==BLOCKS and len(report['warmup'])==4
    for i,block in enumerate([report['warmup']]+report['blocks'],-1):
        assert [r['version'] for r in block]==list(plan(i))
        for row in block:
            v=row['metrics']
            assert set(v)==set(METRICS) and all(math.isfinite(x) and x>0 for x in v.values())
            assert math.isclose(v['dump'],sum(v[k] for k in PHASES)+v['dump_residual'],abs_tol=1e-8)
            assert math.isclose(v['wall'],v['dump']+v['outside_dump'],abs_tol=1e-8)
            assert row['sha256']==iso.SIG
    stats={}
    for metric in METRICS:
        blocks=[[aggregate(row['version'],pos,[{'version':row['version'],'subrun':0,'seconds':row['metrics'][metric]}],1) for pos,row in enumerate(block)] for block in report['blocks']]
        stats[metric]=analyze(blocks)
    return stats
def measure(exes,pair,folder):
    folder.mkdir(parents=True)
    tools=dict(zip(VERSIONS,(exes[pair[0]],exes[pair[1]])))
    report={'pair':pair,'sha256':iso.SIG,'harnesses':{k:sha(v.read_bytes()) for k,v in tools.items()},'blocks':[],'warmup':[],'invocations':0}
    for block in range(-1,BLOCKS):
        rows=[]
        for version in plan(block):
            dest=folder/'dump.bin'; phase=folder/'dump.bin.phase'
            assert not dest.exists() and not phase.exists()
            start=time.perf_counter()
            cp=subprocess.run([str(tools[version]),'--signature-db',str(dest)],capture_output=True,timeout=300)
            wall=time.perf_counter()-start
            assert cp.returncode==0,(cp.returncode,cp.stderr)
            data=dest.read_bytes();assert int.from_bytes(data[:4],'little')==3347 and sha(data)==iso.SIG
            values=list(map(float,phase.read_text(encoding='ascii').split()))
            assert len(values)==7
            metrics=dict(zip(('dump',*PHASES),values))
            metrics.update(wall=wall,dump_residual=metrics['dump']-sum(metrics[k] for k in PHASES),outside_dump=wall-metrics['dump'])
            rows.append({'version':version,'sha256':iso.SIG,'metrics':metrics})
            dest.unlink();phase.unlink();report['invocations']+=1
        if block<0:report['warmup']=rows
        else:report['blocks'].append(rows)
        save(folder/'timing.json',report)
    report['analysis']=replay(report,pair)
    save(folder/'timing.json',report)
    compact={k:{f:v[f] for f in ('status','median_seconds','candidate_over_reference','median_block_ratio','same_binary_median_spread')} for k,v in report['analysis'].items()}
    print('Signature phase '+pair+' '+json.dumps(compact),flush=True)
    return report
def native(base,out):
    root=base.resolve();out=out.resolve();cur=Path(__file__).resolve().parents[1]
    out.mkdir(parents=True,exist_ok=True)
    assert trial.git(cur,'diff','--name-only',PIN,'HEAD','--',*__import__('P11DependencyBaseline').PRODUCTION_PATHS)==b''
    trial.gate(root,cur)
    old=(root/trial.FILE).read_bytes();new=(cur/trial.FILE).read_bytes()
    original=trial.generate
    def generate(base,work,arch):
        project=original(base,work,arch)
        app=work/'NativeBatchApp.cpp'
        app.write_text(patch(app.read_text(encoding='utf-8-sig')),encoding='utf-8-sig')
        return project
    exes={};builds={}
    try:
        trial.generate=generate
        for label,data,tool,mode in (('A',old,'v143','reference'),('B',trial.v145(old),'v145','reference'),('C',trial.v145(new),'v145','candidate')):
            (root/trial.FILE).write_bytes(data)
            folder=out/('phase-'+label);folder.mkdir()
            identity=trial.toolset(root,'Release',folder,tool)
            exe,evidence=trial.harness_build(root,'x64','Release',mode,folder,out/'harness-release')
            exes[label]=exe;builds[label]={'toolset':identity,'compiler':evidence,'sha256':sha(exe.read_bytes())}
            save(out/'phase-builds.json',builds)
    finally:
        trial.generate=original
        (root/trial.FILE).write_bytes(old)
        trial.gate(root,cur)
    assert trial.command_compare(builds['B']['compiler'],builds['C']['compiler'])['status']=='PASS'
    results={p:measure(exes,p,out/'phase'/p) for p in ('AB','BC','AC')}
    assert sum(v['invocations'] for v in results.values())==108
    save(out/'phase-summary.json',{'status':'DIAGNOSTIC_COMPLETE','qualification':'BLOCKED_EXTERNAL_SLOWDOWN','invocations':108})
def cross(root,out):
    from P14SignatureTimingCross import main as retained
    previous=out.parent/'retained-review.json'
    # A diagnostic must preserve, not waive, the exact prior failure.
    try:retained(root,previous)
    except AssertionError:pass
    def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
    old=load(previous)
    assert old['status']=='FAIL' and set(old['errors'])=={'fresh_signature'}
    assert len(old['pairs'])==3 and sum(v['invocations'] for v in old['pairs'].values())==7992
    expected={'external-AB':'REVIEW_SLOWDOWN','external-BC':'PASS','external-AC':'REVIEW_SLOWDOWN','lookup-AB':'PASS','lookup-BC':'PASS','lookup-AC':'PASS'}
    assert {k:v['status'] for k,v in old['fresh_signature'].items()}==expected
    assert sum(v['invocations'] for v in old['fresh_signature'].values())==972
    folder=root/'phase'
    builds=load(folder/'phase-builds.json')
    summary=load(folder/'phase-summary.json')
    assert summary=={'status':'DIAGNOSTIC_COMPLETE','qualification':'BLOCKED_EXTERNAL_SLOWDOWN','invocations':108}
    result={}
    for pair in ('AB','BC','AC'):
        report=load(folder/'phase'/pair/'timing.json')
        assert list(report['harnesses'].values())==[builds[label]['sha256'] for label in pair]
        stats=replay(report,pair);assert stats==report['analysis']
        result[pair]={k:{'status':v['status'],'ratio':v['candidate_over_reference'],'medians':v['median_seconds'],'block_ratio':v['median_block_ratio'],'spread':v['same_binary_median_spread']} for k,v in stats.items()}
    save(out,{'status':'DIAGNOSTIC_COMPLETE','qualification':'BLOCKED_EXTERNAL_SLOWDOWN','retained_batch':7992,'retained_signature':972,'fresh':108,'pairs':result})
    print('Signature phase replay '+json.dumps(result),flush=True)
if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser()
        for k in ('base','out'):p.add_argument('--'+k,type=Path,required=True)
        a=p.parse_args();native(a.base,a.out)
