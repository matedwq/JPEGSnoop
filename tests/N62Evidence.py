"""Current-run immutable profile inputs for the established full GUI observers."""
import argparse
import json
import math
import os
from pathlib import Path
import shutil
from statistics import median
import sys

from N01DependencyCensus import EXES, STABLE
from N02RetainedEvidence import raw_info, revision, run_identity, load
from N02VersionPolicy import numeric_version
from N52NativeProfile import inspect_profile, no_external
from N61OfflineSource import ROOT, bind as bind_source, git, verify as verify_clean
from P6NativeProductPgo import info, manifest, save, optimization_verdict
from P7OrdinaryProductUi import verify_version

PUBLIC={'x64':'AMD64','ARM64':'ARM64'}
ARCHES=tuple(PUBLIC)
VERSION='1.8.7'
BASE='0f8795073250e724217042a698ab0d336bcae446'
REF='refs/heads/RC_1_8_7_RC3'
SAME=('tests/N02RuntimeQualification.py','tests/N02PerformanceFrozen.py',
      'tests/N02PerformanceIsolation.py','tests/N02FreshRuntime.py',
      'tests/N02MeasurementDiagnostics.py','tests/P7ProductBatch.py',
      'tests/P7HistoricalContracts.py','tests/P7ThreeWayProduct.py',
      'tests/P7BatchComposite.py','tests/P7ShellIconException.py',
      'tests/NativeUiDesktopRunner.cpp','tests/NativeApplicationActiveStop.py',
      'tests/NativeApplicationTiming.py','tests/NativeApplicationMixedConfirmationGuards.py',
      'tests/NativeApplicationQualification.py','tests/N02QualifiedCandidate.py')
# Keep the complete historical observers byte-for-byte. RC2 adds only the
# explicit view of the physical !repair manifest at four P7 and two N02
# call sites. Pin the resulting files too, including placement of the calls.
HOOKS={
    'tests/P7ThreeWayProduct.py':'c0b1e988f31caac7b01ff96fc5af161f760611dfa3613c4b134b46be11de42b2',
    'tests/N02QualifiedCandidate.py':'fd0ce92f93970733fd84ee6dfba123c498cdba00f270806341d5f29b2aeda404',
}
LAYOUT={
    'tests/RC2Layout.py':'4bfc1d115c5e53d722790a1d06c939ba1fb3da8b15f8c1aaa30509c6a2b16f4e',
    'tests/RepairLayout.py':'390ada22a12b13f19c9454b30d0c320f43bb89c9fc0045d6845f450d6ae7e391',
}
ADDITIONS={b'from RC2Layout import rc2_observation',
           b'observed = rc2_observation(observed, role)', b'obs = rc2_observation(obs, role)',
           b'repeated = rc2_observation(repeated, role)'}
FILES=('pgo.exe','ltcg.exe','stable.exe','controller.exe','clean-source-manifest.json',
       'profile-report.json','profile/training-input/fixtures.json','native-profile.json',
       'linux-profile.json','run.json')


def context():
    value=run_identity()
    assert value['commit']==os.environ['GITHUB_SHA'] and os.environ['GITHUB_REF']==REF
    assert value['run_attempt']==1, 'qualification must use a single fresh run'
    return value


def scope():
    git('merge-base','--is-ancestor',BASE,'HEAD')
    git('diff','--exit-code','HEAD','--')
    assert git('rev-parse',STABLE+'^{tree}').decode().strip()=='a1aabeb098b54f5fd6a9af9785d2a705f48ab370'
    for name,digest in (HOOKS | LAYOUT).items():
        assert info(ROOT/name)['sha256']==digest,name
    for name in SAME:
        current=(ROOT/name).read_bytes()
        if name in HOOKS:
            current=b''.join(row for row in current.splitlines(True) if row.strip() not in ADDITIONS)
        assert git('show',BASE+':'+name)==current,name
    return dict(commit=revision(),tree=git('rev-parse','HEAD^{tree}').decode().strip(),
                baseline=BASE,stable=STABLE,observers={n:info(ROOT/n) for n in (*SAME,*LAYOUT)})


def inspect(image,arch):
    from N02ReleasePreparation import inspect as inspect_pe
    verify_version(image,VERSION)
    result=inspect_pe(image,PUBLIC[arch],VERSION,numeric_version(VERSION))
    assert result['identity']==info(image) and result['text_version']==VERSION
    assert result['numeric_version']==[1,8,7,0]
    assert not result['imports']['delay_import_dlls']
    no_external(result['imports']['normal_import_dlls'])
    return result


def stable_id(arch):
    internal,_,_,_,size,digest=EXES[PUBLIC[arch]]
    assert internal==arch
    return dict(bytes=size,sha256=digest)


def binding_sources(assets,arch):
    assert arch in ARCHES
    return {name:assets/name for name in FILES}


def verify_assets(assets,arch,verifier=None):
    run=context()
    assert set(manifest(assets))==set(FILES)
    assert load(assets/'run.json')==run
    clean=load(assets/'clean-source-manifest.json')
    bind_source(clean)
    assert clean['version']==VERSION
    report=load(assets/'profile-report.json')
    approval=load(assets/'linux-profile.json')
    native=load(assets/'native-profile.json')
    assert approval==native and approval['profile']==info(assets/'profile-report.json')
    assert approval['arch']==report['arch']==arch
    assert approval['commit']==report['commit']==run['commit']
    assert report['clean_source_build'] and report['clean_source_manifest']==info(assets/'clean-source-manifest.json')
    assert not report['feasibility_only'] and not report['release_ready']
    assert approval['verdict']==optimization_verdict(report)
    assert all(report[key]==value for key,value in approval['verdict'].items())
    assert report['status']=='PASS_EXPERIMENT'
    assert set(report['performance'])=={'jpeg-1','jpeg-128','jpeg-repair-4','mixed-repair-4'}
    for mode in report['performance'].values():
        assert mode['invocations']==144 and mode['repeats']==4
        assert mode['control_gate_pass'] and mode['slowdown_gate_pass'] and mode['status']=='PASS'
    assert approval['verdict']['decision']=='PGO_ELIGIBLE' and approval['selectable']
    images={role:info(assets/(role+'.exe')) for role in ('stable','ltcg','pgo')}
    assert images['stable']==stable_id(arch)
    assert len({v['sha256'] for v in images.values()})==3
    for role,kind in (('ltcg','reference'),('pgo','optimized')):
        actual=inspect(assets/(role+'.exe'),arch)
        assert images[role]==report['executables'][kind]==approval['images'][kind]['exe']
        assert actual['imports']==approval['images'][kind]['imports']
    assert approval['training_fixture']==run_training(assets,report)
    files={n:info(p) for n,p in binding_sources(assets,arch).items()}
    return dict(status='PASS_CURRENT_PRODUCT_INPUTS',arch=arch,producer=run,binaries=images,
                files=files,controller=files['controller.exe'],profile_receipt=files['profile-report.json'],
                original_linux_approval=files['linux-profile.json'],clean_source_manifest=files['clean-source-manifest.json'],
                clean_archive=clean['archive'],release_ready=False)


def run_training(assets,report):
    # Establish that the independent longer holdout is checked against the
    # actual training fixture manifest in this profile.
    path=assets/'profile/training-input/fixtures.json'
    fixture=load(path)
    assert set(fixture)=={'jpeg','mixed'}
    for name,value in report['training'].items():
        assert value['source']==fixture[name.split('-')[0]]['inputs']
    return info(path)


def verify_binding(out,assets,arch,verifier=None):
    proof=verify_assets(assets,arch,verifier)
    assert manifest(out/'binding')==proof['files']
    return {**proof,'status':'PASS_CURRENT_PRODUCT_BINDING','binding_files':proof['files']}


def bind(out,assets,arch,verifier=None):
    verify_assets(assets,arch,verifier)
    folder=out/'binding'
    folder.mkdir(parents=True,exist_ok=False)
    for name,path in binding_sources(assets,arch).items():
        target=folder/name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(path,target)
    return verify_binding(out,assets,arch,verifier)


def profile_controls(report):
    """Expose the timing controls even when the complete run cannot freeze."""
    from P6NativeProductPgo import BLOCKS, MODES, ROLES, ordered, profile_position
    assert BLOCKS == 8 and set(report['performance']) == {m[0] for m in MODES}
    for name, timing in report['performance'].items():
        spreads = {role: [] for role in ROLES}
        assert len(timing['blocks']) == BLOCKS
        for block, positions in enumerate([timing['warmup'], *timing['blocks']], -1):
            assert tuple(row['role'] for row in positions) == ordered(block)
            cells = []
            for index, row in enumerate(positions):
                profile_position(name, block, index, row)
                cpu = [obs['cpu_seconds'] for obs in row['observations']]
                assert all(math.isfinite(value) and value >= 0 for value in cpu)
                cells.append(dict(role=row['role'], wall=row['seconds'], cpu=sum(cpu)))
            ratios = {}
            for role in ROLES:
                a, b = [cell['wall'] for cell in cells if cell['role'] == role]
                ratios[role] = max(a, b) / min(a, b)
                if block >= 0:
                    spreads[role].append(ratios[role])
            print('Profile block', report['arch'], name, block,
                  json.dumps(dict(positions=cells, same_binary=ratios), allow_nan=False))
        actual = {role: median(values) for role, values in spreads.items()}
        assert actual == timing['same_binary_median_spread']
        assert timing['control_gate_pass'] is (max(actual.values()) <= 1.05)
        print('Profile controls', report['arch'], name, timing['status'],
              json.dumps(actual, allow_nan=False), flush=True)


def approve(directory,arch):
    result=inspect_profile(directory,arch)
    assert result['commit']==context()['commit']
    report=load(directory/'report.json')
    assert report['clean_source_build']
    profile_controls(report)
    return result


def freeze(root,out,clean):
    assert sys.platform=='linux'
    run=context()
    tree=verify_clean(clean)
    assert tree['commit']==run['commit']
    profiles=out/'profiles'
    profiles.mkdir(parents=True,exist_ok=False)
    archive=f'JPEGsnoop-{VERSION}-source.zip'
    shutil.copyfile(clean/archive,profiles/archive)
    shutil.copyfile(clean/'manifest.json',profiles/'clean-source-manifest.json')
    for arch in ARCHES:
        source=root/arch
        profile=source/'profile'
        approval=approve(profile,arch)
        assert approval==load(source/'native-profile.json')
        assert info(profile/'clean-source-manifest.json')==info(clean/'manifest.json')
        target=out/'assets'/arch
        target.mkdir(parents=True)
        for name,origin in {
            'stable.exe':'stable.exe','controller.exe':'controller.exe',
            'pgo.exe':'profile/optimized/JPEGsnoop.exe','ltcg.exe':'profile/reference/JPEGsnoop.exe',
            'profile-report.json':'profile/report.json',
            'clean-source-manifest.json':'profile/clean-source-manifest.json',
            'profile/training-input/fixtures.json':'profile/training-input/fixtures.json',
            'native-profile.json':'native-profile.json'}.items():
            (target/name).parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(source/origin,target/name)
        save(target/'linux-profile.json',approval)
        save(target/'run.json',run)
        binding=verify_assets(target,arch)
        shutil.copytree(target,profiles/'inputs'/arch)
        image=inspect(target/'pgo.exe',arch)
        shutil.copyfile(target/'pgo.exe',profiles/image['filename'])
        save(profiles/(arch+'.json'),dict(run=run,inputs=binding,pe=image,approval=approval))
    print('PASS both clean-source native and Linux profile replays',run)


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['scope','native','freeze'])
    parser.add_argument('--arch',choices=ARCHES)
    for key in ('root','clean','out'):
        parser.add_argument('--'+key,type=lambda x:Path(x).resolve())
    args=parser.parse_args()
    if args.action=='scope':
        save(args.out,scope())
    elif args.action=='native':
        assert os.environ['RUNNER_ARCH'].lower()==args.arch.lower()
        save(args.out,approve(args.root,args.arch))
    else:
        freeze(args.root,args.out,args.clean)
