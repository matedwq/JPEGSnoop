"""Independent replay of the two JPEG routes and damaged PNG/APNG copies."""
from collections import Counter
import hashlib
import io
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import zlib
from PIL import Image
from DeepExtractionAudit import make_corpus
from N12JpegFixtures import compact
from P7HistoricalContracts import DIAGNOSTIC_COUNTS, STANDARD_DHT, stream_inventory

# SHA-256 of the sorted raw SHA-256 multiplicities. The retained Stable
# reference is the ARM64 deep-damaged-on-w1 observation of run 52720014994,
# artifact 18235561580. No candidate observation supplies expected bytes.
ORIGINALS = 'b98870c5447002e269309f7e9bfce5723a9f37fc4ecf2ba3eea406fcffb95317'
OUTPUTS = '1295d95dadde74f789b2a9688e6e114f8169e9f376a5030b8998d1863cf06d72'
TOTALS = dict(inputs=563, verified=52, damaged_jpeg=28, damaged_png=3,
              diagnostics=100, rejected_controls=4, prefix_controls=6, originals=ORIGINALS, outputs=OUTPUTS)


def profiles():
    def rows(n, extra=b''):
        whole = compact(size=(32,64), bits='00'*(4*n))
        return whole[:-2]+extra+whole[-2:]
    return {'short':rows(3), 'half':rows(4), 'code':rows(4,b'\xff\0'*2),
            'excess':rows(8,b'surplus'), 'long':rows(8,b'a'*65537), 'whole':rows(8)}


def digest(files):
    return hashlib.sha256(b''.join(sorted(hashlib.sha256(v).digest() for v in files.values()))).hexdigest()


def fixture(root):
    make_corpus(root)
    inputs, copies, states = {}, {}, {}

    def add(data, kind='', count=1, rows=0, suffix='jpg'):
        for _ in range(count):
            name = f'{len(inputs):04d}.{suffix}'
            inputs[name] = data
            if not kind:
                continue
            if kind == 'dht':
                pos = data.index(b'\xff\xda')
                new = data[:pos] + STANDARD_DHT + data[pos:]
            elif kind == 'eoi':
                new = data + b'\xff\xd9'
            else:
                at = data.index(b'IDAT')
                stop = at + 4 + int.from_bytes(data[at-4:at], 'big')
                new = data[:stop] + zlib.crc32(data[at:stop]).to_bytes(4, 'big') + data[stop+4:]
                assert data != new
            path = name + '.' + kind + '.' + suffix
            copies[path] = new
            states[name] = ('SALVAGED' if rows or suffix=='png' else 'REPAIRED', rows, path)

    for path in sorted((root/'damaged').glob('case*.bin')):
        raw = path.read_bytes()
        assert raw[:6]==b'PREFIX' and raw[-4:]==b'TAIL'
        body = raw[6:-4]
        label = path.stem.split('_', 1)[1]
        if label == 'truncated':
            with Image.open(io.BytesIO(body+b'\xff\xd9')) as img:
                img.load()
                height = img.height
            add(raw[6:], 'eoi', rows=height)
        else:
            add(body, 'dht' if label=='no_dht' else '', 1 if label.startswith('tem_') else 2)
            if label in ('nested', 'exif_thumbnail'):
                start = 20 if label=='nested' else 62
                add(raw[start:start+4096], count=2)
    def blob(key):
        return (root/'damaged'/(key+'.bin')).read_bytes()
    for key in ('zero_height', 'dnl_height', 'exact_minimum', 'one_byte_remainder'):
        add(blob(key), count=2)
    add(blob('duplicates')[:8192], count=4)
    add(blob('short_missing_eoi'), 'eoi')
    pair = blob('new_soi')
    add(pair[:8190], 'eoi')
    add(pair[8190:], count=2)
    add(pair)
    for key, rows in (('jpeg', 48), ('jpeg_real', 80)):
        add(blob(key+'_mutated_media')[6:-4], count=2)
        add(blob(key+'_truncated_media')[6:], 'eoi', rows=rows)
    for key in ('png', 'png_real', 'apng'):
        add(blob(key+'_mutated_media')[6:-4], 'crc.export', suffix='png')
        add(blob(key+'_truncated_media')[6:], suffix='png')
    assert len(inputs)==563 and digest(inputs)==ORIGINALS
    assert len(copies)==83 and digest(copies)==OUTPUTS
    # Independent controls outside the historical corpus.
    altered = bytearray(blob('png_mutated_media')[6:-4])
    altered[90] ^= 1
    trailer = bytearray(blob('png_mutated_media')[6:-4])
    trailer[-17] ^= 2
    animation = bytearray(blob('apng_mutated_media')[6:-4])
    animation[animation.index(b'fdAT')+12] ^= 128
    header = bytearray(blob('png_real_mutated_media')[6:-4])
    header[header.index(b'IDAT')+4] = 0
    guards = {'two.png':bytes(altered), 'trailer.png':bytes(trailer),
              'animation.png':bytes(animation), 'header.png':bytes(header)}
    return inputs, copies, states, guards


def verify(folder, lane, expected):
    inputs, copies, states, guards = expected
    assert (folder/'prefix.tsv').read_bytes()==(
        b'short\t0\t0\nhalf\t0\t32\ncode\t0\t0\nexcess\t0\t64\nlong\t0\t0\nwhole\t1\t0\n')
    trace = (folder/'outcomes.tsv').read_bytes()
    lines = [s.split('\t') for s in trace.decode('ascii').splitlines()]
    assert [k[0] for k in lines]==[*inputs,*guards]
    for name, status, rows, path in lines:
        if name in states:
            assert (status, int(rows), path) == states[name], (name,status,rows,path)
        else:
            assert path=='-' and rows=='0' and status in ('UNSUPPORTED', 'NO_CHANGE', 'UNVERIFIED')
            if name in guards:
                assert status==('UNSUPPORTED' if name=='animation.png' else 'UNVERIFIED')
    assert Counter(row[1] for row in lines[:563])==dict(REPAIRED=52,SALVAGED=31,NO_CHANGE=303,UNSUPPORTED=177)
    assert {p.name:p.read_bytes() for p in (folder/'copies').iterdir()}==copies
    stderr = (folder/'stderr.log').read_bytes()
    stdout = (folder/'stdout.log').read_bytes()
    expected_lines = DIAGNOSTIC_COUNTS['deep-damaged']
    assert stdout==b'' and sum(expected_lines.values())==100
    ending = b'\n' if lane=='portable' else b'\r\n'
    assert Counter(stderr.splitlines(keepends=True))=={
        line.encode('ascii')+ending: count for line,count in expected_lines.items()}
    if lane!='portable':
        streams = stream_inventory(stdout,stderr)
        assert streams['stderr']['bytes']==3890 and streams['stderr_records']==expected_lines
    return dict(**TOTALS,trace=hashlib.sha256(trace).hexdigest())


def run(exe, folder, lane):
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        expected = fixture(base/'deep')
        inputs = {**expected[0], **expected[3]}
        for name, data in profiles().items():
            (base/(name+'.jpeg')).write_bytes(data)
        for name in ('inputs','raw','copies'):
            (base/name).mkdir()
        for name, raw in inputs.items():
            (base/'inputs'/name).write_bytes(raw)
        (base/'cases.txt').write_bytes(''.join(n+'\n' for n in inputs).encode())
        result = subprocess.run([exe,base,'damage'], capture_output=True, timeout=180)
        if result.returncode:
            raise AssertionError((result.returncode,result.stderr[-1000:]))
        assert {p.name:p.read_bytes() for p in (base/'inputs').iterdir()}==inputs
        assert {p.stem:p.read_bytes() for p in base.glob('*.jpeg')}==profiles()
        folder.mkdir(parents=True)
        (folder/'copies').mkdir()
        for p in (base/'copies').iterdir():
            (folder/'copies'/p.name).write_bytes(p.read_bytes())
        (folder/'outcomes.tsv').write_bytes((base/'outcomes.tsv').read_bytes())
        (folder/'prefix.tsv').write_bytes((base/'prefix.tsv').read_bytes())
        (folder/'stdout.log').write_bytes(result.stdout)
        (folder/'stderr.log').write_bytes(result.stderr)
        return verify(folder,lane,expected)
