"""Independent OS/2 packet streams and expected colors, bottom row first."""
from N11BmpRle import EOB, EOL, delta

BLACK = bytes(3)
A, B, C = bytes.fromhex('0051ac'), bytes.fromhex('01fc83'), bytes.fromhex('020bf1')


def run(n, color):
    return bytes([n]) + color


def literal(colors):
    assert 3 <= len(colors) <= 255
    return bytes([0, len(colors)]) + b''.join(colors) + b'\xbd' * (len(colors) % 2)


def rle24():
    # Blue values 0, 1, 2 are ordinary data in an encoded run.
    yield 'blue', run(2, A) + run(1, B) + run(3, C) + EOB, [[A, A, B, C, C, C]]
    yield 'delta', (run(1, A) + delta(1, 2) + literal([B, C, A]) + EOL +
                    run(3, B) + EOB), [[A] + [BLACK] * 4, [BLACK] * 5,
                                       [BLACK, BLACK, B, C, A], [B] * 3 + [BLACK] * 2]
    yield 'blank', EOL + run(1, C) + EOL + EOL + EOB, [[BLACK], [C], [BLACK]]
    for length in (3, 4, 5, 6, 254, 255):
        colors = ([A, C, B] * 85)[:length]
        yield f'literal{length}', literal(colors) + EOB, [colors]
    rows = [[B] * n + [BLACK] * (255 - n) for n in range(1, 256)]
    yield 'runs', b''.join(run(n, B) + EOL for n in range(1, 256)) + EOB, rows
    data, rows = bytearray(), []
    for n in range(3, 256):
        row = [bytes([i, n, (i * 17 + n) % 256]) for i in range(n)]
        data += literal(row) + EOL
        rows.append(row + [BLACK] * (255 - n))
    yield 'literals', bytes(data) + EOB, rows


def bad_rle24():
    # These commands all have exact outer lengths and use a 5 x 2 image.
    full = run(5, A) + EOL
    odd = literal([A, B, C])
    return {
        'blue-only': bytes([5, 0]), 'cut-red': run(1, B)[:3], 'cut-literal': odd[:-2],
        'cut-pad': odd[:-1], 'missing-pad': odd[:-1] + EOL + full + EOB,
        'overrun': run(6, A) + EOB, 'overrun-literal': literal([B] * 6) + EOB,
        'overrun-after': run(3, B) + odd + EOB, 'row3': full * 3 + EOB,
        'dx': run(2, B) + delta(3, 0) + EOB, 'dy': delta(0, 2) + EOB,
        'cut-delta': delta(1, 1)[:-1], 'no-end': full * 2, 'cut-end': full * 2 + b'\0',
    }


# T.4 one-dimensional codes with explicit EOL and return-to-control markers.
LINE = '000000000001'
RTC = LINE * 6
WHITE0 = '00110101'
BLACK0 = '0000110111'


def bits(s):
    return int(s + '0' * (-len(s) % 8), 2).to_bytes((len(s) + 7) // 8, 'big')


def huffman():
    yield 'nine', bits(LINE + '10100' + LINE + WHITE0 + '000100' +
                       LINE + '0111' + '11' + '1100' + RTC), ['0' * 9, '1' * 9, '001100000']
    yield 'makeup', bits(LINE + '11011' + WHITE0 + LINE + WHITE0 + '0000001111' + BLACK0 +
                         RTC), ['0' * 64, '1' * 64]
    for name, height in (('pairs', 2), ('many', 400)):
        yield name, bits((LINE + '000111010' * 4) * height + RTC), ['01010101'] * height


def bad_huffman():
    # Single eight-pixel row. A TIFF strip may stop at a byte boundary
    # after its last row, but a standalone OS/2 stream needs its RTC.
    row = LINE + '10011'
    return {
        'no-eol': bits('10011' + RTC), 'bad-run': bits(LINE + '10100' + RTC),
        'short-row': bits(LINE + '1111' + RTC), 'no-rtc': bits(row),
        'short-rtc': bits(row + LINE * 5), 'extra-eol': bits(row + LINE * 7),
        'no-data': bits(RTC), 'bad-pad': bits(row + RTC + '1'),
        'extra-byte': bits(row + RTC) + b'\0', 'bad-code': bits(LINE * 2 + '10011' + RTC),
    }
