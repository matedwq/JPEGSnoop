// Portable x86-64 regression for the legacy decoder's new SIMD IDCT.
// Compile: g++ -std=c++14 -O2 -mavx2 -ffp-contract=off
//    source/JpegIdctAvx2.cpp tests/JpegLegacyIdctAvx2Smoke.cpp -o /tmp/idct_test
#include "../source/JpegIdctAvx2.h"
#include <cassert>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>

static void Original(const float* table, const signed short* block,
	float* decoded, unsigned limit)
{
	for (unsigned pixel = 0; pixel < 64; ++pixel) {
		float sum = 0;
		for (unsigned coefficient = 1; coefficient < limit; ++coefficient)
			sum += table[pixel * 64 + coefficient] * block[coefficient];
		decoded[pixel] = sum * 0.25f;
	}
}

int main()
{
	float original[64 * 64] = {};
	float transposed[64 * 64] = {};
	const float pi = static_cast<float>(3.141592654);
	const float sqrtHalf = static_cast<float>(0.707106781);
	for (unsigned y = 0; y < 8; ++y)
		for (unsigned x = 0; x < 8; ++x)
			for (unsigned v = 0; v < 8; ++v)
				for (unsigned u = 0; u < 8; ++u) {
					const float cu = u == 0 ? sqrtHalf : 1.0f;
					const float cv = v == 0 ? sqrtHalf : 1.0f;
					const float cosProduct = static_cast<float>(
						std::cos((2 * x + 1) * u * pi / 16) *
						std::cos((2 * y + 1) * v * pi / 16));
					const float value = cu * cv * cosProduct;
					const unsigned pixel = y * 8 + x;
					const unsigned coefficient = v * 8 + u;
					original[pixel * 64 + coefficient] = value;
					transposed[coefficient * 64 + pixel] = value;
				}
	assert(modernjpeg::VerifyLegacyIdctAvx2(original, transposed));
	std::uint32_t randomState = 0x4A504547u;
	signed short block[64] = {};
	float scalar[64] = {};
	float simd[64] = {};
	for (unsigned iteration = 0; iteration < 10000; ++iteration) {
		for (unsigned coefficient = 0; coefficient < 64; ++coefficient) {
			randomState ^= randomState << 13;
			randomState ^= randomState >> 17;
			randomState ^= randomState << 5;
			block[coefficient] = static_cast<signed short>(
				static_cast<int>(randomState & 0xFFFFu) - 32768);
		}
		Original(original, block, scalar, 64);
		modernjpeg::LegacyIdctFloatAvx2(transposed, block, simd, 64);
		assert(std::memcmp(scalar, simd, sizeof scalar) == 0);
	}
	volatile float checksum = 0;
	const auto startScalar = std::chrono::steady_clock::now();
	for (unsigned iteration = 0; iteration < 20000; ++iteration) {
		Original(original, block, scalar, 64);
		checksum += scalar[iteration % 64];
	}
	const auto startSimd = std::chrono::steady_clock::now();
	for (unsigned iteration = 0; iteration < 20000; ++iteration) {
		modernjpeg::LegacyIdctFloatAvx2(transposed, block, simd, 64);
		checksum += simd[iteration % 64];
	}
	const auto end = std::chrono::steady_clock::now();
	const double scalarMs =
		std::chrono::duration<double, std::milli>(startSimd - startScalar).count();
	const double avx2Ms =
		std::chrono::duration<double, std::milli>(end - startSimd).count();
	std::printf("Legacy IDCT AVX2: 10000 exact blocks OK; scalar %.1f ms, AVX2 %.1f ms, speedup %.2fx (checksum %.0f)\n",
		scalarMs, avx2Ms, scalarMs / avx2Ms, checksum);
}
