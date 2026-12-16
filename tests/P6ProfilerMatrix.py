#!/usr/bin/env python3
"""A fixed source-bound x64 counter-width / PATH diagnostic, never qualification.

The unchanged 940 product is compiled once and linked four times. All executable
and instruction descriptors are sealed before any product process. The ordinary
UI lifecycle is copied from the retained diagnostic with declared adapters only.
"""
from __future__ import annotations
import argparse
import ast
import copy
import ctypes as C
from ctypes import wintypes as W
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import struct
import subprocess
import sys
import time
import traceback
import zipfile

import P6ProfilerDiagnostic as retained
from P6ProfilerDiagnostic import (
    identity, file_info, load, save, manifest, command, download, pe, version,
    native_api, process_times, start_sampler, diagnostic_log, window_identity,
    checked_window_owner, live_windows, verify_scene_lifecycle, desktop_proof,
)

ROOT = Path(__file__).resolve().parents[1]
PLAN_FILE = ROOT / 'tests/P6ProfilerMatrixPlan.json'
NEW_PATHS = (
    '.github/workflows/p6-profiler-matrix.yml',
    'docs/P6_PROFILER_MATRIX_DIAGNOSTIC.md',
    'tests/P6ProfilerMatrix.py', 'tests/P6ProfilerMatrixPlan.json',
    'tests/P6ProfilerMatrixSampler.cpp', 'tests/p6_profiler_matrix/CMakeLists.txt',
)
FIXED_NAMES = ('counter32-path', 'counter64-path', 'counter32-nopath', 'counter64-nopath')
REGISTERS = ('rax', 'rbx', 'rcx', 'rdx', 'rsi', 'rdi', 'rbp', 'rsp', 'r8', 'r9', 'r10', 'r11', 'r12', 'r13', 'r14', 'r15', 'rip')
PRODUCT = '94077311ba485d235407f681093cbe6f2c3679c4'
SUPPORT = '89c45c8689b9b0f9f4f5890bdb85c48801425552'


def canonical(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False) + '\n').encode('ascii')


def git(*arguments):
    return subprocess.check_output(['git', *arguments], cwd=ROOT, text=True).strip()


def plan():
    p = load(PLAN_FILE)
    assert p['schema'] == 1 and p['status'] == 'DIAGNOSTIC_ONLY' and p['acceptance'] == 'UNRESOLVED'
    assert p['release_ready'] is False and p['profile_adoption'] is False
    assert p['product_commit'] == PRODUCT and p['support_base_commit'] == SUPPORT
    assert p['product_tree'] == 'eddefe7c833a24730cadf940bc1eb373d1c6f21b'
    assert (p['observation_seconds'], p['sample_period_ms'], p['sample_slots'], p['per_role_repetitions']) == (60, 1000, 60, 1)
    assert (p['workers'], p['formats'], p['repair'], p['recurse'], p['input_files'], p['active_inputs']) == (1, '*', False, True, 130, 129)
    fixed = [dict(name=name, mode='INSTRUMENT', counter_bits=bits, path=path,
                  genprofile_options=f'EXACT,COUNTER{bits},{path},TRACKEH')
             for name, (bits, path) in zip(FIXED_NAMES, ((32, 'PATH'), (64, 'PATH'), (32, 'NOPATH'), (64, 'NOPATH')))]
    assert p['roles'] == fixed
    assert p['region_count'] == 3 and [r['name'] for r in p['regions']] == ['video', 'camera_raw', 'heif']
    assert all(r['max_bytes'] == 32768 for r in p['regions'])
    assert (p['max_exe_bytes'], p['max_probes_per_region']) == (16 * 1024**2, 4096)
    assert p['vector'] == dict(symbol='__PogoRuntimeVector', module='pgort:amd64init.obj', index=3, bytes=8,
        meaning='fixed image-owned entry CALL target; never follow the value')
    assert p['limits'] == dict(desktop_seconds=180, outer_seconds=210, sampler_join_seconds=10,
                              process_join_seconds=10, compile_seconds=900, relink_seconds=300)
    assert p['disassembler'] == 'capstone' and p['disassembler_version'] == '5.0.7'
    assert p['original_runtime_available'] is False and set(p['artifacts']) == {'current'}
    assert p['artifacts']['current'] == retained.plan()['artifacts']['current']
    for path, value in p['old_helpers'].items(): assert file_info(ROOT / path) == value, path
    assert set(p['old_helpers']) == set(retained.NEW_PATHS)
    assert file_info(ROOT / 'tests/NativeUiDesktopRunner.cpp') == p['controller_source']
    assert file_info(ROOT / 'tests/P6NativeProductPgo.py') == p['ordinary_p6_source']
    for region in p['regions']: assert file_info(ROOT / region['source']) == region['source_identity']
    return p


def source_binding(expected):
    head = git('rev-parse', 'HEAD')
    assert head == os.environ['GITHUB_SHA'] and re.fullmatch(r'[0-9a-f]{40}', head)
    assert os.environ['GITHUB_REPOSITORY'] == expected['repository']
    assert os.environ['GITHUB_REF'] == 'refs/heads/' + expected['branch']
    assert os.environ['GITHUB_EVENT_NAME'] in ('push', 'workflow_dispatch')
    assert os.environ['GITHUB_RUN_ATTEMPT'] == '1', 'the fixed four roles are not retried'
    assert not git('status', '--porcelain', '--untracked-files=no')
    assert git('rev-parse', PRODUCT + '^{tree}') == expected['product_tree']
    assert sorted(git('diff', '--name-status', SUPPORT, head).splitlines()) == sorted('A\t' + path for path in NEW_PATHS)
    names = git('ls-files').splitlines()
    assert set(NEW_PATHS).issubset(names)
    files = {name: file_info(ROOT / name) for name in names}
    return dict(repository=expected['repository'], commit=head, tree=git('rev-parse', 'HEAD^{tree}'),
                run_id=int(os.environ['GITHUB_RUN_ID']), attempt=1, workflow_ref=os.environ['GITHUB_WORKFLOW_REF'],
                product_commit=PRODUCT, product_tree=expected['product_tree'], support_base_commit=SUPPORT, files=files)


def checked_zip(bundle, pin=None):
    rows = bundle.infolist()
    names = [row.filename for row in rows]
    assert len(names) == len(set(names))
    for row in rows:
        path = PurePosixPath(row.filename)
        assert not path.is_absolute() and '..' not in path.parts and '\\' not in row.filename and ':' not in row.filename
        assert not stat.S_ISLNK(row.external_attr >> 16)
    if pin:
        assert len(rows) == pin['members'] and sum(r.file_size for r in rows) == pin['uncompressed_bytes']
    assert bundle.testzip() is None
    return rows


def prepare_fixture(archive, root, expected):
    pin = expected['artifacts']['current']
    assert file_info(archive) == {k: pin[k] for k in ('bytes', 'sha256')}
    destination = root / 'retained/current'; destination.mkdir(parents=True, exist_ok=False)
    inputs = root / 'inputs'; inputs.mkdir()
    with zipfile.ZipFile(archive) as bundle:
        rows = checked_zip(bundle, pin)
        report = json.loads(bundle.read('report.json'))
        assert (report['commit'], report['arch'], report['status']) == (PRODUCT, 'x64', 'FAIL')
        sources = json.loads(bundle.read('sources.json'))
        for path, value in sources.items(): assert file_info(ROOT / path) == value, ('retained product source', path)
        raw = bundle.read(expected['fixture_member']); assert identity(raw) == expected['fixture']
        fixture = json.loads(raw)['jpeg']
        assert len(fixture['inputs']) == 130 and fixture['input_count'] == 129 and fixture['positive_inputs'] == 128
        assert len(fixture['streams']) == 128
        assert fixture['inputs']['empty.bin'] == identity(b'') and fixture['inputs']['no-signature.bin'] == identity(b'5' * 8192)
        for name, value in fixture['inputs'].items():
            assert PurePosixPath(name).name == name
            data = bundle.read('training-input/jpeg/' + name); assert identity(data) == value
            (inputs / name).write_bytes(data)
        for name in ('report.json', 'sources.json', expected['fixture_member']):
            target = destination / name; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(bundle.read(name))
    assert manifest(inputs) == fixture['inputs']
    result = dict(status='PREPARED_NOT_EXECUTED', plan=file_info(PLAN_FILE), fixture=fixture,
        artifact=dict(pin=pin, all_crc_checked=True, members=len(rows), retained_files=manifest(destination)))
    save(root / 'preparation.json', result)
    return result


def extract_product(root, expected):
    archive = root / 'product-source.zip'
    command(['git', 'archive', '--format=zip', '--output=' + str(archive), PRODUCT], root / 'source-archive.log')
    destination = root / 'product-source'; destination.mkdir()
    tracked = git('ls-tree', '-r', '--name-only', PRODUCT).splitlines()
    with zipfile.ZipFile(archive) as bundle:
        rows = checked_zip(bundle)
        assert sorted(r.filename for r in rows if not r.is_dir()) == sorted(tracked)
        for row in rows:
            if row.is_dir(): continue
            raw = bundle.read(row); target = destination / row.filename
            target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(raw)
    files = manifest(destination)
    # The only changes from 940 to this support branch are added support files;
    # every archived product byte must still equal its tracked source byte.
    assert set(files) == set(tracked)
    for path, value in files.items(): assert file_info(ROOT / path) == value, ('private product source', path)
    result = dict(commit=PRODUCT, tree=expected['product_tree'], archive=file_info(archive), files=files,
                  all_crc_checked=True, allowed_generated_paths=['third_party/libwebp/lib/libwebp.lib'])
    save(root / 'private-source.json', result)
    return destination


def verify_private_source(root):
    record = load(root / 'private-source.json'); source = root / 'product-source'
    assert record['commit'] == PRODUCT and record['tree'] == plan()['product_tree']
    assert file_info(root / 'product-source.zip') == record['archive']
    for path, value in record['files'].items(): assert file_info(source / path) == value, ('changed private source', path)
    actual = manifest(source)
    assert set(actual) - set(record['files']) <= set(record['allowed_generated_paths'])
    return record


def image_layout(raw):
    base, size, old_sections = pe(raw)
    at, = struct.unpack_from('<I', raw, 0x3c); optional = at + 24
    count, = struct.unpack_from('<H', raw, at + 6)
    optional_size, = struct.unpack_from('<H', raw, at + 20)
    sections = []
    for i in range(count):
        p = optional + optional_size + 40 * i
        name = raw[p:p + 8].split(b'\0')[0].decode('ascii')
        virtual, rva, length, offset = struct.unpack_from('<IIII', raw, p + 8)
        flags, = struct.unpack_from('<I', raw, p + 36)
        sections.append(dict(name=name, rva=rva, virtual_bytes=virtual, bytes=length, raw=offset, flags=flags))
    assert len(old_sections) == len(sections)
    def read(rva, length, executable=None):
        hits = [s for s in sections if s['rva'] <= rva and length <= s['bytes'] - (rva - s['rva'])]
        assert len(hits) == 1 and 0 < length <= size and rva + length <= size
        section = hits[0]
        if executable is not None: assert bool(section['flags'] & 0x20000000) is executable
        offset = section['raw'] + rva - section['rva']
        assert offset + length <= len(raw)
        return raw[offset:offset + length], section
    directory_rva, directory_bytes = struct.unpack_from('<II', raw, optional + 112 + 3 * 8)
    assert directory_bytes and directory_bytes % 12 == 0
    pdata, _ = read(directory_rva, directory_bytes, False)
    functions = [struct.unpack_from('<III', pdata, i) for i in range(0, len(pdata), 12)]
    assert all(0 < start < end <= size for start, end, _ in functions)
    return base, size, sections, functions, read


def disassembler_identity():
    import capstone
    assert capstone.__version__ == plan()['disassembler_version'] == importlib.metadata.version('capstone')
    library = Path(capstone._cs._name).resolve()
    assert library.is_file()
    return dict(version=capstone.__version__, distribution_version=importlib.metadata.version('capstone'), engine=list(capstone.cs_version()),
                python_module=dict(path=str(Path(capstone.__file__).resolve()), **file_info(Path(capstone.__file__))),
                library=dict(path=str(library), **file_info(library)))


def static_descriptors(raw, mapping, policy, expected):
    import capstone as cs
    from capstone import x86_const as x
    from P13ReachabilityCensus import parse_map
    assert cs.__version__ == importlib.metadata.version('capstone') == expected['disassembler_version']
    assert 0 < len(raw) <= expected['max_exe_bytes']
    base, size, sections, functions, read = image_layout(raw)
    _, symbols = parse_map(mapping.decode('utf-8-sig', errors='strict'))
    vector_symbols = [s for s in symbols if s['symbol'] == expected['vector']['symbol']]
    assert len(vector_symbols) == 1 and vector_symbols[0]['module'] == expected['vector']['module']
    vector = int(vector_symbols[0]['address'], 16) - base + 3 * 8
    _, vector_section = read(vector, 8, False)
    md = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64); md.detail = True
    result = dict(**policy, exe=identity(raw), map=identity(mapping), image_base=base, image_bytes=size,
                  vector=dict(rva=vector, symbol=vector_symbols[0], section=vector_section, counter_memory_read=False), regions=[])
    for spec in expected['regions']:
        named = [s for s in symbols if s['symbol'].startswith(spec['symbol_prefix'])]
        assert len(named) == 1, ('ambiguous map function', spec['name'], named)
        symbol = named[0]
        assert symbol['module'] == spec['module'] and symbol['code'] and 'f' in symbol['flags']
        start = int(symbol['address'], 16) - base
        intervals = [f for f in functions if f[0] == start]
        assert len(intervals) == 1, ('missing/ambiguous .pdata owner', spec['name'], start)
        begin, end, unwind = intervals[0]
        assert 0 < end - begin <= spec['max_bytes']
        inner = [s for s in symbols if s['code'] and 'f' in s['flags'] and begin < int(s['address'], 16) - base < end]
        assert not inner, ('nested public function ownership', spec['name'], inner)
        code, section = read(begin, end - begin, True)
        decoded = list(md.disasm(code, base + begin))
        assert decoded and b''.join(bytes(i.bytes) for i in decoded) == code, 'incomplete static instruction decode'
        cursor = base + begin
        for ins in decoded:
            assert ins.address == cursor; cursor += ins.size
        assert cursor == base + end
        instructions = []; probes = []; incoming = {}
        for ins in decoded:
            rr, rw = ins.regs_access()
            row = dict(rva=ins.address - base, offset=ins.address - base - begin, size=ins.size,
                       bytes=bytes(ins.bytes).hex(), mnemonic=ins.mnemonic, operands=ins.op_str,
                       registers_read=[ins.reg_name(r) for r in rr], registers_written=[ins.reg_name(r) for r in rw])
            if ins.group(cs.CS_GRP_JUMP) or ins.group(cs.CS_GRP_CALL):
                row['control_transfer'] = 'call' if ins.group(cs.CS_GRP_CALL) else 'jump'
                row['direct_target_rva'] = ins.operands[0].imm - base if ins.operands and ins.operands[0].type == x.X86_OP_IMM else None
                if row['direct_target_rva'] is not None:
                    incoming.setdefault(row['direct_target_rva'], []).append(row['rva'])
            instructions.append(row)
            if not ins.mnemonic.startswith('lock '): continue
            assert ins.id in (x.X86_INS_INC, x.X86_INS_ADD) and ins.operands[0].type == x.X86_OP_MEM, ('unsupported locked operation', row)
            assert len(ins.operands) == (1 if ins.id == x.X86_INS_INC else 2)
            if ins.id == x.X86_INS_ADD: assert ins.operands[1].type == x.X86_OP_IMM and ins.operands[1].imm == 1
            operand = ins.operands[0]; mem = operand.mem
            base_register = ins.reg_name(mem.base) if mem.base else None
            index_register = ins.reg_name(mem.index) if mem.index else None
            assert ins.addr_size == 8 and not mem.segment and operand.size in (4, 8)
            assert base_register in REGISTERS and index_register in (None, *REGISTERS[:-1])
            assert mem.scale in (1, 2, 4, 8) and (base_register != 'rip' or index_register is None)
            assert not set(row['registers_written']) & set(REGISTERS), 'increment changes an address register'
            probe = dict(row, width=operand.size, address_kind='rip_relative' if base_register == 'rip' else 'register_relative',
                         base_register=base_register, index_register=index_register, scale=mem.scale, displacement=mem.disp,
                         post_pc_rva=row['rva'] + ins.size)
            probes.append(probe)
        assert 0 < len(probes) <= expected['max_probes_per_region']
        for probe in probes:
            probe['post_pc_incoming_from_within_region'] = incoming.get(probe['post_pc_rva'], [])
            probe['post_pc_implies_execution'] = False
            probe['counter_memory_read'] = False
        result['regions'].append(dict(name=spec['name'], source=spec['source'], source_identity=spec['source_identity'],
            symbol=symbol, rva=begin, bytes=end - begin, end_rva=end, unwind_rva=unwind, section=section,
            code=identity(code), instructions=instructions, probes=probes,
            emitted_width_counts={str(width): sum(p['width'] == width for p in probes) for width in (4, 8)}))
    return result


def descriptor_header(descriptors, descriptor_sha):
    assert re.fullmatch(r'[0-9a-f]{64}', descriptor_sha)
    assert [r['name'] for r in descriptors['roles']] == list(FIXED_NAMES)
    assert all([r['name'] for r in role['regions']] == ['video', 'camera_raw', 'heif'] for role in descriptors['roles'])
    lines = ['// Generated from the sealed four-link static descriptor; no product process has run.',
             'constexpr const char* DescriptorSha256 = "' + descriptor_sha + '";']
    for role_index, role in enumerate(descriptors['roles']):
        for region_index, region in enumerate(role['regions']):
            lines.append(f'constexpr Probe Probes_{role_index}_{region_index}[] = {{')
            for probe in region['probes']:
                raw = bytes.fromhex(probe['bytes'])
                assert 0 < len(raw) <= 15
                values = ','.join(str(b) for b in raw)
                lines.append('    {' + str(probe['offset']) + ',' + str(len(raw)) + ',{{' + values + '}}},')
            lines.append('};')
    lines.append('constexpr std::array<Role, 4> Roles{{')
    for i, role in enumerate(descriptors['roles']):
        lines.append('    {"' + role['name'] + '",' + str(role['exe']['bytes']) + ',"' + role['exe']['sha256'] + '",' + str(role['vector']['rva']) + ',{{')
        for j, region in enumerate(role['regions']):
            lines.append('        {"' + region['name'] + '",' + str(region['rva']) + ',' + str(region['bytes']) + ',"' +
                         region['code']['sha256'] + '",Probes_' + str(i) + '_' + str(j) + ',' + str(len(region['probes'])) + '},')
        lines.append('    }}},')
    lines.append('}};')
    return ('\n'.join(lines) + '\n').encode('ascii')


def common_inputs(root):
    from P6NativeProductPgo import link_inputs
    return link_inputs(root / 'build', root / 'product-source')


def verify_link_policy(link, responses, role, database):
    expected = '/GENPROFILE:' + role['genprofile_options'] + ',PGD=' + database.replace('\\', '/')
    assert not re.search(r'[\s;,]', database)
    occurrences = re.findall(r'/GENPROFILE:[^\s"\r\n]+', link, re.I)
    assert len(occurrences) == 1 and occurrences[0].replace('\\', '/') == expected
    assert '/LTCG' in link.upper()
    assert not re.search(r'/(?:GENPROFILE|FASTGENPROFILE|USEPROFILE|POGO|LTCG:PG)', responses, re.I)
    assert not re.search(r'/(?:FASTGENPROFILE|USEPROFILE|LTCG:PG)', link, re.I)
    assert 'NOEXACT' not in link.upper()
    return link.replace(occurrences[0], '<DECLARED_GENPROFILE_AND_PGD>')



def actual_link_evidence(log, ninja, responses, role, database):
    """Bind both printed executed commands, with two explicit CMake formats.

    The only removed prefix is Ninja's validated [completed/total] counter.
    CMake vs_link_exe prints its argument vector without quotes, collapses the
    one template gap before /out, then adds its fixed manifest embedding flag.
    No flags, executable path, response path, or other bytes are discarded.
    """
    rows = [line for line in log.splitlines() if '/GENPROFILE:' in line.upper()]
    assert len(rows) == 2, ('unexpected executed-link transcript', rows)
    m = re.fullmatch(r'\[([1-9][0-9]*)/([1-9][0-9]*)\] (.+)', rows[0])
    assert m and int(m[1]) <= int(m[2]) and m[3] == ninja, 'executed Ninja command differs from its retained graph'
    assert ninja.count(' -- "') == 1 and ninja.endswith(' && cd ."')
    inner = ninja.split(' -- ', 1)[1][:-len(' && cd ."')]
    assert inner.startswith('"')
    end = inner.index('"', 1)
    linker, arguments = inner[1:end], inner[end + 1:]
    assert linker.lower().endswith('\\link.exe') and '"' not in arguments
    assert arguments.startswith(' /nologo @') and arguments.count('  /out:') == 1
    actual = linker + arguments.replace('  /out:', ' /out:', 1) + ' /MANIFEST:EMBED,ID=1'
    assert rows[1] == actual, 'actual CMake linker invocation differs from the exact declared argument vector'
    return dict(ninja=rows[0], linker=rows[1],
                normalized_ninja=verify_link_policy(m[3], responses, role, database),
                normalized_linker=verify_link_policy(rows[1], responses, role, database))


def configure(root, role, database):
    command(['cmake', '-G', 'Ninja', '-S', ROOT / 'tests/p6_profiler_matrix', '-B', root / 'build',
             '-DCMAKE_BUILD_TYPE=Release', '-DCMAKE_EXPORT_COMPILE_COMMANDS=ON', '-DCMAKE_NINJA_FORCE_RESPONSE_FILE=ON',
             '-DMATRIX_PRODUCT_SOURCE=' + str(root / 'product-source'), '-DMATRIX_COUNTER=' + str(role['counter_bits']),
             '-DMATRIX_PATH=' + role['path'], '-DMATRIX_PGD=' + str(database)],
            root / 'links' / role['name'] / 'configure.log')


def build_variants(root, expected):
    verify_private_source(root)
    command(['pwsh', '-NoProfile', '-File', root / 'product-source/Restore_WebP.ps1', '-Platform', 'x64'], root / 'restore.log')
    before = None; compiler = None; normalized = None; response_identity = None; actual_normalized = None
    receipts = []; descriptors = []
    for index, role in enumerate(expected['roles']):
        folder = root / 'links' / role['name']; folder.mkdir(parents=True)
        database = (folder / 'JPEGsnoop.pgd').resolve()
        assert not database.exists()
        configure(root, role, database)
        current_compiler = load(root / 'build/compile_commands.json')
        assert current_compiler and all('/GL' in row['command'] for row in current_compiler if '/source/native_' in row['file'].replace('\\', '/'))
        if compiler is None:
            compiler = current_compiler; save(root / 'common-compiler.json', compiler)
            # Build only real object/resource/static-library targets. This
            # excludes the product EXE and its optional import library.
            output = subprocess.check_output(['ninja', '-C', str(root / 'build'), '-t', 'targets', 'all'], text=True)
            (root / 'common-targets.txt').write_text(output, encoding='utf-8')
            targets = [line.rsplit(': ', 1)[0] for line in output.splitlines() if ': ' in line]
            targets = sorted(set(t for t in targets if t.lower().endswith(('.obj', '.res')) or
                (PurePosixPath(t.replace('\\', '/')).name.startswith('Jpegsnoop') and t.endswith('.lib'))))
            assert len(targets) > 30 and all(not t.lower().endswith('.exe') for t in targets)
            save(root / 'common-target-selection.json', targets)
            command(['ninja', '-C', root / 'build', '-v', '-d', 'keeprsp', *targets], root / 'common-build.log', expected['limits']['compile_seconds'])
            assert not (root / 'build/product-build/product/JPEGsnoop.exe').exists(), 'common compile unexpectedly linked the product'
            before = common_inputs(root); save(root / 'common-inputs.json', before)
        assert current_compiler == compiler and common_inputs(root) == before
        save(folder / 'inputs-before.json', common_inputs(root)); save(folder / 'compiler-before.json', current_compiler)
        command(['cmake', '-E', 'env', 'VERBOSE=1', 'cmake', '--build', root / 'build', '--target', 'JPEGsnoopNativeGUI',
                 '--parallel', '3', '--', '-v', '-d', 'keeprsp'], folder / 'build.log', expected['limits']['relink_seconds'])
        commands = subprocess.check_output(['ninja', '-C', str(root / 'build'), '-t', 'commands', 'JPEGsnoopNativeGUI'], text=True)
        (folder / 'commands.txt').write_text(commands, encoding='utf-8')
        deps = subprocess.check_output(['ninja', '-C', str(root / 'build'), '-t', 'deps'], text=True)
        assert deps.strip(); (folder / 'dependencies.txt').write_text(deps, encoding='utf-8')
        links = [line for line in commands.splitlines() if 'vs_link_exe' in line and 'JPEGsnoop.exe' in line]
        assert len(links) == 1
        rsp = {p.relative_to(root / 'build').as_posix(): p.read_bytes() for p in sorted((root / 'build').rglob('*.rsp'))}
        assert rsp
        responses = '\n'.join(v.decode('utf-8-sig', errors='strict') for v in rsp.values())
        (folder / 'responses.txt').write_text(responses, encoding='utf-8')
        rsp_manifest = {name: identity(data) for name, data in rsp.items()}
        for name, data in rsp.items():
            path = folder / 'response-files' / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(data)
        current_normalized = verify_link_policy(links[0], responses, role, str(database))
        if normalized is None: normalized = current_normalized; response_identity = rsp_manifest
        assert current_normalized == normalized and rsp_manifest == response_identity, 'another link input/option changed'
        actual = (folder / 'build.log').read_text(encoding='utf-8-sig', errors='strict')
        executed = actual_link_evidence(actual, links[0], responses, role, str(database))
        if actual_normalized is None: actual_normalized = executed['normalized_linker']
        assert actual_normalized == executed['normalized_linker'], 'another actual linker argument changed'
        save(folder / 'executed-link.json', executed)
        after = common_inputs(root); after_compiler = load(root / 'build/compile_commands.json')
        save(folder / 'inputs-after.json', after); save(folder / 'compiler-after.json', after_compiler)
        assert before == after and compiler == after_compiler
        verify_private_source(root)
        executable = root / 'executables' / role['name']; executable.mkdir(parents=True)
        for source, target in ((root / 'build/product-build/product/JPEGsnoop.exe', executable / 'JPEGsnoop.exe'),
                               (root / 'build/product-build/product/JPEGsnoop.map', executable / 'JPEGsnoop.map')):
            shutil.copyfile(source, target)
        assert database.is_file() and database.stat().st_size > 0
        command(['dumpbin.exe', '/DISASM:BYTES', '/OUT:' + str(executable / 'dumpbin-disassembly.txt'), executable / 'JPEGsnoop.exe'],
                executable / 'dumpbin.log')
        descriptor = static_descriptors((executable / 'JPEGsnoop.exe').read_bytes(), (executable / 'JPEGsnoop.map').read_bytes(), role, expected)
        raw = (executable / 'JPEGsnoop.exe').read_bytes(); _, _, _, _, read = image_layout(raw)
        for region in descriptor['regions']:
            code, _ = read(region['rva'], region['bytes'], True)
            (executable / ('static-' + region['name'] + '.bin')).write_bytes(code)
        descriptors.append(descriptor)
        receipt = dict(role=role['name'], requested_genprofile=role['genprofile_options'], database=str(database),
            exe=descriptor['exe'], map=descriptor['map'], database_before_launch=file_info(database),
            normalized_link=current_normalized, executed_link=executed, responses=rsp_manifest, common_inputs=file_info(root / 'common-inputs.json'),
            compiler=file_info(root / 'common-compiler.json'), evidence=manifest(folder),
            emitted={region['name']: region['emitted_width_counts'] for region in descriptor['regions']})
        save(folder / 'receipt.json', receipt); receipts.append(receipt)
    assert len(receipts) == 4 and common_inputs(root) == before
    data = dict(schema=1, status='SEALED_STATIC_DESCRIPTORS_NOT_EXECUTED', product_commit=PRODUCT,
                plan=file_info(PLAN_FILE), disassembler=disassembler_identity(), roles=descriptors)
    # The platform-specific tool identity is retained but excluded from the
    # regenerated instruction payload comparison; exact version is mandatory.
    (root / 'descriptors.json').write_bytes(canonical(data))
    (root / 'P6ProfilerMatrixDescriptors.h').write_bytes(descriptor_header(data, file_info(root / 'descriptors.json')['sha256']))
    save(root / 'link-receipts.json', receipts)
    return data


def build_tools(root, expected):
    output = root / 'tools'; output.mkdir()
    tools = {}
    for name, source in (('NativeUiDesktopRunner', 'tests/NativeUiDesktopRunner.cpp'),
                         ('P6ProfilerMatrixSampler', 'tests/P6ProfilerMatrixSampler.cpp')):
        exe = output / (name + '.exe')
        command(['cl.exe', '/nologo', '/std:c++latest', '/EHsc', '/W4', '/WX', '/MT', '/utf-8',
                 '/permissive-', '/O2', '/I' + str(root), ROOT / source, '/Fo' + str(output / (name + '.obj')),
                 '/Fe' + str(exe), '/link', '/INCREMENTAL:NO', '/MACHINE:X64', 'User32.lib', 'Advapi32.lib'], output / (name + '-build.log'))
        pe(exe.read_bytes()); tools[name] = dict(source=file_info(ROOT / source), exe=file_info(exe))
    assert tools['NativeUiDesktopRunner']['source'] == expected['controller_source']
    tools['P6ProfilerMatrixSampler']['generated_header'] = file_info(root / 'P6ProfilerMatrixDescriptors.h')
    save(output / 'identities.json', tools)
    return tools


def choose_runtime(root):
    result = retained.choose_runtime(root)
    del result['common_for_both_instrumented_roles']
    result['common_for_all_four_instrumented_roles'] = True
    for name in ('dumpbin.exe',):
        path = Path(shutil.which(name)).resolve()
        result['tools'][name] = dict(path=str(path), **file_info(path), **version(path))
    save(root / 'runtime.json', result)
    return result


def seal_all(root, expected, source, tools, runtime, descriptors):
    assert not (root / 'roles').exists(), 'no product process is permitted before the seal'
    verify_private_source(root)
    assert common_inputs(root) == load(root / 'common-inputs.json')
    record = dict(status='SEALED_BEFORE_ANY_PRODUCT_PROCESS', acceptance='UNRESOLVED', release_ready=False,
                  profile_adoption=False, tick_ms=int(native_api().GetTickCount64()), source_binding=source,
                  plan=file_info(PLAN_FILE), roles=list(FIXED_NAMES),
                  files={name: file_info(root / name) for name in ('descriptors.json', 'P6ProfilerMatrixDescriptors.h',
                      'link-receipts.json', 'common-inputs.json', 'common-compiler.json', 'preparation.json',
                      'private-source.json', 'runtime.json', 'tools/identities.json')},
                  binaries={role['name']: role['exe'] for role in descriptors['roles']}, tools=tools, runtime=runtime)
    save(root / 'seal.json', record)
    return record


def sealed_plan(jobfile):
    expected = plan(); job = load(jobfile); root = Path(jobfile).resolve().parents[2]
    assert job['seal'] == file_info(root / 'seal.json')
    seal = load(root / 'seal.json')
    assert seal['status'] == 'SEALED_BEFORE_ANY_PRODUCT_PROCESS' and seal['roles'] == list(FIXED_NAMES)
    assert seal['plan'] == file_info(PLAN_FILE) and seal['release_ready'] is False and seal['profile_adoption'] is False
    for path, value in seal['files'].items(): assert file_info(root / path) == value
    descriptors = load(root / 'descriptors.json')
    assert descriptors['plan'] == file_info(PLAN_FILE) and descriptors['product_commit'] == PRODUCT
    for spec, role in zip(expected['roles'], descriptors['roles']):
        assert all(role[key] == value for key, value in spec.items())
        assert file_info(root / 'executables' / role['name'] / 'JPEGsnoop.exe') == role['exe'] == seal['binaries'][role['name']]
    assert len(descriptors['roles']) == 4
    expected['roles'] = descriptors['roles']
    return expected


def verify_lifecycle_copy():
    """Only role/descriptor/tool adapters differ from the already observed UI loop."""
    original = Path(retained.__file__).read_text(encoding='utf-8')
    current = Path(__file__).read_text(encoding='utf-8')
    def function(text, name):
        return next(n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == name)
    a = ast.get_source_segment(original, function(original, 'observe'))
    a = a.replace('expected = plan(); job = load(jobfile)', 'expected = sealed_plan(jobfile); job = load(jobfile)')
    a = a.replace('0 <= index < 3', '0 <= index < 4')
    b = ast.get_source_segment(current, function(current, 'observe'))
    assert ast.dump(ast.parse(a), include_attributes=False) == ast.dump(ast.parse(b), include_attributes=False)
    original_invoke = ast.get_source_segment(original, function(original, 'invoke'))
    adapted_invoke = original_invoke.replace('P6ProfilerThreadSampler', 'P6ProfilerMatrixSampler')
    adapted_invoke = adapted_invoke.replace(
        "'sampler_identity': tools['P6ProfilerMatrixSampler']['exe'], 'fixture': prepared['fixture']}",
        "'sampler_identity': tools['P6ProfilerMatrixSampler']['exe'], 'fixture': prepared['fixture'],\n           'seal': file_info(root / 'seal.json')}")
    actual_invoke = ast.get_source_segment(current, function(current, 'invoke'))
    assert ast.dump(ast.parse(adapted_invoke), include_attributes=False) == ast.dump(ast.parse(actual_invoke), include_attributes=False)
    return dict(original=file_info(Path(retained.__file__)), adapter='sealed_plan + four fixed role indices only; invoke sampler name + seal field',
                original_invoke=identity(original_invoke.encode()), adapted_invoke=identity(actual_invoke.encode()),
                original_observe=identity(ast.get_source_segment(original, function(original, 'observe')).encode()),
                adapted_observe=identity(b.encode()))


def observe(jobfile):
    import threading
    import winreg
    import P122RuntimeBaseline as g
    from P44NativeProductGui import registry_snapshot
    from P6NativeProductPgo import process_meter
    expected = sealed_plan(jobfile); job = load(jobfile)
    assert 'GITHUB_TOKEN' not in os.environ, 'artifact credential must not reach the observer or product'
    index = job['role_index']; assert type(index) is int and 0 <= index < 4
    role = expected['roles'][index]
    assert job['plan'] == file_info(PLAN_FILE) and job['role'] == role['name']
    exe, source, work, out, sampler_exe = (Path(job[key]).resolve() for key in ('exe', 'source', 'work', 'out', 'sampler'))
    assert file_info(exe) == role['exe'] and file_info(sampler_exe) == job['sampler_identity']
    assert manifest(source) == job['fixture']['inputs'] and job['fixture']['input_count'] == 129
    assert registry_snapshot() is None, 'refuse to replace an existing application profile'
    out.mkdir(parents=True, exist_ok=False); work.mkdir(parents=True, exist_ok=False)
    for name in ('logs', 'exports', 'profile-data', 'database'): (work / name).mkdir()
    db = work / 'database'; g.seed_database(ROOT, db); db_before = manifest(db)
    default = Path(os.environ['APPDATA']) / 'JPEGsnoop'
    default_existed = default.exists(); default_before = manifest(default) if default_existed else None
    record = {'status': 'DIAGNOSTIC_ERROR', 'acceptance': 'UNRESOLVED', 'release_ready': False, 'profile_adoption': False,
              'role': role['name'], 'controller_pid': os.getpid(), 'exe': role['exe'], 'plan': job['plan'], 'sampler': job['sampler_identity'],
              'ordinary_gui_route': True, 'workers': 1, 'repair': False, 'formats': '*', 'recurse': True,
              'source': job['fixture']['inputs'], 'profile_before': None, 'observation_seconds': 60,
              'samples': [], 'errors': []}
    process = sampler = None; stop_event = None; created = launch_attempted = False
    window = None; kernel = native_api(); sampler_launch = None
    watchdog = None; watchdog_stop = threading.Event(); watchdog_result = {}
    start_perf = start_tick = deadline = None
    dynamic_snapshot = False

    def remaining(seconds):
        value = min(seconds, deadline - time.perf_counter())
        assert value > 0, 'fixed process observation budget ended'
        return value

    def alive():
        assert process.poll() is None, ('owned process exited', process.returncode, watchdog_result)
        assert not (out / 'sampler/resume-unproved.json').exists(), 'sampler could not prove ResumeThread'
        if sampler.poll() is not None: assert sampler.returncode == 0, ('sampler failed', sampler.returncode)
        return True

    def wait(predicate, caption, seconds):
        return g.wait(lambda: (alive() and predicate()), caption, remaining(seconds))

    def modal(caption):
        return next((h for h in g.owned(process.pid) if g.visible(h) and g.txt(g.klass, h) == '#32770'
                     and g.txt(g.title, h) == caption), None)

    def owner_proof():
        exit_valid = process.poll() is not None
        values = process_times(kernel, process)
        assert values[0] == record['creation_times'][0], 'Popen creation identity changed'
        return {'pid': process.pid, 'creation_filetime': values[0], 'alive': process.poll() is None,
                'tick_ms': int(kernel.GetTickCount64()), 'times': values, 'exit_time_valid': exit_valid}

    def snapshot():
        result = {'seconds': time.perf_counter() - start_perf, 'tick_ms': int(kernel.GetTickCount64()),
                  'foreground': g.foreground_info(), 'dynamic_window_reader': dynamic_snapshot,
                  'process_before': owner_proof(), 'scene_index': len(record.setdefault('scene_attempts', []))}
        try:
            if dynamic_snapshot: live_windows(g, process.pid, result)
            else: result['windows'] = g.startup_windows(process.pid)
            if window and g.iswindow(window):
                result['log'], result['log_read'] = diagnostic_log(g, window, 'start_observed_seconds' not in record)
            result['exit_time_valid'] = process.poll() is not None
            result['times'] = process_times(kernel, process)
            return result
        except BaseException:
            result['error'] = traceback.format_exc(); raise
        finally:
            try: result['process_after'] = owner_proof()
            except BaseException:
                result['process_after_error'] = traceback.format_exc(); raise
            finally:
                raw = json.dumps(result, ensure_ascii=True)
                record['scene_attempts'].append(json.loads(raw))
                with (out / 'scene-attempts.jsonl').open('a', encoding='utf-8') as stream:
                    stream.write(raw + '\n'); stream.flush()

    def budget_owner():
        delay = max(0., deadline - time.perf_counter())
        if watchdog_stop.wait(delay):
            watchdog_result.update(action='joined_before_budget', tick_ms=int(kernel.GetTickCount64()))
            return
        # This thread uses the original Popen creation handle, never a PID
        # lookup. Terminating the target also releases any unproved suspension.
        watchdog_result.update(action='budget_expired', tick_ms=int(kernel.GetTickCount64()),
                               elapsed_seconds=time.perf_counter() - start_perf)
        try:
            watchdog_result['times_before_exit_valid'] = process.poll() is not None
            watchdog_result['times_before'] = process_times(kernel, process)
            if process.poll() is None:
                process.kill(); watchdog_result['termination_requested'] = True
            else: watchdog_result['termination_requested'] = False
        except BaseException: watchdog_result['error'] = traceback.format_exc()

    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG): created = True
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG + r'\General') as key:
            for name, value in (('EulaAccepted', 1), ('UpdateAuto', 0), ('DbSubmitNet', 0)):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
            winreg.SetValueEx(key, 'UserDbPath', 0, winreg.REG_SZ, str(db) + os.sep)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, g.REG + r'\Coach') as key:
            for name in ('DecodeIdct', 'ReprocessAuto'): winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 0)
        assert not {key for key in os.environ if key.startswith('VCPROFILE_') and key != 'VCPROFILE_PATH'}, 'unplanned profiler environment'
        environment = dict(os.environ); environment['VCPROFILE_PATH'] = str(work / 'profile-data')
        record['profiler_environment'] = {'VCPROFILE_PATH': environment['VCPROFILE_PATH']}
        with (out / 'stdout.log').open('wb') as stdout, (out / 'stderr.log').open('wb') as stderr:
            start_tick = int(kernel.GetTickCount64()); start_perf = time.perf_counter(); deadline = start_perf + 60
            launch_attempted = True
            process = subprocess.Popen([str(exe)], cwd=work, env=environment, stdout=stdout, stderr=stderr)
            record.update(pid=process.pid, start_tick_ms=start_tick, creation_times=process_times(kernel, process), creation_exit_time_valid=False)
            watchdog = threading.Thread(target=budget_owner, name='owned-process-60s-budget', daemon=False); watchdog.start()
            sampler, stop_event, sampler_launch = start_sampler(process, start_tick, index, exe, sampler_exe, out / 'sampler', kernel)
            record['sampler_launch'] = sampler_launch
            window = wait(lambda: next((h for h in g.owned(process.pid) if g.visible(h) and g.menu(h)
                and [row['text'] for row in g.menurows(g.menu(h))] == g.ROOTS), None), 'ordinary main frame', 30)
            record['initial_frame_minimized'] = bool(g.isiconic(window))
            if g.isiconic(window):
                g.show(window, 9); wait(lambda: not g.isiconic(window), 'ordinary frame restored', 5)
            g.activate(window, record)
            record['dpi'] = g.dpi(window); assert record['dpi'] == 96
            record['initial_scene'] = snapshot()
            header = (ROOT / 'source/resource.h').read_text(encoding='utf-8-sig')
            ids = {name: int(value) for name, value in re.findall(r'^\s*#define\s+(\w+)\s+(\d+)\s*$', header, re.M)}
            assert g.post(window, 0x111, g.lookup(g.menurows(g.menu(window)), 'Batch Process...'), 0)
            dialog = wait(lambda: modal('Batch Processing'), 'actual Batch setup', 30)
            assert not g.enabled(window)
            def control(identifier):
                value = ids[identifier] if isinstance(identifier, str) else identifier
                matches = [h for h in g.collect(g.enumchild, dialog) if g.controlid(h) == value and g.visible(h)]
                assert len(matches) == 1, identifier
                return matches[0]
            for identifier, value in (('IDC_EDIT_DIR_SRC', source), ('IDC_EDIT_DIR_DST', work / 'logs'),
                                     ('IDC_EDIT_DIR_EXTRACT', work / 'exports'), ('IDC_EDIT_WORKERS', 1), ('IDC_EDIT_FORMATS', '*')):
                text = C.create_unicode_buffer(str(value)); field = control(identifier)
                assert g.message(field, 0xc, 0, C.addressof(text)) and g.child_text(field) == str(value)
            for identifier, wanted in (('IDC_CHECK_SUBDIRS', 1), ('IDC_CHECK_JPEG_AUTO_REPAIR', 0), ('IDC_CHECK_REPAIR_EXISTING', 0)):
                field = control(identifier)
                if g.message(field, 0xf0) != wanted: g.message(field, 0xf5)
                assert g.message(field, 0xf0) == wanted
            g.activate(dialog, record)
            record['batch_start_scene'] = snapshot()
            initial_handles = {row['hwnd'] for row in record['initial_scene']['windows']}
            combo_handles = [row['hwnd'] for row in record['batch_start_scene']['windows']
                             if row['class'] == 'ComboLBox' and row['hwnd'] not in initial_handles]
            assert len(combo_handles) == 2 and len(set(combo_handles)) == 2
            setup_handles = [dialog] + combo_handles
            assert len(set(setup_handles)) == 3
            before_teardown = {str(handle): window_identity(g, handle) for handle in setup_handles}
            for proof in before_teardown.values():
                checked_window_owner(proof, process.pid)
                assert proof['is_window'] and proof['is_window_after_owner_query']
            record['setup_teardown'] = {'hwnds': setup_handles, 'before': before_teardown, 'polls': []}
            record['batch_start_seconds'] = time.perf_counter() - start_perf
            assert g.post(control(1), 0xf5, 0, 0)
            dynamic_snapshot = True
            def setup_destroyed():
                row = {'seconds': time.perf_counter() - start_perf, 'process': owner_proof(),
                       'windows': {str(handle): window_identity(g, handle) for handle in setup_handles}}
                record['setup_teardown']['polls'].append(row)
                assert row['process']['alive']
                for handle, proof in row['windows'].items():
                    checked_window_owner(proof, process.pid)
                    if proof['is_window_after_owner_query']:
                        assert proof['owner_thread'] == before_teardown[handle]['owner_thread'], 'setup HWND changed live thread'
                return all(not proof['is_window'] and not proof['is_window_after_owner_query'] for proof in row['windows'].values())
            wait(setup_destroyed, 'the observed Batch setup windows were destroyed',
                 max(0., 30 - (time.perf_counter() - start_perf - record['batch_start_seconds'])))
            record['setup_closed_seconds'] = time.perf_counter() - start_perf
            meter = process_meter(process); completion = None; next_sample = 0.
            loop_reason = 'observation_budget'
            expected_workers = 'Batch workers: requested 1, started 1, input files 129'
            while time.perf_counter() < deadline:
                if process.poll() is not None:
                    loop_reason = 'process_exit'; break
                alive()
                elapsed = time.perf_counter() - start_perf
                if 'setup_closed_seconds' in record and 'start_observed_seconds' not in record:
                    text, observed = diagnostic_log(g, window, True)
                    if 'Batch processing started...' in text and expected_workers in text:
                        record['start_observed_seconds'] = elapsed
                        record['start_observed_log'] = text; record['start_log_read'] = observed
                if elapsed - record['batch_start_seconds'] >= 30:
                    assert 'setup_closed_seconds' in record and 'start_observed_seconds' in record, 'actual worker start was not observed'
                if elapsed >= next_sample:
                    row = snapshot(); row['meter'] = meter()
                    record['samples'].append(row)
                    with (out / 'progress.jsonl').open('a', encoding='utf-8') as stream:
                        stream.write(json.dumps(row, ensure_ascii=True) + '\n'); stream.flush()
                    next_sample = elapsed + 1.
                for candidate in g.owned(process.pid):
                    if not g.visible(candidate) or g.txt(g.klass, candidate) != '#32770': continue
                    texts = [g.child_text(h) for h in g.collect(g.enumchild, candidate) if g.visible(h) and g.txt(g.klass, h) == 'Static']
                    assert 'Batch processing failed. Check the log.' not in texts, texts
                    if 'Batch Processing Complete!' in texts: completion = candidate; break
                if completion:
                    loop_reason = 'completion'; break
                time.sleep(.01)
            record['loop_stop'] = {'reason': loop_reason, 'seconds': time.perf_counter() - start_perf,
                                   'process': owner_proof(), 'returncode': process.poll()}
            if completion:
                record['outcome'] = 'EARLY_COMPLETION_OBSERVED'
                record['completion_seconds'] = time.perf_counter() - start_perf
                assert 'setup_closed_seconds' in record and 'start_observed_seconds' in record
                record['final_scene'] = snapshot()
                (out / 'complete-log.txt').write_text(record['final_scene'].get('log', ''), encoding='utf-8')
                # Stop sampling before normal shutdown. The watchdog remains
                # active until the actual product has joined; completion does
                # not grant an extension to the 60-second product budget.
                assert kernel.SetEvent(stop_event)
                sampler.wait(timeout=10)
                assert sampler.returncode == 0, ('sampler error', sampler.returncode)
                buttons = [h for h in g.collect(g.enumchild, completion) if g.visible(h) and g.controlid(h) == 2]
                assert len(buttons) == 1 and g.child_text(buttons[0]) == 'OK'
                assert g.post(buttons[0], 0xf5, 0, 0)
                wait(lambda: not modal('JPEGsnoop') and g.enabled(window), 'Batch completion acknowledged', 10)
                assert g.post(window, 0x10, 0, 0)
                process.wait(timeout=10)
                record['ordinary_exit_code'] = process.returncode
                assert process.returncode == 0, ('ordinary close exit', process.returncode)
            else:
                # After the deadline the watchdog may already be destroying
                # windows. Retain the process-only stop proof and last live
                # samples, without a new window read racing that termination.
                record['outcome'] = 'FIXED_BUDGET_OBSERVED' if loop_reason == 'observation_budget' else 'PROCESS_EXIT_OBSERVED'
            record['status'] = 'DIAGNOSTIC_ONLY'
    except BaseException:
        error = traceback.format_exc()
        record['errors'].append(error)
        if process is not None and 'loop_stop' not in record:
            record['loop_stop'] = {'reason': 'controller_error', 'seconds': time.perf_counter() - start_perf,
                                   'returncode': process.poll()}
            try: record['loop_stop']['process'] = owner_proof()
            except BaseException: record['loop_stop']['process_error'] = traceback.format_exc()
        record['controller_error_seconds'] = time.perf_counter() - start_perf if start_perf is not None else None
        record['outcome'] = 'CONTROLLER_ERROR'
        if process is not None and process.poll() is None and not (out / 'sampler/resume-unproved.json').exists():
            try: record['failure_scene'] = snapshot()
            except BaseException: record['failure_scene_error'] = traceback.format_exc()
    finally:
        # No sampler is killed while its target is alive. In particular, an
        # unproved ResumeThread marker forces target termination and join first.
        cleanup = {'target_joined': False, 'sampler_joined': sampler is None, 'watchdog_joined': watchdog is None}
        try:
            if process is not None:
                if process.poll() is None:
                    critical = (out / 'sampler/resume-unproved.json').exists()
                    cleanup['resume_unproved'] = critical
                    if not critical:
                        if stop_event: kernel.SetEvent(stop_event)
                        if sampler is not None:
                            try: sampler.wait(timeout=10)
                            except subprocess.TimeoutExpired: cleanup['sampler_prejoin_timeout'] = True
                    # Critical-resume branch never waits for the sampler until
                    # the actual target has been terminated and joined.
                    process.kill(); cleanup['target_termination_requested'] = True
                process.wait(timeout=10); cleanup['target_joined'] = True; cleanup['target_exit_code'] = process.returncode
                cleanup['target_final_times'] = process_times(kernel, process); cleanup['target_final_exit_time_valid'] = True
                if sampler is not None:
                    if stop_event: assert kernel.SetEvent(stop_event)
                    try: sampler.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        sampler.kill(); sampler.wait(timeout=10); cleanup['sampler_forced_after_target_join'] = True
                    cleanup.update(sampler_joined=True, sampler_exit_code=sampler.returncode)
            else: cleanup['target_joined'] = not launch_attempted
        except BaseException:
            cleanup['error'] = traceback.format_exc(); record['errors'].append(cleanup['error'])
        finally:
            if cleanup['target_joined']: watchdog_stop.set()
            if watchdog is not None:
                # If early cleanup could not prove target death, leave its
                # independent budget armed. The existing desktop job is the
                # final bounded owner for all descendants.
                wait_seconds = 10 if cleanup['target_joined'] else max(0., deadline - time.perf_counter()) + 2
                watchdog.join(timeout=wait_seconds); cleanup['watchdog_joined'] = not watchdog.is_alive()
            if stop_event and not kernel.CloseHandle(stop_event):
                cleanup['stop_close_error'] = C.get_last_error()
                record['errors'].append('stop event CloseHandle failed')
        record['watchdog'] = watchdog_result; record['cleanup'] = cleanup
        safe = cleanup['target_joined'] and cleanup['sampler_joined'] and cleanup['watchdog_joined']
        try:
            if safe:
                try:
                    record['source_unchanged'] = manifest(source) == job['fixture']['inputs']
                    record['database_unchanged'] = manifest(db) == db_before
                    record['exe_unchanged'] = file_info(exe) == role['exe']
                    record['profile_after'] = registry_snapshot()
                    record['exports'] = manifest(work / 'exports'); record['logs'] = manifest(work / 'logs')
                    record['profile_data'] = manifest(work / 'profile-data')
                    # Keep all complete and partial output bytes, never adopt
                    # them as fixtures, profile inputs, or qualification.
                    shutil.copytree(work / 'logs', out / 'reports')
                    shutil.copytree(work / 'exports', out / 'exports')
                    shutil.copytree(work / 'profile-data', out / 'profile-data')
                except BaseException: record['errors'].append(traceback.format_exc())
                try:
                    if created: g.erase(g.REG)
                    record['profile_restored'] = registry_snapshot() is None
                except BaseException: record['errors'].append(traceback.format_exc())
                try:
                    if not default_existed and default.exists():
                        assert not any(default.iterdir()), 'unexpected default-directory files'
                        default.rmdir()
                    record['default_directory_restored'] = default.exists() == default_existed and (not default_existed or manifest(default) == default_before)
                except BaseException: record['errors'].append(traceback.format_exc())
            else:
                record['profile_restored'] = False; record['default_directory_restored'] = False
            if not safe or record['errors'] or not all(record.get(key) for key in (
                    'source_unchanged', 'database_unchanged', 'exe_unchanged', 'profile_restored', 'default_directory_restored')):
                record['status'] = 'DIAGNOSTIC_ERROR'
            if cleanup.get('sampler_exit_code', 0) != 0 or cleanup.get('sampler_forced_after_target_join'):
                record['status'] = 'DIAGNOSTIC_ERROR'
        finally:
            save(out / 'observation.json', record)
    return record


def invoke(index, root, prepared, runtime, tools, expected):
    import P122RuntimeBaseline as g
    from P44NativeProductGui import registry_snapshot
    role = expected['roles'][index]; name = role['name']
    folder = root / 'roles' / name; folder.mkdir(parents=True)
    exe = root / 'executables' / name / 'JPEGsnoop.exe'
    if role['mode'] == 'INSTRUMENT':
        shutil.copyfile(root / 'runtime/pgort140.dll', exe.parent / 'pgort140.dll')
        assert file_info(exe.parent / 'pgort140.dll') == {key: runtime['chosen'][key] for key in ('bytes', 'sha256')}
    job = {'role_index': index, 'role': name, 'plan': file_info(PLAN_FILE),
           'exe': str(exe.resolve()), 'source': str((root / 'inputs').resolve()),
           'work': str((folder / 'work').resolve()), 'out': str((folder / 'observation').resolve()),
           'sampler': str((root / 'tools/P6ProfilerMatrixSampler.exe').resolve()),
           'sampler_identity': tools['P6ProfilerMatrixSampler']['exe'], 'fixture': prepared['fixture'],
           'seal': file_info(root / 'seal.json')}
    jobfile = folder / 'job.json'; save(jobfile, job)
    args = [str(root / 'tools/NativeUiDesktopRunner.exe'), str(folder / 'desktop.jsonl'), '180', '--',
            sys.executable, str(Path(__file__).resolve()), '--observe', str(jobfile)]
    kernel = native_api(); launch = {'arguments': args, 'runner': tools['NativeUiDesktopRunner']['exe']}
    assert registry_snapshot() is None, 'outer owner refuses an existing profile'
    default = Path(os.environ['APPDATA']) / 'JPEGsnoop'
    default_existed = default.exists(); default_before = manifest(default) if default_existed else None
    outer = {'profile_before': None, 'default_existed': default_existed, 'default_before': default_before,
             'zero_descendants_proved': False, 'profile_restored': False, 'default_directory_restored': False}
    observation = None
    try:
        with (folder / 'controller.log').open('wb') as log:
            process = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT)
            launch.update(pid=process.pid, creation_times=process_times(kernel, process), creation_exit_time_valid=False)
            save(folder / 'desktop-launch.json', launch)
            try: code = process.wait(timeout=210)
            except subprocess.TimeoutExpired:
                # No parent-only kill followed by a false restoration claim.
                # Existing 180s runner/job cleanup must supply actual proof.
                save(folder / 'outer-timeout.json', {'status': 'UNPROVED_DESKTOP_CLEANUP', 'pid': process.pid, 'seconds': 210})
                raise
        facts = dict(next(iter(json.loads(line).items())) for line in (folder / 'desktop.jsonl').read_text().splitlines())
        proof = desktop_proof(folder / 'desktop.jsonl', process.pid, int(facts['observer_process']))
        outer['zero_descendants_proved'] = True
        launch.update(exit_code=code, final_times=process_times(kernel, process), final_exit_time_valid=True, desktop=proof)
        save(folder / 'desktop-launch.json', launch)
        assert code == int(proof['observer_exit'])
        observation = load(folder / 'observation/observation.json')
        assert observation['controller_pid'] == int(proof['observer_process'])
    finally:
        # The outer owner may restore the original None profile only AFTER
        # the unchanged desktop runner proves all descendants dead. This does
        # not turn the child's failed restoration or observation into success.
        if outer['zero_descendants_proved']:
            try:
                outer['profile_after_join'] = registry_snapshot()
                if outer['profile_after_join'] is not None: g.erase(g.REG)
                outer['profile_restored'] = registry_snapshot() is None
                if not default_existed and default.exists():
                    assert not any(default.iterdir()), 'unexpected default-directory files'
                    default.rmdir()
                outer['default_directory_restored'] = default.exists() == default_existed and (not default_existed or manifest(default) == default_before)
                outer['inputs_unchanged'] = manifest(root / 'inputs') == prepared['fixture']['inputs']
                outer['exe_unchanged'] = file_info(exe) == role['exe']
                # Retain partial output if inner cleanup failed before copy.
                for original, copied in (('logs', 'reports'), ('exports', 'exports'), ('profile-data', 'profile-data')):
                    source_path = folder / 'work' / original
                    destination = folder / 'observation' / copied
                    if source_path.exists():
                        destination.mkdir(parents=True, exist_ok=True)
                        for path in source_path.rglob('*'):
                            if path.is_file():
                                target = destination / path.relative_to(source_path); target.parent.mkdir(parents=True, exist_ok=True)
                                if target.exists(): assert file_info(target) == file_info(path)
                                else: shutil.copyfile(path, target)
                outer['retained_outputs'] = {name: manifest(folder / 'observation' / name) for name in ('reports', 'exports', 'profile-data')}
            except BaseException: outer['error'] = traceback.format_exc()
        save(folder / 'outer-cleanup.json', outer)
    assert outer['zero_descendants_proved'] and outer['profile_restored'] and outer['default_directory_restored']
    assert outer['inputs_unchanged'] and outer['exe_unchanged'] and 'error' not in outer
    return observation


def replay_role(root, index, expected, runtime, tools):
    role = expected['roles'][index]; folder = root / 'roles' / role['name']
    job = load(folder / 'job.json'); report = load(folder / 'observation/observation.json')
    launch = load(folder / 'desktop-launch.json'); sampler_launch = load(folder / 'observation/sampler-launch.json')
    assert job['role_index'] == index and job['role'] == role['name'] and job['plan'] == file_info(PLAN_FILE)
    assert report['role'] == role['name'] and report['exe'] == role['exe'] and report['plan'] == job['plan']
    assert report['acceptance'] == 'UNRESOLVED' and report['release_ready'] is False and report['profile_adoption'] is False
    assert report['controller_pid'] == int(launch['desktop']['observer_process'])
    assert report['observation_seconds'] == 60 and report['workers'] == 1 and report['repair'] is False
    assert report['formats'] == '*' and report['recurse'] is True and report['ordinary_gui_route'] is True
    assert file_info(root / 'executables' / role['name'] / 'JPEGsnoop.exe') == role['exe']
    assert tools['NativeUiDesktopRunner']['exe'] == file_info(root / 'tools/NativeUiDesktopRunner.exe') == launch['runner']
    assert tools['P6ProfilerMatrixSampler']['exe'] == file_info(root / 'tools/P6ProfilerMatrixSampler.exe') == report['sampler'] == sampler_launch['sampler']
    assert sampler_launch == report['sampler_launch']
    assert sampler_launch['target_pid'] == report['pid'] and sampler_launch['target_times_at_launch'][0] == report['creation_times'][0]
    assert sampler_launch['process_access'] == 0x100410 and sampler_launch['stop_access'] == 0x100000
    assert sampler_launch['handle_origin'] == 'DuplicateHandle of Popen creation handle'
    assert report['creation_exit_time_valid'] is False and sampler_launch['target_exit_time_valid_at_launch'] is False
    assert report['cleanup']['target_final_exit_time_valid'] is True
    assert launch['creation_exit_time_valid'] is False and launch['final_exit_time_valid'] is True
    assert report['cleanup']['target_final_times'][0] == report['creation_times'][0]
    assert report['cleanup']['target_final_times'][1] >= report['creation_times'][0]
    assert desktop_proof(folder / 'desktop.jsonl', launch['pid'], report['controller_pid']) == launch['desktop']
    assert int(launch['desktop']['observer_exit']) == launch['exit_code']
    outer = load(folder / 'outer-cleanup.json')
    assert outer['profile_before'] is None and all(outer[key] is True for key in (
        'zero_descendants_proved', 'profile_restored', 'default_directory_restored', 'inputs_unchanged', 'exe_unchanged'))
    assert 'error' not in outer
    for key in ('source_unchanged', 'database_unchanged', 'exe_unchanged', 'profile_restored', 'default_directory_restored'):
        assert report[key] is True, key
    attempts = [json.loads(line) for line in (folder / 'observation/scene-attempts.jsonl').read_text().splitlines()]
    verify_scene_lifecycle(report, attempts)
    assert all(report['cleanup'][key] is True for key in ('target_joined', 'sampler_joined', 'watchdog_joined'))
    assert manifest(folder / 'observation/reports') == report['logs']
    assert manifest(folder / 'observation/exports') == report['exports']
    assert manifest(folder / 'observation/profile-data') == report['profile_data']
    seal = load(root / 'seal.json')
    assert job['seal'] == file_info(root / 'seal.json')
    assert seal['tick_ms'] <= report['start_tick_ms']
    assert sampler_launch['arguments'][1] == str(index)
    assert sampler_launch['arguments'][3:6] == [str(report['pid']), str(report['creation_times'][0]), str(report['start_tick_ms'])]
    rows = [json.loads(line) for line in (folder / 'observation/sampler/samples.jsonl').read_text().splitlines()]
    identities = [row for row in rows if row['event'] == 'identity']; assert len(identities) == 1
    owned = identities[0]
    assert owned['role'] == role['name'] and owned['pid'] == report['pid']
    assert owned['creation_filetime'] == report['creation_times'][0] and owned['start_tick_ms'] == report['start_tick_ms']
    assert (owned['context_size'], owned['context_alignment'], owned['region_count']) == (1232, 16, 3)
    assert owned['descriptor_sha256'] == file_info(root / 'descriptors.json')['sha256']
    assert {key: owned['image'][key] for key in ('bytes', 'sha256')} == role['exe']
    runtimes = [row for row in rows if row['event'] == 'loaded_runtime']; assert len(runtimes) == 1
    actual = runtimes[0]['file']
    assert {key: actual[key] for key in ('bytes', 'sha256', 'file_version', 'product_version')} == {
        key: runtime['chosen'][key] for key in ('bytes', 'sha256', 'file_version', 'product_version')}
    assert actual['path'].lower() == str(PurePosixPath(job['exe'].replace('\\', '/')).parent / 'pgort140.dll').replace('/', '\\').lower()
    slots = [row for row in rows if row['event'] in ('slot', 'missed_slot')]
    numbers = [row['slot'] for row in slots]
    assert numbers and numbers == list(range(numbers[-1] + 1)) and numbers[-1] < 60
    for row in slots:
        assert row['due_tick_ms'] == report['start_tick_ms'] + row['slot'] * 1000
        assert row['tick_ms'] >= row['due_tick_ms']
        if row['event'] == 'slot':
            assert row['tick_ms'] < row['due_tick_ms'] + 1000
            assert row['process_exit_time_valid'] is False and row['process_times'][0] == report['creation_times'][0]
    live = [row for row in rows if row['event'] == 'live_code']
    unique = set(); live_bytes = {}
    static_bytes = [(root / 'executables' / role['name'] / ('static-' + region['name'] + '.bin')).read_bytes() for region in role['regions']]
    for region, static in zip(role['regions'], static_bytes): assert identity(static) == region['code']
    for row in live:
        assert type(row['region']) is int and 0 <= row['region'] < 3
        region = role['regions'][row['region']]; static = static_bytes[row['region']]
        assert row['path'] == 'live-' + region['name'] + '-' + str(row['slot']) + '.bin'
        assert row['rva'] == region['rva'] and row['bytes'] == len(static)
        raw = (folder / 'observation/sampler' / row['path']).read_bytes()
        assert identity(raw) == {key: row[key] for key in ('bytes', 'sha256')}
        assert row['matches_static'] is (raw == static)
        pair = (row['slot'], row['region']); assert pair not in unique; unique.add(pair); live_bytes[pair] = raw
    vector_rows = [row for row in rows if row['event'] == 'profile_vector_slot']
    assert len({row['slot'] for row in vector_rows}) == len(vector_rows)
    for row in vector_rows:
        assert row['rva'] == role['vector']['rva']
        assert 0 <= int(row['pointer'], 16) < 2**64
        assert bytes.fromhex(row['bytes']) == struct.pack('<Q', int(row['pointer'], 16))
        assert row['counter_memory_read'] is False and row['dynamic_target_read'] is False
    thread_rows = [row for row in rows if row['event'] == 'thread']
    contexts = []; start_hits = post_hits = 0
    for row in thread_rows:
        assert row['owner_pid'] == report['pid'] and row['creation_filetime'] >= report['creation_times'][0]
        assert row['exit_time_valid'] is False and row['times'][0] == row['creation_filetime']
        assert row['pause_end_tick'] >= row['pause_begin_tick'] >= report['start_tick_ms']
        assert row['suspend_previous'] == 0xffffffff or row['resume_previous'] == row['suspend_previous'] + 1
        assert set(row['registers']) == set(REGISTERS)
        registers = {name: int(value, 16) for name, value in row['registers'].items()}
        assert all(0 <= value < 2**64 for value in registers.values())
        assert all(row[name] == row['registers'][name] for name in ('rip', 'rsp', 'r12'))
        modules = [m['module'] for m in rows if m['event'] == 'module' and m['slot'] == row['slot'] and m['module']['path'].lower() == job['exe'].lower()]
        assert len(modules) == 1 and modules[0]['size'] == role['image_bytes']
        image_base = int(modules[0]['base'], 16)
        rip = registers['rip'] - image_base
        observed = dict(slot=row['slot'], tid=row['tid'], rip=row['rip'], image_rva=rip, registers=row['registers'],
                        known_instruction_start=None, known_post_instruction_pc=None)
        for key, at_end in (('known_instruction_start', False), ('known_post_instruction_pc', True)):
            matches = [(i, j, region, probe) for i, region in enumerate(role['regions']) for j, probe in enumerate(region['probes'])
                       if row['context_okay'] and rip == (probe['post_pc_rva'] if at_end else probe['rva'])]
            assert len(matches) <= 1
            hit = row[key]
            if not matches:
                assert hit is None; continue
            i, j, region, probe = matches[0]
            assert hit and hit['region'] == i and hit['probe'] == j and hit['rva'] == probe['rva']
            code = bytes.fromhex(hit['bytes']); assert len(code) == probe['size']
            assert hit['matches_sealed_instruction'] is (hit['read_error'] == 0 and code.hex() == probe['bytes'])
            assert hit['counter_memory_read'] is False
            relative = probe['rva'] - region['rva']
            same_slot = live_bytes[(row['slot'], i)][relative:relative + probe['size']]
            derived = derive_operand(probe, registers, image_base) if hit['matches_sealed_instruction'] else None
            observed[key] = dict(region=region['name'], probe=j, raw=hit, matches_same_slot_code=code == same_slot,
                                 operand=derived, post_pc_implies_execution=False if at_end else None,
                                 post_pc_incoming_from_within_region=probe['post_pc_incoming_from_within_region'] if at_end else None)
            if at_end: post_hits += 1
            else: start_hits += 1
        contexts.append(observed)
    finished = [row for row in rows if row['event'] == 'finished']; assert len(finished) == 1
    final = finished[0]
    cadence = verify_cadence(rows, report['start_tick_ms'])
    assert final['status'] == 'DIAGNOSTIC_ONLY' and final['release_ready'] is False and final['acceptance'] == 'UNRESOLVED'
    assert final['process_times'][0] == report['creation_times'][0] and final['runtime_seen'] is True
    assert final['missed_slots'] == len([row for row in slots if row['event'] == 'missed_slot'])
    if report['status'] == 'DIAGNOSTIC_ONLY':
        assert report['errors'] == [] and report['cleanup']['sampler_exit_code'] == 0 and final['errors'] == 0
        assert not [row for row in rows if row['event'] in ('thread_error', 'slot_error')]
        if final['partial_slots'] == 0:
            assert len(live) == final['sampled_slots'] * 3 and len(vector_rows) == final['sampled_slots']
        assert all(row['suspend_previous'] == 0 and row['resume_previous'] == 1 and row['context_okay'] for row in thread_rows)
    else: assert report['status'] == 'DIAGNOSTIC_ERROR'
    times = report['cleanup']['target_final_times']
    return dict(role=role['name'], status=report['status'], outcome=report.get('outcome'),
        observation=file_info(folder / 'observation/observation.json'), sample_log=file_info(folder / 'observation/sampler/samples.jsonl'),
        live_code_records=len(live), known_start_contexts=start_hits, known_post_pc_contexts=post_hits,
        contexts=contexts, sampler_errors=final['errors'], sampled_slots=final['sampled_slots'], missed_slots=final['missed_slots'],
        exe=role['exe'], runtime=actual, cleanup_proved=True, cadence=cadence, requested=role['genprofile_options'],
        emitted={region['name']: region['emitted_width_counts'] for region in role['regions']},
        cpu_seconds=(times[2] + times[3]) / 10**7, lifetime_seconds=(times[1] - times[0]) / 10**7,
        complete_or_partial_reports=len(report['logs']), complete_or_partial_exports=len(report['exports']))



def verify_cadence(rows, started):
    """No late context can be relabelled as an earlier 1Hz slot."""
    slots = [r for r in rows if r['event'] in ('slot', 'missed_slot')]
    assert slots and [r['slot'] for r in slots] == list(range(slots[-1]['slot'] + 1))
    assert slots[-1]['slot'] < 60
    partial_count = complete_count = 0
    for slot in slots:
        index = slot['slot']; due = started + index * 1000
        assert slot['due_tick_ms'] == due and slot['tick_ms'] >= due
        group = [r for r in rows if r.get('slot') == index]
        if slot['event'] == 'missed_slot':
            assert slot['tick_ms'] >= due + 1000 and group == [slot]
            continue
        assert slot['tick_ms'] < min(due + 1000, started + 60000)
        ends = [r for r in group if r['event'] in ('partial_slot', 'slot_complete', 'slot_error')]
        assert len(ends) == 1
        terminal = ends[0]
        live = [r for r in group if r['event'] == 'live_code']
        vectors = [r for r in group if r['event'] == 'profile_vector_slot']
        threads = [r for r in group if r['event'] == 'thread']
        assert [r['region'] for r in live] == list(range(len(live))) and len(live) <= 3
        assert len(vectors) <= 1 and (not vectors or len(live) == 3)
        for row in live + vectors:
            assert due <= row['read_begin_tick'] < min(due + 1000, started + 60000)
            assert row['read_begin_tick'] <= row['read_end_tick'] <= row['tick_ms']
        for row in threads:
            assert due <= row['pause_begin_tick'] < min(due + 1000, started + 60000)
            assert row['pause_begin_tick'] <= row['pause_end_tick'] <= row['tick_ms']
        if terminal['event'] == 'slot_error': continue
        assert terminal['completed_regions'] == len(live) and terminal['completed_threads'] == len(threads)
        assert terminal['vector_read'] is bool(vectors)
        if terminal['event'] == 'slot_complete':
            complete_count += 1
            assert len(live) == 3 and len(vectors) == 1
        else:
            partial_count += 1
            assert terminal['phase'] in ('before_modules', 'before_live_code', 'before_vector', 'before_threads', 'before_thread_open', 'before_context')
            assert type(terminal['thread_id']) is int and terminal['thread_id'] >= 0
            assert (terminal['thread_id'] > 0) is (terminal['phase'] in ('before_thread_open', 'before_context'))
            reason = terminal['reason']; now = terminal['gate_tick_ms']
            assert reason in ('slot_expired', 'fixed_budget', 'target_exit', 'owner_stop', 'process_wait_error', 'stop_wait_error')
            assert due <= now <= terminal['tick_ms']
            if reason == 'slot_expired': assert due + 1000 <= now < started + 60000
            if reason == 'fixed_budget': assert now >= started + 60000
            if reason != 'slot_expired': assert index == slots[-1]['slot']
            if reason in ('slot_expired', 'fixed_budget', 'target_exit', 'owner_stop'): assert terminal['gate_error'] == 0
        # The end marker follows every retained record belonging to this slot.
        assert all(rows.index(r) < rows.index(terminal) for r in live + vectors + threads)
    finished = [r for r in rows if r['event'] == 'finished']; assert len(finished) == 1
    assert finished[0]['sampled_slots'] == complete_count and finished[0]['partial_slots'] == partial_count
    assert finished[0]['missed_slots'] == sum(r['event'] == 'missed_slot' for r in slots)
    return dict(complete_slots=complete_count, partial_slots=partial_count, missed_slots=finished[0]['missed_slots'])


def derive_operand(probe, registers, image_base):
    """Arithmetic only; it never dereferences a counter address or proves execution."""
    base = image_base + probe['post_pc_rva'] if probe['address_kind'] == 'rip_relative' else registers[probe['base_register']]
    index = registers[probe['index_register']] if probe['index_register'] else 0
    address = base + index * probe['scale'] + probe['displacement']
    if not 0 <= address < 2**64: return None
    width = probe['width']
    return dict(address_kind=probe['address_kind'], base_register=probe['base_register'], base=hex(base),
                index_register=probe['index_register'], index=hex(index), scale=probe['scale'], displacement=probe['displacement'],
                width=width, address=hex(address), mod8=address % 8, mod64=address % 64,
                crosses_64_byte_line=address % 64 + width > 64, counter_memory_read=False, execution_proved=False)


def replay_static(root, expected):
    seal = load(root / 'seal.json'); descriptors = load(root / 'descriptors.json')
    assert seal['status'] == 'SEALED_BEFORE_ANY_PRODUCT_PROCESS' and seal['roles'] == list(FIXED_NAMES)
    assert seal['plan'] == descriptors['plan'] == file_info(PLAN_FILE)
    assert seal['acceptance'] == 'UNRESOLVED' and seal['release_ready'] is False and seal['profile_adoption'] is False
    for path, value in seal['files'].items(): assert file_info(root / path) == value, ('seal file changed', path)
    assert (root / 'P6ProfilerMatrixDescriptors.h').read_bytes() == descriptor_header(descriptors, file_info(root / 'descriptors.json')['sha256'])
    verify_private_source(root)
    assert common_inputs(root) == load(root / 'common-inputs.json')
    compiler = load(root / 'common-compiler.json'); common = load(root / 'common-inputs.json')
    assert load(root / 'build/compile_commands.json') == compiler
    receipts = load(root / 'link-receipts.json')
    assert len(receipts) == len(descriptors['roles']) == 4
    normalized = None; responses = None; actual_normalized = None
    for policy, role, receipt in zip(expected['roles'], descriptors['roles'], receipts):
        folder = root / 'links' / policy['name']; exe = root / 'executables' / policy['name']
        assert load(folder / 'receipt.json') == receipt and receipt['role'] == policy['name']
        for name, value in receipt['evidence'].items(): assert file_info(folder / name) == value, ('link receipt changed', name)
        assert manifest(folder) == {**receipt['evidence'], 'receipt.json': file_info(folder / 'receipt.json')}
        assert file_info(exe / 'JPEGsnoop.exe') == role['exe'] == receipt['exe'] == seal['binaries'][role['name']]
        assert file_info(exe / 'JPEGsnoop.map') == role['map'] == receipt['map']
        assert file_info(folder / 'JPEGsnoop.pgd') == receipt['database_before_launch']
        assert load(folder / 'inputs-before.json') == load(folder / 'inputs-after.json') == common
        assert load(folder / 'compiler-before.json') == load(folder / 'compiler-after.json') == compiler
        response_raw = {name: (folder / 'response-files' / name).read_bytes() for name in receipt['responses']}
        assert {name: identity(raw) for name, raw in response_raw.items()} == receipt['responses']
        commands = (folder / 'commands.txt').read_text(encoding='utf-8-sig')
        links = [line for line in commands.splitlines() if 'vs_link_exe' in line and 'JPEGsnoop.exe' in line]
        assert len(links) == 1
        joined = '\n'.join(raw.decode('utf-8-sig') for raw in response_raw.values())
        current = verify_link_policy(links[0], joined, policy, receipt['database'])
        assert current == receipt['normalized_link']
        actual = (folder / 'build.log').read_text(encoding='utf-8-sig')
        executed = actual_link_evidence(actual, links[0], joined, policy, receipt['database'])
        assert executed == receipt['executed_link'] == load(folder / 'executed-link.json')
        if actual_normalized is None: actual_normalized = executed['normalized_linker']
        assert actual_normalized == executed['normalized_linker']
        if normalized is None: normalized = current; responses = receipt['responses']
        assert normalized == current and responses == receipt['responses']
        assert static_descriptors((exe / 'JPEGsnoop.exe').read_bytes(), (exe / 'JPEGsnoop.map').read_bytes(), policy, expected) == role
        for region in role['regions']: assert file_info(exe / ('static-' + region['name'] + '.bin')) == region['code']
    assert descriptors['disassembler']['version'] == descriptors['disassembler']['distribution_version'] == expected['disassembler_version']
    return descriptors


def replay(root):
    expected = plan(); report = load(root / 'report.json')
    assert report['plan'] == file_info(PLAN_FILE) and report['fixed_order'] == list(FIXED_NAMES)
    assert report['status'] in ('DIAGNOSTIC_ONLY', 'DIAGNOSTIC_ERROR')
    assert report['acceptance'] == 'UNRESOLVED' and report['release_ready'] is False and report['profile_adoption'] is False
    before, after = load(root / 'source-before.json'), load(root / 'source-after.json')
    assert before == after == report['source_binding']
    assert before['commit'] == git('rev-parse', 'HEAD') and before['tree'] == git('rev-parse', 'HEAD^{tree}')
    assert before['product_commit'] == PRODUCT and before['support_base_commit'] == SUPPORT
    assert before['attempt'] == 1 and before['repository'] == expected['repository']
    assert set(before['files']) == set(git('ls-files').splitlines())
    for name, value in before['files'].items(): assert file_info(ROOT / name) == value
    assert load(root / 'lifecycle-copy.json') == verify_lifecycle_copy()
    prepared = load(root / 'preparation.json')
    assert prepared['plan'] == file_info(PLAN_FILE) and manifest(root / 'inputs') == prepared['fixture']['inputs']
    pin = expected['artifacts']['current']; archive = root / 'archives/current/artifact.zip'
    assert file_info(archive) == {key: pin[key] for key in ('bytes', 'sha256')}
    assert prepared['artifact']['pin'] == pin and prepared['artifact']['all_crc_checked'] is True
    assert manifest(root / 'retained/current') == prepared['artifact']['retained_files']
    with zipfile.ZipFile(archive) as bundle:
        checked_zip(bundle, pin)
        assert identity(bundle.read(expected['fixture_member'])) == expected['fixture']
        assert json.loads(bundle.read(expected['fixture_member']))['jpeg'] == prepared['fixture']
        for name, value in prepared['fixture']['inputs'].items(): assert identity(bundle.read('training-input/jpeg/' + name)) == value
    descriptors = replay_static(root, expected); expected['roles'] = descriptors['roles']
    seal = load(root / 'seal.json'); assert seal['source_binding'] == before and file_info(root / 'seal.json') == report['seal']
    tools = load(root / 'tools/identities.json'); runtime = load(root / 'runtime.json')
    assert seal['tools'] == tools and seal['runtime'] == runtime
    assert tools['P6ProfilerMatrixSampler']['source'] == file_info(ROOT / 'tests/P6ProfilerMatrixSampler.cpp')
    assert tools['P6ProfilerMatrixSampler']['generated_header'] == file_info(root / 'P6ProfilerMatrixDescriptors.h')
    assert runtime['historical_runtime_available'] is False and runtime['common_for_all_four_instrumented_roles'] is True
    assert file_info(root / 'runtime/pgort140.dll') == {key: runtime['chosen'][key] for key in ('bytes', 'sha256')}
    rows = [replay_role(root, i, expected, runtime, tools) for i in range(4)]
    assert report['roles'] == [dict(role=row['role'], status=row['status'], outcome=row['outcome']) for row in rows]
    if report['status'] == 'DIAGNOSTIC_ONLY': assert not report['errors'] and all(row['status'] == 'DIAGNOSTIC_ONLY' for row in rows)
    result = dict(status='DIAGNOSTIC_ONLY', acceptance='UNRESOLVED', release_ready=False, profile_adoption=False,
                  scope='Literal four-link source/static/live/raw evidence; no product or PGO qualification',
                  raw_binding_status='VERIFIED', observed_experiment_status=report['status'],
                  source_binding=before, plan=file_info(PLAN_FILE), seal=file_info(root / 'seal.json'), roles=rows)
    save(root / 'independent-replay.json', result)
    return result


def execute(out):
    expected = plan(); assert os.name == 'nt' and os.environ.get('GITHUB_ACTIONS') == 'true'
    assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted' and os.environ.get('RUNNER_ARCH', '').upper() == 'X64'
    assert C.sizeof(C.c_void_p) == 8
    out = out.resolve(); out.mkdir(parents=True, exist_ok=False)
    record = dict(status='DIAGNOSTIC_ERROR', acceptance='UNRESOLVED', release_ready=False, profile_adoption=False,
                  plan=file_info(PLAN_FILE), roles=[], errors=[], fixed_order=list(FIXED_NAMES))
    try:
        source = source_binding(expected); record['source_binding'] = source; save(out / 'source-before.json', source)
        save(out / 'lifecycle-copy.json', verify_lifecycle_copy())
        folder = out / 'archives/current'; folder.mkdir(parents=True)
        archive = download('current', folder, expected)
        os.environ.pop('GITHUB_TOKEN', None)
        prepared = prepare_fixture(archive, out, expected)
        extract_product(out, expected)
        descriptors = build_variants(out, expected)
        tools = build_tools(out, expected); runtime = choose_runtime(out)
        seal_all(out, expected, source, tools, runtime, descriptors)
        record['seal'] = file_info(out / 'seal.json')
        # All four variants are sealed now. No reconfigure/link is allowed
        # after this point and no product run can choose another descriptor.
        replay_static(out, expected)
        expected['roles'] = descriptors['roles']
        for index in range(4):
            assert common_inputs(out) == load(out / 'common-inputs.json')
            assert file_info(out / 'seal.json') == record['seal']
            row = invoke(index, out, prepared, runtime, tools, expected)
            record['roles'].append(dict(role=FIXED_NAMES[index], status=row['status'], outcome=row.get('outcome')))
            save(out / 'report.json', record)
        record['status'] = 'DIAGNOSTIC_ONLY' if all(row['status'] == 'DIAGNOSTIC_ONLY' for row in record['roles']) else 'DIAGNOSTIC_ERROR'
    except BaseException:
        record['errors'].append(traceback.format_exc()); record['status'] = 'DIAGNOSTIC_ERROR'
    finally:
        try:
            after = source_binding(expected); save(out / 'source-after.json', after)
            assert record.get('source_binding') == after
            if (out / 'private-source.json').exists(): verify_private_source(out)
        except BaseException:
            record['errors'].append(traceback.format_exc()); record['status'] = 'DIAGNOSTIC_ERROR'
        save(out / 'report.json', record)
    if len(record['roles']) == 4:
        try: replay(out)
        except BaseException:
            record['errors'].append(traceback.format_exc()); record['status'] = 'DIAGNOSTIC_ERROR'; save(out / 'report.json', record)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_mutually_exclusive_group(required=True)
    commands.add_argument('--run', type=Path); commands.add_argument('--observe', type=Path); commands.add_argument('--replay', type=Path)
    arguments = parser.parse_args()
    result = observe(arguments.observe) if arguments.observe else replay(arguments.replay.resolve()) if arguments.replay else execute(arguments.run)
    print(json.dumps(dict(status=result['status'], acceptance='UNRESOLVED', release_ready=False, profile_adoption=False)))
    return 0 if result['status'] == 'DIAGNOSTIC_ONLY' else 2


if __name__ == '__main__':
    raise SystemExit(main())
