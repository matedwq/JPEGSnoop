// JPEGsnoop Modern 1.8.6.4.1 - accelerated legacy 8x8 inverse DCT.
// GPL-2.0-or-later. Portable interface; AVX2 implementation is isolated.
#pragma once

namespace modernjpeg {

// The original legacy decoder skips coefficient zero (DC) and accumulates
// coefficients 1..limit-1 in ascending order. The transposed lookup has
// layout [coefficient][output pixel], 64 floats per row.
void LegacyIdctFloatAvx2(const float* lookupByCoefficient,
	const signed short* dctCoefficients, float* decodedPixels, unsigned limit);

// Verify bit-for-bit equality against the original scalar loop for a mix of
// sparse, extreme and damaged-looking coefficient blocks. Call once per
// legacy decoder instance, ONLY after a successful runtime AVX2 check.
bool VerifyLegacyIdctAvx2(const float* originalLookup,
	const float* lookupByCoefficient);

} // namespace modernjpeg
