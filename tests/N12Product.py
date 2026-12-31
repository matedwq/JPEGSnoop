"""Exercise real GUI document ownership and native revalidation before repair publication."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import subprocess
import tempfile

from PIL import Image
from N11IndexedBmp import context, save, sha
from N12JpegFixtures import compact
from N12ProgressiveFixtures import encode as progressive
from N12ExtendedFixtures import with_lines
from N12CmykFixtures import encode as four
from P12HistoricalRepair import fixture, inspect
from P7HistoricalContracts import STANDARD_DHT, STANDARD_DHT_SHA256
from P12HistoricalBaseline import input_manifest

if not __debug__:
    raise RuntimeError('Assertions required')


def inputs(parent, historical):
    def read(family, name):
        return (parent / family / 'fixtures' / (name+'.'+family)).read_bytes()

    rgb = read('progressive', 'libjpeg-YCbCr-2-1')
    cmyk = read('cmyk', 'libjpeg-adobe-baseline-0')
    ycck = read('cmyk', 'libjpeg-ycck-progressive-1')
    examples = {'scan-baseline': historical['valid.jpg'],
                'view-progressive': rgb, 'view-cmyk': cmyk, 'view-ycck': ycck,
                'view-odd': progressive((31, 17)).data,
                'view-dnl': with_lines(progressive((35, 25))).data,
                'view-straight': four('straight', 'extended', (15, 27)).data,
                'bad-truncated': rgb[:-2], 'bad-suffix': cmyk+b'extra',
                'bad-mpf': read('cmyk', 'mpf'), 'bad-late': read('cmyk', 'late-adobe')}
    damaged = {k[:-4]: v for k, v in historical.items() if k != 'valid.jpg'}
    damaged.update(progressive=rgb[:-2], cmyk=cmyk[:-2], ycck=ycck[:-2], broken=compact(bits='1'*16)[:-2])
    return examples, damaged


def prepare(out):
    out.mkdir(parents=True)
    historical, _ = fixture(out/'historical')
    examples, damaged = inputs(out.parent, historical)
    for name, group in [('documents', examples), ('damaged', damaged)]:
        (out/name).mkdir()
        for key, raw in group.items():
            (out/name/(key+'.jpg')).write_bytes(raw)
    (out/'copies').mkdir()


def verify(out):
    with tempfile.TemporaryDirectory() as temporary:
        original, pixels = fixture(Path(temporary)/'truth')
    examples, damaged = inputs(out.parent, original)
    for name, group in [('documents', examples), ('damaged', damaged),
                        ('historical', {k[:-4]: v for k, v in original.items()})]:
        assert {p.stem: p.read_bytes() for p in (out/name).glob('*.jpg')} == group
    doc = out/'documents'
    docs = list(map(json.loads, (doc/'documents.jsonl').read_text().splitlines()))
    assert [r['name'] for r in docs] == sorted(examples) and len(docs) == 11
    displays = {k for k in examples if k.startswith('view-')}
    assert {p.name for p in doc.glob('*.dib')} == {k+'.jpg.dib' for k in displays}
    truth = {'view-odd': progressive((31, 17)).pixels, 'view-dnl': progressive((35, 25)).pixels,
             'view-straight': four('straight', 'extended', (15, 27)).pixels}
    for name, family, key in [('view-cmyk', 'cmyk', 'libjpeg-adobe-baseline-0'),
                              ('view-ycck', 'cmyk', 'libjpeg-ycck-progressive-1'),
                              ('view-progressive', 'progressive', 'libjpeg-YCbCr-2-1')]:
        truth[name] = (out.parent/family/'fixtures'/(key+'.bgra')).read_bytes()
    for row in docs:
        k, r = row['name'], row['result']
        assert row['display'] == (k in displays)
        assert (r['status'] == 'FULL_DECODE') == (not k.startswith('bad-')), k
        if row['display']:
            stride = r['width']*4
            data = (doc/(k+'.jpg.dib')).read_bytes()
            assert len(data) == stride*r['height'] and stride > 0
            assert b''.join(data[i:i+stride] for i in range(len(data)-stride, -1, -stride)) == truth[k]
    assert sha(STANDARD_DHT) == STANDARD_DHT_SHA256 and len(STANDARD_DHT) == 420
    rows = list(map(json.loads, (out/'repair.jsonl').read_text().splitlines()))
    assert sorted(r['name'] for r in rows) == sorted(damaged) and len(rows) == 7
    assert {p.name for p in (out/'copies').iterdir()} == {r[k] for r in rows for k in ('path', 'second')}
    for row in rows:
        k = row['name']
        data = damaged[k]
        dht = k in ('missing_dht', 'missing_both')
        eoi = k != 'missing_dht'
        method = '+'.join(m for m, enabled in [('INSERT_STANDARD_DHT', dht), ('APPEND_EOI', eoi)] if enabled)
        if dht:
            sos = data.index(b'\xff\xda')
            data = data[:sos]+STANDARD_DHT+data[sos:]
        if eoi:
            data += b'\xff\xd9'
        assert row['method'] == method and row['path'] != row['second']
        assert (out/'copies'/row['path']).read_bytes() == data == (out/'copies'/row['second']).read_bytes()
        if k == 'broken':
            assert row['status'] == 'UNVERIFIED' and row['path'].endswith('.unverified.jpg')
            assert row['result']['status'] == 'DECODE_FAILED'
            assert row['result']['diagnostic'] == 'JPEG invalid Huffman code'
        else:
            assert row['status'] == 'REPAIRED' and '.unverified' not in row['path']
            assert row['result']['status'] == 'FULL_DECODE'
            with Image.open(BytesIO(data)) as image:
                if k.startswith('missing_'):
                    assert image.convert('RGB').tobytes() == pixels
                else:
                    assert image.convert('RGBA').tobytes('raw', 'BGRA') == truth['view-'+k]
    return {'documents': docs, 'repairs': rows, 'copies': input_manifest(out/'copies'),
            'display_pixels': sum(map(len, truth.values()))//4}


def run_batch(probe, build, out):
    from WindowsNativeBatchRegression import invoke
    from NativeApplicationValidation import public_summary
    work = out/'work'
    for mode in ('off', 'on', 'standalone'):
        for role, exe in [('reference', build.parent/'_reference/LegacyForensic.exe'),
                          ('candidate', build/'NativeApplicationBatchCli.exe')]:
            files, logs, status = invoke(exe, out/'historical', work, formats='JPG', workers=1,
                                         auto_repair=mode == 'on', repair_existing=mode == 'standalone')
            assert public_summary(status) and files.is_dir() and logs.is_dir()
            dest = out/mode/role
            dest.parent.mkdir(exist_ok=True)
            work.rename(dest)
        if mode != 'off':
            (work/'EXTRACTED').mkdir(parents=True)
            (work/'logs').mkdir()
            count = subprocess.check_output([probe, out, mode], timeout=90)
            (work/'confirmed.txt').write_bytes(count)
            work.rename(out/mode/'observed')


def verify_batch(out):
    from NativeApplicationValidation import public_summary
    with tempfile.TemporaryDirectory() as temporary:
        original, pixels = fixture(Path(temporary)/'truth')
    results = {}
    for mode in ('off', 'on', 'standalone'):
        key = None
        for role in ('reference', 'candidate', 'observed'):
            if role == 'observed' and mode == 'off':
                continue
            folder = out/mode/role
            output, logs = folder/'EXTRACTED', folder/'logs'
            from RepairLayout import inspect_verified
            actual = (inspect if role=='reference' else inspect_verified)(output, original, pixels, mode)
            records = input_manifest(logs)
            assert len(records) == (0 if mode == 'standalone' else 4)
            if role == 'reference':
                key = actual, records
            assert key == (actual, records), (mode, role)
            if role == 'observed':
                assert int((folder/'confirmed.txt').read_text()) == len(actual['repairs'])
            else:
                status = (folder/'native_status.txt').read_text(encoding='utf8')
                assert 'NATIVE_BATCH_SUCCESS' in status
                if mode == 'standalone':
                    assert 'JPEG Repair: inspected 4, verified recovered copies 3, discarded candidates 0' in status
                if role == 'reference':
                    summary = public_summary(status)
                assert summary == public_summary(status)
        results[mode] = key[0]
    assert results['off']['originals'] == results['on']['originals']
    assert input_manifest(out/'off/candidate/logs') == input_manifest(out/'on/candidate/logs')
    return results


def run(build, lane, out):
    probe = build/('N12ProductTest' if lane == 'portable' else 'N12ProductTest.exe')
    prepare(out)
    subprocess.run([probe, out], timeout=90, check=True)
    report = {'context': context(), 'lane': lane, 'probe_sha256': sha(probe.read_bytes()), 'status': 'PASS'}
    if lane != 'portable':
        run_batch(probe, build, out)
        report['batch'] = verify_batch(out)
    report['checks'] = verify(out)
    save(out/'report.json', report)
    print(lane, 'JPEG owner and repair PASS', report['checks']['display_pixels'], 'display pixels')


def cross(root):
    checks = {}
    for lane in ('portable', 'x64', 'ARM64'):
        out = root/('n11-'+lane)/'product'
        report = json.loads((out/'report.json').read_text())
        assert report['lane'] == lane and report['status'] == 'PASS' and report['context'] == context()
        actual = verify(out)
        assert actual == report['checks'] == checks.setdefault('checks', actual)
        if lane != 'portable':
            batch = verify_batch(out)
            assert batch == report['batch'] == checks.setdefault('batch', batch)
    save(root/'product-cross.json', {**checks, 'context': context(), 'status': 'PASS'})
    print('JPEG display pixels, repair bytes, reports and native dispatch PASS')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='op', required=True)
    launch = sub.add_parser('run')
    launch.add_argument('--build', type=Path, required=True)
    launch.add_argument('--out', type=Path, required=True)
    launch.add_argument('--lane', choices=('portable', 'x64', 'ARM64'), required=True)
    sub.add_parser('cross').add_argument('root', type=Path)
    args = parser.parse_args()
    if args.op == 'run':
        run(args.build.resolve(), args.lane, args.out.resolve())
    else:
        cross(args.root.resolve())
