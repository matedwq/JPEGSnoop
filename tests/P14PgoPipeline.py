"""P1.4c3a: establish actual separate product and Batch-harness PGO profiles."""
import argparse,json,os,re,random,shutil,struct,subprocess,sys,traceback,tempfile,time
import xml.etree.ElementTree as ET
from pathlib import Path
from PIL import Image
import P14LtcgAdoption as adoption
import P14StableCpp23Trial as trial
import P14SignatureCacheArmCompact as compact
import P14Cpp23CacheFullRegression as full
import WindowsNativeBatchRegression as batch
from P14DebugQualification import run,smoke
from P13OfflineTailTrial import db_gate
from P13NetworkPEDiagnosis import save,sha
from P12HistoricalBaseline import input_manifest
PIN='814a25b8ca5d7d393ae42c55aefad37a243047c9'
MACHINE={'x64':0x8664,'ARM64':0xaa64}
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def gate(root):
    assert trial.git(root,'diff','--name-only',PIN,'HEAD','--',*__import__('P11DependencyBaseline').PRODUCTION_PATHS)==b''
    assert len(trial.tree(root))==137
    return adoption.gate(root)
def fileinfo(p):return {'bytes':p.stat().st_size,'sha256':sha(p.read_bytes())}
def machine(p):
    raw=p.read_bytes();off=struct.unpack_from('<I',raw,0x3c)[0]
    assert raw[:2]==b'MZ' and raw[off:off+4]==b'PE\0\0'
    return struct.unpack_from('<H',raw,off+4)[0]
def patch(raw,mode,pgd):
    # Only change modern Release Link additional options; /GL and /LTCG
    # remain exactly as qualified. Use a distinct absolute PGD for each image.
    flag=('/GENPROFILE:EXACT,PGD=' if mode=='instrument' else '/USEPROFILE:PGD=')+'&quot;'+str(pgd)+'&quot;'
    assert not any(x in str(pgd) for x in ('&','<','>',';','"'))
    pat=rb'<ItemDefinitionGroup Condition="[^"]*Release\|(x64|ARM64)\x27">[\s\S]*?</ItemDefinitionGroup>'
    def edit(m):
        s=m.group()
        assert b'<LinkTimeCodeGeneration>UseLinkTimeCodeGeneration</LinkTimeCodeGeneration>' in s
        assert b'<AdditionalOptions>' not in s.split(b'<Link>',1)[1].split(b'</Link>',1)[0]
        return s.replace(b'<Link>',b'<Link>\n      <AdditionalOptions>'+flag.encode('utf-8')+b' %(AdditionalOptions)</AdditionalOptions>',1)
    result,n=re.subn(pat,edit,raw)
    assert n==2
    return result
def tracked_objects(folder):
    rows={p.relative_to(folder).as_posix():fileinfo(p) for p in sorted(folder.rglob('*')) if p.is_file() and p.suffix.lower() in ('.obj','.res','.pch')}
    assert rows and any(k.lower().endswith('.obj') for k in rows)
    return rows
def commands(folder,out,mode):
    logs=list(folder.rglob('link.command.1.tlog'));assert logs
    text='\n'.join(p.read_bytes().decode('utf-16' if p.read_bytes().startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig') for p in logs)
    text=text.replace('\r\n','\n').replace('\r','\n')
    (out/('link-'+mode+'.txt')).write_bytes(text.encode('utf-8'))
    assert re.search(r'(?i)(?<!\S)/LTCG(?!\S)',text)
    assert mode in ('reference','instrument','optimized')
    assert ('/GENPROFILE:' in text.upper())==(mode=='instrument')
    assert ('/USEPROFILE:' in text.upper())==(mode=='optimized')
    return text
def relink_command(reference,instrument):
    # Tlog root header is a dependency inventory, not linker arguments.
    # Preserve every subsequent argument line and its ordering verbatim.
    rows=instrument.splitlines()
    assert rows and rows[0].startswith('^') and len(rows)>1
    assert sum(x.startswith('^') for x in rows)==1
    assert '/USEPROFILE:' not in instrument.upper()
    pat=r'(?i)(?<!\S)/GENPROFILE:EXACT,PGD="([^"\r\n]+)"(?= )'
    matches=list(re.finditer(pat,instrument))
    assert len(matches)==1 and instrument.upper().count('/GENPROFILE:')==1
    m=matches[0]
    assert instrument[:m.start()]+instrument[m.end()+1:]==reference,'Reference/instrument link command differs beyond PGO'
    optimized=instrument[:m.start()]+'/USEPROFILE:PGD="'+m.group(1)+'"'+instrument[m.end():]
    response=optimized.split('\n',1)[1]
    assert '/GENPROFILE:' not in response.upper() and response.upper().count('/USEPROFILE:')==1
    assert re.search(r'(?i)(?<!\S)/LTCG(?!\S)',response)
    return m.group(1),optimized,response
def profile_usage(log):
    m=re.search(r'(?i)(\d+)\s+of\s+(\d+)\s+functions\s+\([\d.]+%\)\s+were optimized using profile data',log)
    assert m,('Missing affirmative profile-use report',log[-5000:])
    used,total=map(int,m.groups())
    assert 0<used<=total
    return {'used':used,'total':total}
def windows_args(command):
    import ctypes
    from ctypes import wintypes
    count=ctypes.c_int()
    parse=ctypes.windll.shell32.CommandLineToArgvW
    parse.argtypes=[wintypes.LPCWSTR,ctypes.POINTER(ctypes.c_int)]
    parse.restype=ctypes.POINTER(ctypes.c_wchar_p)
    p=parse('link.exe '+command.replace('\n',' '),ctypes.byref(count))
    assert p
    try:return [p[i] for i in range(1,count.value)]
    finally:
        free=ctypes.windll.kernel32.LocalFree
        free.argtypes=[ctypes.c_void_p];free.restype=ctypes.c_void_p
        free(ctypes.cast(p,ctypes.c_void_p))
def direct_relink(root,project,exe,obj,out,arch,pgd,objects,merged):
    reference=(out/'link-reference.txt').read_text(encoding='utf-8')
    instrument=(out/'link-instrument.txt').read_text(encoding='utf-8')
    name,optimized,response=relink_command(reference,instrument)
    assert Path(name).samefile(pgd)
    args=windows_args(response)
    output=[a[5:] for a in args if a.upper().startswith('/OUT:')]
    assert len(output)==1 and Path(output[0]).samefile(exe)
    assert [a.upper() for a in args if a.upper().startswith('/MACHINE:')]==['/MACHINE:'+arch.upper()]
    deps=[Path(a) for a in instrument.splitlines()[0][1:].split('|')]
    assert deps and all(p.is_absolute() and p.is_file() for p in deps)
    inputs=[a for a in args if not a.startswith('/') and a.lower().endswith(('.obj','.res'))]
    manifests=[a.split(':',1)[1] for a in args if a.lower().startswith('/manifestinput:')]
    assert len(inputs)==len(deps) and manifests
    # Validate the working directory against every recorded object/resource.
    # Harness project may have absolute or relative paths.
    expected={os.path.normcase(str(p.resolve(strict=True))) for p in deps}
    candidates=[]
    for cwd in dict.fromkeys((project.parent,root)):
        paths=[cwd/Path(a) for a in inputs]
        mp=[cwd/Path(a) for a in manifests]
        if all(p.is_file() for p in paths+mp) and {os.path.normcase(str(p.resolve(strict=True))) for p in paths}==expected:
            candidates.append((cwd,mp))
    assert candidates,('No valid linker working directory',str(project),inputs,manifests)
    if len(candidates)>1:
        assert all(a.samefile(b) for a,b in zip(candidates[0][1],candidates[1][1]))
    cwd=candidates[0][0]
    link=Path(shutil.which('link.exe') or '').resolve(strict=True)
    assert link.is_file() and link.is_relative_to(Path(os.environ['VCToolsInstallDir']).resolve(strict=True)),str(link)
    rsp=out/'optimized.rsp'
    rsp.write_bytes(response.encode('utf-16'))
    (out/'link-optimized.txt').write_bytes(optimized.encode('utf-8'))
    save(out/'relink-invocation.json',{'linker':str(link),'linker_machine':machine(link),'linker_file':fileinfo(link),'cwd':str(cwd),'response':fileinfo(rsp),'profile':merged,'input_count':len(deps),'output':str(exe)})
    assert tracked_objects(obj)==objects and fileinfo(pgd)==merged
    save(out/'objects-before.json',objects)
    exe.unlink()
    try:run([str(link),'@'+str(rsp)],cwd,out/'optimized-link.log')
    finally:
        after=tracked_objects(obj)
        save(out/'objects-after.json',after)
        changed=sorted(k for k in set(objects)|set(after) if objects.get(k)!=after.get(k))
        print('PGO direct relink result '+json.dumps({'image':exe.name,'exe_exists':exe.is_file(),'changed_objects':changed}),flush=True)
    assert exe.is_file() and after==objects
    log=(out/'optimized-link.log').read_text(encoding='utf-8',errors='replace')
    return profile_usage(log)
def init_report_dir(out):
    out.mkdir(parents=True,exist_ok=True)
    out=out.resolve(strict=True)
    entries=list(out.iterdir())
    assert all(p.name=='preflight.log' and p.is_file() and not p.is_symlink() for p in entries),('Refusing stale PGO report directory',str(out),[p.name for p in entries])
    return out
def preflight():
    root=Path(__file__).resolve().parents[1]
    source=gate(root)
    raw=(root/trial.FILE).read_bytes()
    assert sha(raw)==source['new_project']
    ns={'m':'http://schemas.microsoft.com/developer/msbuild/2003'}
    with tempfile.TemporaryDirectory(prefix='pgo preflight ') as tmp:
        folder=Path(tmp);logs=folder/'obj';logs.mkdir();dest=folder/'reports';dest.mkdir()
        fresh=folder/'fresh-report'
        actual=init_report_dir(fresh)
        assert actual.is_dir() and fresh.is_dir() and actual.samefile(fresh),(str(actual),str(fresh))
        # The CI workflow creates this directory before starting native().
        existing=folder/'existing-report';existing.mkdir()
        log=existing/'preflight.log';log.write_bytes(b'preflight evidence')
        actual=init_report_dir(existing)
        assert actual.samefile(existing) and log.read_bytes()==b'preflight evidence',(str(actual),str(existing))
        # Equivalent paths need not have identical spelling (8.3 aliases, junctions).
        alias=existing/'..'/'existing-report'
        assert init_report_dir(alias).samefile(existing)
        stale=existing/'pgo.json';stale.write_bytes(b'{}')
        try:init_report_dir(existing)
        except AssertionError:pass
        else:raise AssertionError('Stale result accepted')
        assert stale.read_bytes()==b'{}'
        observer_preflight(folder/'observer-test')
        pgd=folder/'profile data.pgd'
        ref='^A.OBJ|B.RES\n/LTCG /OUT:product.exe A.OBJ\nB.RES\n'
        inst=ref.replace(' A.OBJ\n',' /GENPROFILE:EXACT,PGD="'+str(pgd)+'" A.OBJ\n')
        n,opt,rsp=relink_command(ref,inst)
        assert n==str(pgd) and opt==inst.replace('/GENPROFILE:EXACT,PGD=','/USEPROFILE:PGD=')
        assert rsp==opt.split('\n',1)[1] and 'B.RES\n' in rsp
        assert profile_usage('294 of 294 functions (100.0%) were optimized using profile data')=={'used':294,'total':294}
        for a,b in ((ref,inst.replace('/LTCG','/DEBUG /LTCG')),(ref,ref),(ref,inst.replace(' A.OBJ\n',' C.OBJ\n'))):
            try:relink_command(a,b)
            except AssertionError:pass
            else:raise AssertionError('Bad relink command accepted')
        for mode,flag in (('reference',''),('instrument','/GENPROFILE:EXACT,PGD="'+str(pgd)+'"'),('optimized','/USEPROFILE:PGD="'+str(pgd)+'"')):
            expected=raw if mode=='reference' else patch(raw,mode,pgd)
            xml=ET.fromstring(expected)
            groups=xml.findall('m:ItemDefinitionGroup',ns)
            modern=[g for g in groups if any(('Release|'+a+"'") in g.attrib.get('Condition','') for a in ('x64','ARM64'))]
            assert len(modern)==2
            for g in modern:
                assert g.findtext('m:ClCompile/m:WholeProgramOptimization',namespaces=ns)=='true'
                assert g.findtext('m:Link/m:LinkTimeCodeGeneration',namespaces=ns)=='UseLinkTimeCodeGeneration'
                opts=g.findtext('m:Link/m:AdditionalOptions',default='',namespaces=ns)
                assert opts==(flag+' %(AdditionalOptions)' if flag else '')
            for g in groups:
                if g not in modern:
                    assert not any('/GENPROFILE:' in (e.text or '') or '/USEPROFILE:' in (e.text or '') for e in g.iter())
            text='^OBJECT.OBJ\n/LTCG /OUT:product.exe '+flag+'\n'
            for encoding in ('utf-8','utf-8-sig','utf-16'):
                for newline in ('\n','\r\n'):
                    # Explicit bytes emulate both Windows and Linux on every host.
                    (logs/'link.command.1.tlog').write_bytes(text.replace('\n',newline).encode(encoding))
                    assert commands(logs,dest,mode)==text,(mode,encoding,repr(newline))
                    assert (dest/('link-'+mode+'.txt')).read_bytes()==text.encode('utf-8')
        for text,mode in (('/LTCG /USEPROFILE:PGD=a.pgd','instrument'),('/LTCG /GENPROFILE:EXACT','reference'),('/GENPROFILE:EXACT','instrument')):
            (logs/'link.command.1.tlog').write_text(text,encoding='utf-8')
            try:commands(logs,dest,mode)
            except AssertionError:pass
            else:raise AssertionError('wrong linker mode accepted')
    print('PGO preflight PASS: XML flags, 18 encoding/newline/mode combinations, three negative flag cases, report-directory identity checks, nonintrusive observer, frozen source',flush=True)
def install_profiler(exe,arch,out):
    imports=trial.imports(exe,out)
    names=[n for n in imports if re.fullmatch(r'pgort[\w.-]*\.dll',n,re.I)]
    # If profiling runtime is statically provided, no additional DLL is needed.
    copied=[]
    for name in names:
        candidates=list(Path(os.environ['VCToolsInstallDir']).rglob(name))
        candidates += [Path(x)/name for x in os.environ['PATH'].split(os.pathsep) if x]
        candidates=[p for p in candidates if p.is_file() and machine(p)==MACHINE[arch]]
        assert candidates,('native profiling runtime missing',name)
        dest=exe.parent/name
        assert not dest.exists()
        shutil.copyfile(candidates[0],dest);copied.append(dest)
    return copied
def live_inventory(root):
    """Directory-entry names only: never open, hash or stat a live output."""
    files=[];temporary=[];errors=[]
    def onerror(exc):errors.append(str(exc))
    for folder,dirs,names in os.walk(root,onerror=onerror,followlinks=False):
        for name in names:
            rel=(Path(folder)/name).relative_to(root).as_posix()
            (temporary if name.lower().startswith('.jpegsnoop.writing.') else files).append(rel)
    return {'files':sorted(files),'temporary':sorted(temporary),'errors':errors}
def observer_preflight(folder):
    from unittest.mock import patch as mock_patch
    folder.mkdir()
    committed=folder/'finished.jpg';committed.write_bytes(b'finished')
    pending=folder/'.jpegsnoop.writing.1.1.0';pending.write_bytes(b'pending')
    expected={'files':['finished.jpg'],'temporary':['.jpegsnoop.writing.1.1.0'],'errors':[]}
    with mock_patch.object(Path,'open',side_effect=AssertionError('live file opened')), mock_patch.object(Path,'read_bytes',side_effect=AssertionError('live file read')), mock_patch.object(Path,'stat',side_effect=AssertionError('live file stat')):
        assert live_inventory(folder)==expected
    if os.name=='nt':
        # Real Win32 exclusive-open regression for the previous sharing error.
        import ctypes as C
        from ctypes import wintypes as W
        k=C.WinDLL('kernel32',use_last_error=True)
        create=k.CreateFileW
        create.argtypes=[W.LPCWSTR,W.DWORD,W.DWORD,C.c_void_p,W.DWORD,W.DWORD,W.HANDLE]
        create.restype=W.HANDLE
        close=k.CloseHandle;close.argtypes=[W.HANDLE];close.restype=W.BOOL
        handle=create(str(pending),0x40000000,0,None,3,0x80,None)
        assert handle not in (None,C.c_void_p(-1).value),C.get_last_error()
        try:
            try:pending.read_bytes()
            except PermissionError:pass
            else:raise AssertionError('exclusive file unexpectedly readable')
            assert live_inventory(folder)==expected
        finally:assert close(handle)
    pending.unlink()
    assert live_inventory(folder)=={'files':['finished.jpg'],'temporary':[],'errors':[]}
    assert input_manifest(folder)=={'finished.jpg':fileinfo(committed)}
def batch_observer(gui,proc,work,out,original_wait):
    """Record real progress without modifying or injecting code into the child."""
    import ctypes as C
    from ctypes import wintypes as W
    kernel=C.WinDLL('kernel32',use_last_error=True)
    times=kernel.GetProcessTimes
    times.argtypes=[W.HANDLE]+[C.POINTER(W.FILETIME)]*4
    times.restype=W.BOOL
    def cpu():
        v=[W.FILETIME() for _ in range(4)]
        if not times(int(proc._handle),*(C.byref(t) for t in v)):return None
        return sum((t.dwHighDateTime<<32)|t.dwLowDateTime for t in v[2:])/1e7
    def observe(predicate,desc,seconds=25):
        if desc!='real Batch completion notice':return original_wait(predicate,desc,seconds)
        start=time.monotonic();next_sample=0
        rows=[];status='RUNNING';deadline=600
        def sample():
            roots=sorted(p for p in work.glob('batch-*') if p.is_dir())
            assert len(roots)==1,roots
            batchroot=roots[0]
            windows=[{'title':gui.txt(gui.title,h),'class':gui.txt(gui.klass,h),'enabled':bool(gui.enabled(h))}
                     for h in gui.owned(proc.pid) if gui.visible(h)]
            reports=live_inventory(batchroot/'logs');exports=live_inventory(batchroot/'recovered')
            row={'elapsed_seconds':round(time.monotonic()-start,3),'cpu_seconds':cpu(),
                 'process_exit':proc.poll(),'windows':windows,
                 'reports':reports['files'],'exports':exports['files'],
                 'temporary_reports':reports['temporary'],'temporary_exports':exports['temporary'],
                 'enumeration_errors':reports['errors']+exports['errors']}
            rows.append(row)
            save(out/'batch-observation.json',{'status':status,'original_limit_seconds':seconds,'diagnostic_limit_seconds':deadline,'sampling':'directory-names-only','samples':rows})
            print('PGO Batch observation '+json.dumps({k:v for k,v in row.items() if k not in ('reports','exports','temporary_reports','temporary_exports')}|{'reports':len(row['reports']),'exports':len(row['exports']),'temporary_reports':len(row['temporary_reports']),'temporary_exports':len(row['temporary_exports'])}),flush=True)
        try:
            while time.monotonic()-start<deadline:
                value=predicate()
                if value:
                    status='PASS';sample();return value
                if time.monotonic()-start>=next_sample:
                    sample();next_sample=time.monotonic()-start+5
                time.sleep(.1)
            status='TIMEOUT'
            raise AssertionError('timeout: '+desc+' (diagnostic 600-second bound)')
        except Exception:
            if status=='RUNNING':status='FAIL'
            raise
        finally:
            if status!='PASS':
                try:sample()
                except Exception as exc:
                    # Preserve the original diagnostic failure, not a secondary
                    # failure to enumerate a process that may already have exited.
                    print('PGO final observation unavailable: '+repr(exc),flush=True)
    return observe
def product_work(exe,root,out,workers,count):
    import winreg
    import P122RuntimeBaseline as gui
    assert os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
    out.mkdir(parents=True)
    work=out/'isolated';work.mkdir()
    db=work/'db';db.mkdir();gui.seed_database(root,db)
    fixture=work/'p122-fixture.jpg'
    Image.new('RGB',(32,32),(1,2,3)).save(fixture)
    report={'states':{},'actions':[],'file_fixture':{'sha256_before':sha(fixture.read_bytes())}}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,gui.REG):pass
    except FileNotFoundError:pass
    else:raise AssertionError('existing profile: refuse to touch')
    proc=None;created=False
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,gui.REG):created=True
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,gui.REG+r'\General') as key:
            for n,v in [('EulaAccepted',1),('UpdateAuto',0),('DbSubmitNet',0)]:winreg.SetValueEx(key,n,0,winreg.REG_DWORD,v)
            winreg.SetValueEx(key,'UserDbPath',0,winreg.REG_SZ,str(db)+'\\')
        proc=subprocess.Popen([str(exe)],cwd=work)
        def frame():
            assert proc.poll() is None,proc.returncode
            return next((h for h in gui.owned(proc.pid) if gui.visible(h) and gui.menu(h) and [r['text'] for r in gui.menurows(gui.menu(h))]==gui.ROOTS),None)
        h=gui.wait(frame,'PGO main frame',60)
        original_wait=gui.wait
        gui.wait=batch_observer(gui,proc,work,out,original_wait)
        try:gui.real_batch_actions(h,proc,work,out,report,root,workers,count,1)
        finally:gui.wait=original_wait
        assert gui.post(h,0x10,0,0);proc.wait(timeout=60);assert proc.returncode==0
        key='real_batch' if count==2 else ('stress' if count==128 else 'parallel')+'_batch_'+str(workers)
        q=report[key];assert q['status']=='PASS' and q['inputs']==q['inputs_after']
        # Only after normal exit: independently hash the completed output tree.
        batchroot=work/q['root']
        obs=load(out/'batch-observation.json')
        obs['final_exports']=input_manifest(batchroot/'recovered')
        obs['final_reports']=input_manifest(batchroot/'logs')
        obs['final_process_exit']=proc.returncode
        assert obs['final_exports']==q['exports'] and obs['final_reports']==q['logs']
        assert not any(Path(n).name.lower().startswith('.jpegsnoop.writing.') for n in list(obs['final_exports'])+list(obs['final_reports']))
        save(out/'batch-observation.json',obs)
        return {k:q[k] for k in ('status','inputs','inputs_after','exports','worker_line')}
    finally:
        if proc is not None and proc.poll() is None:proc.kill();proc.wait(timeout=10)
        if created:gui.erase(gui.REG)
        save(out/'gui-evidence.json',report)
def product_check(exe,root,out):
    out.mkdir(parents=True)
    return {'w1-n2':product_work(exe,root,out/'w1-n2',1,2),
            'w1-n8':product_work(exe,root,out/'w1-n8',1,8)}
def product_training(exe,root,out):
    out.mkdir(parents=True)
    runs={}
    for workers,count in ((1,8),(4,8),(128,128)):
        name=f'w{workers}-n{count}'
        q=product_work(exe,root,out/name,workers,count)
        assert len(q['inputs'])==count+1 and len(q['exports'])==2*count
        runs[name]=q
    return runs
TRAIN_SEED=18690401
HOLD_SEED=18690499
def expanded_fixture(out,seed,groups):
    from JpegRepairRealSmoke import remove_dht
    out.mkdir()
    rng=random.Random(seed)
    for i in range(groups):
        for kind,ext in (('JPEG','jpg'),('PNG','png'),('WEBP','webp'),('TIFF','tif'),('GIF','gif')):
            w,h=128+16*i,112+16*i
            image=Image.frombytes('RGB',(w,h),rng.randbytes(w*h*3))
            folder=out/('Unicode_Тест_数据' if i%2 else 'plain')
            folder.mkdir(exist_ok=True)
            p=folder/f'{i:02}-{ext}.{ext}'
            options={'quality':87+i%5,'progressive':bool(i%2)} if kind=='JPEG' else {'lossless':True} if kind=='WEBP' else {}
            image.save(p,kind,**options)
            raw=p.read_bytes()
            assert batch.MIN_BYTES<=len(raw)<=batch.MAX_BYTES
            with Image.open(p) as check:check.load();assert check.size==(w,h)
            if kind=='JPEG' and i==0:
                for name,data in (('missing-eoi',raw[:-2]),('missing-dht',remove_dht(raw)),('missing-both',remove_dht(raw)[:-2])):
                    assert batch.MIN_BYTES<=len(data)
                    (folder/(name+'.jpg')).write_bytes(data)
            if kind=='JPEG' and i==1:
                (folder/'embedded-boundary.bin').write_bytes(b'\x97'*((1<<20)-2)+raw+b'GAP'+raw+b'TAIL')
    # Genuine negative input with no image markers; empty input filtered.
    (out/'no-signature.bin').write_bytes(b'\x35'*8192+seed.to_bytes(4,'little'))
    (out/'empty.bin').write_bytes(b'')
    return input_manifest(out)
def harness_work(exe,source,out,training=False):
    before=input_manifest(source)
    rows={}
    plan=((False,1),(False,4),(False,16),(True,4),(True,16)) if training else ((False,1),(False,4),(True,4))
    for repair,workers in plan:
        f=out/f'{int(repair)}-{workers}'
        exports,logs,status=batch.invoke(exe,source,f,formats='*',workers=workers,auto_repair=repair,timeout=600)
        assert input_manifest(source)==before
        rows[f.name]=input_manifest(exports)
        assert rows[f.name]
        assert any(k.upper().startswith('JPG/') for k in rows[f.name])
    # Exercise the full signature database on instrumented harness only.
    # The known signature oracle is a functional test, not held-out timing.
    signatures={}
    if training:
        for flag,want in (('--signature-db',compact.SIG),('--signature-variants',compact.VARIANTS)):
            dest=out/(flag[2:]+'.bin')
            cp=subprocess.run([str(exe),flag,str(dest)],capture_output=True,timeout=600)
            assert cp.returncode==0 and sha(dest.read_bytes())==want
            signatures[flag]=fileinfo(dest)
    return {'inputs':before,'outputs':rows,'signatures':signatures}
def pipeline(root,project,raw,exe,obj,out,arch,train,check):
    out.mkdir(parents=True)
    pgd=out/(exe.stem+'.pgd');profiles=out/'pgc';profiles.mkdir()
    assert not pgd.exists()
    old_env=os.environ.get('VCPROFILE_PATH')
    os.environ['VCPROFILE_PATH']=str(profiles)
    cmd=['msbuild',str(project),'/nologo','/m','/p:Configuration=Release','/p:Platform='+arch,'/verbosity:minimal']
    result={'profile_name':pgd.name,'builds':{}}
    def checkpoint(stage,**extra):
        result.update(stage=stage,**extra)
        save(out/'pipeline-progress.json',result)
        print('PGO pipeline stage '+json.dumps({'image':exe.name,'stage':stage}),flush=True)
    checkpoint('REFERENCE_BUILD')
    try:
        project.write_bytes(raw)
        run(cmd+['/t:Rebuild'],root,out/'reference-build.log')
        assert exe.is_file()
        commands(obj,out,'reference')
        ref=out/'reference';ref.mkdir();old=ref/exe.name;shutil.copyfile(exe,old)
        a=trial.detailed_pe(old);dlls=trial.imports(old,ref)
        compiler=trial.capture(obj,'candidate','Release',out/'reference-compiler')
        checkpoint('REFERENCE_BUILT',reference_size=a['bytes'])
        reference_check=check(old,out/'reference-check')
        checkpoint('REFERENCE_CHECK_PASS')
        # Rebuild once for instrumentation. Reuse exactly the /GL objects for
        # optimized link; any object mutation blocks feasibility.
        project.write_bytes(patch(raw,'instrument',pgd))
        run(cmd+['/t:Rebuild'],root,out/'instrument-build.log')
        commands(obj,out,'instrument')
        assert pgd.is_file() and pgd.stat().st_size>0
        initial=fileinfo(pgd);objects=tracked_objects(obj)
        ci=trial.capture(obj,'candidate','Release',out/'instrument-compiler')
        compact.same(compiler,ci,'Release')
        checkpoint('INSTRUMENTED',initial_pgd=initial,objects=len(objects))
        inst=out/'instrument';inst.mkdir()
        copied=install_profiler(exe,arch,inst)
        try:training=train(exe,out/'training')
        finally:
            for p in copied:p.unlink()
        pgcs=sorted(set(profiles.rglob('*.pgc'))|set(out.rglob('*.pgc'))|set(exe.parent.glob('*.pgc')))
        assert pgcs and all(p.stat().st_size>0 for p in pgcs)
        pgc_manifest={str(p):fileinfo(p) for p in pgcs}
        checkpoint('TRAINED',pgc=pgc_manifest)
        # Retain exact training bytes before any profile management operation.
        evidence=out/'merged-pgc';evidence.mkdir()
        for i,p in enumerate(pgcs):
            retained=evidence/f'{i:03}.pgc.evidence'
            shutil.copyfile(p,retained)
            assert fileinfo(retained)==pgc_manifest[str(p)]
        run(['pgomgr','/merge',*map(str,pgcs),str(pgd)],root,out/'merge.log')
        merged=fileinfo(pgd);assert merged!=initial
        shutil.copyfile(pgd,out/'merged.pgd.evidence')
        assert fileinfo(out/'merged.pgd.evidence')==merged
        checkpoint('MERGED',merged_pgd=merged)
        # Remove only the explicitly merged training files before relink,
        # preventing implicit double counting. Exact copies are retained.
        for i,p in enumerate(pgcs):
            assert fileinfo(evidence/f'{i:03}.pgc.evidence')==pgc_manifest[str(p)]
            if p.exists():
                assert fileinfo(p)==pgc_manifest[str(p)]
                p.unlink()
        assert not (set(profiles.rglob('*.pgc'))|set(out.rglob('*.pgc'))|set(exe.parent.glob('*.pgc')))
        # PGOMGR summary can rewrite its input. Use an isolated copy
        # and a separate working directory, not the linker's PGD.
        summary_dir=out/'summary-copy';summary_dir.mkdir()
        summary_pgd=summary_dir/pgd.name
        shutil.copyfile(pgd,summary_pgd)
        assert fileinfo(summary_pgd)==merged
        run(['pgomgr','/summary','/detail',str(summary_pgd)],summary_dir,out/'profile-detail.log')
        assert (out/'profile-detail.log').stat().st_size>0
        summary_after=fileinfo(summary_pgd)
        assert summary_after['bytes']>0
        assert fileinfo(pgd)==fileinfo(out/'merged.pgd.evidence')==merged
        checkpoint('SUMMARY_PASS',summary=fileinfo(out/'profile-detail.log'),
                   summary_pgd_before=merged,summary_pgd_after=summary_after,
                   summary_modified_copy=summary_after!=merged,link_pgd_before=merged)
        project.write_bytes(patch(raw,'optimized',pgd))
        assert fileinfo(pgd)==merged
        usage=direct_relink(root,project,exe,obj,out,arch,pgd,objects,merged)
        final_compiler=trial.capture(obj,'candidate','Release',out/'optimized-compiler')
        compact.same(ci,final_compiler,'Release')
        checkpoint('OPTIMIZED_LINK',profile_usage=usage)
        log=(out/'optimized-link.log').read_text(encoding='utf-8',errors='replace')
        assert not re.search(r'(?i)LNK(?:1268|1257|1269|1270|1271|1272|1273|1274|1275)|profile.*(?:ignored|not found|mismatch|out of date|invalid)',log),log[-8000:]
        opt=out/'optimized';opt.mkdir();new=opt/exe.name;shutil.copyfile(exe,new)
        b=trial.detailed_pe(new);newdlls=trial.imports(new,opt)
        assert a['machine']==b['machine']==MACHINE[arch] and a['resources']==b['resources'] and len(a['resources'])==129
        assert dlls==newdlls and not any('pgort' in n.lower() for n in newdlls)
        optimized_check=check(new,out/'optimized-check')
        assert reference_check==optimized_check
        result.update(reference={'pe':a,'dlls':dlls,'sha256':sha(old.read_bytes())},
                      optimized={'pe':b,'dlls':newdlls,'sha256':sha(new.read_bytes())},
                      initial_pgd=initial,merged_pgd=merged,pgc=pgc_manifest,objects=len(objects),
                      training=training,holdout=reference_check,objects_unchanged=True,compiler_unchanged=True)
        checkpoint('PASS')
        save(out/'pipeline.json',result)
        return old,new,result
    finally:
        project.write_bytes(raw)
        if old_env is None:os.environ.pop('VCPROFILE_PATH',None)
        else:os.environ['VCPROFILE_PATH']=old_env
def native(out,arch,name,prior,product_builder=None):
    root=Path(__file__).resolve().parents[1];out=init_report_dir(out)
    source=gate(root);project=root/trial.FILE;raw=project.read_bytes()
    assert sha(raw)==source['new_project']
    product_dir=root/arch/'Release';product=product_dir/(name+'.exe')
    result={'status':'RUNNING','source':source,'architecture':arch}
    save(out/'pgo.json',result)
    # GUI product profile: actual Batch supervisor, normal shutdown.
    if product_builder is None:
        a,b,q=pipeline(root,project,raw,product,product_dir,out/'product',arch,
            lambda e,f:product_training(e,root,f),
            lambda e,f:product_check(e,root,f))
    else:
        a,b,q=product_builder(root,arch,name,out/'product')
    result['product']=q
    profiles={k:trial.runtime(e,root,out/('runtime-'+k)) for k,e in (('C',a),('D',b))}
    assert profiles['C']==profiles['D'];result['runtime']=profiles
    result['db']=db_gate(a,b,root,out,arch);assert result['db']['status']=='PASS_PARITY_ONLY'
    save(out/'pgo.json',result)
    work=out/'harness-work';hp=trial.generate(root,work,arch)
    hraw=hp.read_text(encoding='utf-8').replace(r'$(MSBuildProjectDirectory)\source',str(root/'source')).encode('utf-8')
    app=work/'NativeBatchApp.cpp';app.write_text(compact.cache.app_patch(app.read_text(encoding='utf-8-sig')),encoding='utf-8-sig')
    train=out/'train-input';train_manifest=expanded_fixture(train,TRAIN_SEED,6)
    hold=out/'holdout-input';hold_manifest=expanded_fixture(hold,HOLD_SEED,2)
    # Empty inputs intentionally have the same hash; all nonempty inputs differ.
    assert len(train_manifest)==36 and len(hold_manifest)==16
    assert not ({v['sha256'] for v in train_manifest.values() if v['bytes']} &
                {v['sha256'] for v in hold_manifest.values() if v['bytes']})
    result['corpora']={'train':train_manifest,'holdout':hold_manifest,'seeds':[TRAIN_SEED,HOLD_SEED]}
    save(out/'pgo.json',result)
    ha,hb,q=pipeline(root,hp,hraw,work/'out'/'NativeBatchHarness.exe',work/'obj',out/'harness',arch,
        lambda e,f:harness_work(e,train,f,True),lambda e,f:harness_work(e,hold,f))
    result['harness']=q
    for label,e in (('C',ha),('D',hb)):
        dest=out/(label+'-variants.bin')
        cp=subprocess.run([str(e),'--signature-variants',str(dest)],capture_output=True,timeout=300)
        assert cp.returncode==0 and sha(dest.read_bytes())==compact.VARIANTS and dest.stat().st_size==compact.cache.QUERY_COUNT
    result['smoke']=smoke({'reference':ha,'candidate':hb},out/'smoke')
    reg=out/'regression';reg.mkdir()
    common=['--reference-exe',ha,'--candidate-exe',hb,'--arch',arch]
    save(reg/'provenance.json',{'reference_commit':PIN,'candidate_commit':PIN,'comparison':'LTCG vs experimental PGO','note':'Historical version labels are harness aliases'})
    for script,extra in (('P12HistoricalBaseline.py',['--root',out/'extract','--report',reg/'historical.json','--provenance',reg/'provenance.json']),('P12HistoricalRepair.py',['--root',out/'repair','--report',reg/'repair.json'])):
        assert subprocess.run([sys.executable,str(root/'tests'/script),*map(str,common+extra)],cwd=root).returncode==0
    builds={'C':{'sha256':sha(ha.read_bytes())},'D':{'sha256':sha(hb.read_bytes())}}
    full.historical(reg,prior.resolve(),builds,'CD')
    size={'reference':result['product']['reference']['pe']['bytes'],'candidate':result['product']['optimized']['pe']['bytes']}
    assert size['reference']==adoption.QUALIFIED[arch]
    result['size']=size;result['size_pass']=size['candidate']<=adoption.CAP[arch] and 10*size['candidate']<=11*size['reference']
    assert project.read_bytes()==raw;gate(root)
    result['status']='PASS_EXPERIMENT'
    save(out/'pgo.json',result)
    print('PGO pipeline native '+json.dumps({'arch':arch,'size':size,'size_pass':result['size_pass'],'product_pgc':len(result['product']['pgc']),'harness_pgc':len(result['harness']['pgc'])}),flush=True)
def cross(root,out,fresh_both=False):
    cur=Path(__file__).resolve().parents[1];source=gate(cur)
    pinned=list((root/'prior').rglob('comparison.json'))
    old=[load(p) for p in pinned if load(p).get('status')=='PASS' and load(p).get('source')==source]
    assert len(old)==1 and old[0]['retained_batch_invocations']==4248 and old[0]['retained_signature_invocations']==1352 and not old[0]['errors']
    qualified=load(root/'qualified-pgo'/'comparison.json')
    assert qualified['status']=='PASS_EXPERIMENT' and qualified['source']==source and not qualified['errors'] and qualified['decision']=='TIMING_TRIAL_ELIGIBLE'
    previous=load(root/'retained-expanded'/'comparison.json')
    assert previous['status']=='REVIEW' and previous['source']==source and set(previous['architectures'])=={'ARM64'}
    assert previous['architectures']['ARM64']['profile_pipeline']=='PASS'
    result={'status':'REVIEW','source':source,'architectures':{},'errors':[],'retained_small_profile':qualified['architectures'],'retained_ARM64_run':49266287681}
    for arch in ('x64','ARM64'):
        try:
            f=root/arch;q=load(f/'pgo.json');assert q['status']=='PASS_EXPERIMENT' and q['source']==source and q['architecture']==arch
            for kind in ('product','harness'):
                z=q[kind];assert z==load(f/kind/'pipeline.json')
                assert z['initial_pgd']!=z['merged_pgd'] and z['pgc'] and z['objects']>0 and z['objects_unchanged'] and z['compiler_unchanged']
                assert z['stage']=='PASS' and fileinfo(f/kind/'merged.pgd.evidence')==z['merged_pgd']
                assert fileinfo(f/kind/'profile-detail.log')==z['summary'] and z['summary']['bytes']>0
                assert z['summary_pgd_before']==z['link_pgd_before']==z['merged_pgd']
                assert fileinfo(f/kind/'summary-copy'/z['profile_name'])==z['summary_pgd_after']
                assert z['summary_pgd_after']['bytes']>0
                assert z['summary_modified_copy']==(z['summary_pgd_after']!=z['merged_pgd'])
                k=f/kind
                n,opt,rsp=relink_command((k/'link-reference.txt').read_text(encoding='utf-8'),(k/'link-instrument.txt').read_text(encoding='utf-8'))
                assert (k/'link-optimized.txt').read_text(encoding='utf-8')==opt
                assert (k/'optimized.rsp').read_bytes().decode('utf-16')==rsp
                inv=load(k/'relink-invocation.json')
                assert inv['response']==fileinfo(k/'optimized.rsp') and inv['profile']==z['merged_pgd']
                assert load(k/'objects-before.json')==load(k/'objects-after.json') and len(load(k/'objects-before.json'))==z['objects']
                assert z['profile_usage']==profile_usage((k/'optimized-link.log').read_text(encoding='utf-8',errors='replace'))
                compact.same(load(k/'instrument-compiler'/'commands.json'),load(k/'optimized-compiler'/'commands.json'),'Release')
                retained=sorted((f/kind/'merged-pgc').glob('*.pgc.evidence'))
                assert len(retained)==len(z['pgc'])
                assert sorted((fileinfo(p)['sha256'],fileinfo(p)['bytes']) for p in retained)==sorted((v['sha256'],v['bytes']) for v in z['pgc'].values())
                a,b=z['reference'],z['optimized']
                assert a['pe']['machine']==b['pe']['machine']==MACHINE[arch]
                assert a['pe']['resources']==b['pe']['resources'] and len(a['pe']['resources'])==129
                assert a['dlls']==b['dlls'] and not any('pgort' in n.lower() for n in b['dlls'])
                assert z['holdout'] and z['training']
            assert q['product']['profile_name']!=q['harness']['profile_name']
            p=q['product'];h=q['harness']
            assert set(p['training'])=={'w1-n8','w4-n8','w128-n128'} and len(p['pgc'])==3
            for name,workers,count in (('w1-n8',1,8),('w4-n8',4,8),('w128-n128',128,128)):
                z=p['training'][name]
                assert z['status']=='PASS' and z['inputs']==z['inputs_after'] and len(z['inputs'])==count+1 and len(z['exports'])==2*count
                assert z['worker_line']==f'Batch workers: requested {workers}, started {workers}, input files {count}'
            if arch=='x64':
                assert p['holdout']['w1-n8']==p['training']['w1-n8']
                for path,expect in (('reference-check/w1-n2',4),('reference-check/w1-n8',16),
                                    ('training/w1-n8',16),('training/w4-n8',16),('training/w128-n128',256),
                                    ('optimized-check/w1-n2',4),('optimized-check/w1-n8',16)):
                    obs=load(f/'product'/path/'batch-observation.json')
                    assert obs['status']=='PASS' and obs['diagnostic_limit_seconds']==600
                    assert obs['sampling']=='directory-names-only' and obs['samples']
                    assert obs['samples'][-1]['process_exit'] is None and obs['final_process_exit']==0
                    assert len(obs['final_exports'])==expect and len(obs['final_reports'])==expect//2
                    phase,name=path.split('/')
                    target=p['training'][name] if phase=='training' else p['holdout'][name]
                    assert obs['final_exports']==target['exports']
                    assert set(obs['samples'][-1]['exports'])==set(obs['final_exports'])
                    assert not obs['samples'][-1]['temporary_exports'] and not obs['samples'][-1]['temporary_reports']
                    assert not obs['samples'][-1]['enumeration_errors']
            corp=q['corpora']
            assert corp['seeds']==[TRAIN_SEED,HOLD_SEED]
            assert corp['train']==input_manifest(f/'train-input') and len(corp['train'])==36
            assert corp['holdout']==input_manifest(f/'holdout-input') and len(corp['holdout'])==16
            assert not ({v['sha256'] for v in corp['train'].values() if v['bytes']} & {v['sha256'] for v in corp['holdout'].values() if v['bytes']})
            assert h['training']['inputs']==corp['train'] and h['holdout']['inputs']==corp['holdout']
            assert set(h['training']['outputs'])=={'0-1','0-4','0-16','1-4','1-16'} and len(h['pgc'])==7
            assert set(h['holdout']['outputs'])=={'0-1','0-4','1-4'} and not h['holdout']['signatures']
            assert h['training']['signatures']['--signature-db']['sha256']==compact.SIG
            assert h['training']['signatures']['--signature-variants']['sha256']==compact.VARIANTS
            for kind in ('product','harness'):
                for label in ('reference','optimized'):
                    z=q[kind][label]
                    files=list((f/kind/label).glob('*.exe'))
                    assert len(files)==1 and fileinfo(files[0])=={'sha256':z['sha256'],'bytes':z['pe']['bytes']}
                    assert machine(files[0])==MACHINE[arch]
            assert q['runtime']['C']==q['runtime']['D'] and q['db']['status']=='PASS_PARITY_ONLY'
            assert q['smoke']['signature_sha256']==compact.SIG and q['smoke']['ycc_cases']==48
            for label in 'CD':assert sha((f/(label+'-variants.bin')).read_bytes())==compact.VARIANTS
            h=q['harness'];builds={'C':{'sha256':h['reference']['sha256']},'D':{'sha256':h['optimized']['sha256']}}
            full.historical(f/'regression',root/('truth-'+arch),builds,'CD')
            size=q['size'];assert size=={'reference':q['product']['reference']['pe']['bytes'],'candidate':q['product']['optimized']['pe']['bytes']}
            assert size['reference']==adoption.QUALIFIED[arch]
            assert q['size_pass']==(size['candidate']<=adoption.CAP[arch] and 10*size['candidate']<=11*size['reference'])
            result['architectures'][arch]={'size':size,'size_pass':q['size_pass'],'product_pgc':len(q['product']['pgc']),'harness_pgc':len(q['harness']['pgc']),'gui_training_inputs':144,'gui_training_outputs':288,'harness_train_inputs':36,'harness_holdout_inputs':16,'historical':7,'repair':33,'profile_pipeline':'PASS','small_profile_size':qualified['architectures'][arch]['size']['candidate'],'profile_usage':{k:q[k]['profile_usage'] for k in ('product','harness')}}
        except Exception:result['errors'].append(arch+' '+traceback.format_exc())
    if not fresh_both and result['architectures'].get('ARM64')!=previous['architectures']['ARM64']:
        result['errors'].append('Retained ARM64 cross evidence mismatch')
    if fresh_both:
        result['retained_ARM64_run']=None
        result['fresh_both']=True
    result['status']='PASS_EXPERIMENT' if not result['errors'] else 'REVIEW'
    result['decision']='TIMING_TRIAL_ELIGIBLE' if result['status']=='PASS_EXPERIMENT' and all(v['size_pass'] for v in result['architectures'].values()) else 'RETAIN_OR_REVIEW'
    out.parent.mkdir(parents=True,exist_ok=True);save(out,result)
    print('PGO pipeline cross '+json.dumps(result),flush=True)
    assert result['status']=='PASS_EXPERIMENT'
if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--arch',choices=('x64','ARM64'),required=True);p.add_argument('--name',required=True);p.add_argument('--prior',type=Path,required=True)
        a=p.parse_args();native(a.out,a.arch,a.name,a.prior)
