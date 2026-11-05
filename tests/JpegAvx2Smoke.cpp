// Standalone AVX2 scanner regression test (run only on AVX2-capable CPU).
#include <cassert>
#include <cstddef>
#include <cstdio>
#include <cstring>

extern "C" std::size_t JpegFindFFAvx2(const unsigned char*, std::size_t, std::size_t);

int main()
{
	unsigned char data[160];
	std::memset(data, 1, sizeof(data));
	data[2] = data[31] = data[32] = data[99] = 0xFF;
	assert(JpegFindFFAvx2(data, sizeof(data), 0) == 2);
	assert(JpegFindFFAvx2(data, sizeof(data), 3) == 31);
	assert(JpegFindFFAvx2(data, sizeof(data), 32) == 32);
	assert(JpegFindFFAvx2(data, sizeof(data), 33) == 99);
	assert(JpegFindFFAvx2(data, sizeof(data), 100) == sizeof(data));
	std::puts("AVX2 SIMD search smoke passed");
}
