"""Check the RC2 destinations in the frozen 49-case GUI corpus.

Keep the physical manifests and their digests intact. Offer the historical
oracles an injective view with the old directory prefix only after validating
the exact expected format, grade and repeat suffix of every new repair.
"""
import re
from RepairLayout import historical_path


def expected_destination(leaf):
    # The only three PNG repairs in this corpus have a corrected IDAT CRC
    # and no measurable row coverage (see N62Damage). Truncated JPEGs have
    # at least half the rows. The remaining repairs pass whole-file decoding.
    if leaf.endswith('.png'):
        family = 'APNG' if '.apng.export.' in leaf else 'PNG'
        return f'!repair/{family}/02_partial/unknown/{leaf}'
    assert leaf.endswith('.jpg'), leaf
    truncated = re.match(r'^\d{8}_(?:case\d+_truncated|jpeg(?:_real)?_truncated_media)\.bin\.', leaf)
    grade = '02_partial/50-100pct' if truncated else '01_verified'
    return f'!repair/JPEG/{grade}/{leaf}'


def historical_manifest(entries):
    result = {}
    for path, entry in entries.items():
        assert '\\' not in path, path
        old = historical_path(path)
        if old != path:
            assert path == expected_destination(path.rsplit('/', 1)[1]), path
        else:
            assert '.recovered.export.' not in path, path
        assert old not in result, old
        result[old] = entry
    return result


def rc2_observation(raw, role):
    if role != 'candidate':
        assert role in ('reference', '1.8.6.6', '1.8.6.8')
        assert not any(k.startswith('!repair/') for k in raw['exports'])
        return raw
    before, after = raw['outputs_before'], raw['exports']
    if before:
        # Only the standalone case is repeated in the frozen GUI matrix.
        assert len(before) == 3 and all(k.startswith('!repair/JPEG/01_verified/') and
            k.endswith('.jpg') and '.run' not in k for k in before)
        expected = {k[:-4] + '.run000001.jpg': v for k, v in before.items()}
        assert after == before | expected
    return dict(raw, outputs_before=historical_manifest(before), exports=historical_manifest(after))


def preflight():
    jpeg = '00000001_missing_eoi.jpg.recovered.export.eoi.jpg'
    fragment = '00000002_case03_truncated.bin.carver.export.000001.partial.jpg.recovered.export.eoi.jpg'
    apng = '00000003_apng_mutated_media.bin.apng.export.000001.png.recovered.export.crc.export.png'
    png = apng.replace('apng', 'png')
    paths = ['!repair/JPEG/01_verified/' + jpeg, '!repair/JPEG/02_partial/50-100pct/' + fragment,
             '!repair/APNG/02_partial/unknown/' + apng, '!repair/PNG/02_partial/unknown/' + png]
    raw = dict(outputs_before={}, exports=dict(zip(paths, range(4))))
    result = rc2_observation(raw, 'candidate')
    assert result['exports'] == {'JPG_RECOVERED/' + jpeg: 0, 'JPG_RECOVERED/' + fragment: 1,
                                 'PNG_RECOVERED/' + apng: 2, 'PNG_RECOVERED/' + png: 3}
    assert list(raw['exports']) == paths and rc2_observation(result, 'reference') is result
    first = {paths[0].replace('00000001', f'{n:08d}'): n for n in range(3)}
    extra = {k[:-4] + '.run000001.jpg': v for k, v in first.items()}
    repeated = dict(outputs_before=first, exports=first | extra)
    assert len(rc2_observation(repeated, 'candidate')['exports']) == 6

    def reject(value, role='candidate'):
        try:
            rc2_observation(value, role)
        except AssertionError:
            return
        raise AssertionError(value)

    reject(raw, 'reference')
    reject(result)
    for bad in (paths[0].replace('01_verified', '03_structure_only'), paths[2].replace('APNG', 'PNG'),
                paths[1].replace('50-100pct', 'under-50pct'), paths[3].replace('unknown', '50-100pct'),
                'JPG/' + jpeg, 'JPG_RECOVERED/' + jpeg, paths[0].replace('/', '\\')):
        reject(dict(raw, exports=raw['exports'] | {bad: 0}))
    reject(dict(repeated, exports=first))
    reject(dict(repeated, exports=first | {k.replace('000001.jpg', '000002.jpg'): v for k,v in extra.items()}))
    reject(dict(repeated, exports=first | extra | {next(iter(extra)): 99}))
    print('PASS RC2 physical repair format, coverage, exact repeat names, bytes and negative controls')


if __name__ == '__main__':
    preflight()
