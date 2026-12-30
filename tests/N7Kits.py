"""Reconstruct both Windows owner kits offline. Export the original ZIPs only."""
import argparse
from pathlib import Path
import shutil
import sys
import tempfile

import N7Package as gate
from owner import binding
from pack import assemble


def compare(actual,expected):
    # pack.py writes exactly two files in Windows text mode. Reproduce their
    # bytes in the local reference, leaving every downloaded byte untouched.
    if sys.platform=='linux':
        for name in ('README.txt','product/public.json'):
            path=expected/name
            raw=path.read_bytes()
            assert b'\r' not in raw
            path.write_bytes(raw.replace(b'\n',b'\r\n'))
    reference=gate.manifest(expected)
    received=gate.manifest(actual)
    assert received==reference,'Windows kit differs from independently prepared files'
    return len(reference)


def export(inputs,assets,destination):
    assert sys.platform=='linux'
    receipts=gate.actions(gate.read(inputs/'run.json'),gate.read(inputs/'jobs.json'),
                          gate.read(inputs/'artifacts.json'))
    assert not destination.exists()
    with tempfile.TemporaryDirectory() as temp:
        work=Path(temp)
        for name in gate.REQUIRED:
            gate.unpack(inputs/(name+'.zip'),receipts[name],work/name)
        rc=work/gate.RC
        report=gate.evidence(rc,work/'rc-evidence',work/'offline-production-source')
        result={}
        for label in gate.final.PUBLIC.values():
            name='owner-qualification-'+label
            expected=work/label
            exe=rc/f'JPEGsnoop-{gate.VERSION}-{label}.exe'
            assemble(expected,assets,exe,label,gate.VERSION,gate.QUALIFICATION)
            assert gate.owner.public(report,label)==binding(work/name/'product')
            count=compare(work/name,expected)
            result[label]=dict(archive=name,files=count,exe=gate.info(exe),zip=gate.info(inputs/(name+'.zip')))
        destination.mkdir(parents=True)
        for label,row in result.items():
            target=destination/f'JPEGsnoop-{gate.VERSION}-Owner-{label}.zip'
            shutil.copyfile(inputs/(row['archive']+'.zip'),target)
            assert gate.info(target)==row['zip']
        gate.save(destination/'kits.json',dict(status='PENDING_OWNER',qualification=gate.EXPECTED,kits=result))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('inputs','assets','destination'):
        p.add_argument(arg,type=Path)
    a=p.parse_args()
    export(a.inputs.resolve(),a.assets.resolve(),a.destination.resolve())
