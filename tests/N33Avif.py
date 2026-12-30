"""Keep pre-integration viewer and product evidence separate in every lane."""
import argparse
from pathlib import Path
import json
import subprocess
from N11IndexedBmp import context,save,sha
import N31Iso as iso
from N33AvifFixtures import avif_cases

PIN='9cc681185ac4858d5c9a6d0bc527d435c0a761dacb05fcf0ad252c8d3e68733d'


def verify(out,samples):
    result=iso.verify(out,samples,PIN)
    assert len(samples)==127 and result['counts']==dict(items=109,ranges=181,properties=392,references=10,
        extract=86,partial=86,pixels=527216,samples=984960,full=86)
    return result


def viewer(root,lane,samples,build=None):
    eligible={k:c for k,c in samples.items() if c.outcome=='full'}
    out=root/'avif-viewer'
    folder=out/'fixtures'
    if build:
        probe=build/('N33AvifProbe' if lane=='portable' else 'N33AvifProbe.exe')
        folder.mkdir(parents=True)
        for name,c in eligible.items():
            (folder/(name+'.iso')).write_bytes(c.data)
        subprocess.run([probe,folder],check=True,timeout=240)
    assert {p.name for p in folder.iterdir()}=={name+ext for name in eligible for ext in ('.iso','.yuv','.bgra')}
    captures={}
    for name,c in eligible.items():
        assert (folder/(name+'.iso')).read_bytes()==c.data
        raw=(folder/(name+'.yuv')).read_bytes()
        pixels=(folder/(name+'.bgra')).read_bytes()
        assert raw and pixels
        captures[name]=[sha(raw),sha(pixels)]
    report=dict(context=context(),lane=lane,captures=captures,status='PASS')
    if build:
        save(out/'report.json',dict(**report,probe_sha256=sha(probe.read_bytes())))
    else:
        actual=json.loads((out/'report.json').read_bytes())
        probe_hash=actual.pop('probe_sha256')
        assert actual==report and len(probe_hash)==64
        assert probe_hash!=json.loads((root/'avif'/'report.json').read_bytes())['probe_sha256']
    return captures


def run(build,lane,out,samples):
    before=viewer(out,lane,samples,build)
    iso.run(build,lane,out/'avif',samples,verify)
    assert before==verify(out/'avif',samples)['captures']


def cross(root,samples):
    iso.cross(root,'avif',samples,verify)
    captures=json.loads((root/'avif-cross.json').read_bytes())['checks']['captures']
    for lane in ('portable','x64','ARM64'):
        assert viewer(root/('n11-'+lane),lane,samples)==captures
    save(root/'avif-viewer.json',dict(context=context(),captures=captures,status='PASS'))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='op',required=True)
    launch=sub.add_parser('run')
    launch.add_argument('--build',type=Path,required=True)
    launch.add_argument('--out',type=Path,required=True)
    launch.add_argument('--lane',choices=('portable','x64','ARM64'),required=True)
    sub.add_parser('cross').add_argument('root',type=Path)
    args=parser.parse_args()
    if args.op=='run':
        run(args.build.resolve(),args.lane,args.out.resolve(),avif_cases())
    else:
        cross(args.root.resolve(),avif_cases())
