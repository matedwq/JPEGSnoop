"""N4.1 JPEG 2000 portable and Windows evidence."""
from collections import Counter
from N41Still import verify,cli
from N41Jp2Fixtures import W,H,profile,cases,FULL,BAD,PARTIAL,LIMIT,REJECT

PIN='a1aaadfdfb8fed3af995d1be5b70d92b1137f936f90a60099002b5ba6f2d82dd'


def inspect(out,samples):
    assert Counter(c.outcome for c in samples.values())=={FULL:244,BAD:28,PARTIAL:8,LIMIT:4,REJECT:9}
    evidence,rows=verify(out,samples,PIN)
    counts=Counter()
    for row in rows:
        name,r=row['name'],row['result']
        c=samples[name]
        if c.outcome==PARTIAL:
            assert r['unexamined_trailing_bytes']==name.startswith('tail-')
            assert r['untraversed_image_graph']==name.startswith('double-')
        if c.outcome!=FULL:
            continue
        i,order=int(c.source[1:3]),int(c.source[-1])
        cfg=profile(i)
        assert (r['width'],r['height'])==(W,H) and r['expected_frames']==1
        assert row['precision']==cfg['depth'] and row['components']==cfg['channels']
        assert row['mct']==cfg['mct'] and row['reversible']!=cfg['lossy']
        assert row['levels']==cfg['levels'] and row['layers']==cfg['layers'] and row['order']==order
        assert row['tiles']==(6 if cfg['tiled'] else 1)
        assert row['parts']==(24 if i==19 and order==0 else row['tiles'])
        assert row['boxes']==(0 if c.family=='J2K' else 8 if c.color=='palette' else 6)
        assert not row['ht'] and row['indexed']==(c.color=='palette')
        assert (row['offset'],row['length'])==(c.offset,len(c.stream))
        assert c.data[c.offset:c.offset+row['length']]==c.stream
        counts['full']+=1
        counts['pixels']+=W*H
        counts['tiles']+=row['tiles']
        counts['parts']+=row['parts']
    counts['exports']=len(evidence['exported'])
    assert counts==dict(full=244,pixels=777140,tiles=604,parts=640,exports=249)
    return dict(**evidence,counts=dict(counts))


if __name__=='__main__':
    cli('jp2',cases(),inspect)
