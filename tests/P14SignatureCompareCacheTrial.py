"""P1.4b4d: transient local compare cache, exact semantics and original timing."""
import argparse,json,os,platform,re,sys,subprocess
from collections import Counter
from pathlib import Path
import P14SignatureMatchedRequalification as matched
import P14SignatureTimingIsolation as iso
import P14StableCpp23Trial as trial
from P13NetworkPEDiagnosis import save,sha

PIN='9e560a606489d43a39b7abdfde56e01ae70cb289'
SOURCE='source/DbSigs.cpp'
PAIRS=('AC','AD','CD')
TOTAL=972
QUERY_COUNT=3347*10
BODY=r'''bool CDbSigs::SearchSignatureExactInternal(CString strMake, CString strModel, CString strSig)
{
    // Cache only the last immutable string ID's comparison result per field.
    // Keep the original CString equality and normal/rotated semantics.
    unsigned lastMake=0x10000u, lastModel=0x10000u;
    bool makeMatch=false, modelMatch=false;
    for(unsigned i=0;i<m_nSigListNum;++i) {
        const auto& row=m_sSigList[i];
        const unsigned make=row.fields[0];
        if(make!=lastMake) {
            lastMake=make;
            makeMatch=(kSignatureStrings[make]==strMake);
        }
        if(!makeMatch)continue;
        const unsigned model=row.fields[1];
        if(model!=lastModel) {
            lastModel=model;
            modelMatch=(kSignatureStrings[model]==strModel);
        }
        if(modelMatch && ((kSignatureStrings[row.fields[3]]==strSig) ||
                          (kSignatureStrings[row.fields[4]]==strSig)))return true;
    }
    return false;
}'''
def patch(raw):
    pattern=rb'bool CDbSigs::SearchSignatureExactInternal\(CString strMake, CString strModel, CString strSig\)\r?\n\{[\s\S]*?\r?\n\}(?=\r?\n\r?\nbool CDbSigs::SearchCom)'
    body=BODY.encode('ascii')
    if b'\r\n' in raw:body=body.replace(b'\n',b'\r\n')
    result,n=re.subn(pattern,lambda _:body,raw)
    assert n==1 and result!=raw
    return result
CPP=r'''
static int SignatureVariants(const wchar_t* path) {
    CDbSigs db;
    const unsigned count=db.GetNumSigsInternal();
    if(count!=3347)return 190;
    FILE* file=nullptr;
    if(_wfopen_s(&file,path,L"wb") || !file)return 191;
    bool ok=true;
    for(unsigned i=0;i<count && ok;++i) {
        CompSig r{},next{};
        if(!db.GetDBEntry(i,&r)||!db.GetDBEntry((i+1)%count,&next)){ok=false;break;}
        CString lower=r.strXMake;lower.MakeLower();
        CString embedded=r.strXMake;embedded.AppendChar(0);embedded.AppendChar(L'X');
        const unsigned char answers[]={
            static_cast<unsigned char>(db.SearchSignatureExactInternal(r.strXMake,r.strXModel,r.strCSig)),
            static_cast<unsigned char>(db.SearchSignatureExactInternal(r.strXMake,r.strXModel,r.strCSigRot)),
            static_cast<unsigned char>(db.SearchSignatureExactInternal(r.strXMake+L"!",r.strXModel,r.strCSig)),
            static_cast<unsigned char>(db.SearchSignatureExactInternal(r.strXMake,r.strXModel+L"!",r.strCSig)),
            static_cast<unsigned char>(db.SearchSignatureExactInternal(r.strXMake,r.strXModel,r.strCSig+L"!")),
            static_cast<unsigned char>(db.SearchSignatureExactInternal(lower,r.strXModel,r.strCSig)),
            static_cast<unsigned char>(db.SearchSignatureExactInternal(r.strXMake,next.strXModel,next.strCSig)),
            static_cast<unsigned char>(db.SearchSignatureExactInternal(L"",L"",L"")),
            static_cast<unsigned char>(db.SearchSignatureExactInternal(L"\u2603",r.strXModel,r.strCSig)),
            static_cast<unsigned char>(db.SearchSignatureExactInternal(embedded,r.strXModel,r.strCSig))
        };
        ok=answers[0] && answers[1] && fwrite(answers,1,sizeof(answers),file)==sizeof(answers);
    }
    return fclose(file)==0 && ok?0:192;
}
'''
def app_patch(s):
    assert s.count('int RunNativeBatchHarness(int argc, wchar_t** argv);')==1
    s=s.replace('int RunNativeBatchHarness(int argc, wchar_t** argv);',CPP+'\nint RunNativeBatchHarness(int argc, wchar_t** argv);')
    old='DumpSignatureDb(argv[2]) : argc==4'
    assert s.count(old)==1
    return s.replace(old,'DumpSignatureDb(argv[2]) : argc==3 && wcscmp(argv[1],L"--signature-variants")==0 ? SignatureVariants(argv[2]) : argc==4')
def preflight():
    matched.preflight()
    raw=(Path(__file__).resolve().parents[1]/SOURCE).read_bytes()
    assert patch(raw).count(b'lastMake=0x10000u')==1
    app_patch(Path(__file__).with_name('WindowsNativeBatchEntry.inl').read_text(encoding='utf-8-sig'))
    assert TOTAL==3*(288+36)
    print('Signature compare cache preflight PASS',flush=True)
def same_commands(a,b):
    assert a['config']==b['config']=='Release' and a['mode']==b['mode']=='23'
    assert Counter(map(tuple,a['rows']))==Counter(map(tuple,b['rows']))
def native(base,out,lane):
    root=base.resolve();out=out.resolve();cur=Path(__file__).resolve().parents[1]
    out.mkdir(parents=True,exist_ok=True)
    assert trial.git(cur,'diff','--name-only',PIN,'HEAD','--',*__import__('P11DependencyBaseline').PRODUCTION_PATHS)==b''
    trial.gate(root,cur)
    old=(root/trial.FILE).read_bytes();new=(cur/trial.FILE).read_bytes()
    src=root/SOURCE;raw=src.read_bytes();candidate=patch(raw)
    original=trial.generate
    def semantic(base,work,arch):
        project=original(base,work,arch)
        app=work/'NativeBatchApp.cpp'
        app.write_text(app_patch(app.read_text(encoding='utf-8-sig')),encoding='utf-8-sig')
        return project
    exes={};builds={}
    try:
        for kind in ('plain','semantic'):
            trial.generate=original if kind=='plain' else semantic
            exes[kind]={};builds[kind]={}
            for label in ('ACD' if kind=='plain' else 'AD'):
                data,tool,mode=(old,'v143','reference') if label=='A' else (trial.v145(new),'v145','candidate')
                (root/trial.FILE).write_bytes(data);src.write_bytes(candidate if label=='D' else raw)
                folder=out/(kind+'-'+label);folder.mkdir()
                identity=trial.toolset(root,'Release',folder,tool)
                exe,evidence=trial.harness_build(root,'x64','Release',mode,folder,out/'harness-release')
                dest=folder/'signature.bin'
                cp=subprocess.run([str(exe),'--signature-db',str(dest)],capture_output=True,timeout=300)
                assert cp.returncode==0 and sha(dest.read_bytes())==iso.SIG
                dest.unlink()
                exes[kind][label]=exe
                builds[kind][label]={'toolset':identity,'compiler':evidence,'sha256':sha(exe.read_bytes()),'source_sha256':sha(src.read_bytes())}
                save(out/'cache-builds.json',builds)
        same_commands(builds['plain']['C']['compiler'],builds['plain']['D']['compiler'])
        for label,exe in exes['semantic'].items():
            dest=out/('variants-'+label+'.bin')
            cp=subprocess.run([str(exe),'--signature-variants',str(dest)],capture_output=True,timeout=300)
            assert cp.returncode==0 and dest.stat().st_size==QUERY_COUNT
        a=(out/'variants-A.bin').read_bytes();d=(out/'variants-D.bin').read_bytes()
        assert a==d and set(a)=={0,1}
        assert all(a[i]==a[i+1]==1 for i in range(0,len(a),10))
    finally:
        trial.generate=original
        (root/trial.FILE).write_bytes(old);src.write_bytes(raw)
        trial.gate(root,cur)
        assert src.read_bytes()==raw
    host={'lane':lane,'runner':os.environ.get('RUNNER_NAME',''),'image':os.environ.get('ImageVersion',''),
          'processor':platform.processor(),'os':platform.platform(),'cpu_count':os.cpu_count()}
    save(out/'cache-host.json',host)
    reports={}
    for pair in (PAIRS if lane==1 else PAIRS[::-1]):
        for kind in (('grouped','single') if lane==1 else ('single','grouped')):
            v=matched.unmodified(lambda:iso.measure(exes['plain'],'external',pair,out/'cache'/kind/pair),kind)
            reports[kind+'-'+pair]=v['status']
    passed=all(v=='PASS' for k,v in reports.items() if not k.endswith('-AC'))
    save(out/'cache-summary.json',{'status':'PASS' if passed else 'REVIEW','reports':reports,'invocations':TOTAL,'variants_sha256':sha(a),'queries':QUERY_COUNT})
    print('Signature cache trial '+json.dumps({'host':host,'reports':reports,'queries':QUERY_COUNT,'variants_sha256':sha(a)}),flush=True)
    assert passed,'Cache candidate requires review'
def cross(root,out):
    retained=out.parent/'retained-matched.json'
    try:matched.cross(root,retained)
    except AssertionError:pass
    previous=matched.load(retained)
    assert previous['status']=='REVIEW' and previous['fresh']==2160
    assert previous['lanes']['2']['reports']['grouped-AC']['status']=='REVIEW_SLOWDOWN'
    result={};passed=True;zen4=False
    for lane in (1,2):
        folder=root/('opt-'+str(lane));host=matched.load(folder/'cache-host.json')
        assert host['lane']==lane and host['runner']
        zen4=zen4 or 'Family 25 Model 17' in host['processor']
        builds=matched.load(folder/'cache-builds.json');summary=matched.load(folder/'cache-summary.json')
        same_commands(builds['plain']['C']['compiler'],builds['plain']['D']['compiler'])
        for k in builds:
            assert builds[k]['A']['source_sha256']!=builds[k]['D']['source_sha256']
            if 'C' in builds[k]:assert builds[k]['A']['source_sha256']==builds[k]['C']['source_sha256']
        a=(folder/'variants-A.bin').read_bytes();d=(folder/'variants-D.bin').read_bytes()
        assert a==d and len(a)==QUERY_COUNT and set(a)=={0,1}
        assert summary['variants_sha256']==sha(a) and summary['queries']==QUERY_COUNT
        reports={}
        for pair in PAIRS:
            for kind in ('grouped','single'):
                v=matched.load(folder/'cache'/kind/pair/'timing.json')
                s=matched.unmodified(lambda:iso.replay_report(v,'external',pair),kind)
                assert list(v['harnesses'].values())==[builds['plain'][label]['sha256'] for label in pair]
                reports[kind+'-'+pair]={k:s[k] for k in ('status','candidate_over_reference','median_block_ratio','same_binary_median_spread')}
        assert summary['reports']=={k:v['status'] for k,v in reports.items()} and summary['invocations']==TOTAL
        good=all(v['status']=='PASS' for k,v in reports.items() if not k.endswith('-AC'))
        assert summary['status']==('PASS' if good else 'REVIEW')
        passed=passed and good
        result[str(lane)]={'host':host,'reports':reports,'queries':QUERY_COUNT,'variants_sha256':sha(a)}
    assert result['1']['variants_sha256']==result['2']['variants_sha256']
    status='PASS' if passed and zen4 else 'REVIEW'
    report={'status':status,'qualification':'TRIAL_ONLY','zen4_observed':zen4,'fresh':TOTAL*2,'retained_matched':2160,'lanes':result}
    save(out,report);print('Signature cache cross '+json.dumps(report),flush=True)
    assert status=='PASS'
if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser()
        for k in ('base','out'):p.add_argument('--'+k,type=Path,required=True)
        p.add_argument('--lane',type=int,choices=(1,2),required=True)
        a=p.parse_args();native(a.base,a.out,a.lane)
