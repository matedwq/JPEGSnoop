"""Read only five SHARE JSON documents. Keep all private inputs off GitHub."""
import argparse
import json
from pathlib import Path
import re
import sys

if not __debug__:
    raise RuntimeError('Assertions required')

sys.path.insert(0,str(Path(__file__).parent/'owner'))
from owner import ARCH, KINDS, PUBLIC, ROLES, readback

SCALES = (120,144,168,192)
MINIMUM = 500000


def unique(pairs):
    value = dict(pairs)
    assert len(value) == len(pairs), 'duplicate JSON keys'
    return value


def parse(path):
    assert not path.is_symlink() and path.is_file() and path.suffix == '.json'
    assert 0 < path.stat().st_size <= 16384
    return json.loads(path.read_bytes(),object_pairs_hook=unique)


def public(candidate, arch):
    assert arch in ARCH and candidate['version'] == '1.8.7'
    assert candidate['status'] == 'AUTOMATED_GATES_PASSED_PENDING_OWNER'
    assert candidate['release_ready'] is False and candidate['published'] is False
    assert candidate['owner_corpus'] == dict(status='PENDING_OWNER',minimum_files=MINIMUM,protocols_only=True)
    assert candidate['owner_dpi'] == dict(status='PENDING_OWNER',required_actual_dpi=list(SCALES))
    commit = candidate['commit']
    assert re.fullmatch('[a-f0-9]{40}',commit)
    product = candidate['products']['x64' if arch=='AMD64' else arch]
    assert product['public_architecture'] == arch
    assert product['optimization'] == 'PGO' and product['decision'] == 'PGO_RUNTIME_ELIGIBLE'
    identity = product['identity']
    assert set(identity)=={'bytes','sha256'} and type(identity['bytes']) is int and identity['bytes']>0
    assert re.fullmatch('[a-f0-9]{64}',identity['sha256'])
    return dict(arch=arch,stage='QUALIFICATION',version='1.8.7',commit=commit,**identity)


def verify(paths,candidate):
    assert len(paths)==len(SCALES)+1, 'one Batch and four DPI protocols required'
    reports = [parse(path) for path in paths]
    binding = public(candidate,reports[0]['arch'])
    dpi = set()
    batch = None
    for raw in reports:
        report = readback(raw,binding)
        if report['phase']=='dpi':
            assert report['status']=='VISUAL_OK' and report['awareness']==2
            assert not report['runs'] and not report['comparisons']
            assert report['inputs']==report['empty']==0
            value = report['actual_dpi']
            assert value in SCALES and value not in dpi, 'unexpected or repeated window DPI'
            dpi.add(value)
            continue
        assert batch is None and report['phase']=='finished' and report['status']=='MATCH'
        assert report['inputs']>0 and report['inputs']+report['empty']>=MINIMUM
        rows = report['runs']
        for role in ROLES:
            assert rows[role]['batch_ms']>0
            assert all(rows[role][kind]==rows['candidate'][kind] for kind in KINDS)
        batch = report
    assert batch and sorted(dpi)==list(SCALES)
    # The local reports are owner evidence. The decision records no identifying
    # source metadata, machine details, times, exact output counts or raw JSON.
    return dict(status='PASS_LOCAL_OWNER_REVIEW',arch=binding['arch'],commit=binding['commit'],
                candidate_sha256=binding['sha256'],references=batch['baseline_sha256'],
                minimum_files=MINIMUM,actual_dpi=sorted(dpi),visual_ok=True,
                comparison='MATCH',independently_measured_by_ci=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('qualification',type=Path)
    parser.add_argument('decision',type=Path)
    parser.add_argument('protocols',type=Path,nargs=5)
    args=parser.parse_args()
    result=verify(args.protocols,json.loads(args.qualification.read_bytes(),object_pairs_hook=unique))
    with args.decision.open('x',encoding='ascii') as stream:
        json.dump(result,stream,indent=2)
        stream.write('\n')
    print(result['status'],result['arch'])
