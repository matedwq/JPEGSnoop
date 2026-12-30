// JPEGsnoop Modern - read-only JPEG integrity inspection.
// Copyright (C) 2026 JPEGsnoop Modern contributors. GPL-2.0-or-later.
// Standalone, 64-bit streaming marker/table validation and pixel checks.
#pragma once

#include <cstdint>
#include <string>

namespace jpegsnoop::app::admission { class JpegMemo; }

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
    // A separate recovery pass can prove an intact prefix. This field
    // never contributes to the strict decodedRows or all-rows verdict.
    unsigned verifiedPrefixRows = 0;
    bool deferredHeight = false;
	bool hasEndMarker = false;
	bool structureComplete = false;
	bool decoderAcceptedAllRows = false;
	std::string verdict; // DECODE_OK, STRUCTURE_OK, SUSPECT, TRUNCATED, CORRUPT, IO_ERROR.
	std::string decoder; // Verification result or NOT_RUN.
	std::string detail;
	double structureMs = 0; // Streaming structural marker analysis.
	double decoderMs = 0; // Complete pixel verification.
	double totalMs = 0;
};

// Opens the extracted JPEG read-only. Does not change, transcode, or repair it.
// Pixel admission bounds the frame, work and scratch space.
// Returns false only for source I/O errors.
bool AnalyzeIntegrity(const std::wstring& path, IntegrityResult& result,
                      jpegsnoop::app::admission::JpegMemo* sameInput=nullptr,
                      bool inspectPrefix=false);

} // namespace modernjpeg
