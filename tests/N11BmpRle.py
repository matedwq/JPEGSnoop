"""BMP RLE packets and independently specified palette-index rows, bottom first."""
EOL = b'\0\0'
EOB = b'\0\1'


def delta(dx, dy):
    return bytes((0, 2, dx, dy))


def run(depth, length, first, second=15):
    return bytes((length, first if depth == 8 else first * 16 + second))


def literal(depth, indices):
    assert 3 <= len(indices) <= 255
    packed = bytes(indices)
    if depth == 4:
        # Nonzero ignored low nibble and alignment byte may exceed biClrUsed.
        digits = ''.join(format(index, 'x') for index in indices)
        packed = bytes.fromhex(digits + ('f' if len(digits) % 2 else ''))
    return bytes((0, len(indices))) + packed + b'\xe7' * (len(packed) % 2)


def valid(depth):
    """Yield label, packet stream, expected rows, declared palette size and DIB size."""
    high = (1 << depth) - 1
    # Encoded runs alternate high/low nibbles in RLE4, including odd counts.
    pair = [1, 2] if depth == 4 else [1, 1]
    for length in (1, 2, 3, 7, 8, 15, 16, 31, 127, 254, 255):
        expected = (pair * 128)[:length]
        yield f'run{length}', run(depth, length, 1, 2) + EOB, [expected], 3, 40
    for length in (3, 4, 5, 6, 7, 8, 9, 10, 13, 14, 15, 16, 253, 254, 255):
        indices = [i % 3 for i in range(length)]
        yield f'literal{length}', literal(depth, indices) + EOL + EOB, [indices], 3, 40

    # Every legal encoded and absolute packet length in two independent rasters.
    rows = [(pair * 128)[:n] + [0] * (255 - n) for n in range(1, 256)]
    data = b''.join(run(depth, n, 1, 2) + EOL for n in range(1, 256))
    yield 'allruns', data + EOB, rows, 3, 40
    data, rows = bytearray(), []
    for length in range(3, 256):
        indices = [(high - i) % (high + 1) for i in range(length)]
        rows.append(indices + [high] * (255 - length))
        data += literal(depth, indices)
        if length < 255:
            data += run(depth, 255 - length, high, high)
        data += EOL
    yield 'allliterals', bytes(data) + EOB, rows, 0, 40

    # Change both axes from a nonzero x. Preserve the column on a vertical move.
    data = (run(depth, 1, 1) + delta(2, 2) + run(depth, 2, 2, 2) +
            delta(0, 1) + run(depth, 1, 3) + EOB)
    rows = [[1] + [0] * 6, [0] * 7, [0, 0, 0, 2, 2, 0, 0], [0] * 5 + [3, 0]]
    for header in (40, 52, 56, 108, 124):
        yield f'delta{header}', data, rows, 4, header
    yield 'corner', delta(255, 255) + run(depth, 1, 1) + EOB, (
        [[0] * 256] * 255 + [[0] * 255 + [1]]), 2, 40
    yield 'blanklines', EOL + run(depth, 1, 1) + EOL + EOL + EOB, [[0, 0], [1, 0], [0, 0]], 2, 40
    yield 'noop', delta(0, 0) + run(depth, 1, 0) + EOB, [[0]], 1, 40
    yield 'split', (run(depth, 1, 2) + literal(depth, [0, 1, 2]) + run(depth, 3, 1, 2) + EOB), (
        [[2, 0, 1, 2] + pair + [1]]), 3, 40

    # A compressed Batch input larger than the 2048-byte extraction minimum.
    data, rows = bytearray(), []
    for y in range(128):
        indices = [(y + i) % 4 for i in range(9)]
        rows.append(pair * 2 + [1] + [0] * 3 + indices + [3] * 48)
        data += run(depth, 5, 1, 2) + delta(3, 0) + literal(depth, indices) + run(depth, 48, 3, 3) + EOL
    yield 'mixed', bytes(data) + EOB, rows, 4, 40


def malformed(depth):
    # All samples use a 7 x 2 raster with three palette entries. Outer lengths
    # include only these bytes, so each failure tests the commands themselves.
    one = run(depth, 1, 1)
    full = run(depth, 7, 1, 2)
    odd = literal(depth, [1] * (5 if depth == 4 else 3))
    return {
        'half-command': b'\x01',
        'half-escape': one + b'\0',
        'missing-eob': full + EOL + full + EOL,
        'cut-eob': full + EOL + full + b'\0',
        'run-over': run(depth, 8, 1, 2) + EOB,
        'run-over-after': one + full + EOB,
        'literal-over': literal(depth, [0] * 8) + EOB,
        'literal-cut': b'\0\xff' + bytes(126),
        'literal-last': odd[:-2],
        'missing-pad': odd[:-1] + EOL + full + EOB,
        'run-index': run(depth, 1, 3) + EOL + full + EOB,
        'second-index': run(depth, 2, 1, 3) + EOB if depth == 4 else run(depth, 2, 255) + EOB,
        'literal-index': literal(depth, [0, 0, 1, 3]) + EOL + full + EOB,
        'delta-truncated': b'\0\2\1',
        'delta-x': one + delta(6, 0) + EOB,
        'delta-y': EOL + delta(0, 1) + EOB,
        'delta-after-full': full + delta(0, 1) + EOB,
        'row-after-last': full + EOL + full + EOL + one + EOB,
        'too-many-lines': full + EOL + EOL + EOL + EOB,
    }
