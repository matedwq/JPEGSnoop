"""Cross-architecture exact candidate recovery and metadata digest gate."""
import json,sys
from pathlib import Path
a,b=map(Path,sys.argv[1:])
def read(root,stem,arch):
    return json.loads((root/f'{stem}-{arch}.json').read_text(encoding='utf-8-sig'))
x,y=read(a,'deep','x64'),read(b,'deep','ARM64')
assert x['status']==y['status']=='PASS'
assert x['input_files']==y['input_files'] and x['known_objects']==y['known_objects']
assert x['cases'].keys()==y['cases'].keys()
for case in x['cases']:
    for key in ('candidate_manifest','candidate_repair_manifest','candidate_truth_misses'):
        assert x['cases'][case][key]==y['cases'][case][key],(case,key)
for stem,key in [('signature','sha256'),('dicom','candidate_sha256')]:
    left,right=read(a,stem,'x64'),read(b,stem,'ARM64')
    assert left['status']==right['status']=='PASS'
    assert left[key]==right[key],(stem,key)
for root,arch in ((a,'x64'),(b,'ARM64')):
    for stem in ('native','legacy','performance','video','sections','icons'):
        assert read(root,stem,arch)['status']=='PASS',(arch,stem)
print('PASS: all 12 deep extraction manifests, repairs and databases match across AMD64/ARM64')
