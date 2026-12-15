"""P2.4b: native Bitmap product integration and legacy service exclusion.

This prospective gate preserves the historical gates and frozen artifacts.
It qualifies actual Shell handlers, image pixels and exported TIFF/PSD data,
then independently replays all raw evidence. PGO adoption remains separate.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import traceback
from pathlib import Path
from xml.sax.saxutils import escape

import P23ShellLinksBaseline as baseline
import P23NativeShell as service
import P24NativeBitmap as bitmap
import P24ProductBitmapGui as bitmap_gui
import P14PgoPipeline as pgo
import P14StableCpp23Trial as trial
import P22Md5Exclusion as md5_product
from P11DependencyBaseline import PRODUCTION_PATHS
from P14Cpp20Trial import checked_checkout

ROOT = Path(__file__).resolve().parents[1]
PIN = 'dc0715a397e1619c63a12817fae0139127eb25ea'
SERVICE_PIN = 'e7617a2d93ef3237d1cd72a17eb81e1e220bbfd4'
SERVICE_RUN = 49569212932
SERVICE_VERDICT = {'bytes': 12840, 'sha256': '2dc042f03076d51d076005bfcf89eb2a56da4ac94dde9e7d91ab51368e75c465'}
SHELL_PRODUCT_VERDICT = {'bytes': 3107, 'sha256': '6aa7eb7baa1222cd94a7bfb988da48af0d58214572ec61e697dc60d64bead6f4'}
BITMAP_VERDICT = {'bytes': 24894, 'sha256': '8ab540f695314a00b34f5b5f358736076a5319cbf11066a5571dcec85c2872a0'}
BITMAP_STREAM = {'bytes': 777590, 'sha256': '18440ecc5e71fe1b92c6dbb3d7893512a44548203f143229eeefb43cb41a66fc'}
LEGACY_OBJECTS = ('registry', 'md5', 'folderdlg', 'hyperlinkstatic', 'dib')
PRODUCTION = {'JPEGsnoop.vcxproj': 'eefb84afef5805e1ec8fdc79c9a17b424f02163f', 'JPEGsnoop.vcxproj.filters': '9132bbc9d64a2d919858d3642d0fe074057366e5', 'source/DecodePs.cpp': '5713a68fa5bd2bea2aa05e972b5e230761bff440', 'source/DecodePs.h': '139ce870f34b53b2464cbd999c3aef9994ed6c07', 'source/ImgDecode.cpp': '4cef1700faf498c87fade0608ee1db4d521396b9', 'source/ImgDecode.h': '3425fc14aeedcc9bdb7b9f0e31009711b49d2fa7', 'source/JPEGsnoop.cpp': '305414fa6f619b7039d125edb7fb493ea6499d30', 'source/JPEGsnoopDoc.h': '1214d3daf0137bc3dcef0a5ba208ec2f27739b0a', 'source/JPEGsnoopViewImg.h': '97c841b8d480fd6c5094e95d75d883584b12f1e3', 'source/SettingsDlg.cpp': '96193065e09f301bb647155d2379c9325b6126c9', 'source/SettingsDlg.h': '8cf8224042fa54bc155375129d8de25b2cf66626', 'source/NativeBitmap.h': 'ca47a8831831515bdfed52d4476c4a4453c57ae7'}
SUPPORT = {'tests/P23ShellIntegration.py', 'tests/P23ShellProductGui.py',
           'tests/P24ProductIntegration.py', 'tests/P24ProductBitmapGui.py',
           '.github/workflows/native-services-product.yml',
           'docs/NATIVE_MODERNIZATION_1.8.6.9.md'}
ARCHES = ('x64', 'ARM64')
CAP = {'x64': 5065984, 'ARM64': 5993574}
info, load, save = service.info, pgo.load, service.save


def tree(ref):
    raw = baseline.git('ls-tree', '-r', '-z', ref, '--', *PRODUCTION_PATHS)
    rows, modes = {}, {}
    for entry in raw.split(b'\0'):
        if entry:
            meta, name = entry.split(b'\t', 1)
            path = name.decode('utf-8')
            mode, kind, digest = meta.decode('ascii').split()
            assert kind == 'blob'
            rows[path], modes[path] = digest, mode
    return rows, modes, hashlib.sha256(raw).hexdigest()


def source_gate():
    old, old_modes, _ = tree(PIN)
    current, modes, digest = tree('HEAD')
    assert len(old) == 145 and len(current) == 146
    assert set(current) == set(old) | {'source/NativeBitmap.h'}
    assert modes == {**old_modes, 'source/NativeBitmap.h': '100644'}
    assert {p for p in current if current[p] != old.get(p)} == set(PRODUCTION)
    assert {p: current[p] for p in PRODUCTION} == PRODUCTION
    changed = set(baseline.git('diff', '--name-only', '-z', PIN, 'HEAD').decode().strip('\0').split('\0'))
    assert changed == set(PRODUCTION) | SUPPORT, ('stage scope', sorted(changed))
    assert not baseline.git('status', '--porcelain', '--untracked-files=no', '--', *PRODUCTION_PATHS, *SUPPORT)
    for path in current:
        checked_checkout(path, baseline.git('show', 'HEAD:' + path), (ROOT / path).read_bytes())
    a = baseline.git('show', SERVICE_PIN + ':tests/P23NativeShell.h').splitlines()
    b = baseline.git('show', 'HEAD:source/NativeShell.h').splitlines()
    assert a[3:] == b[3:]
    a = baseline.git('show', '7014162fd9c5cb6ba8859ef4ace8e2d57f93d897:tests/P24NativeBitmap.h')
    b = baseline.git('show', 'HEAD:source/NativeBitmap.h')
    assert a[a.index(b'\n#pragma once\n'):] == b[b.index(b'\n#pragma once\n'):]
    for path in ('tests/P23NativeShell.h', 'tests/P23NativeShellTest.cpp', 'tests/P23NativeShell.py',
                 'tests/P23ShellLinksBaseline.py', *bitmap.TRIAL_SOURCES,
                 'source/Dib.cpp', 'source/Dib.h', 'source/FolderDlg.cpp', 'source/FolderDlg.h',
                 'source/HyperlinkStatic.cpp', 'source/HyperlinkStatic.h'):
        assert baseline.git('show', PIN + ':' + path) == baseline.git('show', 'HEAD:' + path)
    for path in ('tests/P23ShellIntegration.py', 'tests/P23ShellProductGui.py'):
        assert baseline.git('show', '31d09702f26aced7fb662fcb7a5d9ce42fbb6aaf:' + path) == baseline.git('show', 'HEAD:' + path)
    doc = 'docs/NATIVE_MODERNIZATION_1.8.6.9.md'
    assert baseline.git('show', 'HEAD:' + doc).startswith(baseline.git('show', PIN + ':' + doc))
    return {'pin': PIN, 'production_tree_sha256': digest, 'production_blobs': len(current),
            'changed_production': PRODUCTION, 'unchanged_production': len(old) - 11,
            'qualified_shell_product': SHELL_PRODUCT_VERDICT, 'qualified_bitmap_service': BITMAP_VERDICT,
            'qualification_blobs': {p: hashlib.sha256(baseline.git('show', 'HEAD:' + p)).hexdigest()
                                    for p in sorted(SUPPORT) if p.startswith('tests/')}}


def preconditions(root):
    expected = {'shell-product-verdict/comparison.json': SHELL_PRODUCT_VERDICT,
                'bitmap-verdict/comparison.json': BITMAP_VERDICT}
    for name, fingerprint in expected.items():
        assert info(root / name) == fingerprint, ('qualified verdict fingerprint', name)
    shell = load(root / 'shell-product-verdict/comparison.json')
    assert shell['status'] == 'PASS_FUNCTIONAL' and not shell['errors']
    assert shell['decision'] == 'NATIVE_SHELL_PRODUCT_INTEGRATION_QUALIFIED'
    dib = load(root / 'bitmap-verdict/comparison.json')
    assert dib['status'] == 'PASS' and not dib['errors']
    assert dib['decision'] == 'NATIVE_BITMAP_INTEGRATION_TRIAL_ELIGIBLE'
    assert dib['records'] == 39 and dib['common_groups'] == 14 and dib['native_groups'] == 6
    assert set(shell['architectures']) == set(dib['architectures']) == set(ARCHES)
    for row in dib['architectures'].values():
        assert row['files']['native/common.bin'] == BITMAP_STREAM
    return {'shell_product': SHELL_PRODUCT_VERDICT, 'bitmap_service': BITMAP_VERDICT}


def reference(root, arch):
    preconditions(root)
    v = root / 'shell-verdict/comparison.json'
    assert info(v) == SERVICE_VERDICT
    shell = load(v)
    assert shell['status'] == 'PASS' and not shell['errors']
    assert shell['decision'] == 'NATIVE_SHELL_SERVICE_INTEGRATION_ELIGIBLE'
    assert shell['architectures'][arch]['contracts']['cases'] == len(service.CASES) == 20
    paths = baseline.admit(root, arch)
    prior = root / ('md5-' + arch)
    old = load(prior / 'final.json')
    # The final artifact contains the full successful DB001 oracle and inputs.
    md5_product.strict_db(old['db'])
    for kind, path in paths.items():
        assert trial.detailed_pe(path) == old['images'][kind]['pe']
        # The historical dumpbin helper recorded .dll names only. Read every
        # import now, including the existing WINSPOOL.DRV, and compare complete
        # candidate/reference tables below rather than silently dropping it.
        assert [d for d in imports(path, arch) if d.endswith('.dll')] == sorted(d.lower() for d in old['images'][kind]['dlls'])
    return prior, old, paths, shell['architectures'][arch]


def imports(path, arch):
    """Independently read the product import table during Linux replay too."""
    raw = path.read_bytes()
    assert raw[:2] == b'MZ'
    pe = struct.unpack_from('<I', raw, 0x3c)[0]
    assert raw[pe:pe + 4] == b'PE\0\0'
    machine, count = struct.unpack_from('<HH', raw, pe + 4)
    assert machine == pgo.MACHINE[arch]
    opt = pe + 24
    assert struct.unpack_from('<H', raw, opt)[0] == 0x20b
    opt_size = struct.unpack_from('<H', raw, pe + 20)[0]
    assert struct.unpack_from('<I', raw, opt + 108)[0] >= 14
    sections = [struct.unpack_from('<IIII', raw, opt + opt_size + i * 40 + 8) for i in range(count)]

    def offset(rva, length):
        for _, va, n, start in sections:
            delta = rva - va
            if 0 <= delta and delta + length <= n and start + delta + length <= len(raw):
                return start + delta
        raise AssertionError(('invalid import range', rva, length))

    assert struct.unpack_from('<II', raw, opt + 112 + 13 * 8) == (0, 0)
    rva, length = struct.unpack_from('<II', raw, opt + 112 + 8)
    assert rva and length >= 20
    start = offset(rva, length)
    names = []
    for pos in range(start, start + length - 19, 20):
        descriptor = struct.unpack_from('<IIIII', raw, pos)
        if descriptor == (0, 0, 0, 0, 0):
            assert names and len(names) == len(set(names))
            return sorted(names)
        at = offset(descriptor[3], 1)
        end = raw.find(b'\0', at, at + 256)
        assert end != -1
        names.append(raw[at:end].decode('ascii').lower())
    raise AssertionError('unterminated import descriptors')


def contract_build(out, arch, qualified):
    out.mkdir(parents=True)
    source = out / 'ShellProductionOracle.cpp'
    original = (ROOT / 'tests/P23NativeShellTest.cpp').read_text(encoding='utf-8-sig')
    needle = '#include "P23NativeShell.h"'
    assert original.count(needle) == 1
    source.write_text(original.replace(needle, '#include "' + (ROOT / 'source/NativeShell.h').as_posix() + '"'), encoding='utf-8')
    text = service.project_text(arch)
    needle = escape(str(ROOT / 'tests/P23NativeShellTest.cpp'))
    assert text.count(needle) == 1
    project = out / 'NativeShellTest.vcxproj'
    project.write_text(text.replace(needle, escape(str(source))), encoding='utf-8')
    pgo.run(['msbuild', str(project), '/m', '/p:Configuration=Release', '/p:Platform=' + arch,
             '/v:minimal'], ROOT, out / 'build.log')
    exe = out / 'NativeShellTest.exe'
    cp = subprocess.run([str(exe)], cwd=out, capture_output=True, timeout=120)
    (out / 'contracts.log').write_bytes(cp.stdout)
    (out / 'contracts.stderr').write_bytes(cp.stderr)
    assert cp.returncode == 0 and not cp.stderr
    result = {'exe': info(exe), 'project': info(project), 'source': info(source),
              'contracts': service.verify_log(cp.stdout), 'log': info(out / 'contracts.log'),
              'imports': service.pe_imports(exe, arch)}
    assert result['contracts'] == qualified['contracts'] and result['log'] == qualified['log']
    assert result['imports'] == qualified['imports']
    save(out / 'proof.json', result)
    return result


def exclusion(obj, folder):
    proof = md5_product.exclusion(obj, folder)
    stems = {Path(path).stem.casefold() for path in proof['objects']}
    assert not stems.intersection(LEGACY_OBJECTS), sorted(stems)
    assert {'batchdlg', 'settingsdlg', 'imgdecode', 'decodeps'} <= stems
    link = (folder / 'link-reference.txt').read_text(encoding='utf-8')
    assert not re.search(r'(?i)(?<![a-z0-9_])(?:Registry|Md5|FolderDlg|HyperlinkStatic|Dib)\.obj(?![a-z0-9_])', link)
    proof['excluded_legacy_objects'] = list(LEGACY_OBJECTS)
    return proof


def bitmap_contract(out, arch):
    legacy, _ = bitmap.build(out / 'legacy', arch, True)
    native = out / 'native'
    native.mkdir()
    original = (ROOT / 'tests/P24NativeBitmapTest.cpp').read_text(encoding='utf-8-sig')
    needle = '#include "P24NativeBitmap.h"'
    assert original.count(needle) == 1
    source = native / 'BitmapProductionOracle.cpp'
    source.write_text(original.replace(needle, '#include "' + (ROOT / 'source/NativeBitmap.h').as_posix() + '"'), encoding='utf-8')
    project = (out / 'legacy/project.vcxproj').read_text(encoding='utf-8')
    needle = '<ClCompile Include="' + escape(str(ROOT / 'source/Dib.cpp')) + '"><TreatWarningAsError>false</TreatWarningAsError><WarningLevel>Level3</WarningLevel></ClCompile>'
    assert project.count(needle) == 1
    project = project.replace(needle, '').replace(escape(str(ROOT / 'tests/P24NativeBitmapTest.cpp')), escape(str(source)))
    project = project.replace('<UseOfMfc>Static</UseOfMfc>', '<UseOfMfc>false</UseOfMfc>').replace('P24_LEGACY;', '').replace('BitmapLegacy', 'BitmapNative')
    (native / 'project.vcxproj').write_text(project, encoding='utf-8')
    pgo.run(['msbuild', str(native / 'project.vcxproj'), '/m', '/p:Configuration=Release', '/p:Platform=' + arch, '/v:normal'], ROOT, native / 'build.log')
    exe = native / 'BitmapNative.exe'
    raw = subprocess.check_output(['dumpbin', '/nologo', '/dependents', str(exe)], timeout=60)
    (native / 'imports.txt').write_bytes(raw)
    bitmap.verify_imports(raw, True)
    a = bitmap.execute(legacy, out / 'legacy')
    b = bitmap.execute(exe, native)
    assert a == b and info(native / 'common.bin') == BITMAP_STREAM
    assert (native / 'common.bin').read_bytes() == (out / 'legacy/common.bin').read_bytes()
    bitmap.execute(exe, native, True)
    proof = {'common': b, 'stream': BITMAP_STREAM,
             'files': {p.relative_to(out).as_posix(): info(p) for p in sorted(out.rglob('*'))
                       if p.is_file() and 'obj' not in p.relative_to(out).parts and p.suffix in ('.exe', '.log', '.stderr', '.bin', '.cpp', '.vcxproj', '.txt')}}
    save(out / 'proof.json', proof)
    bitmap_replay(out, arch)
    return proof


def bitmap_replay(out, arch):
    q = load(out / 'proof.json')
    assert q['stream'] == BITMAP_STREAM
    expected_files = {'native/BitmapProductionOracle.cpp', 'native/native.log', 'native/native.stderr'}
    for lane, name in (('legacy', 'BitmapLegacy.exe'), ('native', 'BitmapNative.exe')):
        expected_files.update(lane + '/' + path for path in
                              (name, 'build.log', 'imports.txt', 'project.vcxproj', 'common.bin', 'common.log', 'common.stderr'))
    assert set(q['files']) == expected_files
    for name, fingerprint in q['files'].items():
        assert not Path(name).is_absolute() and '..' not in Path(name).parts
        assert info(out / name) == fingerprint
    for lane, exe in (('legacy', 'BitmapLegacy.exe'), ('native', 'BitmapNative.exe')):
        folder = out / lane
        assert bitmap.machine(folder / exe) == pgo.MACHINE[arch]
        bitmap.verify_imports((folder / 'imports.txt').read_bytes(), lane == 'native')
        bitmap.verify_log((folder / 'common.log').read_bytes())
        assert not (folder / 'common.stderr').read_bytes()
        assert bitmap.verify_binary((folder / 'common.bin').read_bytes()) == q['common']
        assert info(folder / 'common.bin') == BITMAP_STREAM
    assert (out / 'native/common.bin').read_bytes() == (out / 'legacy/common.bin').read_bytes()
    assert (out / 'native/common.log').read_bytes() == (out / 'legacy/common.log').read_bytes()
    bitmap.verify_log((out / 'native/native.log').read_bytes(), True)
    assert not (out / 'native/native.stderr').read_bytes()
    return q


def build(out, arch, old, references):
    for kind in ('product', 'harness'):
        (out / kind).mkdir()
    obj = ROOT / arch / 'Release'
    pgo.run(['msbuild', str(ROOT / trial.FILE), '/nologo', '/m', '/t:Rebuild',
             '/p:Configuration=Release', '/p:Platform=' + arch, '/verbosity:minimal'],
            ROOT, out / 'product/build.log')
    product = out / 'product' / (md5_product.NAMES[arch] + '.exe')
    shutil.copyfile(obj / product.name, product)
    pgo.commands(obj, out / 'product', 'reference')
    trial.capture(obj, 'candidate', 'Release', out / 'product/compiler')
    generate = trial.generate

    def harness_generate(root, work, platform):
        hp = generate(root, work, platform)
        raw = hp.read_text(encoding='utf-8')
        anchor = r'$(MSBuildProjectDirectory)\source'
        assert anchor in raw
        hp.write_text(raw.replace(anchor, str(root / 'source')), encoding='utf-8')
        app = work / 'NativeBatchApp.cpp'
        app.write_text(pgo.compact.cache.app_patch(app.read_text(encoding='utf-8-sig')), encoding='utf-8-sig')
        return hp

    try:
        trial.generate = harness_generate
        harness, _ = trial.harness_build(ROOT, arch, 'Release', 'candidate', out / 'harness', out / 'harness-work')
    finally:
        trial.generate = generate
    pgo.commands(out / 'harness-work/obj', out / 'harness', 'reference')
    paths = {'product': product, 'harness': harness}
    images = {}
    for kind, path in paths.items():
        pe = trial.detailed_pe(path)
        dlls = trial.imports(path, out / kind)
        assert pe['machine'] == pgo.MACHINE[arch]
        assert pe['resources'] == old['images'][kind]['pe']['resources'] and len(pe['resources']) == 129
        assert set(dlls) <= set(old['images'][kind]['dlls'])
        full_imports = imports(path, arch)
        assert set(full_imports) <= set(imports(references[kind], arch))
        assert [d for d in full_imports if d.endswith('.dll')] == sorted(d.lower() for d in dlls)
        images[kind] = {'file': info(path), 'pe': pe, 'dlls': dlls, 'full_imports': full_imports,
                        'exclusion': exclusion(obj if kind == 'product' else out / 'harness-work/obj', out / kind)}
    return paths, images


def historical(out, prior, arch, paths):
    reg = out / 'regression'
    reg.mkdir()
    save(reg / 'provenance.json', {'reference_commit': baseline.PIN,
         'candidate_commit': baseline.git('rev-parse', 'HEAD').decode().strip(),
         'comparison': 'Adopted Native MD5 PGO versus native Shell/Bitmap integration',
         'note': 'Historical version labels are harness aliases; this is not PGO adoption.'})
    common = ['--reference-exe', paths['C'], '--candidate-exe', paths['D'], '--arch', arch]
    for script, extra in (
            ('P12HistoricalBaseline.py', ['--root', out / 'extract', '--report', reg / 'historical.json', '--provenance', reg / 'provenance.json']),
            ('P12HistoricalRepair.py', ['--root', out / 'repair', '--report', reg / 'repair.json'])):
        subprocess.run([sys.executable, str(ROOT / 'tests' / script), *map(str, common + extra)], cwd=ROOT, check=True)
    pgo.full.historical(reg, prior / 'regression', {k: info(p) for k, p in paths.items()}, 'CD')


def compiler_replay(folder):
    proof = load(folder / 'commands.json')
    assert proof['mode'] == '23' and proof['config'] == 'Release'
    rows = []
    for path in sorted(folder.glob('*-CL.command.1.tlog')):
        raw = path.read_bytes()
        text = raw.decode('utf-16' if raw.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig')
        rows.extend(trial.parse(text, 'candidate', 'Release'))
    assert rows and rows == proof['rows']
    assert {trial.tokens(command, 'candidate', 'Release') for _, command in rows} == {'23'}


def verify(root, folder, arch):
    import P23ShellProductGui as gui
    prior, old, ref, qualified = reference(root, arch)
    n = load(folder / 'integration.json')
    assert n['status'] == 'PASS_FUNCTIONAL' and n['architecture'] == arch
    assert n['source'] == source_gate() and n['reference_report'] == info(prior / 'final.json')
    for kind in ('product', 'harness'):
        path = folder / kind / (md5_product.NAMES[arch] + '.exe' if kind == 'product' else 'NativeBatchHarness.exe')
        z = n['images'][kind]
        assert info(path) == z['file'] and trial.detailed_pe(path) == z['pe']
        assert z['pe']['resources'] == old['images'][kind]['pe']['resources'] and len(z['pe']['resources']) == 129
        assert set(z['dlls']) <= set(old['images'][kind]['dlls'])
        assert imports(path, arch) == z['full_imports']
        assert set(z['full_imports']) <= set(imports(ref[kind], arch))
        assert [d for d in z['full_imports'] if d.endswith('.dll')] == sorted(d.lower() for d in z['dlls'])
        proof = z['exclusion']
        assert proof['legacy_registry_obj_absent'] and proof['legacy_md5_obj_absent']
        assert proof['link_sha256'] == info(folder / kind / 'link-reference.txt')
        link = (folder / kind / 'link-reference.txt').read_text(encoding='utf-8')
        assert re.search(r'(?i)(?<!\S)/LTCG(?!\S)', link)
        assert '/GENPROFILE:' not in link.upper() and '/USEPROFILE:' not in link.upper()
        assert not re.search(r'(?i)(?<![a-z0-9_])(?:Registry|Md5|FolderDlg|HyperlinkStatic|Dib)\.obj(?![a-z0-9_])', link)
        assert proof['objects'] and not any(Path(p).stem.casefold() in LEGACY_OBJECTS for p in proof['objects'])
        assert {'batchdlg', 'settingsdlg', 'imgdecode', 'decodeps'} <= {Path(p).stem.casefold() for p in proof['objects']}
        assert proof['excluded_legacy_objects'] == list(LEGACY_OBJECTS)
        compiler_replay(folder / kind / ('compiler' if kind == 'product' else 'harness-compiler'))
    contract = folder / 'shell-contract'
    proof = n['shell_contract']
    assert proof == load(contract / 'proof.json')
    assert proof['exe'] == info(contract / 'NativeShellTest.exe')
    assert proof['imports'] == service.pe_imports(contract / 'NativeShellTest.exe', arch) == qualified['imports']
    assert proof['log'] == info(contract / 'contracts.log') == qualified['log']
    assert proof['contracts'] == service.verify_log((contract / 'contracts.log').read_bytes()) == qualified['contracts']
    assert not (contract / 'contracts.stderr').read_bytes()
    assert proof['source'] == info(contract / 'ShellProductionOracle.cpp')
    assert proof['project'] == info(contract / 'NativeShellTest.vcxproj')
    assert n['bitmap_contract'] == bitmap_replay(folder / 'bitmap-contract', arch)
    assert n['bitmap_gui'] == bitmap_gui.compare(folder / 'bitmap-C', folder / 'bitmap-D')
    for label in 'CD':
        lane = load(folder / ('bitmap-' + label) / bitmap_gui.REPORT)
        expected = info(ref['product']) if label == 'C' else n['images']['product']['file']
        assert {key: lane['executable'][key] for key in ('bytes', 'sha256')} == expected
    assert n['runtime']['C'] == n['runtime']['D'] == old['runtime']
    assert n['db']['C'] == n['db']['D'] == old['db']
    for label in 'CD':
        md5_product.strict_db(n['db'][label])
        for name, key in (('local-db-search-added-analysis.txt', 'search-added'),
                          ('local-db-search-restored-analysis.txt', 'search-restored')):
            f = folder / ('db-' + label) / name
            assert {'sha256': info(f)['sha256'], 'length': f.stat().st_size} == old['db']['local']['observations'][key]
        assert n['folders'][label] == load(folder / ('folder-' + label) / 'functional.json')
        gui.verify(n['folders'][label])
    assert n['folders']['C'] == n['folders']['D']
    assert n['gui']['C'] == n['gui']['D'] == old['gui']
    assert n['gui_stress']['C'] == n['gui_stress']['D'] == old['gui_stress']
    for label in 'CD':
        for sub, expected in [('gui-' + label + '/w1-n2', n['gui'][label]['w1-n2']),
                              ('gui-' + label + '/w1-n8', n['gui'][label]['w1-n8']),
                              ('gui-stress-' + label, n['gui_stress'][label])]:
            obs = load(folder / sub / 'batch-observation.json')
            assert obs['status'] == 'PASS' and obs['final_process_exit'] == 0
            assert obs['final_exports'] == expected['exports']
            assert set(obs['samples'][-1]['exports']) == set(obs['final_exports'])
            assert not obs['samples'][-1]['temporary_exports'] and not obs['samples'][-1]['temporary_reports']
            assert not obs['samples'][-1]['enumeration_errors']
    assert n['holdout']['C'] == n['holdout']['D'] == old['holdout']
    assert n['smoke'] == old['smoke']
    for label in 'CD':
        assert n['variants'][label] == info(folder / (label + '-variants.bin'))
        assert n['variants'][label] == old['variants']
    builds = {'C': info(ref['harness']), 'D': n['images']['harness']['file']}
    pgo.full.historical(folder / 'regression', prior / 'regression', builds, 'CD')
    ref_size = old['images']['product']['file']['bytes']
    cap = min(CAP[arch], ref_size * 11 // 10)
    assert n['size'] == {'reference': ref_size, 'candidate': n['images']['product']['file']['bytes'], 'cap': cap}
    assert n['size']['candidate'] <= cap and n['size_pass'] is True
    assert n['timing_status'] == 'NOT_RUN_PENDING_NEW_PGO_QUALIFICATION'
    assert n['visual_status'] == 'EXACT_BITMAP_IMAGE_PANE_FULL_UI_QUALIFICATION_PENDING'
    return n


def native(root, out, arch):
    import P23ShellProductGui as gui
    assert os.name == 'nt' and os.environ.get('GITHUB_ACTIONS') == 'true'
    assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    assert os.environ.get('RUNNER_ARCH', '').upper() == arch.upper() and not os.environ.get('VCPROFILE_PATH')
    assert out == ROOT / '_pgo_report', 'preserve the established absolute DB001 fixture path'
    out.mkdir(parents=True)
    n = {'status': 'RUNNING', 'architecture': arch}
    try:
        prior, old, ref, qualified = reference(root, arch)
        n.update(source=source_gate(), reference_report=info(prior / 'final.json'))
        n['shell_contract'] = contract_build(out / 'shell-contract', arch, qualified)
        n['bitmap_contract'] = bitmap_contract(out / 'bitmap-contract', arch)
        candidate, n['images'] = build(out, arch, old, ref)
        save(out / 'integration.json', n)
        products = {'C': ref['product'], 'D': candidate['product']}
        harnesses = {'C': ref['harness'], 'D': candidate['harness']}
        for k, e in products.items():
            bitmap_gui.run(e, out / ('bitmap-' + k), out / 'bitmap-fixtures')
        n['bitmap_gui'] = bitmap_gui.compare(out / 'bitmap-C', out / 'bitmap-D')
        save(out / 'integration.json', n)
        n['runtime'] = {k: trial.runtime(e, ROOT, out / ('runtime-' + k)) for k, e in products.items()}
        n['folders'] = {}
        for k, e in products.items():
            n['folders'][k] = gui.run(e, out / ('folder-' + k), out / 'folder-fixtures')
            save(out / 'integration.json', n)
        assert n['folders']['C'] == n['folders']['D']
        n['db'] = {}
        for k, e in products.items():
            n['db'][k] = md5_product.local_db(e, ROOT, out / 'db-isolated', out / ('db-' + k), arch)
            md5_product.strict_db(n['db'][k])
            assert n['db'][k] == old['db']
        n['gui'] = {k: pgo.product_check(e, ROOT, out / ('gui-' + k)) for k, e in products.items()}
        n['gui_stress'] = {k: pgo.product_work(e, ROOT, out / ('gui-stress-' + k), 128, 128) for k, e in products.items()}
        save(out / 'integration.json', n)
        inputs = out / 'holdout-input'
        assert pgo.expanded_fixture(inputs, pgo.HOLD_SEED, 2) == old['holdout']['inputs']
        n['holdout'] = {k: pgo.harness_work(e, inputs, out / ('holdout-' + k)) for k, e in harnesses.items()}
        n['smoke'] = pgo.smoke({'reference': harnesses['C'], 'candidate': harnesses['D']}, out / 'smoke')
        n['variants'] = {}
        for k, e in harnesses.items():
            dest = out / (k + '-variants.bin')
            cp = subprocess.run([str(e), '--signature-variants', str(dest)], capture_output=True, timeout=300)
            assert cp.returncode == 0
            n['variants'][k] = info(dest)
            assert n['variants'][k] == old['variants']
        historical(out, prior, arch, harnesses)
        ref_size = old['images']['product']['file']['bytes']
        n['size'] = {'reference': ref_size, 'candidate': n['images']['product']['file']['bytes'],
                     'cap': min(CAP[arch], ref_size * 11 // 10)}
        n['size_pass'] = n['size']['candidate'] <= n['size']['cap']
        n['timing_status'] = 'NOT_RUN_PENDING_NEW_PGO_QUALIFICATION'
        n['visual_status'] = 'EXACT_BITMAP_IMAGE_PANE_FULL_UI_QUALIFICATION_PENDING'
        n['status'] = 'PASS_FUNCTIONAL'
        save(out / 'integration.json', n)
        verify(root, out, arch)
        print('Native services product functional qualification ' + json.dumps({
            'architecture': arch, 'status': n['status'], 'size': n['size'],
            'product': n['images']['product']['file'], 'folders': len(n['folders']['D']['cases'])}), flush=True)
    except BaseException:
        n['status'] = 'FAIL'
        n['error'] = traceback.format_exc()
        raise
    finally:
        save(out / 'integration.json', n)


def cross(root, out):
    rows = {arch: verify(root, root / arch, arch) for arch in ARCHES}
    result = {'status': 'PASS_FUNCTIONAL', 'decision': 'NATIVE_SHELL_BITMAP_PRODUCT_INTEGRATION_QUALIFIED',
              'source': source_gate(), 'architectures': {}, 'errors': [],
              'remaining': ['fresh PGO and timing qualification',
                            'final full UI/DPI qualification']}
    for arch, n in rows.items():
        result['architectures'][arch] = {
            'native_report': info(root / arch / 'integration.json'), 'images': {k: v['file'] for k, v in n['images'].items()},
            'shell_contract_cases': n['shell_contract']['contracts']['cases'],
            'folder_cases': len(n['folders']['D']['cases']), 'db001': n['db']['D']['db001_status'],
            'resources': len(n['images']['product']['pe']['resources']), 'size': n['size'],
            'bitmap_gui': n['bitmap_gui'], 'bitmap_contract_records': n['bitmap_contract']['common']['records'],
            'excluded_objects': list(LEGACY_OBJECTS),
            'historical_cases': 7, 'repair_cases': 33, 'ycc_cases': n['smoke']['ycc_cases'],
            'signature_variants': n['variants']['D']['bytes'],
            'stress_exports': len(n['gui_stress']['D']['exports'])}
    assert rows['x64']['shell_contract']['log'] == rows['ARM64']['shell_contract']['log']
    assert rows['x64']['bitmap_contract']['stream'] == rows['ARM64']['bitmap_contract']['stream'] == BITMAP_STREAM
    save(out, result)
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    if sys.argv[1:] == ['--source-oracle']:
        print(json.dumps(source_gate()), flush=True)
    elif len(sys.argv) == 4 and sys.argv[1] == '--cross':
        cross(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
    else:
        parser = argparse.ArgumentParser()
        for key in ('inputs', 'out'):
            parser.add_argument('--' + key, type=Path, required=True)
        parser.add_argument('--arch', choices=ARCHES, required=True)
        args = parser.parse_args()
        native(args.inputs.resolve(), args.out.resolve(), args.arch)
