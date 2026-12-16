#!/usr/bin/env python3
"""Portable negative controls for the P7 ordinary UI evidence adapter.

This runs no Windows application and makes no UI qualification claim. It
checks the exact frozen version patch, retained PE version resources, and the
separate external-desktop wire format before spending a native runner.
"""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import traceback


def info(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def version_values(raw):
    """Return string value byte spans from a bounded VS_VERSIONINFO tree."""
    values = {}
    def align(n): return (n + 3) & ~3
    def visit(at, ceiling):
        assert at + 6 <= ceiling <= len(raw)
        size, count, kind = struct.unpack_from('<HHH', raw, at)
        assert size >= 8 and at + size <= ceiling and kind in (0, 1)
        end, key_end = at + size, at + 6
        while key_end + 2 <= end and raw[key_end:key_end + 2] != b'\0\0': key_end += 2
        assert key_end + 2 <= end
        key = raw[at + 6:key_end].decode('utf-16-le')
        value_at = align(key_end + 2)
        value_size = count * 2 if kind == 1 else count
        assert value_at + value_size <= end
        if key in ('FileVersion', 'ProductVersion'):
            assert kind == 1 and count > 1 and key not in values
            values[key] = (value_at, value_size, raw[value_at:value_at + value_size])
        child = align(value_at + value_size)
        while child < end:
            if end - child < 6:
                assert not any(raw[child:end]); break
            child_size = visit(child, end)
            child = align(child + child_size)
        return size
    visit(0, len(raw))
    assert set(values) == {'FileVersion', 'ProductVersion'}
    return values


def run(args):
    root = args.driver_root.resolve()
    path = root / 'tests/P7OrdinaryProductUi.py'
    assert path.is_file()
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location('p7_ordinary_preflight_driver', path)
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    support = {name: info((root / name).read_bytes()) for name in driver.SUPPORT}
    result = {'status': 'RUNNING', 'scope': 'PORTABLE_DRIVER_NEGATIVE_CONTROLS_ONLY',
              'driver_revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip(),
              'driver_support': support, 'windows_execution': False, 'cases': {}, 'references': []}
    def check(name, function):
        try:
            function()
            result['cases'][name] = {'status': 'PASS'}
        except Exception:
            result['cases'][name] = {'status': 'FAIL', 'error': traceback.format_exc()}
    def rejects(function):
        try: function()
        except AssertionError: return
        raise AssertionError('The malformed evidence was accepted')

    frozen = {name: subprocess.check_output(['git', 'show', driver.ui.PIN + ':' + name], cwd=root)
              for name in ('source/snoop.h', 'source/JPEGsnoop.rc')}
    result['frozen_source_pin'] = driver.ui.PIN
    result['frozen_source_bytes'] = {name: info(raw) for name, raw in frozen.items()}
    result['current_source_version'] = driver.version_of_source()
    version = result['current_source_version']
    if version == '1.8.6.8': version = '1.8.6.9'
    result['patch_target_version'] = version
    def write_sources(folder):
        for name, raw in frozen.items():
            target = folder / name; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(raw)
    with tempfile.TemporaryDirectory(prefix='jpegsnoop-p7-preflight-') as temporary:
        temporary = Path(temporary)
        def version_patch():
            folder = temporary / 'version-patch'; write_sources(folder)
            patch = driver.patch_version(folder, version)
            assert set(patch) == set(frozen)
            for name, before in frozen.items():
                raw = (folder / name).read_bytes()
                if name.endswith('snoop.h'):
                    expected = before.replace(b'#define VERSION_STR _T("1.8.6.8")',
                        ('#define VERSION_STR _T("' + version + '")').encode())
                else:
                    expected = before.replace(b'1,8,6,8', version.replace('.', ',').encode()).replace(b'1.8.6.8', version.encode())
                assert raw == expected and patch[name]['before'] == info(before) and patch[name]['after'] == info(raw)
        check('exact-frozen-version-only-patch', version_patch)
        for name, token in (('source/snoop.h', b'#define VERSION_STR _T("1.8.6.8")'),
                            ('source/JPEGsnoop.rc', b'1.8.6.8')):
            def unexpected_occurrence(name=name, token=token):
                folder = temporary / ('unexpected-' + Path(name).name); write_sources(folder)
                (folder / name).write_bytes(frozen[name] + b'\n' + token + b'\n')
                rejects(lambda: driver.patch_version(folder, version))
            check('reject-extra-version-occurrence-' + Path(name).name, unexpected_occurrence)

        from P121UiResourceBaseline import pe_resources
        for index, supplied in enumerate(args.reference_exe):
            exe = supplied.resolve(); before = exe.read_bytes()
            versions = [raw for keys, raw, _ in pe_resources(before) if keys[0] == 16]
            assert len(versions) == 1
            raw = versions[0]
            assert before.count(raw) == 1
            offset = before.index(raw)
            pe = struct.unpack_from('<I', before, 60)[0]
            assert before[:2] == b'MZ' and before[pe:pe + 4] == b'PE\0\0'
            machine = struct.unpack_from('<H', before, pe + 4)[0]
            assert machine in (0x8664, 0xaa64)
            result['references'].append({'path': str(exe), 'exe': info(before), 'machine': machine,
                                         'version_resource': info(raw), 'expected_version': '1.8.6.8'})
            prefix = f'retained-reference-{index}-'
            check(prefix + 'original-version', lambda: driver.verify_version(exe, '1.8.6.8'))
            check(prefix + 'reject-wrong-version', lambda: rejects(lambda: driver.verify_version(exe, version)))
            values = version_values(raw)
            for key, (at, size, text) in values.items():
                assert text == '1.8.6.8\0'.encode('utf-16-le')
                changed = bytearray(before)
                changed[offset + at:offset + at + size] = '1.8.6.9\0'.encode('utf-16-le')
                target = temporary / f'reference-{index}-wrong-{key}.exe'; target.write_bytes(changed)
                check(prefix + 'reject-wrong-' + key,
                      lambda target=target: rejects(lambda: driver.verify_version(target, '1.8.6.8')))
            signature = struct.pack('<I', 0xfeef04bd)
            assert raw.count(signature) == 1
            at = offset + raw.index(signature) + 8
            changed = bytearray(before); changed[at] ^= 1
            target = temporary / f'reference-{index}-wrong-fixed.exe'; target.write_bytes(changed)
            check(prefix + 'reject-wrong-fixed-version',
                  lambda target=target: rejects(lambda: driver.verify_version(target, '1.8.6.8')))
            assert exe.read_bytes() == before

    width, height = 9, 7
    raw = driver.MAGIC + struct.pack('<III', width, height, driver.FLAGS) + bytes(range(189))
    state = {'desktop_surface': {'method': 'BitBlt whole active owned desktop',
             'origin': [-4, -3], 'extent': [width, height]},
             'window': {'rect': [-3, -2, 4, 3], 'style': 0}}
    check('external-wire-and-negative-origin-surface', lambda: (driver.decode(raw), driver.verify_surface(raw, state)))
    malformed = {
        'truncated-header': raw[:19], 'wrong-magic': b'P41RGB01' + raw[8:],
        'wrong-flags': raw[:16] + struct.pack('<I', 7) + raw[20:],
        'truncated-raster': raw[:-1], 'extra-byte': raw + b'\0',
        'zero-width': raw[:8] + struct.pack('<I', 0) + raw[12:],
        'over-width': raw[:8] + struct.pack('<I', 8193) + raw[12:],
        'zero-height': raw[:12] + struct.pack('<I', 0) + raw[16:],
        'over-height': raw[:12] + struct.pack('<I', 8193) + raw[16:],
    }
    for name, value in malformed.items():
        check('reject-' + name, lambda value=value: rejects(lambda: driver.decode(value)))
    for name, change in (
        ('wrong-surface-extent', {'desktop_surface': {**state['desktop_surface'], 'extent': [8, 7]}}),
        ('off-surface-visible-window', {'window': {'rect': [0, 0, 20, 20], 'style': 0}}),
        ('reversed-visible-window', {'window': {'rect': [2, 2, 1, 1], 'style': 0}})):
        check('reject-' + name, lambda change=change: rejects(lambda: driver.verify_surface(raw, {**state, **change})))
    check('declared-minimized-off-surface-record', lambda: driver.verify_surface(raw,
          {**state, 'window': {'rect': [-32000, -32000, -31800, -31900], 'style': 0x20000000}}))
    result['source_unchanged'] = support == {name: info((root / name).read_bytes()) for name in driver.SUPPORT}
    result['status'] = 'PASS_PORTABLE_DRIVER_PREFLIGHT' if result['source_unchanged'] and all(
        row['status'] == 'PASS' for row in result['cases'].values()) else 'FAIL'
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, ensure_ascii=True, indent=2) + '\n')
    print(json.dumps({'status': result['status'], 'cases': len(result['cases']),
        'failed': [name for name, row in result['cases'].items() if row['status'] != 'PASS']}))
    return 0 if result['status'] == 'PASS_PORTABLE_DRIVER_PREFLIGHT' else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--driver-root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--reference-exe', type=Path, nargs='+', required=True)
    parser.add_argument('--report', type=Path, required=True)
    raise SystemExit(run(parser.parse_args()))
