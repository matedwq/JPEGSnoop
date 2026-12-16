"""Differential observation of the frozen actual CLI and native command owners."""
from __future__ import annotations
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import traceback

from NativeApplicationIntegration import ROOT, run, save, sha

def block_end(text, start):
    assert text[start] == '{'
    depth, i = 1, start + 1
    while depth:
        if text.startswith('//', i): i = text.index('\n', i); continue
        if text.startswith('/*', i): i = text.index('*/', i) + 2; continue
        if text[i] in '\"\'':
            quote = text[i]; i += 1
            while text[i] != quote: i += 2 if text[i] == '\\' else 1
            i += 1; continue
        depth += (text[i] == '{') - (text[i] == '}')
        i += 1
    return i

def build_reference(reference_directory, arch, out):
    # Reuse the already-generated frozen project, not a mutable product tree.
    # Its old executable was copied before these observer-only startup edits.
    app = reference_directory / 'build/NativeBatchApp.cpp'
    text = app.read_text(encoding='utf-8-sig')
    original = text
    marker = 'class CMyCommandParser'
    assert text.count(marker) == 1
    prefix = '''#include <string>
#include <vector>
static std::vector<std::wstring> observedCommandMessages;
static std::vector<std::wstring> observedParserMessages;
static int ObserveParserMessage(LPCTSTR text) {
    observedParserMessages.emplace_back(text); return IDOK;
}
'''
    text = text.replace(marker, prefix + marker)
    start = text.index(marker)
    body = text.index('{', start)
    end = block_end(text, body)
    parser = text[start:end]
    assert parser.count('AfxMessageBox(strTmp)') == 1
    text = text[:start] + parser.replace('AfxMessageBox(strTmp)', 'ObserveParserMessage(strTmp)') + text[end:]
    signature = 'void CJPEGsnoopApp::CmdLineMessage(CString strMsg)'
    assert text.count(signature) == 1
    begin = text.index('{', text.index(signature)); end = block_end(text, begin)
    text = text[:begin] + '''{
    observedCommandMessages.emplace_back(strMsg.GetString(), static_cast<std::size_t>(strMsg.GetLength()));
}''' + text[end:]
    include = (ROOT / 'tests/NativeApplicationCommandLineObserver.inl').resolve().as_posix()
    anchor = 'BOOL CJPEGsnoopApp::InitInstance()'
    assert text.count(anchor) == 1
    text = text.replace(anchor, '#include "' + include + '"\n' + anchor)
    anchor = 'int result = argv ? ('
    assert text.count(anchor) == 1
    text = text.replace(anchor, anchor +
        'argc>=3 && (wcscmp(argv[1],L"--parse")==0 || wcscmp(argv[1],L"--execute")==0 || wcscmp(argv[1],L"--file-errors")==0 || wcscmp(argv[1],L"--window-search")==0) ? '
        'RunCommandObservation(argc,argv,[this]{DoCmdLineCore();}) : ')
    app.write_text(text, encoding='utf-8-sig')
    run(['msbuild', reference_directory / 'build/NativeBatchHarness.vcxproj', '/m:2',
         '/p:Configuration=Release', '/p:Platform=' + arch, '/v:normal'], out / 'reference-build.log')
    executable = out / 'LegacyCommandLine.exe'
    shutil.copyfile(reference_directory / 'build/out/NativeBatchHarness.exe', executable)
    return executable, {'generated_app_before': sha(original.encode('utf-8')),
        'generated_app_after': sha(text.encode('utf-8')),
        'observer': sha((ROOT / 'tests/NativeApplicationCommandLineObserver.inl').read_bytes()),
        'window_observer': sha((ROOT / 'tests/NativeApplicationWindowObserver.inl').read_bytes()),
        'window_provenance': sha((ROOT / 'tests/NativeApplicationWindowProvenance.json').read_bytes()),
        'exe': sha(executable.read_bytes()),
        'changes': ['test dispatch', 'parser message receiver', 'console message receiver', 'virtual file-read observer']}

def decode_state(data):
    offset = 0
    def number():
        nonlocal offset
        value = struct.unpack_from('<I', data, offset)[0]; offset += 4
        return value
    def text():
        nonlocal offset
        count = number(); value = data[offset:offset + count * 2].decode('utf-16le', errors='surrogatepass')
        offset += count * 2; return value
    assert number() == 0x31434c4e
    result = {'shell': number(), 'shell_path': text()}
    names = ('gui', 'interactive', 'help', 'open', 'output', 'batch', 'recursive', 'extract',
             'dht_avi', 'done', 'scan', 'maker', 'scan_dump', 'histogram', 'histogram_y', 'dht_expand', 'hide_unknown')
    result.update({name: number() for name in names})
    result['offset_mode'] = number(); result['offset_position'] = number()
    result['input'] = text(); result['output_path'] = text(); result['batch_path'] = text()
    result['parser_messages'] = [text() for _ in range(number())]
    result['command_messages'] = [text() for _ in range(number())]
    assert offset == len(data)
    return result

def compare_windows(reference,candidate,out):
    source=out/'window-inputs'; source.mkdir()
    cases=[]
    def add(name,data,start=0,forward=True):
        path=source/name;path.write_bytes(data);cases.append((name,path,start,forward))
    add('long-no-signature.bin',b'\x11'*(7*131072+3))
    for position in (131070,131071,131072,131073,245760):
        data=bytearray(b'\x11'*(3*131072+7));data[position:position+3]=b'\xff\xd8\xff'
        add(f'boundary-{position}.bin',data)
    add('eof-probe.bin',b'\x11'*131073+b'\xff')
    data=bytearray(b'\x11'*(2*131072+7));data[131071:131074]=b'\xff\xd8\xff'
    add('reverse-boundary.bin',data,len(data)-1,False)
    records={};failed=[]
    for label,path,start,forward in cases:
        pair={};before=sha(path.read_bytes())
        for role,exe in [('reference',reference),('candidate',candidate)]:
            target=out/(label+'-'+role+'.bin')
            run([exe,'--window-search',target,path,str(start),str(int(forward))],out/(label+'-'+role+'.log'))
            raw=target.read_bytes();values=struct.unpack('<'+'I'*(len(raw)//4),raw)
            assert values[0]==0x31574e44 and len(values)==7+3*values[6]
            pair[role]={'matched':values[1],'position':values[2],'cache_ok':values[3],
                'skipped':values[4]+(values[5]<<32),
                'reads':[{'offset':values[i]+(values[i+1]<<32),'bytes':values[i+2]} for i in range(7,len(values),3)]}
            assert sha(path.read_bytes())==before
        equal=pair['reference']==pair['candidate']
        records[label]={'status':'PASS' if equal else 'FAIL','input_sha256':before,**pair}
        if not equal:failed.append(label)
    return {'status':'FAIL' if failed else 'PASS','cases':records,'failures':failed}

def compare(reference_directory, candidate, arch, out):
    assert os.name == 'nt'
    from NativeApplicationIntegration import owner_fixtures
    out.mkdir()
    reference, provenance = build_reference(reference_directory, arch, out)
    result = {'status': 'RUNNING', 'reference': provenance, 'candidate_sha256': sha(candidate.read_bytes()), 'cases': {}}
    cases = [[], ['photo.jpg'], ['one.jpg', 'two.jpg'], [''], ['-help'], ['/h'], ['-?'],
        ['-i', '-photo.jpg', '-o', '/journal.txt'], ['-b', '-folder'], ['-br', '/folder'],
        ['-i'], ['-o'], ['-offset_pos'], ['-offset_pos', '-17'], ['-offset_pos', 'junk'],
        ['-offset_pos', '4294967295'], ['-offset_srch2', '-offset_start', '-offset_srch1'],
        ['-scan', '-maker', '-scandump', '-histo_y', '-dhtexp', '-exif_hide_unk', '-ext_all', '-ext_dht_avi', '-done'],
        ['-SCAN', '-i', 'ignored.jpg'], ['photo.jpg', '-help'], ['photo.jpg', '-i', 'second.jpg'],
        ['photo.jpg', '-offset_pos', '12'], ['-b', 'folder', 'photo.jpg']]
    failures = []
    result['window_boundaries']=compare_windows(reference,candidate,out)
    if result['window_boundaries']['status']!='PASS': failures.append('window-boundaries')
    save(out / 'comparison.json', result)
    errors = {}
    for role, exe in [('reference', reference), ('candidate', candidate)]:
        path = out / ('file-errors-' + role + '.bin')
        run([exe, '--file-errors', path], out / ('file-errors-' + role + '.log'))
        data = path.read_bytes()
        assert struct.unpack_from('<II', data) == (0x31455246, 65536)
        errors[role] = {'mapping': list(struct.unpack_from('<65536I', data, 8)), 'messages': []}
        offset = 8 + 65536 * 4
        for index in range(45):
            count = struct.unpack_from('<I', data, offset)[0]; offset += 4
            errors[role]['messages'].append(data[offset:offset + count * 2].decode('utf-16le'))
            offset += count * 2
        assert offset == len(data)
    mismatches = {code: {'reference': before, 'candidate': after}
        for code, (before, after) in enumerate(zip(errors['reference']['mapping'], errors['candidate']['mapping']))
        if before != after}
    message_mismatches = {index: {'reference': before, 'candidate': after}
        for index, (before, after) in enumerate(zip(errors['reference']['messages'], errors['candidate']['messages']))
        if before != after}
    if mismatches or message_mismatches: failures.append('file-errors')
    result['file_errors'] = {'status': 'FAIL' if mismatches or message_mismatches else 'PASS',
        'mapping_mismatches': mismatches, 'message_mismatches': message_mismatches,
        'windows_error_codes_compared': 65536, 'messages_compared': 45}
    save(out / 'comparison.json', result)
    for index, args in enumerate(cases):
        label = f'parse-{index:02}'
        records = {}
        for role, exe in [('reference', reference), ('candidate', candidate)]:
            path = out / f'{label}-{role}.bin'
            run([exe, '--parse', path, *args], out / f'{label}-{role}.log')
            records[role] = decode_state(path.read_bytes())
        okay = records['reference'] == records['candidate']
        if not okay: failures.append(label)
        result['cases'][label] = {'args': args, 'status': 'PASS' if okay else 'FAIL', **records}
    work = out / 'identical_paths'
    owner_fixtures(work)
    base = {p.relative_to(work): p.read_bytes() for p in work.rglob('*') if p.is_file()}
    (work / 'café.jpg').write_bytes(base[Path('image.jpg')])
    base[Path('café.jpg')] = base[Path('image.jpg')]
    execution = [
        ('help', ['-help', '-done']),
        ('single', ['-i', work / 'image.jpg', '-o', work / 'report.txt']),
        ('offset-search', ['-offset_srch1', '-i', work / 'sequence.bin', '-o', work / 'report.txt']),
        ('offset-position', ['-offset_pos', '6', '-i', work / 'sequence.bin', '-o', work / 'report.txt']),
        ('all', ['-i', work / 'sequence.bin', '-o', work / 'extract.jpg', '-ext_all', '-done']),
        ('batch', ['-b', work / 'catalog']),
        ('recursive-all', ['-br', work / 'catalog', '-ext_all']),
        ('unicode', ['-i', work / 'café.jpg', '-o', work / 'report.txt']),
        ('missing', ['-i', work / 'missing.jpg', '-o', work / 'report.txt']),
        ('missing-parent', ['-i', work / 'nonexistent-parent' / 'missing.jpg', '-o', work / 'report.txt']),
        ('directory-input', ['-i', work / 'catalog', '-o', work / 'report.txt']),
    ]
    for label, args in execution:
        records = {}
        try:
            for role, exe in [('reference', reference), ('candidate', candidate)]:
                for path in work.rglob('*'):
                    if path.is_file() and path.relative_to(work) not in base: path.unlink()
                for relative, data in base.items(): (work / relative).write_bytes(data)
                state = out / f'{label}-{role}.bin'
                run([exe, '--execute', state, *args], out / f'{label}-{role}.log')
                for relative, data in base.items(): assert (work / relative).read_bytes() == data, ('input mutated', role, relative)
                outputs = {p.relative_to(work).as_posix(): p.read_bytes() for p in work.rglob('*')
                           if p.is_file() and p.relative_to(work) not in base}
                retained = out / 'outputs' / label / role
                for relative, data in outputs.items():
                    path = retained / relative; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(data)
                records[role] = {'state': decode_state(state.read_bytes()),
                    'files': {name: {'bytes': len(data), 'sha256': sha(data)} for name, data in outputs.items()}}
            okay = records['reference'] == records['candidate']
            if not okay: failures.append(label)
            result['cases'][label] = {'status': 'PASS' if okay else 'FAIL', **records}
        except Exception:
            failures.append(label)
            result['cases'][label] = {'status': 'FAIL', 'traceback': traceback.format_exc(), **records}
        save(out / 'comparison.json', result)
    result['status'] = 'FAIL' if failures else 'PASS'
    result['failed'] = failures
    save(out / 'comparison.json', result)
    assert not failures, failures
    return result
