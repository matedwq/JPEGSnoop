"""P2.3b standalone Win32 Shell/Links qualification; no product integration.

Pin and replay the completed P2.3a evidence, compile only the service trial,
exercise offline API contracts and actual old-style folder dialogs, then replay
the native artifacts independently. Never activate a real external link.
"""
import argparse
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import traceback
from pathlib import Path
from xml.sax.saxutils import escape

import P23ShellLinksBaseline as baseline

ROOT = Path(__file__).resolve().parents[1]
PIN = '48682659ebc98d1992c04695587c462c265d30a2'
RUN = 49564382470
VERDICT = {'bytes': 32521, 'sha256': '22f51ea4c1ae42e9af86864129a65504a0169a90e21b767ee98586156c27b79f'}
REPORTS = {
    'x64': {'bytes': 32185, 'sha256': '5c1fc4d04ac5557bdcf672b39bae50812bf1ad87fc17219e4241c17776383632'},
    'ARM64': {'bytes': 32187, 'sha256': 'f0236c8f3b07625ef86c9184e0c6464a6926be7d2af8443f43fc6bffcff2d7a3'},
}
SOURCES = ('tests/P23NativeShell.h', 'tests/P23NativeShellTest.cpp', 'tests/P23NativeShell.py')
CHANGED = set(SOURCES) | {'.github/workflows/native-cpp23-stable-toolset.yml',
                          'docs/NATIVE_MODERNIZATION_1.8.6.9.md'}
CASES = ('batch_preset', 'database_preset', 'initial_callback_unicode',
         'empty_initial_no_selection', 'owned_callback_strings', 'aliased_initial_output',
         'reentrant_call_isolation', 'cancel_preserves_output', 'unicode_and_unc_paths',
         'max_path_terminated_boundary', 'decode_false_preserves_output',
         'decode_empty_preserves_output', 'decode_unterminated_preserves_output',
         'decode_exception_releases_pidl', 'embedded_nul_folder_rejected',
         'required_backend_validation', 'literal_link_dispatch',
         'launch_error_success_boundaries', 'invalid_link_no_dispatch',
         'real_unicode_pidl_roundtrip')
GUI_CASES = ('batch-unicode-cancel', 'batch-spaces-cancel', 'batch-latin-cancel',
             'batch-unicode-accept', 'batch-spaces-accept', 'batch-latin-accept',
             'batch-empty-cancel', 'settings-cancel')
BASE_CASES = {f'batch-{key}-{action}': 'PASS'
              for key in ('src', 'dst', 'extract') for action in ('cancel', 'accept-initial')}
BASE_CASES['settings-db-cancel'] = 'PASS'


def info(path):
    raw = path.read_bytes()
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True), encoding='utf-8')


def source_gate():
    inventory = baseline.inventory()
    changed = set(baseline.git('diff', '--name-only', '-z', PIN, 'HEAD').decode().strip('\0').split('\0'))
    assert changed == CHANGED, ('unexpected stage changes', sorted(changed))
    assert not baseline.git('status', '--porcelain', '--untracked-files=no', '--', *CHANGED)
    hashes = {}
    for path in SOURCES:
        raw = baseline.git('show', 'HEAD:' + path)
        assert raw.replace(b'\r\n', b'\n') == (ROOT / path).read_bytes().replace(b'\r\n', b'\n')
        hashes[path] = hashlib.sha256(raw).hexdigest()
    doc = 'docs/NATIVE_MODERNIZATION_1.8.6.9.md'
    assert baseline.git('show', 'HEAD:' + doc).startswith(baseline.git('show', PIN + ':' + doc))
    assert len(CASES) >= 15 and len(CASES) == len(set(CASES))
    return {'pin': PIN, 'baseline_run': RUN, 'baseline_verdict': VERDICT,
            'production_tree_sha256': inventory['production_tree_sha256'],
            'production_blobs': len(inventory['production_blobs']), 'trial_blobs': hashes}


def reference(root):
    verdict = root / 'verdict/comparison.json'
    assert info(verdict) == VERDICT
    q = load(verdict)
    assert q['status'] == 'PASS' and q['decision'] == 'NATIVE_SHELL_LINKS_BASELINE_READY' and not q['errors']
    assert q['source']['inventory'] == baseline.inventory()
    assert q['source']['pin'] == baseline.PIN and q['source']['md5_run'] == baseline.RUN
    assert q['source']['md5_verdict'] == {
        'bytes': len(baseline.FINAL_BYTES), 'sha256': hashlib.sha256(baseline.FINAL_BYTES).hexdigest()}
    assert set(q['architectures']) == set(REPORTS)
    for arch in REPORTS:
        folder = root / ('baseline-' + arch)
        n = load(folder / 'native.json')
        assert info(folder / 'native.json') == REPORTS[arch] == q['architectures'][arch]['native_report']
        assert n['status'] == 'PASS' and n['architecture'] == arch and n['source'] == q['source']
        assert n['images'] == q['architectures'][arch]['images'] == baseline.FINAL['architectures'][arch]['images']
        assert n['gui'] == load(folder / 'gui/gui.json') == q['architectures'][arch]['gui']
        assert n['gui']['status'] == 'PASS' and n['gui']['cases'] == BASE_CASES
    assert q['architectures']['x64']['gui'] == q['architectures']['ARM64']['gui']
    return {'run': RUN, 'verdict': VERDICT, 'native_reports': REPORTS,
            'gui_cases_per_architecture': len(BASE_CASES),
            'adopted_images': {a: q['architectures'][a]['images'] for a in REPORTS}}


def project_text(arch):
    source = escape(str(ROOT / SOURCES[1]))
    return rf'''<?xml version="1.0" encoding="utf-8"?>
<Project DefaultTargets="Build" xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
<ItemGroup Label="ProjectConfigurations"><ProjectConfiguration Include="Release|{arch}"><Configuration>Release</Configuration><Platform>{arch}</Platform></ProjectConfiguration></ItemGroup>
<PropertyGroup Label="Globals"><ProjectGuid>{{DBB21D5D-B39F-4869-9F9A-E85585771368}}</ProjectGuid><WindowsTargetPlatformVersion>10.0</WindowsTargetPlatformVersion></PropertyGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.Default.props"/>
<PropertyGroup Label="Configuration"><ConfigurationType>Application</ConfigurationType><PlatformToolset>v145</PlatformToolset><UseOfMfc>false</UseOfMfc><UseDebugLibraries>false</UseDebugLibraries><CharacterSet>Unicode</CharacterSet></PropertyGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.props"/>
<PropertyGroup><OutDir>$(ProjectDir)</OutDir><IntDir>$(ProjectDir)obj\</IntDir><TargetName>NativeShellTest</TargetName></PropertyGroup>
<ItemDefinitionGroup><ClCompile><PrecompiledHeader>NotUsing</PrecompiledHeader><RuntimeLibrary>MultiThreaded</RuntimeLibrary><LanguageStandard>stdcpp23</LanguageStandard><Optimization>MaxSpeed</Optimization><ExceptionHandling>Sync</ExceptionHandling><WarningLevel>Level4</WarningLevel><TreatWarningAsError>true</TreatWarningAsError><PreprocessorDefinitions>NDEBUG;_CONSOLE;UNICODE;_UNICODE;%(PreprocessorDefinitions)</PreprocessorDefinitions><AdditionalOptions>/utf-8 /permissive- /Zc:__cplusplus %(AdditionalOptions)</AdditionalOptions></ClCompile><Link><SubSystem>Console</SubSystem><GenerateDebugInformation>false</GenerateDebugInformation><AdditionalDependencies>Shell32.lib;Ole32.lib;User32.lib;%(AdditionalDependencies)</AdditionalDependencies></Link></ItemDefinitionGroup>
<ItemGroup><ClCompile Include="{source}"/></ItemGroup>
<Import Project="$(VCTargetsPath)\Microsoft.Cpp.targets"/>
</Project>'''


def pe_imports(path, arch):
    """Read the actual PE on both native and replay jobs; no dumpbin dependency."""
    raw = path.read_bytes()
    assert raw[:2] == b'MZ'
    pe = struct.unpack_from('<I', raw, 0x3c)[0]
    assert raw[pe:pe + 4] == b'PE\0\0'
    machine, count = struct.unpack_from('<HH', raw, pe + 4)
    assert machine == {'x64': 0x8664, 'ARM64': 0xaa64}[arch]
    opt = pe + 24
    assert struct.unpack_from('<H', raw, opt)[0] == 0x20b
    assert struct.unpack_from('<H', raw, opt + 68)[0] == 3  # Console subsystem.
    size = struct.unpack_from('<H', raw, pe + 20)[0]
    assert struct.unpack_from('<I', raw, opt + 108)[0] >= 14
    sections = [struct.unpack_from('<IIII', raw, opt + size + i * 40 + 8) for i in range(count)]

    def offset(rva, length):
        for _, va, n, start in sections:
            delta = rva - va
            if 0 <= delta and delta + length <= n and start + delta + length <= len(raw):
                return start + delta
        raise AssertionError(('unmapped PE range', rva, length))

    assert struct.unpack_from('<II', raw, opt + 112 + 13 * 8) == (0, 0), 'unexpected delay import'
    rva, length = struct.unpack_from('<II', raw, opt + 112 + 8)
    assert rva and length >= 20
    start = offset(rva, length)
    names = []
    terminated = False
    for pos in range(start, start + length - 19, 20):
        descriptor = struct.unpack_from('<IIIII', raw, pos)
        if descriptor == (0, 0, 0, 0, 0):
            terminated = True
            break
        name_at = offset(descriptor[3], 1)
        end = raw.find(b'\0', name_at, name_at + 256)
        assert end != -1
        names.append(raw[name_at:end].decode('ascii').lower())
    assert terminated and names and len(names) == len(set(names))
    allowed = {'kernel32.dll', 'user32.dll', 'shell32.dll', 'ole32.dll', 'advapi32.dll',
               'gdi32.dll', 'comdlg32.dll', 'comctl32.dll', 'shlwapi.dll', 'oleaut32.dll'}
    assert set(names) <= allowed, ('unexpected runtime dependency', names)
    return sorted(names)


def verify_log(raw):
    expected = ''.join('PASS ' + case + '\n' for case in CASES) + 'PASS native_shell_service\n'
    assert raw.decode('ascii').replace('\r\n', '\n') == expected
    return {'cases': len(CASES), 'case_names': list(CASES)}


def gui(exe, out):
    import P122RuntimeBaseline as g

    out.mkdir(parents=True)
    targets = {k: out / v for k, v in [('unicode', 'input_Тест_数据'),
                                      ('spaces', 'folder with spaces'), ('latin', 'recovered_é')]}
    for path in targets.values():
        path.mkdir()
    report = {'status': 'RUNNING', 'cases': {}, 'observations': {}}
    schedule = [(f'batch-{key}-{action}', 'batch', str(path), action)
                for action in ('cancel', 'accept') for key, path in targets.items()]
    schedule += [('batch-empty-cancel', 'batch', '', 'cancel'), ('settings-cancel', 'settings', '', 'cancel')]
    assert tuple(row[0] for row in schedule) == GUI_CASES
    proc = None
    try:
        for name, kind, initial, action in schedule:
            save(out / (name + '.request.json'), {'kind': kind, 'initial': initial, 'action': action})
            proc = subprocess.Popen([str(exe), '--browse', kind, initial], cwd=out,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            def windows():
                assert proc.poll() is None, ('probe exited early', proc.returncode)
                return [w for w in g.owned(proc.pid) if g.visible(w)]

            def controls(w):
                # Do not read geometry while Shell creates/destroys child windows.
                return [c for c in g.collect(g.enumchild, w) if g.visible(c)]

            def locate():
                prompt = ('Select input image folder' if kind == 'batch'
                          else 'Please select folder for User Database')
                for w in windows():
                    if g.txt(g.klass, w) != '#32770':
                        continue
                    children = controls(w)
                    if (any(g.txt(g.klass, c).lower() == 'systreeview32' for c in children)
                            and any(prompt in g.child_text(c) for c in children)):
                        return w
                return None

            picker = g.wait(locate, name + ' old-style picker', 45)
            g.message(picker, 0)  # Service callback/initialization has returned.
            owner = g.wait(lambda: next((w for w in windows()
                                       if g.txt(g.title, w) == 'P2.3b Native Shell Probe'), None),
                           name + ' owner', 20)
            if kind == 'settings':
                assert not g.enabled(owner), 'Settings owner must be disabled during the modal dialog'
            wanted = 1 if action == 'accept' else 2

            def button():
                return next((c for c in controls(picker) if g.controlid(c) == wanted
                             and g.txt(g.klass, c).lower() == 'button' and g.enabled(c)), None)

            target = g.wait(button, name + ' enabled button', 30)
            assert g.post(target, 0x00F5, 0, 0)
            stdout, stderr = proc.communicate(timeout=30)
            (out / (name + '.stdout')).write_bytes(stdout)
            (out / (name + '.stderr')).write_bytes(stderr)
            assert proc.returncode == 0 and not stderr, (name, proc.returncode, stderr)
            row = json.loads(stdout.decode('utf-8'))
            assert row == {'kind': kind, 'status': 'selected' if action == 'accept' else 'cancelled',
                           'path': initial if action == 'accept' else '', 'owner_restored': True}, (name, row)
            report['cases'][name] = 'PASS'
            report['observations'][name] = {'kind': kind, 'status': row['status'],
                                            'path_exact': True, 'owner_restored': row['owner_restored']}
            proc = None
        assert all(not any(path.iterdir()) for path in targets.values())
        report['status'] = 'PASS'
        return report
    except BaseException:
        report['status'] = 'FAIL'
        report['error'] = traceback.format_exc()
        raise
    finally:
        if proc is not None:
            if proc.poll() is None:
                try:
                    report['visible_windows_on_failure'] = [
                        {'class': g.txt(g.klass, w), 'title': g.txt(g.title, w)} for w in g.owned(proc.pid)]
                except Exception:
                    report['window_diagnostic_error'] = traceback.format_exc()
                finally:
                    proc.kill()
            stdout, stderr = proc.communicate(timeout=10)
            (out / 'failure.stdout').write_bytes(stdout)
            (out / 'failure.stderr').write_bytes(stderr)
        save(out / 'gui.json', report)


def native(root, out, arch):
    assert os.name == 'nt' and os.environ.get('GITHUB_ACTIONS') == 'true'
    assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    assert os.environ.get('RUNNER_ARCH', '').upper() == arch.upper()
    out.mkdir(parents=True)
    result = {'status': 'RUNNING', 'architecture': arch}
    try:
        result.update(source=source_gate(), reference=reference(root))
        project = out / 'NativeShellTest.vcxproj'
        project.write_text(project_text(arch), encoding='utf-8')
        with (out / 'build.log').open('wb') as log:
            subprocess.run(['msbuild', str(project), '/m', '/p:Configuration=Release',
                            '/p:Platform=' + arch, '/v:minimal'], cwd=ROOT,
                           stdout=log, stderr=subprocess.STDOUT, check=True, timeout=300)
        exe = out / 'NativeShellTest.exe'
        result['exe'] = info(exe)
        result['imports'] = pe_imports(exe, arch)
        cp = subprocess.run([str(exe)], cwd=out, capture_output=True, timeout=120)
        (out / 'contracts.log').write_bytes(cp.stdout)
        (out / 'contracts.stderr').write_bytes(cp.stderr)
        assert cp.returncode == 0 and not cp.stderr, (cp.returncode, cp.stderr)
        result['contracts'] = verify_log(cp.stdout)
        result['log'] = info(out / 'contracts.log')
        result['gui'] = gui(exe, out / 'gui')
        result['project'] = info(project)
        assert info(exe) == result['exe']
        assert source_gate() == result['source'] and reference(root) == result['reference']
        result['status'] = 'PASS'
        print('P2.3b native Shell service ' + json.dumps(result), flush=True)
    except BaseException:
        result['status'] = 'FAIL'
        result['error'] = traceback.format_exc()
        raise
    finally:
        save(out / 'native.json', result)


def cross(root, out):
    source, old = source_gate(), reference(root)
    rows = {}
    for arch in REPORTS:
        folder = root / arch
        n = load(folder / 'native.json')
        assert n['status'] == 'PASS' and n['architecture'] == arch
        assert n['source'] == source and n['reference'] == old
        assert n['exe'] == info(folder / 'NativeShellTest.exe')
        assert n['imports'] == pe_imports(folder / 'NativeShellTest.exe', arch)
        assert n['log'] == info(folder / 'contracts.log')
        assert n['contracts'] == verify_log((folder / 'contracts.log').read_bytes())
        assert not (folder / 'contracts.stderr').read_bytes()
        assert n['project'] == info(folder / 'NativeShellTest.vcxproj')
        assert n['gui'] == load(folder / 'gui/gui.json') and n['gui']['status'] == 'PASS'
        assert n['gui']['cases'] == {case: 'PASS' for case in GUI_CASES}
        assert set(n['gui']['observations']) == set(GUI_CASES)
        fixture_parents = set()
        for case in GUI_CASES:
            actual = json.loads((folder / 'gui' / (case + '.stdout')).read_text(encoding='utf-8'))
            request = load(folder / 'gui' / (case + '.request.json'))
            assert not (folder / 'gui' / (case + '.stderr')).read_bytes()
            kind = 'settings' if case == 'settings-cancel' else 'batch'
            action = case.split('-')[-1]
            assert request['kind'] == kind and request['action'] == action
            assert set(request) == {'kind', 'initial', 'action'}
            if case not in ('batch-empty-cancel', 'settings-cancel'):
                suffix = {'unicode': 'input_Тест_数据', 'spaces': 'folder with spaces', 'latin': 'recovered_é'}[case.split('-')[1]]
                assert request['initial'].endswith('\\' + suffix)
                fixture_parents.add(request['initial'].rsplit('\\', 1)[0])
            else:
                assert request['initial'] == ''
            expected = {'kind': kind, 'status': 'selected' if action == 'accept' else 'cancelled',
                        'path': request['initial'] if action == 'accept' else '', 'owner_restored': True}
            assert actual == expected, (case, actual, expected)
            assert n['gui']['observations'][case] == {
                'kind': kind, 'status': expected['status'], 'path_exact': True, 'owner_restored': True}
        assert len(fixture_parents) == 1
        rows[arch] = n
    assert (root / 'x64/contracts.log').read_bytes() == (root / 'ARM64/contracts.log').read_bytes()
    assert rows['x64']['gui'] == rows['ARM64']['gui']
    result = {'status': 'PASS', 'decision': 'NATIVE_SHELL_SERVICE_INTEGRATION_ELIGIBLE',
              'source': source, 'reference': old, 'architectures': rows, 'errors': []}
    save(out, result)
    print('P2.3b Shell service cross ' + json.dumps({
        'status': result['status'], 'decision': result['decision'],
        'contract_cases_per_architecture': len(CASES), 'gui_cases_per_architecture': len(GUI_CASES),
        'production_blobs_unchanged': source['production_blobs'],
        'test_images': {a: rows[a]['exe'] for a in rows}}), flush=True)


if __name__ == '__main__':
    if sys.argv[1:] == ['--source-oracle']:
        print('P2.3b source oracle ' + json.dumps(source_gate()), flush=True)
    elif len(sys.argv) == 4 and sys.argv[1] == '--cross':
        cross(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
    else:
        parser = argparse.ArgumentParser()
        for key in ('inputs', 'out'):
            parser.add_argument('--' + key, type=Path, required=True)
        parser.add_argument('--arch', choices=tuple(REPORTS), required=True)
        args = parser.parse_args()
        native(args.inputs.resolve(), args.out.resolve(), args.arch)
