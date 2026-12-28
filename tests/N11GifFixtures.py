"""Deterministic GIF fixtures. Reference pixels come from the source grids,
never from the codec under test. No third-party assets are required.
"""
from dataclasses import dataclass, replace
from io import BytesIO
from itertools import product
import struct

from PIL import Image

FULL = ('FULL_DECODE', 'NONE')
BAD = ('DECODE_FAILED', 'MALFORMED_STRUCTURE')
LATER = ('CODEC_UNAVAILABLE', 'UNSUPPORTED_VARIANT')
LIMIT = ('CODEC_UNAVAILABLE', 'LIMIT_EXCEEDED')
REJECT = ('CODEC_UNAVAILABLE', 'UPSTREAM_REJECTION_UNCLASSIFIED')
PARTIAL = ('STRUCTURE_ONLY', 'PARTIAL_IMAGE_COVERAGE')
NONE = 0xffffffff


def palette(bits, offset=0):
    return tuple(bytes(((i * 11 + offset) % 256, (i * 47 + 3) % 256,
                        (i * 79 + 7) % 256)) for i in range(1 << bits))


GLOBAL = palette(2)
LOCAL = palette(2, 83)


@dataclass(frozen=True)
class Frame:
    width: int = 1
    height: int = 1
    indices: bytes = b'\1'
    x: int = 0
    y: int = 0
    local: tuple = ()
    interlace: bool = False
    disposal: int = 0
    delay: int = 0
    transparent: int = NONE
    user: bool = False
    control: bool = True
    minimum: int = 2
    split: int = 255
    compressed: bytes | None = None
    metadata: bytes = b''


@dataclass(frozen=True)
class Display:
    header: bytes
    width: int
    height: int
    pixels: bytes
    canvas: bytes


@dataclass(frozen=True)
class Case:
    data: bytes
    outcome: tuple
    size: tuple = ()
    frames: tuple = ()
    declared: int = 0  # Nonzero only when entropy decoding must be attempted.
    trailing: int = 0
    batch: bool = False


def blocks(data, split=255):
    chunks = (data[i:i+split] for i in range(0, len(data), split))
    return b''.join(bytes([len(chunk)]) + chunk for chunk in chunks) + b'\0'


def literals(indices, minimum, *, reset=0):
    # Emit literals only. At a width transition the next code uses one more
    # bit. A full dictionary stays saturated until an explicit clear.
    clear = 1 << minimum
    encoded = []
    width = minimum + 1
    for i, index in enumerate(indices):
        count = i % reset if reset else i
        if not count:
            encoded.append((clear, width))
            width = minimum + 1
        encoded.append((index, width))
        if count and clear + 2 + count == 1 << width and width < 12:
            width += 1
    encoded.append((clear + 1, width))
    return pack_codes(encoded)


def pack_codes(codes):
    bits = ''.join(format(n, f'0{width}b')[::-1] for n, width in codes)
    return int(bits[::-1], 2).to_bytes((len(bits) + 7) // 8, 'little')


def small(*codes):
    return pack_codes((n, 3) for n in codes)


def flags(colors):
    return 0 if not colors else 128 | (len(colors).bit_length() - 2)


def screen(size=(1, 1), colors=GLOBAL, bg=0, version=b'89a'):
    return b'GIF' + version + struct.pack('<HHBBB', *size, flags(colors) | 112, bg, 0) + b''.join(colors)


def loop(count, label=b'NETSCAPE2.0'):
    return b'!\xff\x0b' + label + b'\x03\x01' + struct.pack('<H', count) + b'\0'


def encode(f):
    ext = b''
    if f.control:
        gce = f.disposal * 4 + 2 * f.user + (f.transparent != NONE)
        ext = b'!\xf9\x04' + struct.pack('<BHBx', gce, f.delay, f.transparent & 255)
    desc = struct.pack('<BHHHHB', 44, f.x, f.y, f.width, f.height, flags(f.local) | f.interlace * 64)
    codes = f.compressed
    if codes is None:
        indices = f.indices
        if f.interlace:
            def pass_number(y):
                return 3 if y % 2 else 2 if y % 4 else 1 if y % 8 else 0
            order = sorted(range(f.height), key=pass_number)
            indices = b''.join(indices[y*f.width:(y+1)*f.width] for y in order)
        codes = literals(indices, f.minimum)
    return ext + f.metadata + desc + b''.join(f.local) + bytes([f.minimum]) + blocks(codes, f.split)


def reference(size, frames, colors, bg, repeats):
    # Compose top-down in Python. For disposal 3 retain the entire old screen.
    # Apply disposal immediately after recording the visible frame.
    width, height = size
    background = colors[bg][::-1] + b'\xff' if colors else bytes(4)
    initial = background if frames[0].transparent == NONE else bytes(4)
    canvas = [initial] * (width * height)
    for f in frames:
        assert len(f.indices) == f.width * f.height
        assert f.x + f.width <= width and f.y + f.height <= height
        before = canvas.copy()
        pixels = []
        table = f.local or colors
        for i, index in enumerate(f.indices):
            pixel = table[index][::-1] + bytes([0 if index == f.transparent else 255])
            pixels.append(pixel)
            if index != f.transparent:
                canvas[(f.y + i // f.width) * width + f.x + i % f.width] = pixel
        fields = (*size, f.x, f.y, f.width, f.height, f.delay, f.disposal,
                  f.user, f.transparent, repeats, bool(colors))
        yield Display(struct.pack('<12I', *fields) + background, f.width, f.height,
                      b''.join(pixels), b''.join(canvas))
        if f.disposal == 2:
            for y in range(f.y, f.y + f.height):
                start = y * width + f.x
                canvas[start:start + f.width] = [initial] * f.width
        elif f.disposal == 3:
            canvas = before


def animation(size, frames, *, colors=GLOBAL, bg=0, repeats=NONE, label=b'NETSCAPE2.0',
              version=b'89a', batch=False):
    data = screen(size, colors, bg, version)
    if repeats != NONE:
        data += loop(repeats, label)
    data += b''.join(map(encode, frames)) + b';'
    return Case(data, FULL, size, tuple(reference(size, frames, colors, bg, repeats)), len(frames), batch=batch)


def pillow_check(case):
    with Image.open(BytesIO(case.data)) as image:
        assert image.size == case.size and image.n_frames == len(case.frames)
        for i, display in enumerate(case.frames):
            image.seek(i)
            assert image.convert('RGBA').tobytes('raw', 'BGRA') == display.canvas


def pillow_animation():
    # A separate encoder exercises dictionary references and real sub-blocks.
    # Both corners change, so each delta has full screen bounds.
    w, h = 81, 39
    colors = palette(8)
    frames, images = [], []
    for t in range(5):
        grid = bytes((x * y + x // 2 + t * 19) % 256 for y in range(h) for x in range(w))
        im = Image.frombytes('P', (w, h), grid)
        im.putpalette(b''.join(colors))
        images.append(im)
        frames.append(Frame(w, h, grid, delay=3+t, disposal=1))
    output = BytesIO()
    images[0].save(output, 'GIF', save_all=True, append_images=images[1:], optimize=False,
                   duration=[f.delay * 10 for f in frames], disposal=1, loop=2)
    case = Case(output.getvalue(), FULL, (w, h), tuple(reference((w, h), frames, colors, 0, 2)),
                len(frames), batch=True)
    pillow_check(case)
    return case


def animations():
    cases = {'pillow': pillow_animation()}
    for transparent, a, b, c in product((False, True), range(4), range(4), range(4)):
        frames = (Frame(3, 2, b'\0\1\2\3\0\1', 1, 1, disposal=a, delay=1,
                        transparent=0 if transparent else NONE),
                  Frame(3, 3, b'\2\3\1\1\0\2\2\0\3', 2, 0, LOCAL, True, b, 2, 2, True, split=1),
                  Frame(2, 2, b'\0\3\2\1', 0, 2, disposal=c, delay=65535, transparent=3),
                  Frame(x=4, y=3, control=False))
        key = f'overlap-{int(transparent)}{a}{b}{c}'
        cases[key] = animation((5, 4), frames, bg=3, repeats=(NONE, 0, 1, 2)[a],
                              label=b'ANIMEXTS1.0' if transparent else b'NETSCAPE2.0',
                              batch=a == b == c)
    for bits in range(1, 9):
        for h in (1, 2, 3, 4, 5, 7, 8, 9, 16, 17):
            w = 19
            grid = bytes((i * 31 + i // w) % (1 << bits) for i in range(w * h))
            f = Frame(w, h, grid, interlace=True, minimum=max(2, bits), control=False, split=h)
            case = animation((w, h), [f], colors=palette(bits), version=b'87a', batch=h == 17)
            pillow_check(case)
            cases[f'interlace-{bits}-{h:02}'] = case
    for minimum in range(2, 9):
        grid = bytes((i * 127 + i // 5) % (1 << minimum) for i in range(97 * 53))
        for reset in (0, 21, 4100):
            f = Frame(97, 53, grid, minimum=minimum, compressed=literals(grid, minimum, reset=reset),
                      split=7 if reset else 255)
            case = animation((97, 53), [f], colors=palette(minimum))
            pillow_check(case)
            cases[f'dictionary-{minimum}-{reset}'] = case
    cases['local-only'] = animation((3, 2), [Frame(local=LOCAL), Frame(x=2, y=1, local=GLOBAL)],
                                    colors=(), bg=255, repeats=65535, batch=True)
    cases['local-override'] = animation((2, 1), [Frame(local=LOCAL, transparent=3), Frame(x=1)],
                                        colors=palette(1), batch=True)
    cases['duplicate-colors'] = animation((2, 1), [Frame(2, 1, b'\0\1', transparent=0)],
                                          colors=(GLOBAL[0], GLOBAL[0]), repeats=0)
    meta = b'!\xfe' + blocks(b'Comment', 2) + b'!\xff\x0bTESTDATA001' + blocks(b'\0\1\2')
    cases['gce-metadata'] = animation((2, 1), [Frame(metadata=meta, delay=7, transparent=1, disposal=3),
                                             Frame(control=False)], batch=True)
    cases['kwkwk'] = animation((3, 1), [Frame(3, 1, bytes(3), compressed=small(4, 0, 6, 5))])
    cases['double-clear'] = animation((1, 1), [Frame(compressed=small(4, 4, 1, 5))])
    cases['high-padding'] = animation((1, 1), [Frame(compressed=b'\x4c\xff')])
    cases['frames-64'] = animation((1, 1), [Frame(indices=bytes([i % 4])) for i in range(64)],
                                   repeats=0, batch=True)
    return cases


def failures():
    f = Frame()
    head = screen()
    block = encode(f)
    gce, desc = block[:8], block[8:]
    plain = b'!\x01\x0c' + struct.pack('<HHHHBBBB', 0, 0, 1, 1, 1, 1, 0, 1) + blocks(b'A')
    cases = {}

    def bad(key, data, outcome=BAD, batch=False):
        cases[key] = Case(data, outcome, batch=batch)

    def control(key, data, outcome=BAD, batch=False):
        bad(key, head + data + desc + b';', outcome, batch)

    bad('short-header', b'GIF89a')
    bad('version', screen(version=b'90a') + block + b';', LATER)
    bad('zero-screen', screen((0, 1)) + block + b';')
    bad('global-index', screen(bg=4) + block + b';', batch=True)
    bad('short-global', head[:-1])
    bad('short-local', screen(colors=()) + encode(Frame(local=LOCAL))[:-6])
    bad('no-palette', screen(colors=()) + block + b';', LATER, batch=True)
    bad('no-frames', head + b';')
    bad('no-trailer', head + block)
    bad('bad-tag', head + b'\x01' + block + b';')
    bad('outside-x', head + encode(Frame(x=1)) + b';', batch=True)
    bad('outside-y', head + encode(Frame(y=65535)) + b';')
    bad('zero-frame', head + encode(Frame(height=0)) + b';')
    bad('local-index', head + encode(Frame(local=palette(1), transparent=2)) + b';')
    bad('missing-pixels', head + encode(Frame(compressed=b'')) + b';')
    bad('short-data', head + block[:-2])
    bad('missing-terminator', head + block[:-1] + b';')
    bad('pending', head + block + gce + b';', batch=True)
    control('unknown-rendering', gce + b'!\x80\x01X\0', LATER, batch=True)
    control('plain-text', gce + plain, LATER, batch=True)
    control('duplicate-gce', gce * 2, batch=True)
    control('reserved-gce', gce[:3] + b'\x20' + gce[4:], batch=True)
    control('wrong-length', gce[:2] + b'\x03' + gce[3:])
    control('gce-terminator', gce[:-1] + b'\1X\0')
    control('bad-app-id', b'!\xff\x0a' + b'X' * 10 + b'\0')
    control('duplicate-loop', loop(0) + loop(1, b'ANIMEXTS1.0'), batch=True)
    control('loop-type', loop(1)[:15] + b'\2\0\0\0')
    control('loop-length', loop(1)[:14] + b'\2\1\0\0')
    control('loop-junk', loop(1)[:-1] + b'\1\0\0')
    for disposal in range(4, 8):
        bad(f'reserved-dispose-{disposal}', head + encode(Frame(disposal=disposal)) + b';',
            LATER, batch=disposal == 4)
    for n in (8, 16):
        bad(f'reserved-image-{n}', head + desc[:9] + bytes([n]) + desc[10:] + b';')
    for n in (0, 1, 9, 255):
        bad(f'code-size-{n}', head + desc[:10] + bytes([n]) + desc[11:] + b';', LATER)
    # Exhaust preflight limits with tiny payloads, before allocating a raster.
    bad('limit-screen', screen((2048, 1025)) + block + b';', LIMIT)
    bad('limit-retained', screen((1024, 1024)) + encode(Frame(1024, 1024)) * 2 + block + b';', LIMIT)
    bad('limit-work', screen((2048, 1024)) + block * 3 + b';', LIMIT)
    bad('limit-frames', head + block * 65 + b';', LIMIT, batch=True)

    sequence = [Frame(x=i, delay=i + 1, indices=bytes([i])) for i in range(3)]
    valid = animation((3, 1), sequence)
    for slot in range(3):
        for name, codes, outcome in [
                ('clear', small(1, 5), REJECT), ('code', small(4, 7, 5), REJECT),
                ('no-eoi', small(4, 1), REJECT), ('early-eoi', small(4, 5), REJECT),
                ('overflow', small(4, 1, 1, 5), REJECT), ('extra-byte', small(4, 1, 5) + b'\0', BAD),
                ('extra-block', small(4, 1, 5) + b'\x87', BAD)]:
            frames = sequence.copy()
            frames[slot] = replace(frames[slot], compressed=codes, split=2 if name == 'extra-block' else 255)
            data = screen(valid.size) + b''.join(map(encode, frames)) + b';'
            cases[f'fault-{slot}-{name}'] = replace(valid, data=data, frames=valid.frames[:slot], outcome=outcome,
                                                    batch=name in ('code', 'extra-block'))
    cases['bad-color'] = Case(screen(colors=palette(1)) + encode(Frame(indices=b'\3')) + b';',
                              REJECT, (1, 1), declared=1)
    for name, tail in [('trailing', b'JUNK'), ('concatenated', valid.data)]:
        cases[name] = replace(valid, data=valid.data + tail, outcome=PARTIAL, trailing=len(tail))
    return cases


def cases():
    result = animations() | failures()
    for key, case in result.items():
        if case.batch:
            assert case.data.endswith(b';') and case.data.count(b'GIF8') == 1
            if len(case.data) < 2048:
                # Preserve the image stream. The Batch carver requires 2 KiB.
                pos = 13 + (3 * (2 << (case.data[10] & 7)) if case.data[10] & 128 else 0)
                data = case.data[:pos] + b'!\xfe' + blocks(b'C' * 2048) + case.data[pos:]
                result[key] = replace(case, data=data)
    return result
