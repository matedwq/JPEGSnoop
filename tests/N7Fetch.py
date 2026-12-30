"""Read GitHub Actions records and download only identified N6.2 archives."""
import argparse
import json
from pathlib import Path
import subprocess

from N7Package import QUALIFICATION, RUN, REPO, WORKFLOW, REQUIRED, actions, info, read, save


def fetch(dest,kits=False):
    dest.mkdir(parents=True,exist_ok=False)
    base=f'repos/{REPO}/actions'

    def get(path,output):
        with (dest/output).open('xb') as stream:
            subprocess.run(['gh','api',base+'/'+path],check=True,stdout=stream)

    run=f'runs/{RUN}'
    get(run,'run.json')
    current=read(dest/'run.json')
    assert current['id']==RUN and current['path']==WORKFLOW and current['head_sha']==QUALIFICATION
    assert current['repository']['full_name']==current['head_repository']['full_name']==REPO
    assert current['run_attempt']==1
    get(run+'/attempts/1/jobs?per_page=100','jobs.json')
    jobs=read(dest/'jobs.json')
    assert jobs['total_count']==len(jobs['jobs'])
    for job in jobs['jobs']:
        assert job['run_id']==RUN and job['head_sha']==QUALIFICATION
        print(job['id'],job['conclusion'] or job['status'],job['name'])
    if current['status']!='completed':
        print('N6.2 pending. No candidate inspected.')
        return
    assert current['conclusion']=='success',current['conclusion']
    artifacts=[]
    for name in REQUIRED:
        raw=subprocess.check_output(['gh','api',base+'/'+run+'/artifacts?per_page=100&name='+name])
        result=json.loads(raw)
        assert result['total_count']==len(result['artifacts'])==1
        artifacts.extend(result['artifacts'])
    save(dest/'artifacts.json',artifacts)
    pins=actions(current,jobs,artifacts)
    for name in (REQUIRED if kits else REQUIRED[:3]):
        entry=pins[name]
        path=name+'.zip'
        get('artifacts/'+str(entry['id'])+'/zip',path)
        assert info(dest/path)=={k:entry[k] for k in ('bytes','sha256')}
    print('Downloaded verified N6.2 archives for read-only review')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--kits',action='store_true',help='Include both Windows rehearsal kits for independent verification')
    args=parser.parse_args()
    fetch(args.folder,args.kits)
