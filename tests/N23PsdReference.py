"""Test-only psd-tools replay. No external Photoshop library is used by the product."""
from collections import Counter
from importlib.metadata import version
from io import BytesIO
import json
from pathlib import Path
import sys
from psd_tools.psd import PSD
from psd_tools.compression import decompress
from psd_tools.constants import Compression,Tag
from psd_tools.psd.layer_and_mask import LayerInfoBlock
from N11IndexedBmp import context, save
from P53PsdOracle import fixtures


def verify(path, row, counts):
    psd=PSD.read(BytesIO(path.read_bytes()))
    header=psd.header
    raw=path.with_suffix('.planes').read_bytes()
    if header.depth==1 and psd.image_data.compression==Compression.RLE:
        # 1.10.13's high-level reader floors bits/8. Request all encoded
        # bytes including the last partial byte of each bitmap row.
        expected=decompress(psd.image_data.data,Compression.RLE,(header.width+7)//8,
                            header.height,8,header.version)
    else:
        expected=psd.image_data.get_data(header,split=False)
    assert len(expected)==row['merged_bytes'] and raw[:len(expected)]==expected, path
    counts['merged_bytes']+=len(expected)
    pos=len(expected)+4*header.width*header.height
    info=psd._get_layer_info()
    tagged=psd.layer_and_mask_information.tagged_blocks
    if tagged and Tag.LAYER in tagged:
        # The high-level API recognizes Lr16 and Lr32 only.
        info=LayerInfoBlock.read(BytesIO(tagged.get_data(Tag.LAYER)),version=header.version)
    layers=info.layer_records if info and info.layer_records else []
    content=info.channel_image_data if layers else []
    for layer,values,observed in zip(layers,content,row['layers'],strict=True):
        assert observed[:5]==[layer.left,layer.top,layer.width,layer.height,layer.opacity]
        counts['layers']+=1
        for field,shape,plane,actual in zip(layer.channel_info,layer.channel_sizes,values,observed[-1],strict=True):
            width,height=shape
            assert actual[:4]==[int(field.id),width,height,int(plane.compression)]
            expected=plane.get_data(width,height,header.depth,header.version)
            assert actual[-1]==len(expected) and raw[pos:pos+len(expected)]==expected,(path,actual)
            pos+=len(expected)
            counts['channel_bytes']+=len(expected)
            counts['channels']+=1
    assert pos+sum(w*h*4 for _,w,h in row['thumbnails'])==len(raw)
    counts['files']+=1


def check(folders):
    counters=Counter()
    historical=fixtures()
    for kind,folder in folders.items():
        for row in map(json.loads,(folder/'results.jsonl').read_bytes().splitlines()):
            if kind=='historical':
                index=int(row['name'])
                c=historical[index]
                fmt=c['expected']['format'].lower()
                path=folder/'fixtures'/(row['name']+'.'+fmt)
                assert path.read_bytes()==c['raw']
                assert row['result']['status']==c['status']
                counters['external']+=int(c['external'])
            else:
                if row['result']['status']!='FULL_DECODE':
                    continue
                path=folder/'fixtures'/(row['name']+'.'+kind)
            verify(path,row,counters)
    assert counters==dict(merged_bytes=1485024,layers=328,channel_bytes=568925,
                          channels=1373,files=279,external=5)
    return dict(counters)


def replay(root):
    assert version('psd-tools')=='1.10.13'
    evidence={'context':context(),'lanes':{},'psd_tools':version('psd-tools')}
    for lane in ('portable','x64','ARM64'):
        folders={k:root/('n11-'+lane)/k for k in ('psd','psb','historical')}
        for folder in folders.values():
            record=json.loads((folder/'report.json').read_bytes())
            assert record['lane']==lane and record['status']=='PASS' and record['context']==evidence['context']
        values=check(folders)
        assert values==evidence.setdefault('counts',values)
        evidence['lanes'][lane]=values
    save(root/'psd-reference.json',{**evidence,'status':'PASS'})
    print('psd-tools replay PASS',evidence['counts'])


if __name__=='__main__':
    replay(Path(sys.argv[1]))
