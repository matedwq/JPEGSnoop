// JPEGsnoop Modern - read-only JPEG integrity inspection.
// Copyright (C) 2026 JPEGsnoop Modern contributors. GPL-2.0-or-later.
// Standalone, 64-bit streaming marker/table validation, with an additional
// scanline decoder check when Windows Imaging Component is available.
#pragma once

#include <cstdint>
#include <string>

namespace modernjpeg {

struct IntegrityResult {
	std::uint64_t bytes = 0;
	std::uint64_t errorOffset = UINT64_MAX; // Unknown unless a structural fault was located.
	unsigned width = 0;
	unsigned height = 0;
	unsigned markerSegments = 0;
	unsigned scans = 0;
	unsigned restartMarkers = 0;
	unsigned quantizationTables = 0;
	unsigned huffmanTables = 0;
	std::uint64_t decodedRows = 0;
	bool hasEndMarker = false;
	bool structureComplete = false;
	bool decoderAcceptedAllRows = false;
	std::string verdict; // DECODE_OK, STRUCTURE_OK, SUSPECT, TRUNCATED, CORRUPT, IO_ERROR.
	std::string decoder; // WIC_OK, WIC_FAILED_0x..., WIC_UNAVAILABLE, or NOT_RUN.
	std::string detail;
	double structureMs = 0; // Streaming structural marker analysis.
	double decoderMs = 0; // WIC scanline pixel decoding, when available.
	double totalMs = 0;
};

// Opens the extracted JPEG read-only. Does not change, transcode, or repair it.
// No bitmap-sized allocation is made by our code; the WIC decoder is called
// with bounded scanline strips. Returns false only for source I/O errors.
bool AnalyzeIntegrity(const std::wstring& path, IntegrityResult& result);

} // namespace modernjpeg
