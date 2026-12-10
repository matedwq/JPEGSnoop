from pathlib import Path
import base64
import hashlib
import re
import io
import struct
import sys
import os
import subprocess
from PIL import Image

root = Path(__file__).resolve().parents[1]
expected = {
    "JPEGsnoopDoc.ico": "2a1f1ae6ef15e51df8c39bc028bbfb2171822ba5",
    "Toolbar.bmp": "d501723c1ceb781cccf04bc42408a2bee6b0eab4",
    "jpegsnoop-prog-icon1-novista.ico": "61893cf0631bfcfc2c3562d17e7850ed7064346e"
}
header = (root / 'source/EmbeddedImages.h').read_text()
entries = re.findall(r'\{"([A-Za-z0-9.-]+)", (\d+), "([A-Za-z0-9+/=]+)"\}', header)
assert len(entries) == len(expected)
for name, size, packed in entries:
    size = int(size)
    src = base64.b64decode(packed)
    out = bytearray()
    p = 0
    while len(out) < size:
        flags = src[p]
        p += 1
        for bit in range(8):
            if len(out) == size:
                break
            if flags & (1 << bit):
                lo, hi = src[p:p+2]
                p += 2
                distance, length = lo | ((hi >> 4) << 8), (hi & 15) + 3
                assert 0 < distance <= len(out) and len(out) + length <= size
                for _ in range(length):
                    out.append(out[-distance])
            else:
                out.append(src[p])
                p += 1
    assert p == len(src) and len(out) == size and len(src) < size
    if name != 'jpegsnoop-prog-icon1-novista.ico':
        assert hashlib.sha1(f'blob {size}\0'.encode() + out).hexdigest() == expected[name]
    else:
        # The complete regression launcher invokes this script without args.
        # Always require the exact original artwork, never skip pixel checks.
        reference_path = sys.argv[1] if len(sys.argv) > 1 else os.environ.get('JPEGSNOOP_ARTWORK_REFERENCE')
        if reference_path:
            reference_header = Path(reference_path).read_text()
        else:
            reference_header = subprocess.check_output(
                ['git','-C',str(root),'show','f5a9e2e2865e85ceb165f030fea8d543be4ed613:source/EmbeddedImages.h'],
                text=True, encoding='utf-8')
        item = next(m for m in re.finditer(r'\{"([^"]+)", (\d+), "([^"]+)"\}', reference_header) if m[1] == name)
        original_size = int(item[2])
        data = base64.b64decode(item[3])
        original = bytearray()
        at = 0
        while len(original) < original_size:
            flags = data[at]; at += 1
            for bit in range(8):
                if len(original) == original_size: break
                if flags & (1 << bit):
                    lo, hi = data[at:at+2]; at += 2
                    distance = lo | ((hi >> 4) << 8)
                    for _ in range((hi & 15)+3): original.append(original[-distance])
                else:
                    original.append(data[at]); at += 1
        assert hashlib.sha1(f'blob {len(original)}\0'.encode()+original).hexdigest()==expected[name]
        count=struct.unpack_from('<H',original,4)[0]
        assert count==struct.unpack_from('<H',out,4)[0]==9
        for i in range(count):
            off=6+i*16
            old_len,old_pos=struct.unpack_from('<II',original,off+8)
            new_len,new_pos=struct.unpack_from('<II',out,off+8)
            old=original[old_pos:old_pos+old_len]
            new=out[new_pos:new_pos+new_len]
            w,h=original[off],original[off+1]
            assert out[off:off+2]==original[off:off+2]
            if i<6:
                assert new==old and out[off:off+8]==original[off:off+8]
                continue
            assert new.startswith(b'\x89PNG\r\n\x1a\n')
            rgba=Image.open(io.BytesIO(new)).convert('RGBA')
            assert rgba.size==(w,h)
            pixels=rgba.tobytes()
            stride=((w+31)//32)*4
            for y in range(h):
                for x in range(w):
                    p=40+((h-1-y)*w+x)*4
                    b,g,r,a=old[p:p+4]
                    assert pixels[(y*w+x)*4:(y*w+x+1)*4]==bytes((r,g,b,a))
                    mask=old[40+w*h*4+(h-1-y)*stride+x//8]
                    assert bool(mask & (128>>(x%8)))==(a==0)
            print(f'PASS: icon {w}x{h} exact RGBA and alpha mask {old_len} -> {new_len}')
        assert len(out)<len(original)
    assert not (root / 'res' / name).exists()
    print(f'PASS: {name} {size} -> {len(src)} bytes; verified lossless')
license = (root / 'LICENSE.txt').read_text(encoding='ascii').encode('ascii')
literal = (root / 'source/AboutLicense.h').read_text()
size = int(re.search(r'kAboutLicenseBytes = (\d+)', literal)[1])
packed = bytes(int(v, 16) for v in re.findall(r'0x([0-9a-f]{2})', literal))
p = 0
out = bytearray()
def length(n):
    global p
    if n == 15:
        while True:
            part = packed[p]
            p += 1
            n += part
            if part != 255:
                break
    return n
while p < len(packed):
    token = packed[p]
    p += 1
    n = length(token >> 4)
    assert p + n <= len(packed)
    out.extend(packed[p:p+n])
    p += n
    if p == len(packed):
        break
    offset = int.from_bytes(packed[p:p+2], 'little')
    p += 2
    n = length(token & 15) + 4
    assert 0 < offset <= len(out) and len(out) + n <= size
    for _ in range(n):
        out.append(out[-offset])
assert len(out) == size and out == license
assert len(packed) < len(license)
print(f'PASS: complete GPL license {size} -> {len(packed)} bytes; byte exact')
