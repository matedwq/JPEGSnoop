"""Four component device colors from independently reconstructed DCT planes."""
from decimal import Decimal

from N12JpegOracle import clamp, reconstruct

# Fixed-point weights of the libjpeg YCbCr -> CMY conversion, obtained
# from the decimal coefficients. Evaluate in integer units of 1/65536.
UNIT = 1 << 16
RED, GREEN_B, GREEN_R, BLUE = [round(Decimal(n)*UNIT) for n in ('1.402', '.34414', '.71414', '1.772')]


def colors(planes, model):
    a, second, c, black = planes
    assert model in ('straight', 'adobe', 'ycck')
    assert len(a) == len(second) == len(c) == len(black)
    result = bytearray()
    for x, u, v, k in zip(a, second, c, black, strict=True):
        if model == 'adobe':
            r, g, b = x, u, v
        elif model == 'straight':
            r, g, b, k = 255-x, 255-u, 255-v, 255-k
        else:
            # Round CMY before inverting. Clip the unscaled ink values.
            y, cb, cr = x*UNIT + UNIT//2, u-128, v-128
            r = 255-clamp((y + RED*cr)//UNIT)
            g = 255-clamp((y - GREEN_B*cb - GREEN_R*cr)//UNIT)
            b = 255-clamp((y + BLUE*cb)//UNIT)
        # The denominator 255 is odd. No product lies exactly on a tie.
        result.extend((round(b*k/255), round(g*k/255), round(r*k/255), 255))
    return bytes(result)


def render(size, sampling, quantizers, coefficients, model):
    return colors(reconstruct(size, sampling, quantizers, coefficients), model)
