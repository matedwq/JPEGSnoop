#!/usr/bin/env python3
"""Additional real product commands for the P44 read-only GUI observer.

All commands operate on the disposable fixture, local profile and local
database. No application state is injected and no network submission occurs.
"""
from __future__ import annotations
import hashlib
from pathlib import Path
import re


def fingerprint(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def parse_database(raw):
    position = 0
    def string():
        nonlocal position
        start = position
        while position + 2 <= len(raw):
            position += 2
            if raw[position - 2:position] == b'\0\0':
                return raw[start:position - 2].decode('utf-16-le')
        raise AssertionError('unterminated database string')
    assert [string() for _ in range(3)] == ['JPEGsnoop', '03', '*DB*']
    assert position + 4 <= len(raw)
    count = int.from_bytes(raw[position:position + 4], 'little')
    position += 4
    assert count <= 300
    fields = ('make', 'model', 'editor', 'quality', 'signature', 'rotated',
              'subsampling', 'software_trim', 'software_display')
    rows = [dict(zip(fields, [string() for _ in fields])) for _ in range(count)]
    assert string() == '*Z*' and position == len(raw)
    return rows


def document_routes(p, frame, work, ids):
    import winreg
    g = p.g
    source = work / 'inputs/p44-fixture.jpg'
    raw = source.read_bytes()
    database = work / 'database/JPEGsnoop_db.dat'
    initial_database = database.read_bytes()
    assert parse_database(initial_database) == []
    result = p.report['application_results']
    log = next(w for w in g.collect(g.enumchild, frame) if g.txt(g.klass, w) == 'RICHEDIT50W')

    def opened(command, caption, name):
        p.command(frame, ids[command])
        window = p.opened(caption)
        assert not g.enabled(frame)
        p.capture(window, name)
        return window

    def close(window, caption, accept=False):
        p.press(window, 1 if accept else 2)
        p.closed(caption, frame)

    def text(window, identifier):
        return p.text(p.control(window, ids[identifier]))

    def check(window, identifier):
        return g.message(p.control(window, ids[identifier]), 0xf0)

    def reprocess(name):
        p.command(frame, ids['ID_FILE_REPROCESS'])
        g.wait(lambda: g.enabled(frame) and 'Marker: EOI' in p.text(log), name, 30)
        p.capture(frame, name)
        return p.text(log)

    caption = 'Lookup File Offset of MCU'
    window = opened('ID_TOOLS_LOOKUPMCUOFFSET', caption, 'lookup-initial')
    assert text(window, 'IDC_RNGX') == '(0..63)' and text(window, 'IDC_RNGY') == '(0..47)'
    p.press(window, ids['IDC_BTN_CALC'])
    g.wait(lambda: text(window, 'IDC_OFFSET') != 'Not Calculated', 'real MCU lookup callback', 10)
    value = text(window, 'IDC_OFFSET')
    assert value == '0x0000026F : 0', ('frozen fixture MCU offset', value)
    result['lookup_offset'] = value
    p.capture(window, 'lookup-calculated')
    close(window, caption)

    caption = 'Detailed Scan Decode Options'
    window = opened('ID_SCANSEGMENT_DETAILEDDECODE', caption, 'detail-initial')
    identifiers = ('IDC_EDIT1', 'IDC_EDIT2', 'IDC_EDIT3')
    assert [text(window, key) for key in identifiers] == ['0', '0', '1'] and check(window, 'IDC_CHECK1') == 0
    p.press(window, ids['IDC_BTN_LOAD'])
    g.wait(lambda: check(window, 'IDC_CHECK1') == 1, 'load actual last marker coordinates', 10)
    assert [text(window, key) for key in identifiers] == ['0', '0', '0']
    p.capture(window, 'detail-loaded-coordinates')
    close(window, caption)
    window = opened('ID_SCANSEGMENT_DETAILEDDECODE', caption, 'detail-cancel-reopened')
    assert [text(window, key) for key in identifiers] == ['0', '0', '1'] and check(window, 'IDC_CHECK1') == 0
    close(window, caption)

    caption = 'File Overlay Test'
    window = opened('ID_TOOLS_FILEOVERLAY', caption, 'overlay-initial')
    assert check(window, 'IDC_OVREN') == 0 and text(window, 'IDC_OVRLEN') == '0'
    offset = 8
    p.set_text(window, ids['IDC_OVRPOS'], f'{offset:X}')
    p.press(window, ids['IDC_OVR_LOAD'])
    expected_hex = '0x ' + ' '.join(f'{value:02X}' for value in raw[offset:offset + 8]) + ' ...'
    expected_bin = '0b ' + ' '.join(f'{value:08b}' for value in raw[offset:offset + 8]) + ' ...'
    g.wait(lambda: text(window, 'IDC_OVRCUR') == expected_hex, 'actual overlay clean byte reader', 10)
    assert text(window, 'IDC_OVRCURBIN') == expected_bin
    result['overlay_clean_read'] = {'offset': offset, 'hex': expected_hex, 'binary': expected_bin}
    p.capture(window, 'overlay-loaded-original')
    close(window, caption)
    # Apply an identity overlay through the real document callback. It must
    # persist in the in-memory overlay and leave the owned source bytes intact.
    window = opened('ID_TOOLS_FILEOVERLAY', caption, 'overlay-before-commit')
    p.set_text(window, ids['IDC_OVRPOS'], '0')
    p.set_text(window, ids['IDC_OVRLEN'], '1')
    p.set_text(window, ids['IDC_OVRNEW'], 'FF')
    p.toggle(window, ids['IDC_OVREN'])
    assert check(window, 'IDC_OVREN') == 1
    p.capture(window, 'overlay-identity-configured')
    close(window, caption, True)
    p.capture(frame, 'overlay-identity-applied')
    window = opened('ID_TOOLS_FILEOVERLAY', caption, 'overlay-committed-reopened')
    assert check(window, 'IDC_OVREN') == 1 and text(window, 'IDC_OVRLEN') == '1'
    assert text(window, 'IDC_OVRNEW') == 'FF' and text(window, 'IDC_OVRPOS') == '0x00000000'
    p.toggle(window, ids['IDC_OVREN'])
    close(window, caption, True)
    p.capture(frame, 'overlay-disabled')
    assert source.read_bytes() == raw

    # An inert owned JPEG is also an exact byte fixture for the DQT search.
    # It is opened only as data by the existing executable-search command.
    p.choose(frame, 'Open Executable file for Search', source, 'dqt-source', ids['ID_TOOLS_SEARCHEXECUTABLEFORDQT'])
    g.wait(lambda: '  Done Search' in p.text(log), 'actual DQT search completed', 30)
    p.capture(frame, 'dqt-search-complete')
    search = p.text(log).split('*** Searching Executable for DQT ***')[-1]
    offset = raw.index(b'\xff\xdb') + 5
    assert str(source) in search and f'Found @ 0x{offset:08X}' in search
    result['dqt_search'] = {'table_offset': offset, 'text': search}
    analysis = reprocess('tools-analysis-restored')

    # Submit only to the disposable local database. Check the actual registry
    # immediately before the command and again before accepting the modal.
    def offline():
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, g.REG + r'\General') as key:
            assert winreg.QueryValueEx(key, 'DbSubmitNet') == (0, winreg.REG_DWORD)
            value, kind = winreg.QueryValueEx(key, 'UserDbPath')
            assert kind == winreg.REG_SZ and Path(value) == database.parent

    observations = result['database_steps'] = {}
    def disk(name, wanted):
        observed = database.read_bytes()
        rows = parse_database(observed)
        assert rows == wanted, (name, rows, wanted)
        path = p.folder / ('database-' + name + '.dat')
        path.write_bytes(observed)
        observations[name] = {'file': path.name, 'raw': fingerprint(observed), 'rows': rows}
        offline()
        return observed

    signature = re.search(r'(?m)^  Signature: +([0-9A-F]{32})\r?$', analysis)
    rotated = re.search(r'(?m)^  Signature \(Rotated\): +([0-9A-F]{32})\r?$', analysis)
    subsampling = re.search(r'(?m)^  Chroma subsampling: +([^\r\n]+)\r?$', analysis)
    assert signature and rotated and subsampling
    assert signature[1] == '013BA18D5561625796E986FDBC09F846'
    normal, reverse = sorted((signature[1], rotated[1]))
    software, quality = 'P44 Local Fixture', 'Q90-local'
    expected = {'make': '', 'model': '', 'editor': '2', 'quality': quality,
                'signature': normal, 'rotated': reverse, 'subsampling': subsampling[1],
                'software_trim': '', 'software_display': software}
    submit_caption = 'Submit Compression Signature to Database'
    manage_caption = 'Manage User Database'
    offline()
    window = opened('ID_TOOLS_ADDCAMERATODB', submit_caption, 'signature-cancel-initial')
    assert text(window, 'IDC_SIG') == signature[1]
    close(window, submit_caption)
    assert disk('cancelled', []) == initial_database
    window = opened('ID_TOOLS_ADDCAMERATODB', submit_caption, 'signature-submit-initial')
    p.toggle(window, ids['IDC_RADIO_SW'])
    assert check(window, 'IDC_RADIO_SW') == 1
    p.set_text(window, ids['IDC_USER_SOFTWARE'], software)
    p.set_text(window, ids['IDC_QUAL'], quality)
    p.capture(window, 'signature-local-configured')
    offline()
    p.press(window, 1)
    notice = p.opened('JPEGsnoop')
    assert 'Added Compression signature to database' in [p.text(child) for child in g.collect(g.enumchild, notice)]
    p.capture(notice, 'signature-local-result')
    added = disk('added-before-ack', [expected])
    p.press(notice, 2)
    p.closed('JPEGsnoop')
    p.closed(submit_caption, frame)
    assert disk('added', [expected]) == added
    analysis = reprocess('signature-local-reprocessed')
    assert 'Searching Compression Signatures: (3347 built-in, 1 user(*) )' in analysis
    assert any('*SW :' in line and software in line and quality in line for line in analysis.splitlines())

    window = opened('ID_TOOLS_MANAGELOCALDB', manage_caption, 'database-manage-added')
    listing = p.control(window, ids['IDC_LIST'])
    assert g.message(listing, 0x18b) == 1
    g.message(listing, 0x186, 0)
    p.press(window, ids['IDC_REMOVE'])
    g.wait(lambda: g.message(listing, 0x18b) == 0, 'pending local DB remove', 10)
    p.capture(window, 'database-remove-pending')
    close(window, manage_caption)
    assert disk('remove-cancel', [expected]) == added
    window = opened('ID_TOOLS_MANAGELOCALDB', manage_caption, 'database-cancel-reopened')
    assert g.message(p.control(window, ids['IDC_LIST']), 0x18b) == 1
    close(window, manage_caption, True)
    assert disk('stored-reloaded', [expected]) == added
    window = opened('ID_TOOLS_MANAGELOCALDB', manage_caption, 'database-before-remove-all')
    listing = p.control(window, ids['IDC_LIST'])
    p.press(window, ids['IDC_REMOVEALL'])
    g.wait(lambda: g.message(listing, 0x18b) == 0, 'remove all owned local entries', 10)
    p.capture(window, 'database-remove-all-pending')
    close(window, manage_caption, True)
    assert disk('removed', []) == initial_database
    analysis = reprocess('database-restored-analysis')
    assert 'Searching Compression Signatures: (3347 built-in, 0 user(*) )' in analysis
    assert database.read_bytes() == initial_database and source.read_bytes() == raw


def verify_document_routes(folder, report):
    result = report['application_results']
    assert result['lookup_offset'] == '0x0000026F : 0'
    assert result['overlay_clean_read']['offset'] == 8
    assert f"Found @ 0x{result['dqt_search']['table_offset']:08X}" in result['dqt_search']['text']
    steps = result['database_steps']
    assert set(steps) == {'cancelled', 'added-before-ack', 'added', 'remove-cancel', 'stored-reloaded', 'removed'}
    for name, item in steps.items():
        assert item['file'] == 'database-' + name + '.dat'
        raw = (folder / item['file']).read_bytes()
        assert fingerprint(raw) == item['raw'] and parse_database(raw) == item['rows']
    assert steps['cancelled']['raw'] == steps['removed']['raw'] == report['database_before']
    assert steps['cancelled']['rows'] == steps['removed']['rows'] == []
    assert steps['added']['raw'] == steps['added-before-ack']['raw'] == steps['remove-cancel']['raw'] == steps['stored-reloaded']['raw']
    assert len(steps['added']['rows']) == 1 and steps['added']['rows'][0]['software_display'] == 'P44 Local Fixture'
