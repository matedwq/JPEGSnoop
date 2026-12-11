"""Compare frozen reference captures without masking any differences."""
import argparse, hashlib, json
from pathlib import Path
from PIL import Image, ImageChops

NAMES=('formats','video-range','about','batch','batch-repair')
def sha(data):return hashlib.sha256(data).hexdigest()
def difference(a,b):
    diff=ImageChops.difference(a,b)
    r,g,c=diff.split()
    mask=ImageChops.lighter(ImageChops.lighter(r,g),c).point(lambda x:255 if x else 0)
    return diff,mask

def compare(old,new,out,label):
    result={}
    for name in NAMES:
        a=old/'dialogs'/(name+'.bmp')
        b=new/'dialogs'/(name+'.bmp')
        with Image.open(a) as im: first=im.convert('RGB')
        with Image.open(b) as im: second=im.convert('RGB')
        ca=Path(str(a)+'.controls.tsv').read_bytes()
        cb=Path(str(b)+'.controls.tsv').read_bytes()
        ra=Path(str(a)+'.render.tsv').read_bytes().decode('utf-16le').strip()
        rb=Path(str(b)+'.render.tsv').read_bytes().decode('utf-16le').strip()
        lines=cb.decode('utf-16le').splitlines()
        entry={'old_size':first.size,'new_size':second.size,
               'old_pixel_sha256':sha(first.tobytes()),'new_pixel_sha256':sha(second.tobytes()),
               'controls_exact':ca==cb,'render_metadata_exact':ra==rb,
               'old_render':ra,'new_render':rb,'window':lines[0]}
        if first.size==second.size:
            diff,mask=difference(first,second)
            changed=mask.histogram()[255];bbox=mask.getbbox()
            entry.update(changed_pixels=changed,changed_fraction=changed/(first.width*first.height),
                         difference_bbox=bbox,pixels_exact=changed==0)
            if changed:
                # Child rectangles are client-relative; diff is full-window-relative.
                entry['child_client_rectangles']=[
                    {'id':row.split('\t')[0],'class':row.split('\t')[1],
                     'rect':list(map(int,row.split('\t')[2:6]))}
                    for row in lines[1:] if len(row.split('\t'))>=6]
                first.save(out/f'{label}-{name}-old.png')
                second.save(out/f'{label}-{name}-new.png')
                mask.save(out/f'{label}-{name}-diff-mask.png')
                diff.save(out/f'{label}-{name}-diff-rgb.png')
                if bbox:
                    first.crop(bbox).save(out/f'{label}-{name}-old-region.png')
                    second.crop(bbox).save(out/f'{label}-{name}-new-region.png')
        else:
            entry.update(pixels_exact=False,reason='dimensions_changed')
        entry['status']='EXACT' if entry['pixels_exact'] and entry['controls_exact'] and entry['render_metadata_exact'] else 'DIFFERENT'
        result[name]=entry
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('x64-old','x64-new','arm-old','arm-new','hosted','out'):
        p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    first=Image.new('RGB',(4,3));second=first.copy();second.putpixel((1,2),(0,0,1))
    _,mask=difference(first,second)
    assert mask.histogram()[255]==1 and mask.getbbox()==(1,2,2,3)
    # Windows PowerShell 5.1 Tee-Object emits UTF-16 LE with BOM;
    # PowerShell 7 typically emits UTF-8. json.loads(bytes) detects both.
    sample={'os':'Windows 10 IoT Корпоративная LTSC','session_id':0,'user_interactive':False}
    for encoding in ('utf-8','utf-8-sig','utf-16','utf-16-le','utf-16-be','utf-32'):
        assert json.loads(json.dumps(sample,ensure_ascii=False).encode(encoding))==sample,encoding
    print('JSON encoding fixtures PASS: UTF-8, UTF-8 BOM, UTF-16 LE/BE, UTF-32',flush=True)
    a.out.mkdir(parents=True,exist_ok=True)
    comparisons={'self_hosted_x64':compare(a.x64_old,a.x64_new,a.out,'x64'),
                 'hosted_arm64':compare(a.arm_old,a.arm_new,a.out,'arm64')}
    env={}
    for label,folder in [('self_hosted_x64',a.x64_new),('hosted_arm64',a.arm_new),('hosted_x64',a.hosted)]:
        env[label]=json.loads((folder/'capture-environment.json').read_bytes())
    report={'status':'DIAGNOSTIC_ONLY','source_runs':[48705344052,48710464702],
            'comparisons':comparisons,'environment':env,
            'qualification':{'Windows10_interactive':'BLOCKED_SESSION_0',
                             'WindowsServer2022_hosted':'capture PASS, not Windows10 parity',
                             'Windows11_ARM64_hosted':'capture PASS, repeatability pending review'},
            'note':'No pixel masking or normalization. Nonidentical captures are not accepted as exact. Different OS builds are not compared for parity.'}
    (a.out/'capture-repeatability.json').write_text(json.dumps(report,indent=2,ensure_ascii=True))
    print(json.dumps(report,indent=2,ensure_ascii=True))
    assert all(v['pixels_exact'] for v in comparisons['self_hosted_x64'].values())
    assert all(comparisons['hosted_arm64'][n]['pixels_exact'] for n in NAMES if n!='batch-repair')
    assert env['self_hosted_x64']['session_id']==0 and env['self_hosted_x64']['user_interactive'] is False
    assert env['hosted_x64']['user_interactive'] and env['hosted_arm64']['user_interactive']

if __name__=='__main__':main()
