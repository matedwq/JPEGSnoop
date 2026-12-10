"""Cross-architecture exact candidate recovery and metadata digest gate."""
import json,sys
from pathlib import Path
a,b=map(Path,sys.argv[1:3])
r53='--r53' in sys.argv[3:]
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
        report=read(root,stem,arch)
        if r53 and arch=='x64' and stem=='performance':
            assert report['status']=='REVIEW'
            assert {k for k,v in report['cases'].items() if v['review']}=={'jpeg_2workers'}
            follow=read(root,'parallel-r53','x64')
            assert follow['status']=='PASS' and follow['control_valid']
            assert max(follow['candidate_over_reference'],follow['median_paired_ratio'])<=1.05
            assert read(root,'sections-r53','x64')['status']=='PASS'
            assert read(root,'icons-r53','x64')['status']=='PASS'
        else:
            assert report['status']=='PASS',(arch,stem)
print('PASS: all 12 deep extraction manifests, repairs and databases match across AMD64/ARM64')
