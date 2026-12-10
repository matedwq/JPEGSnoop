"""Exercise real MFC Batch video selection, range independence and joining."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time


def unescape(value):
    return re.sub(r'\\([\\trn])', lambda m: {'t':'\t','r':'\r','n':'\n','\\':'\\'}[m[1]], value)


def main(exe, work, report):
    work.mkdir(parents=True, exist_ok=True)
    root=Path(__file__).resolve().parents[1]
    fixtures=root/'tests/fixtures/video'
    inputs=work/'inputs';inputs.mkdir()
    for sample in fixtures.iterdir():
        if sample.suffix != '.json':shutil.copyfile(sample,inputs/sample.name)
    # Same video twice in a binary source, and a Unicode source/destination path.
    movie=(fixtures/'avc.mp4').read_bytes()
    duplicate=inputs/'embedded_видео.bin'
    duplicate.write_bytes(b'\xaa'*197+movie+b'\xbb'*33+movie)
    # Include a real image: video-only selection must not run any image engine.
    from PIL import Image
    Image.new('RGB',(96,96),'#ffba28').save(inputs/'image.png')
    results=[]
    previous=None
    for repair,workers,maximum in ((False,1,20*1024**3),(True,2,20*1024**3),(True,2,4096)):
        output=work/f'output_{repair}_{workers}_{maximum}';output.mkdir()
        logs=output/'logs';logs.mkdir()
        exported=output/'выгрузка';exported.mkdir()
        log=output/'native_status.txt'
        env=dict(os.environ,JPEGSNOOP_TEST_VIDEO_MAX=str(maximum))
        command=[str(exe),str(inputs),str(logs),str(exported),'VIDEO',str(workers),str(int(repair)),'0',str(log)]
        started=time.monotonic()
        status=subprocess.run(command,env=env,capture_output=True,text=True,timeout=180)
        text=log.read_text(encoding='utf-8') if log.exists() else ''
        assert status.returncode==0 and 'NATIVE_BATCH_SUCCESS' in text,(status.returncode,text,status.stderr)
        assert 'NATIVE_DEFAULTS min=2048 max=209715200' in text,text
        assert not list(exported.rglob('*.jpg')) and not list(exported.rglob('*.png'))
        manifests=list((exported/'VIDEO').glob('video_parts*.tsv'));assert len(manifests)==1
        with manifests[0].open(encoding='utf-8',newline='') as file:rows=list(csv.DictReader(file,delimiter='\t'))
        groups={}
        for row in rows:
            source=Path(unescape(row['source_file']))
            output_path=Path(unescape(row['output_path']))
            size=int(row['bytes']);assert 2048<=size<=maximum
            assert output_path.stat().st_size==size
            groups.setdefault((str(source),row['group']),[]).append(row)
        recovered=[]
        for (source,group),parts in groups.items():
            parts.sort(key=lambda p:int(p['part']))
            first=parts[0];assert len(parts)==int(first['parts'])
            cursor=0;content=bytearray()
            for index,part in enumerate(parts,1):
                assert int(part['part'])==index and int(part['part_offset'])==cursor
                data=Path(unescape(part['output_path'])).read_bytes();content.extend(data);cursor+=len(data)
            offset=int(first['source_offset']);total=int(first['stream_bytes'])
            assert len(content)==total and bytes(content)==Path(source).read_bytes()[offset:offset+total]
            recovered.append((Path(source).name,offset,total,hashlib.sha256(content).hexdigest()))
        recovered.sort()
        # All default-size fixture videos must appear; the two sub-2048-byte
        # AV1 samples stay below the requested range.
        names={r[0] for r in recovered}
        for sample in fixtures.iterdir():
            if sample.suffix!='.json' and sample.stat().st_size>=2048:assert sample.name in names,sample.name
        assert len([r for r in recovered if r[0]==duplicate.name])==2
        if previous is not None:assert recovered==previous,('Repair/workers/splitting changed video bytes',recovered,previous)
        previous=recovered
        # Native PowerShell tool must produce the exact contiguous source span.
        source,group=next(k for k,v in groups.items() if Path(k[0]).name=='mjpeg.avi')
        target=output/'joined.avi'
        assemble=['powershell','-NoProfile','-ExecutionPolicy','Bypass','-File',str(root/'tools/Assemble-VideoParts.ps1'),
                  '-Manifest',str(manifests[0]),'-SourceFile',source,'-Group',group,'-OutputPath',str(target)]
        joined=subprocess.run(assemble,capture_output=True,text=True,timeout=30)
        assert joined.returncode==0,(joined.stdout,joined.stderr)
        assert target.read_bytes()==(fixtures/'mjpeg.avi').read_bytes()
        refused=subprocess.run(assemble,capture_output=True,text=True,timeout=30)
        assert refused.returncode!=0 and target.read_bytes()==(fixtures/'mjpeg.avi').read_bytes()
        if maximum==4096:
            # Deliberate missing part: fail before creating a plausible movie.
            bad=output/'missing.tsv'
            first_rows=[r for r in rows if not (unescape(r['source_file'])==source and r['group']==group and r['part']=='2')]
            with bad.open('w',encoding='utf-8',newline='') as file:
                writer=csv.DictWriter(file,fieldnames=list(rows[0]),delimiter='\t');writer.writeheader();writer.writerows(first_rows)
            bad_command=assemble.copy();bad_command[bad_command.index('-Manifest')+1]=str(bad)
            bad_command[-1]=str(output/'missing.avi')
            assert subprocess.run(bad_command,capture_output=True,timeout=30).returncode!=0
            assert not (output/'missing.avi').exists()
        results.append({'repair':repair,'workers':workers,'maximum':maximum,'streams':len(groups),
                        'parts':len(rows),'seconds':time.monotonic()-started})
    screen=work/'dialogs';screen.mkdir()
    ui=subprocess.run([str(exe),'--video-ui',str(screen)],capture_output=True,timeout=30)
    assert ui.returncode==0,('Native format/range dialogs',ui.returncode,ui.stderr)
    assert all((screen/name).stat().st_size>10000 for name in ('formats.bmp','video-range.bmp'))
    displayed=(screen/'about.bmp.license.txt').read_bytes().decode('utf-16-le').replace('\r\n','\n')
    assert displayed==(root/'LICENSE.txt').read_text(encoding='ascii'), 'Displayed GPL differs from original license'
    result={'status':'PASS','runs':results,'about_license_exact':True,'native_dialogs':'PASS','part_joining':'byte-exact, overwrite/missing-part refused'}
    report.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe',type=Path,required=True)
    parser.add_argument('--work-dir',type=Path,required=True)
    parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args();main(args.exe.resolve(),args.work_dir.resolve(),args.report.resolve())
