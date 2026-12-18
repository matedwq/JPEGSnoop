// JPEGsnoop Modern 1.8.6.4.1 - x64 AVX2 legacy IDCT hot path.
// GPL-2.0-or-later. Compile this translation unit with /arch:AVX2 only.
#include "JpegIdctAvx2.h"
#include <immintrin.h>
#include <cstdint>
#include <cstring>

namespace modernjpeg {

void LegacyIdctFloatAvx2(const float* lookupByCoefficient,
	const signed short* dctCoefficients, float* decodedPixels, unsigned limit)
{
	const unsigned count = limit < 64 ? limit : 64;
	const __m256 quarter = _mm256_set1_ps(0.25f);
	for (unsigned pixel = 0; pixel < 64; pixel += 8) {
		__m256 sum = _mm256_setzero_ps();
		for (unsigned coef = 1; coef < count; ++coef) {
			// The eight output pixels are independent lanes. Unlike vectorizing
			// the coefficient reduction, this preserves each pixel's EXACT
			// original coefficient accumulation order and float rounding.
			const __m256 weights = _mm256_loadu_ps(
				lookupByCoefficient + coef * 64 + pixel);
			const __m256 value = _mm256_set1_ps(
				static_cast<float>(dctCoefficients[coef]));
			sum = _mm256_add_ps(sum, _mm256_mul_ps(weights, value));
		}
		_mm256_storeu_ps(decodedPixels + pixel, _mm256_mul_ps(sum, quarter));
	}
}

bool VerifyLegacyIdctAvx2(const float* originalLookup,
	const float* lookupByCoefficient)
{
	signed short block[64] = {};
	float expected[64] = {};
	float actual[64] = {};
	std::uint32_t state = 0xC0FFEE01u;
	for (unsigned trial = 0; trial < 64; ++trial) {
		for (unsigned coefficient = 0; coefficient < 64; ++coefficient) {
			state ^= state << 13;
			state ^= state >> 17;
			state ^= state << 5;
			int value = static_cast<int>(state & 0xFFFFu) - 32768;
			if (trial == 0) value = 0;
			if (trial == 1) value = coefficient & 1 ? -32768 : 32767;
			if (trial == 2) value = coefficient == 63 ? 32767 : 0;
			if (trial == 3) value = coefficient == 1 ? -32768 : 0;
			block[coefficient] = static_cast<signed short>(value);
		}
		const unsigned limit = (trial % 4 == 0) ? 1u :
			(trial % 4 == 1) ? 16u : (trial % 4 == 2) ? 32u : 64u;
		for (unsigned pixel = 0; pixel < 64; ++pixel) {
			float sum = 0;
			for (unsigned coef = 1; coef < limit; ++coef)
				sum += originalLookup[pixel * 64 + coef] * block[coef];
			expected[pixel] = sum * 0.25f;
		}
		LegacyIdctFloatAvx2(lookupByCoefficient, block, actual, limit);
		if (std::memcmp(expected, actual, sizeof(expected)) != 0)
			return false;
	}
	return true;
}

} // namespace modernjpeg
