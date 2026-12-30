"""Deterministic AV1 profiles, alpha, geometry, tile graphs and damage."""
from N31IsoFixtures import AV,Path,b64decode,sha256,json,make,replace

S=Path(__file__).with_name('N33AvifStreams.json').read_bytes()
assert sha256(S).hexdigest()=='863b5fc694bc4cbbba3179868180bac145c72e28bf83dbc94f548eaf6c1130d0'
VECTORS=json.loads(S)
for v in VECTORS.values():
    v.update(config=bytes.fromhex(v['config']),stream=b64decode(v['stream']))


def avif_cases():
    result={}
    for key in VECTORS:
        for idx,(wide,method,split) in enumerate(((0,0,False),(0,1,True),(1,0,True),(1,1,False))):
            result[f'profile-{key}-{idx}']=make(key,av1=VECTORS,wide=wide,method=method,split=split)
    for wide in (False,True):
        for angle in range(4):
            for mirror in (None,0,1):
                operations=[('clap',0),('irot',angle)]
                if mirror is not None:
                    operations.append(('imir',mirror))
                name=f'transform-{int(wide)}-{angle}-{mirror}'
                # Keep the centered crop as a negative. AVIF 1.2 requires
                # a visible uncropped secondary image for a nonzero origin.
                centered=make('420-10',av1=VECTORS,wide=wide,ops=operations,split=True)
                result['center-'+name]=replace(centered,outcome='unsupported',extract=False)
                operations[0]=('clap',-4)
                result[name]=make('420-10',av1=VECTORS,wide=wide,ops=operations,split=True)
        for depth in (8,10,12):
            result[f'alpha-{int(wide)}-{depth}']=make(f'420-{depth}',av1=VECTORS,wide=wide,
                                                       alpha=f'400-{depth}',split=True)
        result[f'grid-{int(wide)}']=make(wide=wide,av1=VECTORS,tiled=True,method=int(wide),split=True)
        result[f'rotated-grid-{int(wide)}']=make(wide=wide,av1=VECTORS,tiled=True,ops=[('irot',1)])
    for error in ('unknown','duplicate','external','cycle','count','length','short-frame','reserved'):
        c=make(av1=VECTORS,tiled=error in ('cycle','count'),problem=error)
        result['error-'+error]=replace(c,outcome='bad') if error=='reserved' else c
    for key in ('profile-420-8-0','alpha-0-10','grid-0'):
        valid=result[key]
        for trim in (1,19,len(valid.data)//2):
            result[f'cut-{key}-{trim}']=replace(valid,data=valid.data[:-trim],outcome='reject',extract=False)
    return result
