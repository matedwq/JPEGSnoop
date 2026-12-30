"""Hosted Windows only. Exercise the packaged observer, including the two original EXEs."""
from io import BytesIO
import json
import os
from pathlib import Path
import random
import subprocess
import sys
from PIL import Image
from owner import HERE, binding, readback


def main(base):
    assert __debug__ and os.name == 'nt' and os.environ['GITHUB_ACTIONS'] == 'true'
    assert os.environ['RUNNER_ENVIRONMENT'] == 'github-hosted'
    sys.path.insert(0,str(HERE.parent))
    import winreg
    import P122RuntimeBaseline as g
    from P44NativeProductGui import registry_snapshot
    from P7ProductBatch import desktop_facts
    assert registry_snapshot() is None
    kit = base/'kit'
    public = binding(kit/'product')
    assert public['stage'] == 'QUALIFICATION' and public['version']=='1.8.7' and public['commit'] == os.environ['GITHUB_SHA']
    image = Image.frombytes('RGB',(97,79),random.Random(187).randbytes(97*79*3))
    jpeg, webp = BytesIO(), BytesIO()
    image.save(jpeg,'JPEG',quality=93)
    image.save(webp,'WEBP',lossless=True)
    assert min(len(x.getvalue()) for x in (jpeg,webp)) > 2048
    source, destination = base/'secret-owner',base/'results'
    source.mkdir()
    destination.mkdir()
    (source/'same.bin').write_bytes(b'begin'+jpeg.getvalue()+b'end')
    (source/'folder').mkdir()
    (source/'folder/same.bin').write_bytes(b'prefix'+webp.getvalue()+b'suffix')
    (source/'other.bin').write_bytes(jpeg.getvalue()+b'\0'*17+jpeg.getvalue())
    (source/'empty').touch()
    db = base/'database'
    db.mkdir()
    g.seed_database(HERE.parents[1],db)
    created = False
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,g.REG):
            created = True
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,g.REG+r'\General') as key:
            for name,value in [('EulaAccepted',1),('UpdateAuto',0),('DbSubmitNet',0)]:
                winreg.SetValueEx(key,name,0,winreg.REG_DWORD,value)
            winreg.SetValueEx(key,'UserDbPath',0,winreg.REG_SZ,str(db)+os.sep)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,g.REG+r'\Coach') as key:
            for keyname in ('DecodeIdct','ReprocessAuto'):
                winreg.SetValueEx(key,keyname,0,winreg.REG_DWORD,0)
        runtime = kit/'runtime'
        subprocess.run([base/'desktop.exe',base/'desktop.jsonl','360','--',runtime/'python.exe',
                        '-X','utf8','-I','-B',runtime/'owner.py','--source',source,'--output',destination],
                       cwd=base,timeout=410,check=True)
        desktop_facts(base/'desktop.jsonl')
        output, = destination.iterdir()
        receipt, = (output/'SHARE').iterdir()
        document = readback(json.loads(receipt.read_text(encoding='ascii')),public)
        assert document['status']=='MATCH' and document['inputs']==3 and document['empty']==1
        for row in document['runs'].values():
            assert row['modern_jpeg'] == row['legacy_jpeg'] == 3 and row['other'] == 1
            assert row['dpi'] == 96 and row['report'] == 3
        assert all(s not in receipt.read_text(encoding='ascii') for s in
                   ('secret-owner','.bin','same','folder','PRIVATE',str(base)))
        (base/'report.json').write_bytes(receipt.read_bytes())
        print('PASS exact product comparison with private synthetic collection',document)
    finally:
        if created:
            g.erase(g.REG)
        assert registry_snapshot() is None


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
