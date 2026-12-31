// JPEGsnoop Modern - independent PNG/APNG forensic extraction module.
// Copyright (C) 2026 JPEGsnoop Modern contributors. GPL-2.0-or-later.
// This module does not call or modify either JPEG decoder.
#pragma once
#include "RepairVerification.h"
#include "UnifiedSignatureScanner.h"

#include <cstdint>
#include <string>
#include <vector>

namespace jpegsnoop::app::admission { class RasterMemo; }

namespace modernpng {

struct CrcCorrection {
	std::uint64_t offset = 0;  // Relative to the PNG signature.
	std::uint32_t calculated = 0;
    std::uint32_t previous = 0;
};

struct Inspection {
	bool pngHeader = false;
	bool complete = false;
	bool animated = false;
	bool hasImageData = false;
	bool truncatedChunk = false;
    bool exportRangeFallback = false;
	bool apngSequenceOk = true;
	unsigned width = 0;
	unsigned height = 0;
	unsigned chunks = 0;
	unsigned frames = 0;
	unsigned declaredFrames = 0;
	unsigned crcErrors = 0;
	unsigned animationDataCrcErrors = 0; // Protect fdAT payloads from CRC-only repairs.
	std::uint64_t bytes = 0;
    // Optional complete-chunk prefix for a separately verified IEND repair.
    // The raw export still includes a surviving short next-chunk header.
    std::uint64_t repairPrefixBytes = 0;
    // Original parser's complete-chunk boundary, before retaining a cut tail.
    std::uint64_t completePrefixBytes = 0;
    // Compatibility boundary only: never limits normal full-image parsing.
    std::uint64_t legacyLimitPrefixBytes = 0;
	std::uint64_t errorOffset = UINT64_MAX;
	std::string verdict;
	std::string detail;
	std::vector<CrcCorrection> corrections;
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

struct RepairResult {
	std::string status = "NO_CHANGE";
	std::string method;
	std::wstring outputPath;
	std::string detail;
	bool defaultImageDecoded = false;
    double stageMs = 0, verifyMs = 0, publishMs = 0;
    std::uint64_t prefixSamples = 0; // Complete rows in pass order, never full-decode evidence.
};

// Both selections are independent: an APNG is exported once only if APNG is
// selected; a static PNG is exported once only if PNG is selected.
// Output files always retain "export" in their names, and are never overwritten.
bool CarveFile(const std::wstring& source, const std::wstring& outputPrefix,
	const std::wstring& reportFile, bool selectPng, bool selectApng,
	bool deepCheck, Statistics& stats, std::vector<Recovered>* output,
	const modernscan::Index* signatures = nullptr,
	std::uint64_t maxExportBytes = 0, std::uint64_t minExportBytes = 0);

// The native verifier checks the default PNG image and every APNG frame.
bool VerifyDefaultImage(const std::wstring& file, unsigned width,
	unsigned height, std::string& detail,
    jpegsnoop::app::admission::RasterMemo* repeated = nullptr);

// Lossless-only attempts: correct CRC metadata and/or append an absent IEND.
// Never modify source files; verify a new candidate before keeping it.
bool AttemptRepair(const Recovered& original, const std::wstring& outputPrefix,
	RepairResult& result, std::uint64_t maxExportBytes = 0,
	std::uint64_t minExportBytes = 0,
    modernrepair::Observer verification = {},
    modernrepair::Destination destination = nullptr,
    const std::wstring* previousOutput = nullptr);

} // namespace modernpng
