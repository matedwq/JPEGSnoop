// JPEGsnoop Modern 1.8.6 - conservative, non-destructive JPEG repair.
// GPL-2.0-or-later. Originals are opened read-only; repaired copies use
// exclusive creation; unverified but structurally improved copies are marked separately.
#pragma once
#include "RepairVerification.h"

#include "JpegIntegrity.h"
#include <string>

namespace modernjpeg {

enum class PixelProof { not_requested, unavailable, failed, complete };
using CandidateVerifier = PixelProof (*)(const std::wstring&, const IntegrityResult&) noexcept;

struct RepairResult {
	IntegrityResult before;
	IntegrityResult after;
	PixelProof pixels = PixelProof::not_requested;
	std::string status; // REPAIRED, SALVAGED, NO_CHANGE, UNSUPPORTED, UNVERIFIED, IO_ERROR.
	std::string method; // APPEND_EOI, INSERT_STANDARD_DHT, or both.
	std::string detail;
	std::wstring outputPath; // Also set for retained .unverified.jpg copies; inspect status.
	double totalMs = 0; // Entire repair attempt, including candidate verification.
	double writeMs = 0; // Candidate copy and marker/table changes.
};

// desiredStem is a full path WITHOUT suffix: ".../filename.recovered.export".
// The function creates unique .eoi.jpg / .dht.jpg files and never modifies
// or overwrites the original, even across repeated or concurrent runs.
// SALVAGED denotes a proven leading raster with the historical EOI name
// and unchanged entropy bytes. Other rejected copies use .unverified.jpg;
// failed writes/structural regressions are not published.
// Optional priorIntegrity avoids running the expensive decoder twice when
// this is called immediately after JPEG Automatic Repair's Deep inspection.
// Returns false for I/O or output creation errors, otherwise true.
bool RepairExistingJpeg(const std::wstring& source,
	const std::wstring& desiredStem, RepairResult& report,
	const IntegrityResult* priorIntegrity = nullptr,
	std::uint64_t maxExportBytes = 0,
	std::uint64_t minExportBytes = 0,
    modernrepair::Observer verification = {},
    CandidateVerifier verifyPixels = nullptr,
    modernrepair::Destination destination = nullptr);

} // namespace modernjpeg
