"""Byte-preserving recovery of independently generated real video samples.

The checked-in 8-frame fixtures were independently decoded with FFmpeg before
being committed. FFmpeg is not a runtime or CI dependency of the carver.
"""
import argparse
import hashlib
import json
from pathlib import Path
import random
import re
import subprocess
import tempfile
import time


def run(cli, source, output, selected='VIDEO', maximum=20 * 1024**3, minimum=2048):
    command = [str(cli), str(source), str(output), selected, str(maximum), str(minimum)]
    result = subprocess.run(command, capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, (command, result.stdout, result.stderr)
    rows = []
    for line in result.stdout.splitlines():
        fields = line.split('\t')
        if fields[0] == 'part':
            rows.append(dict(path=output / fields[1], format=fields[2], codecs=fields[3],
                             offset=int(fields[4]), total=int(fields[5]), at=int(fields[6]),
                             size=int(fields[7]), part=int(fields[8]), parts=int(fields[9]),
                             complete=int(fields[10]), reused=int(fields[11])))
    return rows


def exact_group(rows, offset, expected):
    matches = [r for r in rows if r['offset'] == offset and r['total'] == len(expected)]
    assert matches, ('Missing byte-exact stream', offset, len(expected), rows)
    # More than one parser can describe a source range. Require one whole group.
    first = next(r for r in matches if r['part'] == 1)
    group = [r for r in matches if r['format'] == first['format']]
    assert len(group) == first['parts'], group
    group.sort(key=lambda r: r['part'])
    position = 0
    actual = bytearray()
    for index, row in enumerate(group, 1):
        assert row['part'] == index and row['at'] == position, row
        content = row['path'].read_bytes()
        assert len(content) == row['size'], row
        actual.extend(content)
        position += len(content)
    assert actual == expected, ('Different source bytes', offset, first['format'])
    return group


def exercise(cli, report):
    fixtures = Path(__file__).resolve().parent / 'fixtures/video'
    manifest = json.loads((fixtures / 'manifest.json').read_text())
    # Generator manifests contain one row per fixture, keyed by file name.
    if isinstance(manifest, dict):
        manifest = manifest.get('fixtures', manifest.get('samples', manifest))
    if isinstance(manifest, dict):
        manifest = [dict(name=k, **v) for k, v in manifest.items()]
    cases = []
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='jpegsnoop_video_') as directory:
        root = Path(directory)
        samples = {}
        for entry in manifest:
            name = entry.get('name', entry.get('file'))
            content = (fixtures / name).read_bytes()
            assert hashlib.sha256(content).hexdigest() == entry['sha256'], name
            samples[name] = content
            rows = run(cli, fixtures / name, root / name, minimum=1)
            exact_group(rows, 0, content)
            cases.append({'case': 'real-' + name, 'bytes': len(content)})
            default = run(cli, fixtures / name, root / ('default-' + name))
            if len(content) >= 2048:
                exact_group(default, 0, content)
            else:
                assert not default, (name, default)

        # Header starts at every scan-buffer edge position, with unrelated bytes
        # before/after it; an image extension must not disable video detection.
        for shift in range(-17, 18):
            offset = 1024**2 + shift
            video = samples['avc.mp4']
            source = root / 'embedded.jpg'
            source.write_bytes(b'\xaa' * offset + video + b'\xbb' * 129)
            exact_group(run(cli, source, root / ('edge' + str(shift))), offset, video)
        cases.append({'case': 'scan-buffer-edges', 'positions': 35})

        # Mixed formats, byte-exact extents, and no nested duplicate fragments in
        # complete containers. Elementary streams are tested separately above.
        blob = bytearray(b'unknown prefix')
        positions = []
        for name in ('avc.mp4', 'hevc.mp4', 'av1.mp4', 'vp9.webm', 'mjpeg.avi',
                     'avc.ts', 'mpeg2.mpg', 'avc.flv', 'wmv2.asf', 'vp9.ivf'):
            positions.append((len(blob), samples[name]))
            blob.extend(samples[name]); blob.extend(b'\xcd' * 81)
        source = root / 'mixed.bin'; source.write_bytes(blob)
        rows = run(cli, source, root / 'mixed', minimum=1)
        for offset, content in positions:
            exact_group(rows, offset, content)
        assert len(rows) == len(positions), rows
        cases.append({'case': 'mixed-containers', 'streams': len(rows)})

        # Tight custom limits exercise a tiny last tail, redistribution, maximum
        # inclusivity, and preservation of every byte on reconstruction.
        for name in ('avc.mp4', 'avc.ts', 'mjpeg.avi', 'hevc.hevc'):
            video = samples[name]
            for maximum, minimum in ((2048, 1024), (4096, 2048), (len(video), 2048)):
                source = root / ('input-' + name); source.write_bytes(video)
                parts = exact_group(run(cli, source, root / (name + str(maximum)),
                                        maximum=maximum, minimum=minimum), 0, video)
                assert all(minimum <= r['size'] <= maximum for r in parts), parts
        cases.append({'case': 'contiguous-parts', 'combinations': 12})

        # Video selection must not turn H.265 into H.264 (encoder aliases are
        # accepted). Unidentified metadata stays conservative, tested below.
        for token in ('H264', 'X264', 'AVC'):
            exact_group(run(cli, fixtures/'avc.mp4', root/token, token), 0, samples['avc.mp4'])
            assert not run(cli, fixtures/'hevc.mp4', root/(token+'reject'), token)
        for token, name in (('H265', 'hevc.mp4'), ('AV01','av1.mkv'), ('VP90','vp9.webm')):
            exact_group(run(cli, fixtures/name, root/token, token), 0, samples[name])
        assert not run(cli, fixtures/'avc.mp4', root/'images-only', 'JPG,PNG')
        cases.append({'case': 'codec-filters-and-aliases'})

        # Concatenated identical sources share an exact existing copy while every
        # occurrence is reported; no source bytes or paths are overwritten.
        video = samples['avc.mp4']; source = root/'copies.bin'
        source.write_bytes(video + b'\xaa'*33 + video)
        rows = run(cli, source, root/'copies')
        assert len(rows) == 2 and rows[1]['reused'] == 1, rows
        assert rows[0]['path'] == rows[1]['path']
        rows2 = run(cli, source, root/'copies')
        assert rows2[0]['path'] != rows[0]['path']
        assert rows[0]['path'].read_bytes() == video
        cases.append({'case': 'duplicate-occurrences-and-no-overwrite'})

        # A failed manifest writer is reported, but every subsequent part still
        # gets saved. Journalling must never silently gate source-byte export.
        failed_output=root/'failed-observer'
        failed=subprocess.run([str(cli),str(fixtures/'mjpeg.avi'),str(failed_output),
                               'VIDEO','4096','2048','observer-fail'],
                              capture_output=True,text=True,timeout=30)
        assert failed.returncode==2 and 'manifest write failed' in failed.stderr
        saved=[line.split('\t') for line in failed.stdout.splitlines() if line.startswith('part\t')]
        assert len(saved)>1 and len(saved)==int(saved[0][9]),saved
        assert b''.join((failed_output/r[1]).read_bytes() for r in saved)==samples['mjpeg.avi']
        cases.append({'case': 'manifest-failure-keeps-all-parts'})

        # M2TS has four timestamp bytes before each 188-byte transport packet.
        ts = samples['avc.ts']; assert len(ts)%188 == 0
        m2ts = b''.join(b'\0\0\0\0'+ts[i:i+188] for i in range(0,len(ts),188))
        source = root/'sample.m2ts';source.write_bytes(m2ts)
        exact_group(run(cli, source, root/'m2ts'), 0, m2ts)
        cases.append({'case': 'm2ts-timestamps-preserved'})

        # Truncated and absurd declared sizes must not hide a subsequent intact
        # header; do not trust an open/truncated outer span to suppress it.
        broken = bytearray(samples['avc.mp4'][:600])
        # A 64-bit mdat extending past EOF.
        broken.extend(b'\0\0\0\1mdat'+(2**63).to_bytes(8,'big'))
        offset = len(broken)+37
        broken.extend(b'\xee'*37);broken.extend(samples['mjpeg.avi'])
        source = root/'broken.bin';source.write_bytes(broken)
        exact_group(run(cli, source, root/'broken'), offset, samples['mjpeg.avi'])
        cases.append({'case': 'truncation-does-not-hide-later-header'})

        # Valid SPS headers with no PPS or VCL used to trigger quadratic suffix
        # re-parsing. A negative interval proof must remain codec-specific and
        # stop before the invalid boundary preceding a real later video.
        avc=samples['avc.h264']
        prefixes=[m.start() for m in re.finditer(b'\x00\x00(?:\x00)?\x01',avc)]
        sps=avc[prefixes[0]:prefixes[1]]
        assert sps[4]&31==7
        for count in (2000,100000):
            bad=sps*count
            source=root/'repeated-sps.bin';source.write_bytes(bad)
            assert not run(cli,source,root/('sps-empty-'+str(count)))
            boundary=bad+b'\0\0\1\xff'
            offset=len(boundary)
            source.write_bytes(boundary+avc)
            exact_group(run(cli,source,root/('sps-continued-'+str(count))),offset,avc)
        cases.append({'case':'repeated-sps-linear-negative-proof','headers':100000})

        # Invalid dense headers used to allocate/re-read a 64-KiB probe buffer
        # per start. Reuse must not change results or miss the intact AVI tail.
        fake=b'\0\0\0\x01\x67\0\0\0'*100000
        source=root/'dense-false-headers.bin';source.write_bytes(fake+samples['mjpeg.avi'])
        exact_group(run(cli,source,root/'dense-false-headers'),len(fake),samples['mjpeg.avi'])
        cases.append({'case':'dense-invalid-headers-reuse-probe-cache','headers':100000})

        # Deterministic malformed candidates and hostile counts, with one intact
        # AVI after each payload. A timeout is a regression alarm, not a runtime
        # quota in the product. Also useful under ASan/UBSan.
        rng = random.Random(1865913)
        for index in range(60):
            bad = bytearray(rng.randbytes(rng.randrange(128,4096)))
            marker = rng.choice((b'DKIF', b'RIFF', b'\x1a\x45\xdf\xa3', b'FLV',
                                 b'\0\0\0\x01\x67', b'\0\0\0\x01\x42\x01',
                                 b'\0\0\0\x18ftypisom'))
            bad[:len(marker)] = marker
            offset = len(bad)
            source = root/'fuzz.bin';source.write_bytes(bad+samples['mjpeg.avi'])
            exact_group(run(cli, source, root/('fuzz'+str(index))), offset, samples['mjpeg.avi'])
        cases.append({'case': 'malformed-headers-continued-search', 'rounds': 60})
    result = {'status': 'PASS', 'cases': cases, 'seconds': time.monotonic()-start}
    if report:
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', type=Path, required=True)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    exercise(args.cli.resolve(), args.report)
