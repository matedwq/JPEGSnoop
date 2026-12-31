"""Enforce the production repair hierarchy before historical byte/pixel replay."""
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory


def historical_path(name, verified_jpeg=False):
    path = PurePosixPath(name)
    assert not path.is_absolute() and '..' not in path.parts and path.as_posix() == name
    if path.parts[0] != '!repair':
        assert not any(p.upper().endswith('_RECOVERED') or p.upper() == 'RECOVERED'
                       for p in path.parts[:-1]), name
        return name
    assert len(path.parts) in (4, 5)
    _, family, *groups, leaf = path.parts
    assert family.isalnum() and family == family.upper() and '.recovered.export.' in leaf, name
    assert groups in (['01_verified'], ['02_partial','50-100pct'], ['02_partial','under-50pct'],
                      ['02_partial','unknown'], ['03_structure_only'], ['04_unverified']), name
    if verified_jpeg:
        assert family == 'JPEG' and groups == ['01_verified'] and leaf.endswith('.jpg'), name
    if family == 'JPEG':
        assert ('.unverified.' in leaf) == (groups == ['04_unverified']), name
    family = {'JPEG':'JPG', 'APNG':'PNG'}.get(family, family)
    return family + '_RECOVERED/' + leaf


def inspect_verified(out, cases, pixels, mode):
    # These four precisely known images have no valid partial/structure-only
    # outputs. Keep the frozen oracle, including full names and exact hashes.
    from P12HistoricalRepair import inspect
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for p in out.rglob('*'):
            if p.is_file():
                key = historical_path(p.relative_to(out).as_posix(), verified_jpeg=True)
                target = root/key
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open('xb') as stream:
                    stream.write(p.read_bytes())
        return inspect(root, cases, pixels, mode)
