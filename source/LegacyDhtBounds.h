// JPEGsnoop Modern - conservative bounds checks for legacy JPEG DHT tables.
// Copyright (C) 2026 JPEGsnoop Modern contributors. GPL-2.0-or-later.
#ifndef JPEG_SNOOP_LEGACY_DHT_BOUNDS_H
#define JPEG_SNOOP_LEGACY_DHT_BOUNDS_H

namespace modernjpeg {

// JPEG DHT contains 16 code-length counts (Li), with at most 256 symbols.
// Each Li is one byte, so their sum is at most 16 * 255 and cannot overflow
// an unsigned integer. Accept the legacy decoder's previously valid tables
// unchanged; reject impossible counts BEFORE indexing its fixed-size arrays.
inline bool LegacyDhtCountsFit(const unsigned* countsByLength,
	unsigned symbolBytesRemaining, unsigned& declaredSymbols)
{
	unsigned total = 0;
	for (unsigned bitLength = 1; bitLength <= 16; ++bitLength)
		total += countsByLength[bitLength];
	declaredSymbols = total;
	return total <= 256u && total <= symbolBytesRemaining;
}

} // namespace modernjpeg

#endif // JPEG_SNOOP_LEGACY_DHT_BOUNDS_H
