"""Read the installed integer DDX source and observe the actual legacy dialog.

This is diagnostic evidence, not a parity verdict. No MFC source is copied into
the native product. The separate P41 strict qualification remains unchanged.
"""
from __future__ import annotations

import argparse
import ctypes as C
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
import traceback

INPUTS = ('', 'invalid', '0', '17', '+17', '-1', '4294967295', '4294967296',
          '4294967297', '18446744073709551615', '18446744073709551616',
          ' 17', '17 ', '\t17\t', '17garbage', '17\n', '0x10',
          '000000000000000000000000000000017',
          '0000000000000000000000000000000017',
          '99999999999999999999999999999999999', '-4294967296',
          '-18446744073709551615', '\v17', '17\v')


def info(path):
    raw = Path(path).read_bytes()
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def save(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')


def close_brace(text, start, opening='{', closing='}'):
    """Bound a source region, ignoring delimiters in comments and literals."""
    assert text[start] == opening
    level, state, pos = 0, '', start
    while pos < len(text):
        ch = text[pos]
        pair = text[pos:pos + 2]
        if state in ('"', "'"):
            if ch == '\\':
                pos += 2
                continue
            if ch == state:
                state = ''
        elif state == '//':
            if ch == '\n':
                state = ''
        elif state == '/*':
            if pair == '*/':
                state = ''
                pos += 2
                continue
        elif pair in ('//', '/*'):
            state = pair
            pos += 2
            continue
        elif ch in ('"', "'"):
            state = ch
        elif ch == opening:
            level += 1
        elif ch == closing:
            level -= 1
            if level == 0:
                return pos + 1
        pos += 1
    raise AssertionError('unterminated installed MFC function')


def installed_source(out):
    source = Path(os.environ['VCToolsInstallDir']) / 'atlmfc/src/mfc/dlgdata.cpp'
    raw = source.read_bytes()
    try:
        text = raw.decode('utf-8-sig')
        encoding = 'utf-8-sig'
    except UnicodeDecodeError:
        text = raw.decode('cp1252')
        encoding = 'cp1252'
    # Discover the actual UINT wrapper and its locally defined text/scan
    # helpers. Current MFC need not contain historical helper names at all.
    uncommented = re.sub(r'//[^\n]*|/\*.*?\*/', lambda m: re.sub(r'[^\n]', ' ', m.group()), text, flags=re.S)
    definitions = []
    for match in re.finditer(r'\b([A-Za-z_]\w*)\s*\(', uncommented):
        start = text.rfind('\n', 0, match.start()) + 1
        if not re.search(r'\b(?:void|BOOL|bool|int|UINT|long|DWORD|LONGLONG|ULONGLONG)\b', uncommented[start:match.start()]):
            continue
        end = close_brace(text, match.end() - 1, '(', ')')
        following = re.match(r'\s*\{', uncommented[end:])
        if not following:
            continue
        name = match.group(1)
        signature = text[start:end]
        brace = end + following.end() - 1
        stop = close_brace(text, brace)
        body = text[start:stop]
        code = uncommented[brace + 1:stop - 1]
        called = sorted(set(re.findall(r'\b([A-Za-z_]\w*)\s*\(', code)))
        definitions.append({'name': name, 'signature': signature, 'body': body, 'code': code, 'called': called})
    selected = {i for i, row in enumerate(definitions) if row['name'] == 'DDX_Text' and re.search(r'\bUINT\s*&', row['signature'])}
    assert selected, 'installed UINT DDX_Text definition not found'
    while True:
        called = {name for i in selected for name in definitions[i]['called']}
        extra = {i for i, row in enumerate(definitions) if row['name'] in called and re.search(r'(?:Text|Scanf|Scan)', row['name'])
                 and (row['name'] != 'DDX_Text' or re.search(r'\b(?:BYTE|short|int|UINT|long|LONGLONG|ULONGLONG|DWORD)\s*&', row['signature']))}
        if extra <= selected:
            break
        selected |= extra
    functions = []
    for index in sorted(selected):
        row = definitions[index]
        name, signature, body, code, called = (row[k] for k in ('name', 'signature', 'body', 'code', 'called'))
        # Publish lexical contract evidence, never the Microsoft function
        # bodies. Runtime observations below remain the behavioral oracle.
        literals = re.findall(r'(?:L)?"((?:\\.|[^"\\])*)"', code)
        array_extents = re.findall(r'\b(?:TCHAR|WCHAR|wchar_t|char)\s+\w+\s*\[\s*(\d+)\s*\]', code)
        functions.append({
            'name': name,
            'signature': ' '.join(signature.split()),
            'sha256_utf8': hashlib.sha256(body.encode('utf-8')).hexdigest(),
            'bytes_utf8': len(body.encode('utf-8')),
            'called_identifiers': called,
            'crt_parser_identifiers': [v for v in called if re.search(r'(?:scanf|(?:str|cst|tcst)o[ul]*l|sto[ui]*64)', v, re.I)],
            'input_read_identifiers': [v for v in called if re.search(r'Get(?:DlgItem|Window)Text', v)],
            'whitespace_helper_identifiers': [v for v in called if re.search(r'(?:space|cspn|sspn)', v, re.I)],
            'format_literals': [v for v in literals if '%' in v],
            'whitespace_literals': [v for v in literals if v and not v.replace(' ', '').replace('\\t', '').replace('\\r', '').replace('\\n', '')],
            'declared_text_buffer_elements': [int(v) for v in array_extents],
            'mentions_dynamic_CString': bool(re.search(r'\bCString\b', code)),
            'mentions_errno': bool(re.search(r'\berrno\b', code)),
            'mentions_ERANGE': bool(re.search(r'\bERANGE\b', code)),
            'mentions_int64': bool(re.search(r'\b(?:__int64|int64_t|uint64_t)\b|long\s+long', code)),
            'mentions_uint32': bool(re.search(r'\b(?:UINT|DWORD|uint32_t)\b|unsigned\s+int', code)),
            'mentions_end_pointer': bool(re.search(r'\b\w*[Ee]nd\w*\b', code)),
            'mentions_numeric_limits': bool(re.search(r'\b(?:INT_MAX|UINT_MAX|ULONG_MAX|LLONG_MAX|ULLONG_MAX|numeric_limits)\b', code)),
            'uses_countof': any(v in called for v in ('_countof', '_countof_helper', 'ARRAYSIZE')),
        })
    names = [row['name'] for row in functions]
    facts = out / 'installed-mfc-integer-ddx-facts.json'
    save(facts, {'scope': 'Lexical contract facts and fingerprints only; no source bodies.', 'root': 'UINT DDX_Text',
                 'historical_helpers_defined': [name for name in ('_AfxSimpleScanf', 'DDX_TextWithFormat')
                                                if any(row['name'] == name for row in definitions)],
                 'functions': functions})
    return {'source_file': str(source), 'source': info(source), 'encoding': encoding, 'functions': names,
            'facts': info(facts), 'compiler_version': os.environ.get('VCToolsVersion')}


def probe(exe, product, folder, value):
    from ctypes import wintypes as W
    import P122RuntimeBaseline as g

    folder.mkdir()
    process = subprocess.Popen([str(exe), '--resource', str(product), '--dialog', 'video-range', '--show'],
                               cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               creationflags=subprocess.CREATE_NO_WINDOW)
    result = {'input': value}
    get_long = g.api(g.U, 'GetWindowLongPtrW', C.c_ssize_t, W.HWND, C.c_int)

    def own(window):
        pid = W.DWORD()
        assert process.poll() is None and window and g.pidof(window, C.byref(pid)) and pid.value == process.pid
        return window

    def text(window):
        length = g.message(own(window), 0xe)
        assert 0 <= length <= 4096
        buffer = C.create_unicode_buffer(length + 2)
        g.message(window, 0xd, len(buffer), C.addressof(buffer))
        return buffer.value

    def dialog(caption):
        return next((w for w in g.owned(process.pid) if g.visible(w) and g.txt(g.klass, w) == '#32770'
                     and g.txt(g.title, w) == caption), None)

    def control(window, cid):
        item = own(g.getdlgitem(own(window), cid))
        assert g.visible(item) and g.enabled(item)
        return item

    def press(window, cid):
        item = control(window, cid)
        assert g.txt(g.klass, item).lower() == 'button'
        assert g.post(window, 0x111, cid, item)

    def state(window):
        return {'rect': g.coords(g.rect, own(window)),
                'children': [{'id': g.controlid(child), 'class': g.txt(g.klass, child), 'text': text(child),
                              'style': get_long(child, -16) & 0xffffffff,
                              'selection': g.message(child, 0xb0) if g.txt(g.klass, child).lower() == 'edit' else None}
                             for child in g.collect(g.enumchild, window)]}

    try:
        window = g.wait(lambda: dialog('Video Export Range'), 'legacy numeric dialog', 20)
        for cid, content in ((1157, value), (1158, '0')):
            buffer = C.create_unicode_buffer(content)
            assert g.message(control(window, cid), 0xc, 0, C.addressof(buffer))
        result['before'] = state(window)
        press(window, 1)
        end = time.monotonic() + 15
        error = None
        while time.monotonic() < end:
            if process.poll() is not None:
                break
            error = dialog('JPEGsnoop')
            if error:
                break
            time.sleep(.02)
        else:
            raise AssertionError('legacy numeric action did not finish')
        if error:
            assert not g.enabled(own(window))
            result['validation'] = state(error)
            buttons = [w for w in g.collect(g.enumchild, error)
                       if g.txt(g.klass, w).lower() == 'button' and g.visible(w) and g.enabled(w)]
            assert len(buttons) == 1 and text(own(buttons[0])) == 'OK'
            press(error, g.controlid(buttons[0]))
            g.wait(lambda: not dialog('JPEGsnoop') and g.enabled(window), 'legacy numeric message dismissed', 15)
            result['after'] = state(window)
            press(window, 2)
        stdout, stderr = process.communicate(timeout=15)
        (folder / 'host.stdout').write_bytes(stdout)
        (folder / 'host.stderr').write_bytes(stderr)
        assert process.returncode == 0 and not stderr
        result['output'] = json.loads(stdout.decode('utf-8'))
        assert result['output']['error'] == 0
        assert result['output']['result'] == (2 if error else 1)
        result['accepted'] = not bool(error)
    except Exception:
        result['error'] = traceback.format_exc()
        raise
    finally:
        if process.poll() is None:
            process.kill()
        stdout, stderr = process.communicate(timeout=10)
        if not (folder / 'host.stdout').exists():
            (folder / 'host.stdout').write_bytes(stdout)
            (folder / 'host.stderr').write_bytes(stderr)
        save(folder / 'numeric.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--legacy', required=True, type=Path)
    parser.add_argument('--resource', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    assert os.name == 'nt' and os.environ.get('GITHUB_ACTIONS') == 'true'
    assert os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    exe, product, out = args.legacy.resolve(), args.resource.resolve(), args.out.resolve()
    assert exe.is_file() and product.is_file() and not out.exists()
    out.mkdir(parents=True)
    report = {'scope': 'Installed MFC integer DDX source and actual legacy observations only; no parity verdict.',
              'runner': info(__file__), 'legacy_executable': info(exe), 'resource_product': info(product),
              'observations': [], 'failures': []}
    try:
        try:
            report['installed_source'] = installed_source(out)
        except Exception:
            report['failures'].append({'source_read': traceback.format_exc()})
        for index, value in enumerate(INPUTS):
            try:
                observed = probe(exe, product, out / f'number-{index:02d}', value)
                report['observations'].append(observed)
                print(json.dumps({'input': value, 'accepted': observed['accepted'],
                                  'value': observed['output']['model']['minimum_value']}, ensure_ascii=True), flush=True)
            except Exception:
                report['failures'].append({'input': value, 'error': traceback.format_exc()})
        assert not report['failures'], report['failures']
    finally:
        save(out / 'numeric-diagnostics.json', report)


if __name__ == '__main__':
    main()
