"""Observe P5 calls in the real native Batch, retaining the frozen product oracle.

The diagnostic delta ledger is committed before comparison. Optional historical
CSV files stay disabled; public per-input logs are required to match byte for byte.
"""
from collections import Counter
import io
import json
import os
from pathlib import Path
import random
import re
import shutil
from PIL import Image
from P12HistoricalBaseline import input_manifest, sha
import WindowsNativeBatchRegression as batch

ROOT = Path(__file__).resolve().parents[1]
ROLES = ('reference', 'candidate')
FAMILIES = {'png': 0, 'webp': 1, 'tiff': 2, 'bmp': 3, 'gif': 4, 'psd': 5, 'psb': 6}
COUNTERS = re.compile(r'^NATIVE_CODEC_VALIDATION requests=(\d+) admitted=(\d+) complete=(\d+) '
    r'partial=(\d+) unavailable=(\d+) failed=(\d+) fallbacks=(\d+) input_bytes=(\d+) maximum_native=(\d+)$', re.M)
COUNTER_NAMES = ('requests', 'admitted', 'complete', 'partial', 'unavailable', 'failed',
                 'fallbacks', 'input_bytes', 'maximum_native')
MEMORY_LIMIT = 2 * 1024**3


def counters(status):
    values = COUNTERS.findall(status)
    assert len(values) == 1, status
    result = dict(zip(COUNTER_NAMES, map(int, values[0])))
    assert result['maximum_native'] <= 1
    assert result['requests'] == sum(result[k] for k in ('complete','partial','unavailable','failed'))
    assert result['fallbacks'] == result['requests'] - result['complete']
    return result


def fixture_payloads(contract):
    images = batch.fixture_images()
    result = {name: data for name, data in images.items() if name in ('png','webp','tiff')}
    result['gif'] = images['extra']
    im = Image.frombytes('RGB',(96,80),random.Random(1869054).randbytes(96*80*3))
    encoded = io.BytesIO(); im.save(encoded,'BMP'); result['bmp'] = encoded.getvalue()
    for path in sorted((contract / 'product').glob('*.bin')):
        name = path.stem.replace('tiff_', 'tiff_graph_')
        result[name] = path.read_bytes()
    # The service must leave a real supported oversized input with its original
    # verifier without allocating or reading the new native input buffer.
    large = Image.new('RGB',(2048,1536),(19,37,51))
    encoded = io.BytesIO(); large.save(encoded,'BMP'); result['bmp_input_limit'] = encoded.getvalue()
    assert len(result['bmp_input_limit']) > 8 * 1024**2
    assert all(batch.MIN_BYTES <= len(v) <= batch.MAX_BYTES for v in result.values())
    return result


def public_summary(status):
    prefixes = ('Batch workers:', 'Export size range:', 'Video:', 'Adaptive signature engine:',
        'PNG/APNG:', 'WebP:', 'TIFF/DNG:', 'Camera RAW:', 'HEIC/HEIF/AVIF:',
        'GIF/BMP/PSD/JPEG2000/JXL:', 'JPEG Automatic Repair:', 'JPEG Integrity Analysis:')
    result = [line for line in status.splitlines() if line.startswith(prefixes)]
    # Preserve all semantic counters in the two lines that also contain clocks.
    for line in status.splitlines():
        if line.startswith('Batch summary:'):
            match = re.fullmatch(r'Batch summary: wall [\d.]+ s, thread CPU [\d.]+ s, catalog [\d.]+ s; '
                r'worker stages: carver [\d.]+ s, legacy [\d.]+ s, integrity [\d.]+ s, repair [\d.]+ s; '
                r'(files \d+, modern JPEG \d+, legacy JPEG \d+, repaired \d+)', line)
            assert match, line
            result.append('Batch summary counts: ' + match[1])
        if line.startswith('Legacy stages (sum of workers):'):
            match = re.fullmatch(r'Legacy stages \(sum of workers\): initial [\d.]+ s, signature search [\d.]+ s, '
                r'JPEG parsing [\d.]+ s, export [\d.]+ s, log [\d.]+ s; '
                r'(non-FF bytes skipped in exact signature search \d+)', line)
            assert match, line
            result.append('Legacy work count: ' + match[1])
    assert any(line.startswith('Batch summary counts:') for line in result)
    return sorted(result)


def observe(exe, source, destination, evidence, *, workers=1, auto_repair=True, native=False,
            memory_limit=MEMORY_LIMIT):
    evidence.mkdir(parents=True, exist_ok=False)
    event_file = evidence / 'validation.jsonl'
    variable = 'JPEGSNOOP_TEST_VALIDATION_EVIDENCE'
    previous = os.environ.get(variable)
    if native: os.environ[variable] = str(event_file.resolve())
    metrics = {}
    try:
        out, logs, status = batch.invoke(exe,source,destination,auto_repair=auto_repair,
            workers=workers,timeout=300,memory_metrics=metrics,private_limit=memory_limit)
    finally:
        if previous is None: os.environ.pop(variable,None)
        else: os.environ[variable] = previous
    sources = list(source.rglob('*.bin'))
    outputs = batch.native_manifest(out,sources)
    # Copy the complete status and every actual per-input report before replay
    # at the same paths. No public byte normalization is performed.
    shutil.copyfile(destination / 'native_status.txt',evidence / 'native_status.txt')
    shutil.copytree(logs,evidence / 'logs')
    log_bytes = input_manifest(logs)
    result = {'files':outputs,'logs':log_bytes,'summary':public_summary(status),'memory':metrics}
    if native:
        result['statistics'] = counters(status)
        result['events'] = [json.loads(line) for line in event_file.read_text(encoding='utf-8').splitlines()]
        assert len(result['events']) == result['statistics']['requests']
        for event in result['events']:
            path = Path(event['path'])
            assert path.is_file() and path.is_relative_to(out)
            event['output'] = path.relative_to(out).as_posix()
    return result


def equal_outputs(first, second):
    def key(row): return batch.manifest_key(row) + (row['export_path'],)
    assert Counter(map(key,first['files'])) == Counter(map(key,second['files']))
    assert first['logs'] == second['logs'], 'Public per-input report bytes changed'
    assert first['summary'] == second['summary'], 'Public semantic summary changed'


def compare(reference,candidate,contract,root):
    root.mkdir(parents=True,exist_ok=False)
    ledger = json.loads((ROOT/'tests/NativeApplicationValidationDeltas.json').read_text(encoding='utf-8'))
    (root/'diagnostic-deltas.json').write_text(json.dumps(ledger,indent=2),encoding='utf-8')
    result = {'status':'RUNNING','cases':{},'diagnostic_ledger_sha256':sha(
        (ROOT/'tests/NativeApplicationValidationDeltas.json').read_bytes())}
    payloads = fixture_payloads(contract)
    for label,payload in payloads.items():
        source = root/label/'inputs'; source.mkdir(parents=True)
        (source/(label+'.bin')).write_bytes(b'PREFIX'+payload+b'GAP'+payload)
        before = input_manifest(source)
        destination = root/label/'replayed-path'
        observations = {}
        for role,exe in zip(ROLES,(reference,candidate)):
            observations[role] = observe(exe,source,destination,root/label/role,native=role=='candidate',
                memory_limit=512*1024**2 if 'padded' in label else MEMORY_LIMIT)
            assert input_manifest(source) == before
            shutil.rmtree(destination)
        equal_outputs(observations['reference'],observations['candidate'])
        current = observations['candidate']; events = current['events']; stats = current['statistics']
        family = FAMILIES[label.split('_')[0]]
        assert len(events) == 2 and all(e['family'] == family for e in events), (label,events)
        if label.endswith('partial'):
            assert all(e['native']['status'] == 'STRUCTURE_ONLY' for e in events), (label,events)
            assert stats['partial'] == stats['fallbacks'] == 2 and stats['complete'] == 0
        elif label.endswith('input_limit'):
            assert all(e['native']['status'] == 'CODEC_UNAVAILABLE' and
                       e['native']['reason'] == 'LIMIT_EXCEEDED' for e in events), events
            assert stats['input_bytes'] == 0 and stats['fallbacks'] == 2
        elif label.endswith('padded_limit'):
            assert all(e['native']['status']=='CODEC_UNAVAILABLE' and
                       e['native']['reason']=='LIMIT_EXCEEDED' and
                       not e['native']['decode_attempted'] for e in events),events
            assert stats['input_bytes']>0 and stats['fallbacks']==2
        else:
            assert all(e['native']['status'] == 'FULL_DECODE' and e['native']['decoded_pixel_bytes'] > 0
                       and e['native']['frame_count_known'] for e in events), (label,events)
            assert stats['complete'] == 2 and stats['fallbacks'] == 0, (label,stats)
        result['cases'][label] = {'status':'PASS','inputs':before,**observations}
        (root/'report.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        print('Product native codec',label,'PASS',stats,flush=True)
    # A real Batch with 128 active workers complements the held native decode
    # contract test. Every output/report still compares with the frozen product.
    source = root/'workers128'/'inputs'; source.mkdir(parents=True)
    im = Image.frombytes('RGB',(512,512),random.Random(1869054128).randbytes(512*512*3))
    encoded=io.BytesIO(); im.save(encoded,'PNG'); payload=encoded.getvalue()
    # Preserve one exact encoded payload plus the 128-file hash manifest. The
    # repeated 100 MiB input copies need not inflate every evidence artifact.
    (root/'workers128'/'fixture.png').write_bytes(payload)
    for i in range(128): (source/f'image{i:03}.bin').write_bytes(payload)
    before=input_manifest(source); destination=root/'workers128'/'replayed-path'; observations={}
    for role,exe in zip(ROLES,(reference,candidate)):
        observations[role]=observe(exe,source,destination,root/'workers128'/role,workers=128,native=role=='candidate')
        assert input_manifest(source)==before
        shutil.rmtree(destination)
    equal_outputs(observations['reference'],observations['candidate'])
    stats=observations['candidate']['statistics']
    assert stats['requests']==128 and stats['complete']>0 and stats['fallbacks']>0 and stats['maximum_native']==1,stats
    result['workers128']={'status':'PASS','inputs':before,**observations}
    # With automatic repair disabled the original extraction route does not
    # perform pixel verification; no eager shadow decoder may be introduced.
    destination=root/'workers128'/'extraction-only'
    off=observe(candidate,source,destination,root/'workers128'/'extraction-only-evidence',workers=128,
                auto_repair=False,native=True)
    assert not off['events'] and off['statistics']['requests']==0
    assert off['files']==observations['candidate']['files'] and input_manifest(source)==before
    shutil.rmtree(destination)
    result['extraction_only']={'status':'PASS','statistics':off['statistics']}
    result['status']='PASS'
    (root/'report.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    return result


def cross(root,report):
    ownership=[json.loads((root/arch/'evidence/report.json').read_text(encoding='utf-8'))
               for arch in ('x64','ARM64')]
    checks={}
    a,b=ownership
    checks['typed_contract']=a['validation_contract']==b['validation_contract']
    a,b=(item['native_windows']['product_native_validation'] for item in ownership)
    checks['native_gate']=a['status']==b['status']=='PASS'
    checks['case_identity']=set(a['cases'])==set(b['cases'])
    for label in a['cases']:
        x,y=a['cases'][label],b['cases'][label]
        checks[label+'-inputs']=x['inputs']==y['inputs']
        for role in ROLES:
            checks[label+'-'+role+'-files']=x[role]['files']==y[role]['files']
        # Paths include the runner checkout root. Evidence itself is compared
        # directly, including every digest and honest native coverage field.
        def evidence(value):return [(e['output'],e['family'],e['admitted'],e['native'])
                                     for e in value['candidate']['events']]
        checks[label+'-native-evidence']=evidence(x)==evidence(y)
    for role in ROLES:
        checks['workers128-'+role+'-files']=a['workers128'][role]['files']==b['workers128'][role]['files']
    result={'status':'PASS' if all(checks.values()) else 'FAIL','checks':checks,
            'scope':'Exact actual dispatch, pixel/coverage evidence and exports; timing and concurrent busy schedules are not pooled'}
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Product native codec cross architecture',result['status'],len(checks),flush=True)
    assert result['status']=='PASS',[k for k,v in checks.items() if not v]


if __name__=='__main__':
    import sys
    assert len(sys.argv)==4 and sys.argv[1]=='--cross-arch'
    cross(Path(sys.argv[2]),Path(sys.argv[3]))
