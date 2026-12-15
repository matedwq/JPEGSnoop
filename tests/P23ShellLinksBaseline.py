"""P2.3a: freeze exact adopted MD5 source and inventory Shell/Links.
Native black-box folder selection/cancellation; no production changes,
no real URL activation, no change to the user profile or external folders.
"""
import argparse,json,os,re,subprocess,sys
from pathlib import Path
from P11DependencyBaseline import PRODUCTION_PATHS
from P13NetworkPEDiagnosis import save,sha
import P14PgoPipeline as pgo
ROOT=Path(__file__).resolve().parents[1]
PIN='29a03abe90486e469ae3e74066e70ab3e83e770a'
RUN=49553552414
FINAL=json.loads(r'''{"status":"PASS","decision":"NATIVE_MD5_ADOPTED","source":{"db001_qualification_run":49519598829,"db001_qualification_report":{"bytes":6628,"sha256":"d6d120cddfeb1df6d89fa6797d4e9c88c0f329502e8cc4628200f570988db00d"},"previous_projects":{"JPEGsnoop.vcxproj":"b1b7e72e1eb24cdf3148b843a465b67b76087459c6a353b1b49406a27cac8356","JPEGsnoop.vcxproj.filters":"e05e416eae1a6e99b64975b1dbf21a3d3efed74fd917969060e12cb38f127e04"},"pin":"556baa738072c28355d307e0f315f4d6168a67d9","baseline":"d6e3dca75ba847cddd4dc404a3ebddb8e32a0022","blobs":{"source/NativeRegistry.h":"aacbebefb932aad38142f9b900eefc12d7305b8b4ccf45419082675bd2808456","source/SnoopConfig.cpp":"dd2140cd6208f5890e48f18c20b93c1c4deb17e040b5adff53d8d908ef56b56a","source/JfifDecode.cpp":"ad5e37396ab694b704578c9b44cf428e77c6662c8dd11dd3e10823226157b534","source/NativeMd5.h":"dc5f8dd030130a69da54179fc9287f7957b521053c21daae1fd72016e0b9e50f","source/DbSigs.cpp":"937c5bf689eb0676f81cba5279ff9f18b7be0189ea97dfac3ba2d402a81eb9b4"},"project":"2d3925a49d44dc14c760d7de0df9028cd6d85b2c93b72b9e4863ee42eb335410","settings_run":49460163165,"settings_verdict":{"bytes":4211,"sha256":"d5d6a70cd7e40f32b069320a1a281125248a010d5f0381a6956c5cafbf1f062a"},"projects":{"JPEGsnoop.vcxproj":"2d3925a49d44dc14c760d7de0df9028cd6d85b2c93b72b9e4863ee42eb335410","JPEGsnoop.vcxproj.filters":"57315988f3296b520212416655431ef67a1051c15c1624f1a4462501aa9f4eed"},"exclusion_run":49479455812,"exclusion_verdict":{"bytes":3108,"sha256":"5452352fb27cdd5709129c2569ed5e8bac3ade3d62dc0fae15616105178122e7"},"md5_run":49510227866,"md5_verdict":{"bytes":3591,"sha256":"ff2bd39b942f93c1414c851b5e68c65da6118f5d346c43da1489c1d264a2b585"},"db_fix_run":49514467402,"db_fix_verdict":{"bytes":3962,"sha256":"aed1ca3be352c992d2db915b4906dd8faae626a485805137694c4d178eb54fd4"},"new_project":"2d3925a49d44dc14c760d7de0df9028cd6d85b2c93b72b9e4863ee42eb335410","ltcg_run":49521366573,"ltcg_commit":"3e44bcd8e5a9c22cc2a4154adc8e27af2c538c7a","ltcg_verdict":{"bytes":6981,"sha256":"ffbf1e553dad79cefff94aabfe54818245c2a88d3a1f2cbd13e05212556249c4"},"md5_pgo_run":49523442812,"md5_pgo_verdict":{"bytes":7961,"sha256":"d498460c17d3762dad770c092de0d268ca9ea547a84b9399073d7400f698bf09"},"registry_adoption_run":49506640079,"registry_adoption_verdict":{"bytes":15545,"sha256":"b981015a92b1b601d232a328923b95f171a8b0fc54b43837336e362c06e51382"},"adoption_run":49545622657,"adoption_verdict":{"bytes":16817,"sha256":"0a98edb9d2968de9cf664da87a5cb45e5c2d7a37b59a74f7110425f644e65cb4"}},"architectures":{"x64":{"status":"PASS","images":{"product":{"bytes":4528640,"sha256":"c42132faf4254a6677b0463b01514bc5d8268a05d6735ab44c0234502df80f25"},"harness":{"bytes":4704768,"sha256":"8ac0db552ec0dd71f57f694b39f6b4f0432b61a3011d72608f0341d0beb82785"}},"size":{"reference":4529664,"candidate":4528640},"resources":129,"legacy_md5_obj_absent":true,"legacy_registry_obj_absent":true,"md5_cases":366,"md5_log":{"bytes":29957,"sha256":"c057190e91296c91af5e2b61c9d6b83b8fe8f6c772d122c26ec6be4c2e192d18"},"registry_logs":{"service":{"bytes":31428,"sha256":"4dd164b59ed2a357032f67e403b91c30e7fdeec0956b558af50609032bf8cb6f"},"integration":{"bytes":32173,"sha256":"e07382997e81a116bde41b115456317eb1d6530bfaf4b6523eeb1465765f0933"}},"db001_status":"PASS","db_persistence":{"expected_user_count":1,"input_db_sha256":"7f88b8889b6118957921fb0585c3df1cb2a32cb79db8c00435a459aae8e67e84","input_db_bytes":252,"analysis_sha256":"1c815a9ef6271796bb5ca6adf091d8273492f0b50f51e74964358c2959ed0959","matching_rows":["    *SW :[P123F Local Test         ]                                       [Q90-local       ]                  "],"manage_rows":["Make: [P123F Local Test]\tModel: []\tQual: [Q90-local]"],"exit_code":0,"final_db_sha256":"7f88b8889b6118957921fb0585c3df1cb2a32cb79db8c00435a459aae8e67e84","status":"PASS"},"historical":7,"repair":33,"ycc":48,"signature_variants":33470,"gui_stress_inputs":128,"gui_stress_exports":256,"timing_gates":15,"native_report":{"bytes":214124,"sha256":"59455c92b6d538c8a0de3633bc9d62195ca553b7c5c9a77c1ed6218c1884532b"}},"ARM64":{"status":"PASS","images":{"product":{"bytes":5159424,"sha256":"ec338fe3eb4b6df133cb4fec18ae211daf63abaddc155861049d2bbc6bc0a44c"},"harness":{"bytes":5315584,"sha256":"da275230357c5675813173617e0c88e5f23efaf7cc54afaa99a6bd0be5951834"}},"size":{"reference":5160960,"candidate":5159424},"resources":129,"legacy_md5_obj_absent":true,"legacy_registry_obj_absent":true,"md5_cases":366,"md5_log":{"bytes":29957,"sha256":"c057190e91296c91af5e2b61c9d6b83b8fe8f6c772d122c26ec6be4c2e192d18"},"registry_logs":{"service":{"bytes":31428,"sha256":"4dd164b59ed2a357032f67e403b91c30e7fdeec0956b558af50609032bf8cb6f"},"integration":{"bytes":32173,"sha256":"e07382997e81a116bde41b115456317eb1d6530bfaf4b6523eeb1465765f0933"}},"db001_status":"PASS","db_persistence":{"expected_user_count":1,"input_db_sha256":"7f88b8889b6118957921fb0585c3df1cb2a32cb79db8c00435a459aae8e67e84","input_db_bytes":252,"analysis_sha256":"1c815a9ef6271796bb5ca6adf091d8273492f0b50f51e74964358c2959ed0959","matching_rows":["    *SW :[P123F Local Test         ]                                       [Q90-local       ]                  "],"manage_rows":["Make: [P123F Local Test]\tModel: []\tQual: [Q90-local]"],"exit_code":0,"final_db_sha256":"7f88b8889b6118957921fb0585c3df1cb2a32cb79db8c00435a459aae8e67e84","status":"PASS"},"historical":7,"repair":33,"ycc":48,"signature_variants":33470,"gui_stress_inputs":128,"gui_stress_exports":256,"timing_gates":15,"native_report":{"bytes":214180,"sha256":"7e8bd3eb160c51305c4438a4b88b5e1df6c6d3ce14188b6155ae8b6147bec139"}}},"errors":[],"qualified_run":49523442812,"adoption_run":49545622657,"timing_replay":{"bytes":16817,"sha256":"0a98edb9d2968de9cf664da87a5cb45e5c2d7a37b59a74f7110425f644e65cb4"},"timing_invocations":8480,"timing_gates":30}''')
FINAL_BYTES=json.dumps(FINAL,indent=2,ensure_ascii=True).encode('utf-8')
NAMES=('x64','ARM64')
def git(*args):return subprocess.check_output(['git','-C',str(ROOT),*args])
def fileinfo(p):return pgo.fileinfo(p)
# Preserve strings (including resource labels) while excluding comments.
LEX=re.compile(rb'//[^\r\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
def uncomment(raw):
    return LEX.sub(lambda m:re.sub(rb'[^\r\n]',b' ',m.group()) if m.group().startswith((b'//',b'/*')) else m.group(),raw)
TOKENS=re.compile(rb'\b(?:CFolderDialog|CHyperlinkStatic|CComQIPtr|CComPtr|CFileDialog|CShellManager|IShellFolder|IFolderFilter(?:Site)?|IFileDialog|IFileOpenDialog|IShellLink[AW]?|SHBrowseForFolder[AW]?|SHGetPathFromIDList(?:Ex|[AW])?|SHGetDesktopFolder|SHGetMalloc|SHGetSpecialFolderPath[AW]?|SHGetFolderPath[AW]?|SHGetKnownFolderPath|ShellExecute(?:Ex)?[AW]?|SHFileOperation[AW]?|StrRetToBuf[AW]?|PathAppend[AW]?|PathCombine[AW]?|PathRemoveFileSpec[AW]?|PathFindFileName[AW]?|CoCreateInstance|CoTaskMemFree|AfxOleInit|ConvertPathToLpItemIdList|BrowseForFolder|FreePIDL|SetStartPath|SetHyperlink|SetCaption|BFFM_[A-Z_]+|BIF_[A-Z_]+|WC_LINK|NM_CLICK|NM_RETURN)\b')
def inventory():
    a=git('ls-tree','-r','-z',PIN,'--',*PRODUCTION_PATHS)
    b=git('ls-tree','-r','-z','HEAD','--',*PRODUCTION_PATHS)
    assert a==b and len([x for x in b.split(b'\0') if x])==139
    assert not git('status','--porcelain','--untracked-files=no','--',*PRODUCTION_PATHS)
    rows={};includes={};blobs={}
    for entry in b.split(b'\0'):
        if not entry:continue
        meta,name=entry.split(b'\t',1);path=name.decode('utf-8')
        blobs[path]=meta.decode('ascii')
        if not path.startswith('source/') or not path.lower().endswith(('.h','.cpp','.rc')):continue
        raw=git('show','HEAD:'+path)
        code=uncomment(raw)
        hits=[]
        for i,line in enumerate(code.splitlines(),1):
            for m in TOKENS.finditer(line):
                hits.append({'line':i,'token':m.group().decode('ascii')})
            inc=re.search(rb'^\s*#\s*include\s*["<]([^">]*(?:FolderDlg|HyperlinkStatic|shlobj|shlwapi|shellapi|atlbase|atlcom)[^">]*)[">]',line,re.I)
            if inc:includes.setdefault(path,[]).append({'line':i,'header':inc.group(1).decode('ascii')})
        if hits:rows[path]=hits
    def count(path,token):return sum(x['token']==token for x in rows.get(path,[]))
    assert count('source/BatchDlg.cpp','BrowseForFolder')==3
    assert count('source/BatchDlg.cpp','SetStartPath')==3
    assert count('source/SettingsDlg.cpp','SHBrowseForFolder')==1
    assert count('source/SettingsDlg.cpp','SHGetPathFromIDList')==1
    assert count('source/HyperlinkStatic.cpp','ShellExecute')==1
    assert count('source/SnoopConfig.cpp','SHGetSpecialFolderPath')==1
    legacy={k:sorted(p for p in rows if count(p,k)) for k in ('CFolderDialog','CHyperlinkStatic','ConvertPathToLpItemIdList','CFileDialog','ShellExecute','SHBrowseForFolder','SHGetSpecialFolderPath')}
    project=git('show','HEAD:JPEGsnoop.vcxproj')
    assert all(('source\\'+s+'.cpp').encode() in project for s in ('FolderDlg','HyperlinkStatic'))
    return {'status':'PASS','pin':PIN,'production_tree_sha256':sha(b),'production_blobs':blobs,'hits':rows,'includes':includes,'consumers':legacy,
            'scope':'Lexical inventory, not a reachability or dead-code verdict; CFileDialog and other shell APIs separately listed.'}
def gate(root):
    f=root/'md5-verdict/comparison.json'
    assert f.read_bytes()==FINAL_BYTES
    v=pgo.load(f)
    assert v['status']=='PASS' and v['decision']=='NATIVE_MD5_ADOPTED' and not v['errors']
    assert v['timing_invocations']==8480 and v['timing_gates']==30
    return {'pin':PIN,'md5_run':RUN,'md5_verdict':fileinfo(f),'inventory':inventory()}
def admit(root,arch):
    folder=root/('md5-'+arch);row=FINAL['architectures'][arch]
    n=pgo.load(folder/'final.json')
    assert fileinfo(folder/'final.json')==row['native_report'] and n['status']=='PASS' and n['architecture']==arch
    assert n['source']==FINAL['source'] and n['db']['db001_status']=='PASS'
    images={}
    for kind in ('product','harness'):
        paths=list((folder/'adopted'/kind).glob('*.exe'));assert len(paths)==1
        exe=paths[0]
        assert fileinfo(exe)==row['images'][kind]==n['images'][kind]['file']
        assert pgo.machine(exe)==pgo.MACHINE[arch]
        images[kind]=exe
    return images
def gui_probe(exe,out):
    import ctypes as C
    import winreg
    import P122RuntimeBaseline as g
    out.mkdir(parents=True)
    work=out/'isolated';work.mkdir();db=work/'db';db.mkdir()
    g.seed_database(ROOT,db)
    targets={k:work/v for k,v in [('src','input_Тест_数据'),('dst','logs spaces'),('extract','recovered_é')]}
    for p in targets.values():p.mkdir()
    fields={'src':1128,'dst':1129,'extract':1130}
    buttons={'src':1126,'dst':1127,'extract':1131}
    prompts={'src':'Select input image folder','dst':'Select output log folder','extract':'Select extracted image destination'}
    report={'status':'RUNNING','cases':{}}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,g.REG):pass
    except FileNotFoundError:pass
    else:raise AssertionError('existing profile: refuse to touch')
    proc=None;created=False
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,g.REG):created=True
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,g.REG+r'\General') as key:
            for n,v in [('EulaAccepted',1),('UpdateAuto',0),('DbSubmitNet',0)]:winreg.SetValueEx(key,n,0,winreg.REG_DWORD,v)
            winreg.SetValueEx(key,'UserDbPath',0,winreg.REG_SZ,str(db)+'\\')
        proc=subprocess.Popen([str(exe.resolve())],cwd=work)
        def top():
            assert proc.poll() is None,proc.returncode
            return [w for w in g.owned(proc.pid) if g.visible(w)]
        def dialog(caption):
            return next((w for w in top() if g.txt(g.klass,w)=='#32770' and g.txt(g.title,w)==caption),None)
        def ctl(w,cid,kind):
            matches=[c for c in g.collect(g.enumchild,w) if g.visible(c) and g.controlid(c)==cid and g.txt(g.klass,c).lower()==kind.lower()]
            assert len(matches)==1,(cid,kind,matches)
            return matches[0]
        def click(w,cid):
            b=ctl(w,cid,'Button');assert g.enabled(b)
            assert g.post(b,0x00F5,0,0)
        def settext(w,cid,value):
            e=ctl(w,cid,'Edit');buf=C.create_unicode_buffer(str(value))
            assert g.message(e,0x000C,0,C.addressof(buf))
            assert g.child_text(e)==str(value)
        def gettext(w,cid):return g.child_text(ctl(w,cid,'Edit'))
        def snapshot(w):return {k:gettext(w,cid) for k,cid in fields.items()}
        def modal(label,caption):
            assert g.post(h,0x111,g.lookup(g.menurows(g.menu(h)),label),0)
            return g.wait(lambda:dialog(caption),caption,45)
        def chooser(owner,button,prompt):
            before=set(top());click(owner,button)
            def locate():
                for w in top():
                    if w in before or g.txt(g.klass,w)!='#32770':continue
                    children=g.children(w)
                    if any(c['class'].lower()=='systreeview32' for c in children) and any(prompt in c['text'] for c in children):
                        return w
                return None
            w=g.wait(locate,prompt,45);g.message(w,0)
            return w
        def dismiss(w,button):
            click(w,button)
            g.wait(lambda:w not in top(),'folder/dialog closed',45)
        h=g.wait(lambda:next((w for w in top() if g.menu(w) and [r['text'] for r in g.menurows(g.menu(w))]==g.ROOTS),None),'main frame',60)
        batch=modal('Batch Process...','Batch Processing')
        for key,path in targets.items():settext(batch,fields[key],path)
        original=snapshot(batch)
        # Cancel all three with unchanged edits. Then accept preselected existing
        # folders (no arbitrary navigation or network), including Unicode.
        for key in ('src','dst','extract'):
            w=chooser(batch,buttons[key],prompts[key]);dismiss(w,2)
            assert snapshot(batch)==original,(key,snapshot(batch),original)
            report['cases']['batch-'+key+'-cancel']='PASS'
        for key in ('dst','extract','src'):
            w=chooser(batch,buttons[key],prompts[key])
            g.wait(lambda:g.enabled(ctl(w,1,'Button')),'folder OK enabled',30)
            dismiss(w,1)
            expected=dict(original)
            if key=='src':expected['dst']=expected['src']
            actual=snapshot(batch)
            assert actual==expected,(key,actual,expected)
            report['cases']['batch-'+key+'-accept-initial']='PASS'
        dismiss(batch,2)
        g.wait(lambda:g.enabled(h),'batch closed',30)
        settings=modal('Configuration...','JPEGsnoop Configuration')
        before=gettext(settings,1000)
        w=chooser(settings,1001,'Please select folder for User Database')
        dismiss(w,2)
        assert gettext(settings,1000)==before
        report['cases']['settings-db-cancel']='PASS'
        dismiss(settings,2)
        g.wait(lambda:g.enabled(h),'settings closed',30)
        assert g.post(h,0x10,0,0);proc.wait(timeout=30);assert proc.returncode==0
        report['status']='PASS'
        report['scope']='3 Batch accept initial path, 3 Batch cancel, 1 Settings cancel; no external link activation.'
        return report
    finally:
        if proc is not None and proc.poll() is None:proc.kill();proc.wait(timeout=10)
        if created:g.erase(g.REG)
        save(out/'gui.json',report)
def native(root,out,arch):
    assert os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
    assert os.environ.get('RUNNER_ARCH','').upper()==arch.upper()
    source=gate(root);images=admit(root,arch);out.mkdir(parents=True)
    n={'status':'RUNNING','architecture':arch,'source':source,'images':{k:fileinfo(v) for k,v in images.items()}}
    save(out/'native.json',n)
    n['gui']=gui_probe(images['product'],out/'gui')
    assert n['gui']['status']=='PASS' and len(n['gui']['cases'])==7 and all(v=='PASS' for v in n['gui']['cases'].values())
    assert n['images']=={k:fileinfo(v) for k,v in admit(root,arch).items()}
    n['status']='PASS';save(out/'native.json',n)
    print('P2.3a native shell baseline '+json.dumps({'architecture':arch,'gui':n['gui'],'images':n['images']}),flush=True)
def cross(root,out):
    source=gate(root);rows={}
    for arch in NAMES:
        images=admit(root,arch);f=root/arch;n=pgo.load(f/'native.json')
        assert n['status']=='PASS' and n['architecture']==arch and n['source']==source
        assert n['images']=={k:fileinfo(v) for k,v in images.items()}
        assert n['gui']==pgo.load(f/'gui/gui.json') and n['gui']['status']=='PASS'
        assert set(n['gui']['cases'])=={f'batch-{k}-{a}' for k in ('src','dst','extract') for a in ('cancel','accept-initial')}|{'settings-db-cancel'}
        assert all(v=='PASS' for v in n['gui']['cases'].values())
        rows[arch]={'images':n['images'],'gui':n['gui'],'native_report':fileinfo(f/'native.json')}
    assert rows['x64']['gui']==rows['ARM64']['gui']
    result={'status':'PASS','decision':'NATIVE_SHELL_LINKS_BASELINE_READY','source':source,'architectures':rows,'errors':[]}
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('P2.3a Shell Links cross '+json.dumps({'status':result['status'],'decision':result['decision'],'consumers':source['inventory']['consumers'],'architectures':rows}),flush=True)
if __name__=='__main__':
    if sys.argv[1:]==['--source-oracle']:
        result=inventory()
        print('P2.3a source inventory '+json.dumps({'status':result['status'],'production_tree_sha256':result['production_tree_sha256'],'consumers':result['consumers'],'files_with_hits':len(result['hits'])}),flush=True)
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]).resolve(),Path(sys.argv[3]).resolve())
    else:
        a=argparse.ArgumentParser()
        for k in ('inputs','out'):a.add_argument('--'+k,type=Path,required=True)
        a.add_argument('--arch',choices=NAMES,required=True)
        v=a.parse_args();native(v.inputs.resolve(),v.out.resolve(),v.arch)
