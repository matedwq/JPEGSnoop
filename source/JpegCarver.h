// JPEGsnoop Modern - streaming JPEG recovery (GPL-2.0-or-later).
// This module does not depend on MFC or the legacy process-global decoder.
#pragma once

#include "UnifiedSignatureScanner.h"

#include <cstdint>
#include <string>
#include <vector>

namespace modernjpeg {

struct Statistics {
	std::uint64_t inputBytes = 0;
	std::uint64_t candidates = 0;
	std::uint64_t rejected = 0;
	std::uint64_t skippedSize = 0; // Structurally accepted but exceeds the batch export limit.
	std::uint64_t recovered = 0;
	std::uint64_t incomplete = 0;
	std::uint64_t bounded = 0; // Additional prefixes; included in incomplete.
	std::uint64_t boundedSkippedSize = 0;
	std::uint64_t boundedFailed = 0; // Optional write failures do not stop the search.
	unsigned maxWidth = 0;
	unsigned maxHeight = 0;
	bool avx2 = false;
	std::wstring error;
	std::wstring reportPath; // Actual report filename, possibly suffixed to avoid overwrite.
	std::wstring reportError; // Report failure is visible but never prevents image extraction.
	std::uint64_t dubious = 0; // Raw SOF/SOS candidates with a damaged marker sequence.
	std::uint64_t exportedBytes = 0;
	double readMs = 0; // Reading 1 MiB scan blocks from source.
	double scanMs = 0; // Signature search loop and lightweight bookkeeping.
	double parseMs = 0; // Header/entropy candidate parsing.
	double copyMs = 0; // Saving exported JPEGs to disk.
	double totalMs = 0; // Whole RecoverFile call.
};

// outputPrefix is a unique, absolute filename stem within the JPG directory.
// reportFile is an independent diagnostic log, not the legacy JPEGsnoop log.
// Sources are always opened read-only. Returns false on source/export I/O failure.
// Optional diagnostic failures are returned in Statistics::reportError; exports continue.
bool RecoverFile(const std::wstring& source, const std::wstring& outputPrefix,
	const std::wstring& reportFile, Statistics& statistics,
	std::vector<std::wstring>* exportedPaths = nullptr,
	const modernscan::Index* signatures = nullptr,
	std::uint64_t maxJpegBytes = 0,
	std::uint64_t minJpegBytes = 0); // Zero bounds retain all prior CLI behavior.

bool HasAvx2();

} // namespace modernjpeg
