// JPEGsnoop Modern - independent RIFF/WebP image carving and conservative repair.
// Copyright (C) 2026 JPEGsnoop Modern contributors. GPL-2.0-or-later.
#pragma once
#include "RepairVerification.h"
#include "UnifiedSignatureScanner.h"

#include <cstdint>
#include <string>
#include <vector>

namespace jpegsnoop::app::admission { class RasterMemo; }

namespace modernwebp {

struct Inspection {
	bool webpHeader = false;
	bool complete = false;
	bool animated = false;
	bool hasImageData = false;
	bool containerOk = false;
	bool riffLengthMismatch = false;
	bool missingPad = false;
	unsigned width = 0;
	unsigned height = 0;
	unsigned frames = 0;
	unsigned chunks = 0;
	std::uint32_t declaredRiffSize = 0;
	std::uint64_t bytes = 0;
	std::uint64_t sourceOffset = 0;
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
using CandidateVerifier = PixelProof (*)(const std::wstring&, const Inspection&);

struct RepairResult {
    PixelProof pixels = PixelProof::not_requested;
	std::string status = "NO_CHANGE";
	std::string method;
	std::string detail;
	std::wstring outputPath;
};

// Works on 64-bit file offsets; individual RIFF/WebP containers have a
// maximum 32-bit RIFF size. Exported originals retain their exact bytes.
bool CarveFile(const std::wstring& source, const std::wstring& outputPrefix,
	const std::wstring& reportFile, bool deepCheck, Statistics& stats,
	std::vector<Recovered>* exported,
	const modernscan::Index* signatures = nullptr,
	std::uint64_t maxExportBytes = 0, std::uint64_t minExportBytes = 0);

// Require RIFF geometry and all animation frames to agree with the decoder.
// Returns DECODE_OK, DECODE_FAILED, CODEC_UNAVAILABLE or DECODE_SKIPPED_SIZE.
std::string VerifyImage(const std::wstring& path, unsigned width,
	unsigned height, bool animated = false, unsigned expectedFrames = 0,
    jpegsnoop::app::admission::RasterMemo* repeated = nullptr);

// Repair only RIFF length and an absent odd-byte chunk pad; never rewrite
// compressed VP8/VP8L payload. Originals are preserved.
bool AttemptRepair(const Recovered& original, const std::wstring& outputPrefix,
	RepairResult& result, std::uint64_t maxExportBytes = 0,
	std::uint64_t minExportBytes = 0,
    modernrepair::Observer verification = {}, CandidateVerifier verifyPixels = nullptr,
    modernrepair::Destination destination = nullptr);

}  // namespace modernwebp
