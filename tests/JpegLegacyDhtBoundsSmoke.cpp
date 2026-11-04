// Portable regression for the exact DHT bounds guard used by DecodeDHT().
// Build: g++ -std=c++14 -O2 tests/JpegLegacyDhtBoundsSmoke.cpp -o /tmp/dht_smoke
#include "../source/LegacyDhtBounds.h"

#include <cassert>
#include <cstdio>
#include <cstdint>

int main()
{
	unsigned lengths[17] = {};
	unsigned declared = 999;
	assert(modernjpeg::LegacyDhtCountsFit(lengths, 0, declared) && declared == 0);

	lengths[1] = 1;
	assert(modernjpeg::LegacyDhtCountsFit(lengths, 1, declared) && declared == 1);
	assert(!modernjpeg::LegacyDhtCountsFit(lengths, 0, declared) && declared == 1);

	lengths[1] = 255;
	lengths[16] = 1;
	assert(modernjpeg::LegacyDhtCountsFit(lengths, 256, declared) && declared == 256);
	assert(!modernjpeg::LegacyDhtCountsFit(lengths, 255, declared) && declared == 256);

	lengths[16] = 2;
	assert(!modernjpeg::LegacyDhtCountsFit(lengths, 65535, declared) && declared == 257);

	// Reproduce the malformed Huffman table in the Windows crash:
	// nDhtInd advanced to 2756, far beyond its 256-entry code buffer.
	for (unsigned i = 1; i <= 16; ++i) lengths[i] = (i <= 10 ? 255u : 0u);
	lengths[11] = 206;
	assert(!modernjpeg::LegacyDhtCountsFit(lengths, 65535, declared) && declared == 2756);

	std::uint32_t random = 0xD117B0u;
	for (unsigned test = 0; test != 200000; ++test) {
		unsigned expected = 0;
		for (unsigned i = 1; i <= 16; ++i) {
			random = 1664525u * random + 1013904223u;
			lengths[i] = (random >> 16) & (test % 9 == 0 ? 0xFFu : 0x1Fu);
			expected += lengths[i];
		}
		random = 1664525u * random + 1013904223u;
		const unsigned available = (random >> 16) & 0x1FFFu;
		const bool expectedSafe = expected <= 256 && expected <= available;
		const bool actualSafe = modernjpeg::LegacyDhtCountsFit(lengths, available, declared);
		assert(actualSafe == expectedSafe);
		assert(declared == expected);
	}
	std::puts("Legacy DHT bounds: 200000 randomized count/length checks, exact 256 boundary and 2756-index crash rejected.");
	return 0;
}
