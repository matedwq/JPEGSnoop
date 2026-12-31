"""Portable acceptance and deliberate negative controls for the portable evidence boundary."""
from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from owner import PUBLIC, ROLES, Inventory, KINDS, identity, protocol, readback, distinct
from inventory import offsets, spans, journal


def rejects(fn):
    try:
        fn()
    except (AssertionError, ValueError, KeyError, OSError):
        return
    raise AssertionError('negative control was accepted')


def test(folder):
    source = folder/'SECRET-Иван'
    source.mkdir()
    nested = source/'📷'
    nested.mkdir()
    secret = 'Личный.bin'
    for root in (source,nested):
        (root/secret).write_bytes(b'xyz1234567890'*200)
    (source/'empty').touch()
    distinct(source,folder/'run')
    rejects(lambda:distinct(source,source/'test'))
    rejects(lambda:distinct(source,folder))
    private = folder/'private'
    private.mkdir()
    index = Inventory(private,source)
    assert index.scan(True) == index.scan() == (2,1)
    os.utime(source/secret,ns=(0,10000000000))
    rejects(index.scan)
    (changed,) = index.db.execute('SELECT modified FROM inputs WHERE path=?',(secret,)).fetchone()
    os.utime(source/secret,ns=(changed,changed))
    assert index.scan() == (2,1)
    runs = {}
    for role in ROLES:
        work = private/role
        (work/'exports/JPG').mkdir(parents=True)
        for idx,name in index.db.execute('SELECT id,path FROM inputs WHERE id>=0'):
            report = work/'logs'/(name+'_report.txt')
            report.parent.mkdir(parents=True,exist_ok=True)
            report.write_bytes(b'unchanged \0\r\n')
            for engine in ('carver','legacy'):
                item = work/'exports/JPG'/(f'{idx:08}_{secret}.'+engine+'.export.jpg')
                item.write_bytes(b'xyz1234567890'*50)
                assert offsets(source/name,item)[:2] == (0,151)
        group = '!repair/PNG/02_partial/under-50pct' if role=='candidate' else 'PNG_RECOVERED'
        repaired = work/'exports'/group/'copy.recovered.export.iend.export.png'
        repaired.parent.mkdir(parents=True)
        repaired.write_bytes(b'prior output')
        observed = index.capture(role,work,2)
        assert observed['repair']==1
        runs[role] = dict(observed,dpi=120,batch_ms=10)
    comparison = {role:index.compare(role) for role in ROLES[:2]}
    public = dict(arch='AMD64',version='1.8.6.9.3',stage='REHEARSAL',sha256='1'*64,commit='2'*40)
    receipt = protocol(public,'finished',runs,comparison,2,1)
    assert receipt['status'] == 'MATCH' and receipt['comparisons']['historical']['equal']==7
    assert readback(receipt,public)==receipt
    text = json.dumps(receipt,ensure_ascii=False)
    assert all(value not in text for value in ('SECRET',secret,str(source),identity(source/secret)[1],'📷'))
    for name,value in (('path',str(source)),('status','PASS'),('candidate_sha256','a'*64),('inputs',0)):
        changed = dict(receipt)
        changed[name]=value
        rejects(lambda:readback(changed,public))
    for value in (True,'SECRET',-1,1.2,2**63):
        changed = deepcopy(receipt)
        changed['runs']['candidate']['dpi']=value
        rejects(lambda:readback(changed,public))
    # Alter the file after capture. This must fail the independent byte comparison
    # even if both stored SHA-256 and byte counts still agree.
    damaged = next((private/'candidate/exports/JPG').iterdir())
    damaged.write_bytes(b'!'*damaged.stat().st_size)
    different = index.compare('historical')
    assert different['different'] == 1 and different['equal'] == 6
    comparison['historical'] = different
    assert protocol(public,'finished',runs,comparison,2,1)['status'] == 'DIFFERENCES'
    assert protocol(public,'candidate',runs,{},2,1)['status'] == 'INCOMPLETE'
    index.db.execute("DELETE FROM outputs WHERE role='candidate' AND kind='legacy_jpeg'")
    index.db.execute("UPDATE outputs SET path=path||'extra' WHERE role='candidate' AND kind='report'")
    diff = index.compare('stable')
    assert diff['missing'] == 4 and diff['extra'] == 2
    index.db.close()
    dpi = protocol(public,'dpi',{}, {},0,0,((168,2),True))
    assert readback(dpi,public)['actual_dpi'] == 168 and dpi['status']=='VISUAL_OK'
    assert protocol(public,'dpi',{}, {},0,0,((168,1),True))['status']=='VISUAL_REVIEW'
    export = folder/'exports'
    export.mkdir()
    part = export/'part'
    part.write_bytes(b'yz1234')
    tsv = export/'video.tsv'
    src = str(source/secret).replace('\\','\\\\')
    dst = str(part).replace('\\','\\\\')
    tsv.write_text('source_file\tsource_offset\tbytes\toutput_path\tdecision\n'+
                   f'{src}\t1\t6\t{dst}\tSAVED\n',encoding='utf-8')
    journal(tsv,source,export)
    part.write_bytes(b'xz1234')
    rejects(lambda:journal(tsv,source,export))
    with (folder/'sparse').open('wb') as stream:
        stream.write(b'123')
        stream.seek((1<<20)+17)
        stream.write(b'xyz'*360000)
    part.write_bytes(b'xyz'*360000)
    assert list(spans(folder/'sparse',part)) == [(1<<20)+17]
    part.write_bytes(b'xyz'*359999+b'xy!')
    rejects(lambda:offsets(folder/'sparse',part))
    part.write_bytes(b'aaaa')
    (folder/'overlap').write_bytes(b'aaaaa')
    assert list(spans(folder/'overlap',part)) == [0,1]


if __name__ == '__main__':
    with TemporaryDirectory() as tmp:
        test(Path(tmp))
    print('PASS owner comparison, mutation controls, duplicate names, offsets, reports, journal, DPI and privacy')
