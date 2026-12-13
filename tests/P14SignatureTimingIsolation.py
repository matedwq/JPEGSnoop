"""P1.4b4a: original executable benchmark plus isolated real DB lookup timing."""
import argparse,json,math,statistics,subprocess,sys,time
from pathlib import Path
import P14StableCpp23Trial as trial
from P13NetworkPEDiagnosis import save,sha
from P12HistoricalTimingControl import VERSIONS,BLOCKS,plan,analyze,preflight as oracle_preflight
from P13UrlCleanupArmTiming import aggregate
PIN='09c6458c4fceef834e0283d3d1bc05b252826807'
SIG='ff186d28ce58a866f087265e20f1ad7bf3adffbedccb698dd0f8d4e41d3bab7b'
SWEEPS=16
COUNT={'external':8,'lookup':1}
CPP=r'''
// Test-only diagnostic: the actual production lookup, excluding process startup,
// DB initialization, GetDBEntry and file serialization from the timed interval.
#include <vector>
static int TimeSignatureLookup(const wchar_t* path)
{
    CDbSigs db;
    const unsigned count=db.GetNumSigsInternal();
    if(count!=3347)return 170;
    std::vector<CompSig> rows(count);
    for(unsigned i=0;i<count;++i)
        if(!db.GetDBEntry(i,&rows[i]))return 171;
    constexpr unsigned sweeps=16;
    LARGE_INTEGER frequency{},begin{},end{};
    if(!QueryPerformanceFrequency(&frequency))return 172;
    unsigned long long found=0;
    if(!QueryPerformanceCounter(&begin))return 173;
    for(unsigned repeat=0;repeat<sweeps;++repeat)
        for(const auto& row:rows) {
            if(!db.SearchSignatureExactInternal(row.strXMake,row.strXModel,row.strCSig))return 174;
            if(!db.SearchSignatureExactInternal(row.strXMake,row.strXModel,row.strCSigRot))return 175;
            found+=2;
        }
    if(!QueryPerformanceCounter(&end))return 176;
    FILE* file=nullptr;
    if(_wfopen_s(&file,path,L"wb") || !file)return 177;
    const bool ok=fprintf(file,"%.12f %llu\n",double(end.QuadPart-begin.QuadPart)/double(frequency.QuadPart),found)>0;
    return fclose(file)==0 && ok?0:178;
}
'''
def patch(app):
    text=app.read_text(encoding='utf-8-sig')
    anchor='int RunNativeBatchHarness(int argc, wchar_t** argv);'
    dispatch='DumpSignatureDb(argv[2]) : argc==4'
    assert text.count(anchor)==text.count(dispatch)==1
    app.write_text(text.replace(anchor,CPP+'\n'+anchor).replace(dispatch,'DumpSignatureDb(argv[2]) : argc==3 && wcscmp(argv[1],L"--signature-time")==0 ?\n        TimeSignatureLookup(argv[2]) : argc==4'),encoding='utf-8-sig')
def preflight():
    oracle_preflight()
    assert BLOCKS==8 and COUNT=={'external':8,'lookup':1}
    print('Signature balanced control preflight PASS',flush=True)
def replay_report(report,kind,pair):
    assert report['kind']==kind and report['pair']==pair
    count=COUNT[kind]
    assert report['sha256']==SIG and report['rows']==3347 and report['lookups_per_launch']==6694*(SWEEPS if kind=='lookup' else 1)
    assert report['invocations']==4*(BLOCKS+1)*count
    assert len(report['blocks'])==BLOCKS and len(report['warmup'])==4
    for block,rows in enumerate([report['warmup']]+report['blocks'],-1):
        assert [r['version'] for r in rows]==list(plan(block))
        for pos,row in enumerate(rows):
            assert row==aggregate(row['version'],pos,row['subruns'],count)
            for ob in row['subruns']:
                assert ob['lookups']==report['lookups_per_launch']
                assert ob['wall_seconds']>0 and math.isfinite(ob['wall_seconds'])
                if kind=='external':assert ob['seconds']==ob['wall_seconds'] and ob['sha256']==SIG
                else:assert ob['seconds']<=ob['wall_seconds'] and ob['checksum']==ob['lookups']
    analysis=analyze(report['blocks'])
    assert all(report[k]==v for k,v in analysis.items())
    return report
def measure(exes,kind,pair,folder):
    folder.mkdir(parents=True)
    tools=dict(zip(VERSIONS,(exes[pair[0]],exes[pair[1]])))
    report={'kind':kind,'pair':pair,'status':'RUNNING','sha256':SIG,'rows':3347,
            'lookups_per_launch':6694*(SWEEPS if kind=='lookup' else 1),
            'harnesses':{k:sha(v.read_bytes()) for k,v in tools.items()},
            'blocks':[],'warmup':[],'invocations':0}
    for block in range(-1,BLOCKS):
        rows=[]
        for pos,version in enumerate(plan(block)):
            obs=[]
            for sub in range(COUNT[kind]):
                dest=folder/'output.bin'
                assert not dest.exists()
                start=time.perf_counter()
                cp=subprocess.run([str(tools[version]),'--signature-db' if kind=='external' else '--signature-time',str(dest)],capture_output=True,timeout=300)
                wall=time.perf_counter()-start
                assert cp.returncode==0,(cp.returncode,cp.stderr)
                data=dest.read_bytes();dest.unlink()
                ob={'version':version,'subrun':sub,'wall_seconds':wall,'lookups':report['lookups_per_launch']}
                if kind=='external':
                    assert int.from_bytes(data[:4],'little')==3347 and sha(data)==SIG
                    ob.update(seconds=wall,sha256=SIG)
                else:
                    seconds,checksum=data.decode('ascii').split()
                    assert int(checksum)==report['lookups_per_launch']
                    ob.update(seconds=float(seconds),checksum=int(checksum))
                obs.append(ob);report['invocations']+=1
            rows.append(aggregate(version,pos,obs,COUNT[kind]))
        if block<0:report['warmup']=rows
        else:report['blocks'].append(rows)
        save(folder/'timing.json',report)
    report.update(analyze(report['blocks']))
    replay_report(report,kind,pair)
    save(folder/'timing.json',report)
    print('Signature isolated timing '+json.dumps({k:v for k,v in report.items() if k not in ('blocks','warmup')}),flush=True)
    return report
def main():
    p=argparse.ArgumentParser()
    for k in ('base','out'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();root=a.base.resolve();out=a.out.resolve();cur=Path(__file__).resolve().parents[1]
    out.mkdir(parents=True,exist_ok=True)
    assert trial.git(cur,'diff','--name-only',PIN,'HEAD','--',*__import__('P11DependencyBaseline').PRODUCTION_PATHS)==b''
    trial.gate(root,cur)
    old=(root/trial.FILE).read_bytes();new=(cur/trial.FILE).read_bytes()
    exes={};builds={}
    original_generate=trial.generate
    def instrumented_generate(base,work,arch):
        project=original_generate(base,work,arch)
        patch(work/'NativeBatchApp.cpp')
        return project
    try:
        for kind in COUNT:
            trial.generate=original_generate if kind=='external' else instrumented_generate
            exes[kind]={};builds[kind]={}
            for label,data,tool,mode in (('A',old,'v143','reference'),('B',trial.v145(old),'v145','reference'),('C',trial.v145(new),'v145','candidate')):
                (root/trial.FILE).write_bytes(data)
                folder=out/(kind+'-'+label);folder.mkdir()
                identity=trial.toolset(root,'Release',folder,tool)
                exe,evidence=trial.harness_build(root,'x64','Release',mode,folder,out/'harness-release')
                # Both generated binaries must still pass the original full DB oracle.
                dest=folder/'signature.bin'
                cp=subprocess.run([str(exe),'--signature-db',str(dest)],capture_output=True,timeout=300)
                assert cp.returncode==0 and sha(dest.read_bytes())==SIG
                dest.unlink()
                exes[kind][label]=exe
                builds[kind][label]={'toolset':identity,'compiler':evidence,'sha256':sha(exe.read_bytes())}
                save(out/'signature-builds.json',builds)
    finally:
        trial.generate=original_generate
        (root/trial.FILE).write_bytes(old)
        trial.gate(root,cur)
    assert trial.command_compare(builds['external']['B']['compiler'],builds['external']['C']['compiler'])['status']=='PASS'
    assert trial.command_compare(builds['lookup']['B']['compiler'],builds['lookup']['C']['compiler'])['status']=='PASS'
    results={}
    for kind in COUNT:
        for pair in ('AB','BC','AC'):
            results[kind+'-'+pair]=measure(exes[kind],kind,pair,out/kind/pair)
    status='PASS' if all(v['status']=='PASS' for v in results.values()) else 'REVIEW'
    save(out/'signature-summary.json',{'status':status,'invocations':sum(v['invocations'] for v in results.values()),'reports':{k:{f:v[f] for f in ('status','candidate_over_reference','median_block_ratio','same_binary_median_spread')} for k,v in results.items()}})
    assert status=='PASS'
if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    else:main()
