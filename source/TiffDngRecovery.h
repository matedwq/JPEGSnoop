// JPEGsnoop Modern - independent TIFF, BigTIFF and DNG forensic carving.
// Copyright (C) 2026 JPEGsnoop Modern contributors. GPL-2.0-or-later.
#pragma once
#include "RepairVerification.h"
#include "UnifiedSignatureScanner.h"

#include <cstdint>
#include <string>
#include <vector>

namespace jpegsnoop::app::admission { class RasterMemo; }

namespace moderntiff {

struct Inspection {
	bool tiffHeader = false;
	bool bigTiff = false;
	bool littleEndian = true;
	bool dng = false;
	bool hasImageData = false;
	bool complete = false;
    bool exportRangeFallback = false;
	bool invalidNextIfd = false;
	bool otherDamage = false;
	unsigned width = 0;
	unsigned height = 0;
	unsigned ifds = 0;
	unsigned segments = 0;
	std::uint64_t bytes = 0;
	std::uint64_t sourceOffset = 0;
	std::uint64_t brokenNextPointerOffset = 0;
	unsigned brokenNextPointerBytes = 0;
	std::string verdict;
	std::string detail;
};

struct Recovered {
	std::wstring path;
	Inspection inspection;
};

struct Statistics {
	std::uint64_t inputBytes = 0;
	std::uint64_t candidates = 0;
	std::uint64_t rejected = 0;
	std::uint64_t skippedSize = 0;
	std::uint64_t recovered = 0;
	std::uint64_t partial = 0;
	std::uint64_t exportedBytes = 0;
	std::wstring reportPath;
	std::string error;
};

enum class PixelProof { not_requested, unavailable, failed, complete };
using CandidateVerifier = PixelProof (*)(const std::wstring&, const Inspection&) noexcept;

struct RepairResult {
    PixelProof pixels = PixelProof::not_requested;
	std::string status = "NO_CHANGE";
	std::string method;
	std::string detail;
	std::wstring outputPath;
};

// Scan entire source images/files with 64-bit offsets; always preserve
// unchanged original extracted bytes. DNG is recognized via tag 50706.
bool CarveFile(const std::wstring& input, const std::wstring& outputPrefixTiff,
	const std::wstring& outputPrefixDng, const std::wstring& reportFile,
	bool selectTiff, bool selectDng, bool deepCheck, Statistics& stats,
	std::vector<Recovered>* exported,
	const modernscan::Index* signatures = nullptr,
	std::uint64_t maxExportBytes = 0, std::uint64_t minExportBytes = 0);

// A DNG index alone does not establish full pixel decoding, and
// missing decode support is reported, never silently marked DECODE_OK.
std::string VerifyImage(const std::wstring& path, unsigned width,
	unsigned height, bool dng=false,
    jpegsnoop::app::admission::RasterMemo* repeated = nullptr);

// Conservative repair: remove one impossible trailing NextIFD link in a
// separate copy, structurally reparse, then optionally decode pixels.
bool AttemptRepair(const Recovered& original, const std::wstring& outputPrefix,
	RepairResult& result, std::uint64_t maxExportBytes = 0,
	std::uint64_t minExportBytes = 0,
    modernrepair::Observer verification = {}, CandidateVerifier verifyPixels = nullptr);

} // namespace moderntiff
