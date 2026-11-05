// AVX2 is isolated in this translation unit. Compile with /arch:AVX2 on x64;
// the dispatcher calls it ONLY after verifying CPU and OS AVX support.
#include <cstddef>
#include <cstdint>
#if defined(_MSC_VER)
#include <immintrin.h>
#include <intrin.h>
#else
#include <immintrin.h>
#endif

extern "C" std::size_t JpegFindFFAvx2(const unsigned char* data,
	std::size_t size, std::size_t start)
{
	const __m256i ff = _mm256_set1_epi8(static_cast<char>(0xFF));
	std::size_t pos = start;
	for (; pos + 32 <= size; pos += 32) {
		const __m256i block = _mm256_loadu_si256(
			reinterpret_cast<const __m256i*>(data + pos));
		const unsigned mask = static_cast<unsigned>(_mm256_movemask_epi8(
			_mm256_cmpeq_epi8(block, ff)));
		if (mask) {
#if defined(_MSC_VER)
			unsigned long bit;
			_BitScanForward(&bit, mask);
			return pos + bit;
#else
			return pos + static_cast<unsigned>(__builtin_ctz(mask));
#endif
		}
	}
	for (; pos < size; ++pos)
		if (data[pos] == 0xFF)
			return pos;
	return size;
}
