"""Reference JPEG pixels from natural-order frequency planes, without parsing JPEG.

T.81 Annex A, direct 2-D inverse transform. Build a 64 by 64 matrix using
half-angle radicals, independent of the codec's separable floating-point IDCT.
All raster operations after building the matrix use integer arithmetic.
"""
from decimal import Decimal, localcontext
from functools import cache
from itertools import product

SCALE = 10**30


def weights():
    with localcontext() as context:
        context.prec = 65
        two = Decimal(2)
        # cos(k*pi/16) by symmetry, starting with cos(pi/4).
        root = two.sqrt() / 2
        c2 = ((1 + root) / 2).sqrt()
        c6 = ((1 - root) / 2).sqrt()
        quadrant = [1, ((1 + c2) / 2).sqrt(), c2, ((1 + c6) / 2).sqrt(), root,
                    ((1 - c6) / 2).sqrt(), c6, ((1 - c2) / 2).sqrt(), 0]
        axis = quadrant + [-x for x in quadrant[-2:0:-1]]
        axis += [-x for x in axis]

        def basis(x, u):
            return axis[((2*x + 1)*u) % 32] if u else root

        return tuple(tuple(round(SCALE*basis(x, u)*basis(y, v)/4)
                           for v, u in product(range(8), repeat=2)) for y, x in product(range(8), repeat=2))


MATRIX = weights()


def clamp(n):
    return max(0, min(255, n))


@cache
def inverse(coefficients):
    active = [(i, c) for i, c in enumerate(coefficients) if c]
    return bytes(clamp(128 + (sum(row[i]*v for i, v in active) + SCALE//2)//SCALE)
                 for row in MATRIX)


def plane(size, sampling, blocks, maximum):
    """Reconstruct unpadded sample centers, then integrate separable triangle weights."""
    width, height = size

    def contributions(n, step, span):
        last = (n*step - 1)//span
        for x in range(n):
            center = (2*x + 1)*step
            pos = (center - span)//(2*span)
            yield [(min(max(i, 0), last), 2*span - abs(center - (2*i + 1)*span))
                   for i in (pos, pos + 1)]

    def get(x, y):
        return blocks[x//8, y//8][8*(y % 8) + x % 8]

    xs, ys = (list(contributions(n, step, span)) for n, step, span in zip(size, sampling, maximum))
    denominator = 4*maximum[0]*maximum[1]
    return bytes((sum(get(x, y)*wx*wy for x, wx in xx for y, wy in yy) + denominator//2)//denominator
                 for yy in ys for xx in xs)


def reconstruct(size, sampling, quantizers, coefficients):
    maximum = tuple(map(max, zip(*sampling)))
    planes = []
    for factors, table, grid in zip(sampling, quantizers, coefficients, strict=True):
        blocks = {key: inverse(tuple(c*q for c, q in zip(values, table, strict=True)))
                  for key, values in grid.items()}
        planes.append(plane(size, factors, blocks, maximum))
    return planes


def render(size, sampling, quantizers, coefficients, rgb):
    planes = reconstruct(size, sampling, quantizers, coefficients)
    result = bytearray()
    for pixel in zip(*planes, strict=True):
        if len(pixel) == 1:
            b = g = r = pixel[0]
        elif rgb:
            r, g, b = pixel
        else:
            y, u, v = pixel[0], pixel[1] - 128, pixel[2] - 128
            b = clamp(y + (1772*u + 500)//1000)
            g = clamp(y - (344136*u + 714136*v + 499999)//1000000)
            r = clamp(y + (1402*v + 500)//1000)
        result.extend((b, g, r, 255))
    assert len(result) == size[0]*size[1]*4
    return bytes(result)
