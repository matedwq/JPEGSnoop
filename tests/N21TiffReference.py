"""Independent libtiff strip/tile and NextIFD/SubIFD replay on Linux."""
from collections import Counter
import ctypes as ct
import json
from pathlib import Path
import sys
from N11IndexedBmp import FULL, context, save, sha
from N21TiffFixtures import cases

if sys.byteorder != 'little':
    raise RuntimeError('This libtiff oracle requests little-endian host samples')

lib = ct.CDLL('libtiff.so.6')
handle, off, u32, size = ct.c_void_p, ct.c_uint64, ct.c_uint32, ct.c_ssize_t


def function(symbol, result, *args):
    f = getattr(lib, 'TIFF'+symbol)
    f.restype, f.argtypes = result, args
    return f


open_file = function('Open',handle,ct.c_char_p,ct.c_char_p)
close = function('Close',None,handle)
is_tiled = function('IsTiled',ct.c_int,handle)
is_big = function('IsBigTIFF',ct.c_int,handle)
is_mm = function('IsBigEndian',ct.c_int,handle)
current = function('CurrentDirOffset',off,handle)
select = function('SetSubDirectory',ct.c_int,handle,off)
last = function('LastDirectory',ct.c_int,handle)
advance = function('ReadDirectory',ct.c_int,handle)
get = function('GetField',ct.c_int,handle,u32)
counts = [function('NumberOf'+block+'s',u32,handle) for block in ('Strip','Tile')]
read = [function('ReadEncoded'+block,size,handle,u32,handle,size) for block in ('Strip','Tile')]
block_size = [function(block+'Size64',off,handle) for block in ('Strip','Tile')]


def inspect(file, key, case, totals):
    handle_ = open_file(bytes(file),b'r')
    assert handle_,key
    try:
        assert bool(is_big(handle_))==key.startswith('big-') and bool(is_mm(handle_))==('-mm-' in key)
        pending, links = [current(handle_)], {}
        order = []
        while pending:
            address = pending.pop()
            if address in links:
                totals['shared'] += 1
                continue
            assert select(handle_,address) and current(handle_)==address
            p = case.pages[len(order)]
            assert p.offset==address
            order.append(address)
            width,height = u32(),u32()
            assert get(handle_,256,ct.byref(width)) and get(handle_,257,ct.byref(height))
            assert p.size==(width.value,height.value)
            tile = int(bool(is_tiled(handle_)))
            assert counts[tile](handle_)==len(p.blocks)
            capacity = block_size[tile](handle_)
            assert capacity==max(map(len,p.blocks))
            block = ct.create_string_buffer(capacity)
            for i,expected in enumerate(p.blocks):
                n = read[tile](handle_,i,block,capacity)
                assert n==len(expected) and block.raw[:n]==expected,(key,address,i,n,len(expected))
                totals['tiles' if tile else 'strips'] += 1
                totals['sample_bytes'] += n
            count,children = ct.c_uint16(),ct.POINTER(off)()
            siblings = []
            if get(handle_,330,ct.byref(count),ct.byref(children)):
                siblings = list(children[:count.value])
            next_address = None
            if not last(handle_):
                assert advance(handle_),key
                next_address = current(handle_)
                pending.append(next_address)
            links[address] = next_address
            totals['edges'] += len(siblings)+int(bool(next_address))
            pending.extend(reversed(siblings))
        assert order==[p.offset for p in case.pages]
        main,node = [],order[0]
        while node is not None:
            assert node not in main
            main.append(node)
            node = links[node]
        assert main==[p.offset for p in case.pages if p.main]
        totals['pages'] += len(order)
        totals['files'] += 1
    finally:
        close(handle_)


def check(folder,samples):
    totals = Counter()
    for key,c in sorted(samples.items()):
        if c.outcome != FULL:
            continue
        file = folder/(key+'.tiff')
        assert file.read_bytes()==c.data
        assert file.with_suffix('.pages').read_bytes()==b''.join(p.image[-1] for p in c.pages)
        inspect(file,key,c,totals)
    assert totals == dict(files=256,pages=288,tiles=728,strips=732,sample_bytes=778904,edges=36,shared=4)
    return dict(totals)


def replay(root):
    samples = cases()
    result = {'context':context(),'lanes':{}}
    for lane in ('portable','x64','ARM64'):
        folder = root/('n11-'+lane)/'tiff'
        report = json.loads((folder/'report.json').read_bytes())
        assert report['context']==result['context'] and report['status']=='PASS' and report['lane']==lane
        for k,c in samples.items():
            assert sha(c.data)==report['summary']['inputs'][k]
        observed = check(folder/'fixtures',samples)
        result['lanes'][lane] = observed
    result['status'] = 'PASS'
    save(root/'tiff-reference.json',result)
    print('TIFF independent replay PASS',result['lanes'])


if __name__=='__main__':
    replay(Path(sys.argv[1]))
