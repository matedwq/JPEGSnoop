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
    for k in ('Open','Save'):
        items=sorted(folder.glob('expand-0-'+k+'-*.png'))
        assert len(items)==12
        print(k,Counter(hashlib.sha256(Image.open(p).convert('RGB').tobytes()).hexdigest() for p in items))
else:
    def go():
        os.environ['TEST_DIR']=str(folder/'workspace/inputs')
        subprocess.run(['pwsh','-NoProfile','-File','./pairs.ps1'],check=True,timeout=450)
    phase.prepared(folder,arch,phase_name,go)
