from pathlib import Path
import os,subprocess,sys,json
import N02ShellNavigation as nav, N62DesktopShell as phase
arch = {'ARM64':'ARM64','X64':'x64'}[os.environ['RUNNER_ARCH'].upper()]
folder = Path('captures').resolve()
phase_name = 'startup-shell'
desktop = folder / ('desktop-'+phase_name+'.jsonl')
if len(sys.argv)==1:
    folder.mkdir()
    env={}
    def collect():
        import P7CaretEnvironment as ce
        host=ce.Win32()
        initial=host.snapshot()
        ce.validate_restorable_value(initial['value'])
        try:
            host.write_value(ce.TARGET)
            assert host.set_runtime(ce.INFINITE)['readback']==ce.INFINITE
            assert host.snapshot()==dict(value=ce.TARGET,runtime=ce.INFINITE)
            launch()
            assert host.snapshot()==dict(value=ce.TARGET,runtime=ce.INFINITE)
        finally:
            host.set_runtime(initial['runtime'])
            host.write_value(initial['value'])
            assert host.snapshot()==initial
        nav.save(folder/'caret.json',dict(before=initial,restored=host.snapshot(),target=ce.TARGET))
    def launch():
        subprocess.run([Path('controller.exe').resolve(),desktop,'540','--',sys.executable,
                        '-B',Path(__file__).resolve(),'isolated'],timeout=570,check=True)
    def run():
        return nav.with_icons(collect,env)
    nav.run_owned(nav.Explorer(arch),run,env,nav.configuration(arch))
    env['icons_released']=True
    nav.verify_icons(env)
    nav.save(folder/'host.json',env)
    receipts=phase.read(folder,arch,[phase_name])
    print(receipts)
    from PIL import Image
    from collections import Counter
    import hashlib
    hashes=[]
    for k in ('Open','Save'):
        items=sorted(folder.glob('expand-0-'+k+'-*.png'))
        assert len(items)==12
        hashes.append(Counter(hashlib.sha256(Image.open(p).convert('RGB').tobytes()).hexdigest() for p in items))
        print(k,hashes[-1])
    assert all(list(c.values())==[12] for c in hashes)
else:
    def go():
        os.environ['TEST_DIR']=str(folder/'workspace/inputs')
        import ctypes as c
        from ctypes import wintypes as w
        from P44NativeProductGui import CARET_INTERVAL
        u = c.WinDLL('user32')
        u.GetCaretBlinkTime.restype = w.UINT
        u.SetCaretBlinkTime.argtypes = [w.UINT]
        before=u.GetCaretBlinkTime()
        cursor=w.POINT()
        assert u.GetCursorPos(c.byref(cursor))
        try:
            assert u.SetCaretBlinkTime(CARET_INTERVAL) and u.GetCaretBlinkTime()==CARET_INTERVAL
            assert u.SetCursorPos(0,0)
            subprocess.run(['pwsh','-NoProfile','-File','./pairs.ps1'],check=True,timeout=450)
        finally:
            assert u.SetCaretBlinkTime(before) and u.GetCaretBlinkTime()==before
            assert u.SetCursorPos(cursor.x,cursor.y)
    phase.prepared(folder,arch,phase_name,go)
