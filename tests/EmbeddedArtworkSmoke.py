from pathlib import Path
import base64
import hashlib
import re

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
    assert hashlib.sha1(f'blob {size}\0'.encode() + out).hexdigest() == expected[name]
    assert not (root / 'res' / name).exists()
    print(f'PASS: {name} {size} -> {len(src)} bytes; exact original')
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
