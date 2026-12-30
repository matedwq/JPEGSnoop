"""Reconstruct the locally approved files, then audit draft and public downloads.

No remote API, Git ref update, raw owner protocol or implicit publication.
"""
import argparse
import json
from pathlib import Path
import tempfile

import N7Package as gate

TAG='v'+gate.VERSION
TITLE='JPEGsnoop Modern '+gate.VERSION
LOCATION=f'https://github.com/{gate.REPO}/releases/tag/{TAG}'
NAMES={'SHA256SUMS.txt',gate.final.ARCHIVE}|{
    f'JPEGsnoop-{gate.VERSION}-{name}.{extension}' for name in ('AMD64','ARM64') for extension in ('exe','zip')}


def validate(plan,base,record,files):
    assert base['status']=='PENDING_OWNER' and base['published'] is False
    assert set(files)==NAMES and set(base['products'])==set(gate.final.PUBLIC)
    assert base['qualification']==gate.EXPECTED and base['jobs']==gate.JOBS
    assert plan['status']=='VERIFIED_READY_TO_PUBLISH'
    gate.decision_ok(record,plan['owner'])
    # The clean commit is reconstructed from the inspected archive and the
    # same Stable parent. No commit id or arbitrary path supplied by a caller
    # is used as a source of release files.
    commit=gate.clean_commit(base['source_tree'],plan['commit_epoch'])
    required=dict(base,status='VERIFIED_READY_TO_PUBLISH',owner=plan['owner'],assets=files,
                  clean_commit=commit,previous_main=gate.STABLE,commit_epoch=plan['commit_epoch'])
    assert json.dumps(plan,sort_keys=True)==json.dumps(required,sort_keys=True)
    return commit


def reconstruct(raw,approval,output):
    gate.stage(raw,output,None)
    base=gate.read(output/'proof/plan.json')
    record=gate.read(output/'proof/qualification.json')
    approved=gate.read(approval)
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        rc=Path(tmp)/'candidate'
        gate.unpack(raw/(gate.RC+'.zip'),base['artifacts'][gate.RC],rc)
        gate.final.verify(rc,record)
        proposed=Path(tmp)/'assets'
        verified=gate.distribution(rc,record,proposed)
        commit=validate(approved,base,record,verified)
        proposed.rename(output/'dist')
    assert gate.manifest(output/'dist')==approved['assets']
    gate.save(output/'proof/approved.json',approved)
    (output/'proof/commit.txt').write_text(commit+'\n',encoding='ascii')
    print('Verified production tree and all six approved distribution files',commit)


def metadata(release,assets,draft):
    assert set(assets)==NAMES
    assert release['tag_name']==TAG and release['name']==TITLE
    assert release['draft'] is draft and release['prerelease'] is False
    assert type(release['id']) is int and release['id']>0
    if not draft:
        assert release['published_at'] and release['html_url']==LOCATION
    rows=release['assets']
    assert len(rows)==len({row['id'] for row in rows})==len(assets)
    assert {row['name'] for row in rows}==NAMES
    for row in rows:
        item=assets[row['name']]
        assert row['state']=='uploaded' and row['size']==item['bytes']
        assert row['digest']=='sha256:'+item['sha256']


def downloaded(root,phase):
    draft=phase=='draft'
    assert draft or phase=='published'
    proof=root/'proof'
    plan=gate.read(proof/'approved.json')
    dist=root/'dist'
    assets=gate.manifest(dist)
    assert plan['status']=='VERIFIED_READY_TO_PUBLISH' and plan['assets']==assets
    assert plan['clean_commit']==(proof/'commit.txt').read_text().strip()
    release=gate.read(proof/(phase+'.json'))
    metadata(release,assets,draft)
    folder=root/phase
    assert gate.manifest(folder)==assets
    assert (folder/'SHA256SUMS.txt').read_bytes()==gate.final.checksums(folder)
    record=gate.read(proof/'qualification.json')
    gate.decision_ok(record,plan['owner'])
    for arch,entry in record['products'].items():
        name=entry['filename']
        pin=entry['identity']
        assert pin==plan['products'][arch]==assets[name]
        gate.final.inspect(folder/name,arch,pin)
        gate.final.check_zip(folder/entry['archive']['filename'],{name:pin})
    assert assets[gate.final.ARCHIVE]=={k:record['source_archive'][k] for k in ('bytes','sha256')}
    if not draft:
        previous=gate.read(proof/'draft.json')
        metadata(previous,assets,True)
        assert release['id']==previous['id']
        assert {r['id']:r['name'] for r in release['assets']}=={r['id']:r['name'] for r in previous['assets']}
        latest=gate.read(proof/'latest.json')
        assert latest['id']==release['id'] and latest['tag_name']==TAG
        metadata(latest,assets,False)
    print('Verified downloads and release metadata',phase,release['id'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='action',required=True)
    stage=sub.add_parser('reconstruct')
    for param in ('inputs','approval','output'):
        stage.add_argument(param,type=Path)
    for cmd in ('draft','published'):
        sub.add_parser(cmd).add_argument('output',type=Path)
    args=p.parse_args()
    if args.action=='reconstruct':
        reconstruct(args.inputs,args.approval,args.output)
    else:
        downloaded(args.output,args.action)
