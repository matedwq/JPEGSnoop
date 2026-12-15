#!/usr/bin/env python3
"""Native application settings: real MFC persistence parity and explicit services."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from xml.sax.saxutils import escape

from P34NativeForensic import check_binary

ROOT = Path(__file__).resolve().parents[1]
PIN = 'a3b71686340c479512bf4e1a47ba5fc873fcc6d7'
LEGACY = ('SnoopConfig.cpp', 'SnoopConfig.h', 'stdafx.h', 'snoop.h', 'NativeRegistry.h')
WORKFLOW = '.github/workflows/native-configuration.yml'
FILES = tuple('source/native_app/' + p for p in (
    'Configuration.h', 'Configuration.cpp', 'Win32Configuration.h', 'Win32Configuration.cpp',
    'NativeConfiguration.vcxproj', 'CMakeLists.txt', 'README.md', 'Provenance.json')) + (
    'source/NativeRegistry.h', 'tests/P35NativeConfiguration.py', 'tests/P35ConfigurationTest.cpp',
    'tests/P35ConfigurationPortable.cpp', 'tests/P21RegistrySchema.inl', 'tests/P34NativeForensic.py', WORKFLOW)


def info(path):
    raw = Path(path).read_bytes()
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def source_manifest():
    provenance = json.loads((ROOT/'source/native_app/Provenance.json').read_text())
    assert provenance['schema'] == 1 and provenance['original_commit'] == PIN
    for name, expected in provenance['original_files'].items():
        raw = subprocess.check_output(['git', '-C', str(ROOT), 'show', PIN + ':source/' + name])
        assert expected == {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
    for name, expected in provenance['outputs'].items():
        assert info(ROOT/'source/native_app'/name) == expected
    return {p: info(ROOT / p) for p in FILES}


def frozen_sources():
    return {name: subprocess.check_output(['git', '-C', str(ROOT), 'show', PIN + ':source/' + name])
            for name in LEGACY}


def schema():
    raw = frozen_sources()['SnoopConfig.cpp'].decode('utf-8-sig')
    raw = raw[raw.index('void CSnoopConfig::RegistryStore()'):raw.index('void CSnoopConfig::RegistryLoadStr')]
    rows = re.findall(r'RegistryStore(Str|Bool|Uint)\(\s*_T\("([^"]+)"\),\s*(\w+)\);', raw)
    assert len(rows) == len({key for _, key, _ in rows}) == 36
    expected = ''.join(f'FIELD_{kind}(L"{key}", {field})\n' for kind, key, field in rows)
    assert (ROOT / 'tests/P21RegistrySchema.inl').read_text() == expected
    return rows


def verify_pair_log(raw):
    text = raw.decode('ascii'); lines = text.splitlines()
    cases = ['defaults', 'legacy_limit', 'legacy_equal', 'new_override', 'invalid_0',
             'invalid_129', 'invalid_4294967295', 'unicode_sentinels']
    assert [l[5:] for l in lines if l.startswith('CASE ')] == cases
    assert [l for l in lines if l.startswith('PASS ')] == [
        'PASS dirty_skip', 'PASS missing_max_mib_pair', 'PASS explicit_equal_units',
        'PASS zero_unlimited', 'PASS malformed_config', 'PASS access_denied',
        'PASS isolated_cleanup', 'PASS native_configuration_pair']
    assert [l[6:] for l in lines if l.startswith('STATE ')] == ['constructed', 'use_defaults_noop', 'coach_reset']
    observations = [l for l in lines if l.startswith('OBS ')]
    assert observations[:2] == ['OBS legacy_missing 1 731 731', 'OBS legacy_equal 1 731 731']
    assert observations[2] in ('OBS short_string 4100 rejected', 'OBS short_string 41000000 normalized')
    assert observations[3:] == ['OBS embedded_nul 4100000042000000 rejected', 'OBS wrong_type 2a000000 rejected']
    rows = schema()
    expected = [(key.replace('\\\\', '\\').encode('utf-16-le').hex(), 'SZ' if kind == 'Str' else 'DWORD')
                for kind, key, _ in rows]
    for case in cases:
        start = lines.index('CASE ' + case) + 1
        actual = []
        for line in lines[start:start + 36]:
            key, kind, value = line.split()
            data = bytes.fromhex(value)
            assert (kind == 'DWORD' and len(data) == 4) or (kind == 'SZ' and len(data) >= 2 and len(data) % 2 == 0 and data[-2:] == b'\0\0')
            if kind == 'SZ': data[:-2].decode('utf-16-le')
            actual.append((key, kind))
        assert actual == expected
    states = []
    for label in ('constructed', 'use_defaults_noop', 'coach_reset'):
        start = lines.index('STATE ' + label) + 1
        values = []
        for line in lines[start:]:
            if line.startswith(('STATE ', 'CASE ')): break
            key, separator, value = line.partition(' ')
            assert separator and key and key not in [k for k, _ in values]
            values.append((key, value))
        assert len(values) == 61 and [key for key, _ in values[:36]] == [field for _, _, field in rows]
        states.append(dict(values))
    assert states[0]['bDirty'] == '1' and states[0]['eCmdLineOffset'] == '0'
    assert states[1]['bDirty'] == '0' and states[1]['nBatchWorkers'] == '17' and states[1]['bCoachDecodeIdct'] == '0'
    assert states[2]['bDirty'] == '1' and states[2]['bCoachDecodeIdct'] == '1'
    return {'cases': 8, 'stored_values': 288, 'states': 3, 'state_fields': 61,
            'migration_and_failure_checks': 8, 'short_string': observations[2]}


def verify_portable(raw):
    lines = raw.decode('ascii').splitlines()
    assert sum(line.startswith('CASE ') for line in lines) == 294
    assert [line for line in lines if line.startswith('PASS ')] == [
        'PASS explicit_environment_and_noop_defaults', 'PASS preserved_release_write_failure_contract',
        'PASS explicit_required_environment', 'PASS portable_configuration 294']
    return {'round_trips': 294, 'fields': 36, 'explicit_dependency_groups': 3}


def execute(command, log, timeout=300):
    result = subprocess.run([str(v) for v in command], capture_output=True, timeout=timeout)
    log = Path(log); log.parent.mkdir(parents=True, exist_ok=True)
    log.write_bytes(result.stdout); log.with_suffix(log.suffix + '.stderr').write_bytes(result.stderr)
    assert result.returncode == 0, (result.returncode, str(log), command)
    return result.stdout


def native_build(folder, arch, sanitize):
    folder.mkdir()
    objects = folder / 'objects'; objects.mkdir()
    commands = []
    windows = os.name == 'nt'
    if windows:
        assert os.environ['VSCMD_ARG_TGT_ARCH'].lower() in (arch.lower(), 'amd64' if arch == 'x64' else arch.lower())
        assert not sanitize
        archive = folder / 'JpegsnoopNativeConfiguration.lib'
        cmd = ['msbuild', ROOT/'source/native_app/NativeConfiguration.vcxproj', '/m:2', '/p:Configuration=Release',
               '/p:Platform=' + arch, '/p:OutDir=' + str(folder) + os.sep, '/p:IntDir=' + str(objects) + os.sep, '/v:normal']
        commands.append(cmd); execute(cmd, folder/'build.log')
        common = ['cl', '/nologo', '/std:c++23', '/O2', '/EHsc', '/MT', '/W4', '/WX', '/utf-8',
                  '/DNDEBUG', '/DUNICODE', '/D_UNICODE', '/DNOMINMAX', '/I' + str(ROOT/'source')]
    else:
        assert sanitize and arch == 'x64'
        archive = folder / 'libJpegsnoopNativeConfiguration.a'
        common = ['g++', '-std=c++23', '-O2', '-Wall', '-Wextra', '-Werror', '-DNDEBUG',
                  '-fsanitize=undefined', '-fno-sanitize-recover=undefined']
        obj = objects/'Configuration.o'
        cmd = [*common, '-c', ROOT/'source/native_app/Configuration.cpp', '-o', obj]
        commands.append(cmd); execute(cmd, folder/'build.log')
        cmd = ['ar', 'rcs', archive, obj]
        commands.append(cmd); execute(cmd, folder/'archive.log')
    executables = {}
    for name in ('Portable', 'Test') if windows else ('Portable',):
        source = ROOT/('tests/P35Configuration' + name + '.cpp')
        target = folder/('Configuration' + name + ('.exe' if windows else ''))
        if windows:
            cmd = [*common, '/DP35_NATIVE', source, archive, '/Fo' + str(objects/(name+'.obj')), '/Fe' + str(target),
                   '/link', '/SUBSYSTEM:CONSOLE', 'advapi32.lib', 'shell32.lib', 'shlwapi.lib', 'user32.lib']
        else: cmd = [*common, source, archive, '-o', target]
        commands.append(cmd); execute(cmd, folder/('build-' + name + '.log'))
        executables[name] = target
    details = {'archive': {'name': archive.name, **info(archive)}, 'binaries': {},
               'commands': [[str(v) for v in cmd] for cmd in commands], 'ubsan': sanitize}
    for name, path in executables.items():
        dlls = check_binary(path, arch, windows)
        if windows:
            assert not any(re.match(r'(mfc|atl|msvc[pr]|vcruntime|ucrtbase|api-ms-win-crt-)', value) for value in dlls)
            if name == 'Portable': assert dlls == ['kernel32.dll']
        details['binaries'][name] = {'name': path.name, **info(path), 'imports': dlls}
    if windows:
        text = (folder/'build.log').read_text(errors='replace') + (folder/'build.log.stderr').read_text(errors='replace')
        assert not re.search(r'[\\/]include[\\/](?:afx|atl)\w*\.h', text, re.I), 'native archive included MFC/ATL'
    return executables, details


def legacy_build(folder, arch):
    folder.mkdir()
    snapshot = folder/'source'; snapshot.mkdir()
    frozen = frozen_sources()
    for name, raw in frozen.items(): (snapshot/name).write_bytes(raw)
    sources = [snapshot/'SnoopConfig.cpp', ROOT/'tests/P35ConfigurationTest.cpp']
    items = ''.join('<ClCompile Include="' + escape(str(path)) + '"/>' for path in sources)
    project = f'''<?xml version="1.0" encoding="utf-8"?>
<Project DefaultTargets="Build" xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
<ItemGroup Label="ProjectConfigurations"><ProjectConfiguration Include="Release|{arch}"><Configuration>Release</Configuration><Platform>{arch}</Platform></ProjectConfiguration></ItemGroup>
<PropertyGroup Label="Globals"><ProjectGuid>{{C0FC939F-72EE-477B-B6E7-630DCFF66513}}</ProjectGuid><WindowsTargetPlatformVersion>10.0</WindowsTargetPlatformVersion></PropertyGroup>
<Import Project="$(VCTargetsPath)\\Microsoft.Cpp.Default.props"/>
<PropertyGroup Label="Configuration"><ConfigurationType>Application</ConfigurationType><PlatformToolset>v145</PlatformToolset><UseOfMfc>Static</UseOfMfc><CharacterSet>Unicode</CharacterSet><UseDebugLibraries>false</UseDebugLibraries></PropertyGroup>
<Import Project="$(VCTargetsPath)\\Microsoft.Cpp.props"/>
<PropertyGroup><OutDir>$(ProjectDir)</OutDir><IntDir>$(ProjectDir)objects\\</IntDir><TargetName>ConfigurationLegacy</TargetName></PropertyGroup>
<ItemDefinitionGroup><ClCompile><PrecompiledHeader>NotUsing</PrecompiledHeader><RuntimeLibrary>MultiThreaded</RuntimeLibrary><LanguageStandard>stdcpp23</LanguageStandard><Optimization>MaxSpeed</Optimization><ExceptionHandling>Sync</ExceptionHandling><PreprocessorDefinitions>NDEBUG;_CONSOLE;UNICODE;_UNICODE;%(PreprocessorDefinitions)</PreprocessorDefinitions><AdditionalIncludeDirectories>{escape(str(snapshot))};{escape(str(ROOT/'tests'))};%(AdditionalIncludeDirectories)</AdditionalIncludeDirectories><AdditionalOptions>/utf-8 %(AdditionalOptions)</AdditionalOptions></ClCompile><Link><SubSystem>Console</SubSystem><AdditionalDependencies>Shlwapi.lib;Shell32.lib;Advapi32.lib;%(AdditionalDependencies)</AdditionalDependencies></Link></ItemDefinitionGroup>
<ItemGroup>{items}</ItemGroup><Import Project="$(VCTargetsPath)\\Microsoft.Cpp.targets"/>
</Project>'''
    project_path = folder/'Legacy.vcxproj'; project_path.write_text(project, encoding='utf-8')
    command = ['msbuild', project_path, '/m:2', '/p:Configuration=Release', '/p:Platform=' + arch, '/v:normal']
    execute(command, folder/'build.log')
    binary = folder/'ConfigurationLegacy.exe'
    for name, raw in frozen.items(): assert (snapshot/name).read_bytes() == raw
    return binary, {'pin': PIN, 'sources': {name: info(snapshot/name) for name in frozen},
                    'binary': {'name': binary.name, **info(binary)},
                    'imports': check_binary(binary, arch, True), 'command': [str(v) for v in command]}


def verify(folder):
    report = json.loads((folder/'report.json').read_text())
    assert report['status'] == 'PASS_NATIVE_CONFIGURATION' and report['source'] == source_manifest()
    native = folder/'native'; windows = report['os'] == 'nt'
    details = report['native']; row = details['archive']; archive = native/row['name']
    assert info(archive) == {k: row[k] for k in ('bytes', 'sha256')}
    for name, row in details['binaries'].items():
        path = native/row['name']; assert info(path) == {k: row[k] for k in ('bytes', 'sha256')}
        assert check_binary(path, report['arch'], windows) == row['imports']
        if windows: assert not any(re.match(r'(mfc|atl|msvc[pr]|vcruntime|ucrtbase|api-ms-win-crt-)', value) for value in row['imports'])
    assert info(native/'portable.log') == report['portable_log']
    assert not (native/'portable.log.stderr').read_bytes()
    assert verify_portable((native/'portable.log').read_bytes()) == report['portable']
    assert details['ubsan'] == (not windows)
    if windows:
        old = folder/'legacy'; data = report['legacy']; assert data['pin'] == PIN
        for name, raw in frozen_sources().items():
            assert (old/'source'/name).read_bytes() == raw and info(old/'source'/name) == data['sources'][name]
        assert info(old/data['binary']['name']) == {key: data['binary'][key] for key in ('bytes', 'sha256')}
        assert check_binary(old/data['binary']['name'], report['arch'], True) == data['imports']
        raw = (native/'paired.log').read_bytes()
        assert raw == (old/'paired.log').read_bytes()
        assert report['paired_log'] == info(native/'paired.log') and report['paired'] == verify_pair_log(raw)
        assert not (native/'paired.log.stderr').read_bytes() and not (old/'paired.log.stderr').read_bytes()
    for path in folder.rglob('*.log'):
        assert 'runtime error:' not in path.read_text(errors='replace')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--arch', choices=('x64', 'ARM64'), default='x64')
    parser.add_argument('--sanitize', action='store_true')
    parser.add_argument('--cross', type=Path, nargs='+')
    parser.add_argument('--verify', type=Path)
    args = parser.parse_args()
    if args.cross:
        reports = [verify(path) for path in args.cross]
        assert len(reports) == 3
        first = reports[0]
        for report in reports[1:]:
            for key in ('source', 'revision', 'portable', 'portable_log'): assert report[key] == first[key], key
        windows = [r for r in reports if r['os'] == 'nt']
        assert {r['arch'] for r in windows} == {'x64', 'ARM64'} and len(windows) == 2
        assert windows[0]['paired_log'] == windows[1]['paired_log'] and windows[0]['paired'] == windows[1]['paired']
        result = {'status': 'PASS_EXACT_CONFIGURATION_CROSS', 'revision': first['revision'], 'portable': first['portable'],
                  'portable_log': first['portable_log'], 'paired': windows[0]['paired'], 'paired_log': windows[0]['paired_log']}
        assert args.out; save(args.out, result); print(json.dumps(result)); return
    if args.verify:
        report = verify(args.verify); print(json.dumps({'status': report['status'], 'arch': report['arch']})); return
    assert args.out
    folder = args.out.resolve(); folder.mkdir(parents=True, exist_ok=False)
    report = {'status': 'FAIL', 'os': os.name, 'arch': args.arch, 'source': source_manifest(),
              'revision': subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], text=True).strip()}
    try:
        schema()
        executables, report['native'] = native_build(folder/'native', args.arch, args.sanitize)
        raw = execute([executables['Portable']], folder/'native/portable.log', 120)
        report['portable'] = verify_portable(raw); report['portable_log'] = info(folder/'native/portable.log')
        if os.name == 'nt':
            legacy, report['legacy'] = legacy_build(folder/'legacy', args.arch)
            native_raw = execute([executables['Test']], folder/'native/paired.log', 120)
            legacy_raw = execute([legacy], folder/'legacy/paired.log', 120)
            report['paired'] = verify_pair_log(native_raw); assert native_raw == legacy_raw, 'full MFC/native configuration stream differs'
            report['paired_log'] = info(folder/'native/paired.log')
        assert source_manifest() == report['source']
        report['status'] = 'PASS_NATIVE_CONFIGURATION'; save(folder/'report.json', report); verify(folder)
    except Exception as error:
        report['status'] = 'FAIL'; report['error'] = repr(error); raise
    finally: save(folder/'report.json', report)
    print(json.dumps({'status': report['status'], 'portable': report['portable'], 'paired': report.get('paired')}))


if __name__ == '__main__': main()
