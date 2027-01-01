"""Diagnostic replay of only the first complete phase. Not a qualification."""
from pathlib import Path
import sys, os, shutil, json
import N02ShellNavigation as nav
import N62DesktopShell as desktop
import P7OrdinaryProductUi as ordinary
from P44NativeProductGui import PHASES, PIN, info, save

arch='ARM64'
out=Path('_ui_evidence/ui').resolve()
out.mkdir(parents=True)
controller=Path('_assets/controller.exe').resolve()
product=Path('_assets/pgo.exe').resolve()
assert info(controller)==dict(bytes=308224,sha256='d0fe2189500db106db98c99268b9549777687778c8372ca0b82507cb2ac72832')
assert info(product)==dict(bytes=3421184,sha256='c4548dc51e6e4f586d1d490bbc365024a2521032fb0a601543b2bacc72c548c2')
nav.check_root(arch,json.loads(os.environ['JPS_ROOT_ENUMERATION']))
class EndDiagnostic(Exception): pass
def startup():
    ordinary.configure()
    original,provenance=ordinary.build_original(out,arch)
    image=out/'build/native/JPEGsnoop.exe'
    image.parent.mkdir()
    shutil.copyfile(product,image)
    assert info(product)==info(image)
    save(out/'build.json',dict(diagnostic=True,arch=arch,candidate_commit='484b9e55f650d61ba1235fb3f2a00059239332d2',
         original=provenance,original_commit=PIN,native=dict(exe=info(image),ordinary_executable=True,observer_additions=False)))
    os.environ['JPS_PHASE_SHELL']=desktop.identity()['sha256']
    # Only the complete startup phase is probed. Leave the full cohort
    # intentionally marked incomplete and run the normal cleanup path.
    phase='startup-shell'
    target=out/('desktop-'+phase+'.jsonl')
    try:
        with ordinary.shell_environment.ShellEnvironmentOwner(ordinary,out,PHASES) as owner:
            gate=ordinary.CaretCohortGate(owner,out,PHASES)
            with ordinary.caret_environment.CaretEnvironmentOwner(out/'caret-environment','persisted-and-runtime',
                    gate,ordinary.caret_context(out,arch,PHASES)) as caret:
                caret.apply()
                caret.boundary('before-phase')
                try:
                    owner.run_phase(phase,[controller,target,'600','--',sys.executable,Path(ordinary.__file__).resolve(),
                       '--observe-pair',original,image,'--out',out,'--arch',arch,'--phase',phase],
                       out/('observe-'+phase+'.log'),target)
                finally:
                    if gate.safe: caret.boundary('after-phase')
                assert owner.report['startup_controls']
                print('Strict startup control pairs:',owner.report['startup_controls'])
                raise EndDiagnostic()
    except EndDiagnostic:
        assert owner.report['host_restored'] is True
        assert owner.report['phase_results'][0]['status']=='PASS'
        desktop.read(out,arch,[phase])
        print('DIAGNOSTIC ONLY. Startup comparisons passed and host restored.')
    finally:
        del os.environ['JPS_PHASE_SHELL']

receipt={}
nav.run_owned(nav.Explorer(arch),lambda:nav.with_icons(startup,receipt),receipt,nav.configuration(arch))
receipt['icons_released']=True
nav.verify_icons(receipt)
save(out/'probe.json',receipt)
