"""Regenerate the independent Pillow/libtiff fax and libjpeg tile payloads."""
import base64
import io
import json
from pathlib import Path
from PIL import Image, features


def encode():
    assert features.version('libtiff') == '4.7.0'
    parts = {}
    for name, code in (('tiff_ccitt', 2), ('group3', 3), ('group4', 4)):
        im = Image.new('1', (31, 27))
        im.putdata([255*((x//3+y*y//5+x*y%7) % 2) for y in range(27) for x in range(31)])
        out = io.BytesIO()
        im.save(out, 'TIFF', compression=name)
        check = Image.open(out)
        fields = check.tag_v2
        assert (fields[259], fields[262]) == (code, 1)
        start, = fields[273]
        size, = fields[279]
        assert check.tobytes() == im.tobytes()
        parts[str(code)] = out.getvalue()[start:start+size]
    for color in [0, 48, 128, 224, 255]:
        out = io.BytesIO()
        Image.new('L', (16,16), color).save(out,'JPEG',quality=100)
        assert Image.open(out).tobytes() == bytes([color])*256
        parts['jpeg-'+str(color)] = out.getvalue()
    return {k:base64.b64encode(v).decode('ascii') for k,v in parts.items()}


if __name__ == '__main__':
    Path(__file__).with_name('N21TiffExternal.json').write_bytes((json.dumps(encode(),indent=2)+'\n').encode())
