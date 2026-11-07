"""Measure actual modern carver stages; never assert a machine-specific speedup.

Warm filesystem cache, one process/worker, no pixel decoding or Repair here.
Native Batch benchmarks independently measure the complete Windows pipeline.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import random
import statistics
import subprocess
import tempfile

from PIL import Image
from JpegRecoveryRegressionSmoke import padded_jpeg


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference-cli', type=Path, required=True)
    parser.add_argument('--candidate-cli', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    tools = {'reference': args.reference_cli.resolve(), 'candidate': args.candidate_cli.resolve()}
    rng = random.Random(9859)
    image = Image.frombytes('RGB', (1024, 1024), rng.randbytes(1024 * 1024 * 3))
    encoded = io.BytesIO()
    image.save(encoded, 'JPEG', quality=92)
    short = padded_jpeg(8192)[:-2]
    cases = [('real_jpegs', b'GAP'.join([encoded.getvalue()] * 8), 200 * 1024 * 1024),
             ('synthetic_ff_free_tail', short + b'A' * (32 * 1024 * 1024), 1024 * 1024),
             ('synthetic_dense_stuffing', short + b'\xff\0' * (2 * 1024 * 1024), 1024 * 1024)]
    result = {'scope': __doc__, 'cases': {}}
    with tempfile.TemporaryDirectory(prefix='jpeg_parse_bench_') as temporary:
        root = Path(temporary)
        for label, data, maximum in cases:
            source = root / (label + '.bin')
            source.write_bytes(data)
            samples = {'reference': [], 'candidate': []}
            expected = None
            for repeat in range(6):
                order = list(tools) if repeat % 2 else list(reversed(tools))
                for tag in order:
                    out = root / (label + '_' + tag)
                    out.mkdir(exist_ok=True)
                    run = subprocess.run([str(tools[tag]), str(source), str(out / 'image'),
                                          str(out / 'report.txt'), str(maximum)],
                                         capture_output=True, text=True, check=True, timeout=60)
                    values = {k: float(v) for k, v in (part.split('=') for part in run.stdout.split())}
                    files = sorted((p.name, p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest())
                                   for p in out.glob('*.jpg'))
                    if expected is None:
                        expected = files
                    assert files == expected, (label, tag, 'Benchmark changed exports')
                    if repeat:
                        samples[tag].append(values)
                    for p in out.iterdir():
                        p.unlink()
            medians = {tag: {key: statistics.median(r[key] for r in rows)
                             for key in ('parse_ms', 'copy_ms', 'total_ms')}
                       for tag, rows in samples.items()}
            result['cases'][label] = {'input_bytes': len(data), 'exports': len(expected),
                                     'samples': samples, 'median_ms': medians,
                                     'parse_speedup': medians['reference']['parse_ms'] / medians['candidate']['parse_ms'],
                                     'total_speedup': medians['reference']['total_ms'] / medians['candidate']['total_ms']}
            print(label, 'parse speedup', round(result['cases'][label]['parse_speedup'], 2),
                  'modern carver speedup', round(result['cases'][label]['total_speedup'], 2))
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
