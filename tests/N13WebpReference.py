"""Replay each complete stream against the independent system libraries."""
import argparse
import json
from pathlib import Path
import subprocess

from N11IndexedBmp import FULL, context, save, sha
from N13WebpFixtures import cases


def replay(root, oracle):
    samples = cases()
    selected = sorted(k for k,c in samples.items() if c.outcome == FULL)
    evidence = {'context': context(), 'lanes': {}}
    expected = dict(files=359, frames=709, rectangles=892065, canvases=1021505,
                    yuv_bytes=714253, metadata=156, animation_controls=389)
    for lane in ('portable','x64','ARM64'):
        folder = root/('n11-'+lane)/'webp'
        report = json.loads((folder/'report.json').read_text())
        assert report['context'] == evidence['context'] and report['lane'] == lane and report['status'] == 'PASS'
        f = folder/'fixtures'
        for key in selected:
            assert (f/(key+'.webp')).read_bytes() == samples[key].data
            assert sha((f/(key+'.frames')).read_bytes()) == report['summary']['captures'][key]
        values = subprocess.run([oracle, f], input='\n'.join(selected)+'\n', text=True, stdout=subprocess.PIPE,
                                check=True, timeout=90).stdout.split()
        observed = dict(zip(expected,map(int,values),strict=True))
        assert observed == expected
        evidence['lanes'][lane] = observed
    evidence.update(status='PASS',oracle_sha256=sha(oracle.read_bytes()))
    save(root/'webp-reference.json', evidence)
    print('WebP libwebp/demux complete replay PASS',tuple(evidence['lanes']),expected)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('reference',type=Path)
    args = parser.parse_args()
    replay(args.folder.resolve(),args.reference.resolve())
