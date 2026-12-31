// JPEGsnoop Modern 1.8.6 - conservative JPEG stream repair.
// GPL-2.0-or-later. Does not reconstruct lost compressed pixels.
#include "JpegRepair.h"
#ifdef JPEGSNOOP_NATIVE_VERIFICATION
#include "native_app/RecoveredMedia.h"
#endif
#include "ExportSizeRange.h"
#include "JpegPerformance.h"
#include "SafeExport.h"

#include <algorithm>
#include <cerrno>
#include <cstdio>
#include <cstdint>
#include <cwchar>
#include <limits>
#include <memory>
#include <vector>

namespace modernjpeg {
namespace {

// Standard MJPEG Huffman tables as used by JPEGsnoop's legacy MJPEG decoder.
// They are safe to inject ONLY into baseline (SOF0) JPEGs with zero DHT tables;
// final acceptance is still determined by a complete pixel decode.
const unsigned char kStandardDht[] = {
	0xFF,0xC4,0x01,0xA2,
	0x00,0x00,0x01,0x05,0x01,0x01,0x01,0x01,0x01,0x01,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,
	0x01,0x02,0x03,0x04,0x05,0x06,0x07,0x08,0x09,0x0A,0x0B,0x01,0x00,0x03,0x01,0x01,0x01,0x01,
	0x01,0x01,0x01,0x01,0x01,0x00,0x00,0x00,0x00,0x00,0x00,0x01,0x02,0x03,0x04,0x05,0x06,0x07,
	0x08,0x09,0x0A,0x0B,0x10,0x00,0x02,0x01,0x03,0x03,0x02,0x04,0x03,0x05,0x05,0x04,0x04,0x00,
	0x00,0x01,0x7D,0x01,0x02,0x03,0x00,0x04,0x11,0x05,0x12,0x21,0x31,0x41,0x06,0x13,0x51,0x61,
	0x07,0x22,0x71,0x14,0x32,0x81,0x91,0xA1,0x08,0x23,0x42,0xB1,0xC1,0x15,0x52,0xD1,0xF0,0x24,
	0x33,0x62,0x72,0x82,0x09,0x0A,0x16,0x17,0x18,0x19,0x1A,0x25,0x26,0x27,0x28,0x29,0x2A,0x34,
	0x35,0x36,0x37,0x38,0x39,0x3A,0x43,0x44,0x45,0x46,0x47,0x48,0x49,0x4A,0x53,0x54,0x55,0x56,
	0x57,0x58,0x59,0x5A,0x63,0x64,0x65,0x66,0x67,0x68,0x69,0x6A,0x73,0x74,0x75,0x76,0x77,0x78,
	0x79,0x7A,0x83,0x84,0x85,0x86,0x87,0x88,0x89,0x8A,0x92,0x93,0x94,0x95,0x96,0x97,0x98,0x99,
	0x9A,0xA2,0xA3,0xA4,0xA5,0xA6,0xA7,0xA8,0xA9,0xAA,0xB2,0xB3,0xB4,0xB5,0xB6,0xB7,0xB8,0xB9,
	0xBA,0xC2,0xC3,0xC4,0xC5,0xC6,0xC7,0xC8,0xC9,0xCA,0xD2,0xD3,0xD4,0xD5,0xD6,0xD7,0xD8,0xD9,
	0xDA,0xE1,0xE2,0xE3,0xE4,0xE5,0xE6,0xE7,0xE8,0xE9,0xEA,0xF1,0xF2,0xF3,0xF4,0xF5,0xF6,0xF7,
	0xF8,0xF9,0xFA,0x11,0x00,0x02,0x01,0x02,0x04,0x04,0x03,0x04,0x07,0x05,0x04,0x04,0x00,0x01,
	0x02,0x77,0x00,0x01,0x02,0x03,0x11,0x04,0x05,0x21,0x31,0x06,0x12,0x41,0x51,0x07,0x61,0x71,
	0x13,0x22,0x32,0x81,0x08,0x14,0x42,0x91,0xA1,0xB1,0xC1,0x09,0x23,0x33,0x52,0xF0,0x15,0x62,
	0x72,0xD1,0x0A,0x16,0x24,0x34,0xE1,0x25,0xF1,0x17,0x18,0x19,0x1A,0x26,0x27,0x28,0x29,0x2A,
	0x35,0x36,0x37,0x38,0x39,0x3A,0x43,0x44,0x45,0x46,0x47,0x48,0x49,0x4A,0x53,0x54,0x55,0x56,
	0x57,0x58,0x59,0x5A,0x63,0x64,0x65,0x66,0x67,0x68,0x69,0x6A,0x73,0x74,0x75,0x76,0x77,0x78,
	0x79,0x7A,0x82,0x83,0x84,0x85,0x86,0x87,0x88,0x89,0x8A,0x92,0x93,0x94,0x95,0x96,0x97,0x98,
	0x99,0x9A,0xA2,0xA3,0xA4,0xA5,0xA6,0xA7,0xA8,0xA9,0xAA,0xB2,0xB3,0xB4,0xB5,0xB6,0xB7,0xB8,
	0xB9,0xBA,0xC2,0xC3,0xC4,0xC5,0xC6,0xC7,0xC8,0xC9,0xCA,0xD2,0xD3,0xD4,0xD5,0xD6,0xD7,0xD8,
	0xD9,0xDA,0xE2,0xE3,0xE4,0xE5,0xE6,0xE7,0xE8,0xE9,0xEA,0xF2,0xF3,0xF4,0xF5,0xF6,0xF7,0xF8,
	0xF9,0xFA
};
static_assert(sizeof(kStandardDht) == 0x1A4, "MJPEG DHT segment size mismatch");

using File = std::unique_ptr<FILE, int(*)(FILE*)>;

File OpenRead(const std::wstring& path)
{
	FILE* f = nullptr;
#if defined(_WIN32)
	_wfopen_s(&f, path.c_str(), L"rb");
#else
	const std::string narrow(path.begin(), path.end());
	f = std::fopen(narrow.c_str(), "rb");
#endif
	return File(f, &std::fclose);
}

bool Seek(FILE* f, std::uint64_t position)
{
	if (position > static_cast<std::uint64_t>(std::numeric_limits<std::int64_t>::max()))
		return false;
#if defined(_WIN32)
	return _fseeki64(f, static_cast<__int64>(position), SEEK_SET) == 0;
#else
	return fseeko(f, static_cast<off_t>(position), SEEK_SET) == 0;
#endif
}

std::uint64_t Tell(FILE* f)
{
#if defined(_WIN32)
	const __int64 pos = _ftelli64(f);
#else
	const off_t pos = ftello(f);
#endif
	return pos < 0 ? UINT64_MAX : static_cast<std::uint64_t>(pos);
}

// Stop at the FIRST scan header. Never search untrusted entropy for DHT/SOS.
// Only baseline SOF0 JPEGs may receive the standard tables.
bool LocateBaselineSos(FILE* f, std::uint64_t& sos)
{
	if (!Seek(f, 0) || std::fgetc(f) != 0xFF || std::fgetc(f) != 0xD8)
		return false;
	bool baseline = false;
	for (;;) { // Every accepted segment advances; EOF terminates the scan.
		const std::uint64_t offset = Tell(f);
		if (offset == UINT64_MAX || std::fgetc(f) != 0xFF) return false;
		int code = std::fgetc(f);
		while (code == 0xFF) code = std::fgetc(f);
		if (code < 0 || code == 0x00 || code == 0xD8 || code == 0xD9)
			return false;
		if (code == 0xDA) {
			if (!baseline) return false;
			sos = offset;
			return true;
		}
		if (code == 0x01) continue;
		if (code >= 0xD0 && code <= 0xD7) return false;
		const int hi = std::fgetc(f), lo = std::fgetc(f);
		if (hi < 0 || lo < 0) return false;
		const unsigned length = (static_cast<unsigned>(hi) << 8) | static_cast<unsigned>(lo);
		if (length < 2) return false;
		if (code == 0xC0) baseline = true;
		else if (code >= 0xC0 && code <= 0xCF &&
			code != 0xC4 && code != 0xC8 && code != 0xCC) return false;
		const std::uint64_t payload = Tell(f);
		if (payload == UINT64_MAX || !Seek(f, payload + length - 2)) return false;
	}
}

bool CopyBytes(FILE* input, FILE* output, std::uint64_t length)
{
	safeexport::detail::CopyScratch buffer;
	while (length) {
		const size_t count = static_cast<size_t>(std::min<std::uint64_t>(length, buffer.size()));
		if (std::fread(buffer.data(), 1, count, input) != count ||
			std::fwrite(buffer.data(), 1, count, output) != count) return false;
		length -= count;
	}
	return true;
}

bool RemoveOwnFile(const std::wstring& path)
{
#if defined(_WIN32)
	return _wremove(path.c_str()) == 0;
#else
	const std::string narrow(path.begin(), path.end());
	return std::remove(narrow.c_str()) == 0;
#endif
}

FILE* OpenTemporary(const std::wstring& desired, std::wstring& actualPath)
{
	for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
		const std::wstring candidate = safeexport::detail::ShortTemporaryName(desired, attempt);
		int error = 0;
		auto output = safeexport::detail::OpenNew(candidate, error);
		if (output) { actualPath = candidate; return output.release(); }
		if (error != EEXIST) break;
	}
	actualPath.clear();
	return nullptr;
}

bool PublishCandidate(const std::wstring& temporary, const std::wstring& preferred,
	std::wstring& actualPath)
{
	const std::wstring fitted = safeexport::detail::FitComponentName(preferred);
	for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
		const std::wstring destination = safeexport::detail::CandidateName(fitted, attempt);
		bool exists = false;
		if (safeexport::detail::Publish(temporary, destination, exists)) {
			actualPath = destination;
			return true;
		}
		if (!exists) break;
	}
	return false;
}

} // namespace

#ifdef JPEGSNOOP_NATIVE_VERIFICATION
std::span<const unsigned char> BaselineDefaults(std::FILE* source,std::uint64_t& sos) noexcept {
    if (!LocateBaselineSos(source,sos)) return {};
    return kStandardDht;
}
#endif

bool RepairExistingJpeg(const std::wstring& source,
	const std::wstring& desiredStem, RepairResult& result,
	const IntegrityResult* priorIntegrity, std::uint64_t maxExportBytes,
	std::uint64_t minExportBytes, modernrepair::Observer verification,
	CandidateVerifier verifyPixels, modernrepair::Destination destination)
{
	result = RepairResult();
	ScopedMilliseconds totalTimer(result.totalMs);
	result.status = "NO_CHANGE";
	const bool sourceAnalyzed = priorIntegrity ?
		(result.before = *priorIntegrity, result.before.verdict != "IO_ERROR") :
		AnalyzeIntegrity(source, result.before);
    if (!priorIntegrity) {
        verification.Emit("JPEG", modernrepair::Phase::source, source, source,
            result.before.verdict.c_str(), result.before.decoder.c_str());
    }
	if (!sourceAnalyzed) {
		result.status = "IO_ERROR";
		result.detail = result.before.detail;
		return false;
	}
	const bool originalDecodes = result.before.verdict == "DECODE_OK";
	const bool appendEoi = result.before.verdict == "TRUNCATED" &&
		result.before.detail == "JPEG stream ended before EOI" &&
		result.before.scans > 0 && result.before.width && result.before.height;
	const bool insertDht = result.before.huffmanTables == 0 &&
		result.before.scans > 0 && result.before.quantizationTables > 0 &&
		(result.before.structureComplete || appendEoi);
	// Some decoders implicitly supply the standard tables. Still write
	// the explicit tables for baseline streams so other decoders can open them.
	if (originalDecodes && !insertDht) {
		result.detail = "Original fully decodes; no repair necessary";
		return true;
	}
	if (!appendEoi && !insertDht) {
		result.status = "UNSUPPORTED";
		result.detail = result.before.detail;
		return true;
	}

	File input = OpenRead(source);
	if (!input) {
		result.status = "IO_ERROR";
		result.detail = "Cannot reopen source JPEG";
		return false;
	}
	std::uint64_t insertion = 0;
	if (insertDht && !LocateBaselineSos(input.get(), insertion)) {
		if (originalDecodes) {
			result.detail = "Original fully decodes; no applicable baseline repair";
		} else {
			result.status = "UNSUPPORTED";
			result.detail = "Missing DHT, but not a supported baseline JPEG";
		}
		return true;
	}
	if (insertion > result.before.bytes) {
		result.status = "IO_ERROR";
		result.detail = "Source changed before JPEG repair";
		return false;
	}
	result.method = insertDht ? "INSERT_STANDARD_DHT" : "APPEND_EOI";
	if (insertDht && appendEoi) result.method += "+APPEND_EOI";
	const std::uint64_t extraBytes = (insertDht ? sizeof(kStandardDht) : 0) +
		(appendEoi ? 2 : 0);
	if (modernexport::BelowMinimumAfterAppend(result.before.bytes,
		extraBytes, minExportBytes)) {
		result.status = "SKIPPED_SIZE_LIMIT";
		result.detail = "Repaired JPEG would fall below the minimum export size";
		return true;
	}
	if (maxExportBytes && (result.before.bytes > maxExportBytes ||
		extraBytes > maxExportBytes - result.before.bytes)) {
		result.status = "SKIPPED_SIZE_LIMIT";
		result.detail = "Repaired JPEG would exceed the batch export limit";
		return true;
	}
	const std::wstring suffix = insertDht ? (appendEoi ? L"dht_eoi" : L"dht") : L"eoi";
	std::wstring candidate;
	// Declare cleanup before the FILE owner: exceptions must close the
	// private Windows handle before attempting to remove its temporary file.
	safeexport::detail::TemporaryCleanup cleanup(candidate);
	// Neither an unfinished write nor an unchecked repair is published as a
	// normal JPEG. Verification reads this private file by its magic bytes.
	File output(OpenTemporary(desiredStem, candidate), &std::fclose);
	cleanup.owned = static_cast<bool>(output);
	if (!output) {
		result.status = "IO_ERROR";
		result.detail = "Cannot exclusively create recovered output";
		return false;
	}

	bool copied = false;
	{
		ScopedMilliseconds writeTimer(result.writeMs);
		copied = Seek(input.get(), 0);
		if (copied && insertDht) {
			copied = CopyBytes(input.get(), output.get(), insertion) &&
				std::fwrite(kStandardDht, 1, sizeof(kStandardDht), output.get()) == sizeof(kStandardDht);
		}
		if (copied) {
			const std::uint64_t rest = result.before.bytes - (insertDht ? insertion : 0);
			copied = CopyBytes(input.get(), output.get(), rest);
		}
		if (copied && appendEoi) {
			const unsigned char eoi[] = { 0xFF, 0xD9 };
			copied = std::fwrite(eoi, 1, sizeof(eoi), output.get()) == sizeof(eoi);
		}
		if (std::fflush(output.get()) != 0) copied = false;
		FILE* handle = output.release();
		if (std::fclose(handle) != 0) copied = false;
	}
	if (!copied) {
		RemoveOwnFile(candidate);
		result.status = "IO_ERROR";
		result.detail = "Output write failed; incomplete candidate removed";
		return false;
	}

	const bool analyzed = AnalyzeIntegrity(candidate, result.after, nullptr, appendEoi && !insertDht);
    verification.Emit("JPEG", modernrepair::Phase::candidate, source, candidate,
        result.after.verdict.c_str(), result.after.decoder.c_str());
	const bool structureBetter = analyzed && result.after.structureComplete &&
		result.after.width == result.before.width &&
		result.after.height == result.before.height &&
		result.after.scans == result.before.scans &&
		(!insertDht || result.after.huffmanTables == 4) &&
		(!appendEoi || result.after.hasEndMarker);
	// Check the private, closed candidate before publication. A decoder
	// that accepts truncated entropy cannot override proven native damage.
	if (structureBetter && verifyPixels)
		result.pixels = verifyPixels(candidate, result.after);
#if defined(_WIN32) || defined(JPEGSNOOP_NATIVE_VERIFICATION)
	// Never advertise structural-only fixes as recovered photos on Windows.
	const bool verified = structureBetter && result.after.decoderAcceptedAllRows &&
		result.pixels != PixelProof::failed;
#else
	const bool verified = structureBetter && (!verifyPixels || result.pixels == PixelProof::complete);
#endif
	if (!analyzed || !structureBetter) {
		RemoveOwnFile(candidate);
		result.status = analyzed ? "UNVERIFIED" : "IO_ERROR";
		result.detail = analyzed ?
			"Repair did not preserve structural properties; original retained" :
			"Repair verification could not read the candidate; original retained";
		return analyzed;
	}
    // The historical EOI export keeps every byte including any damaged
    // tail. A prefix proof must never make the complete candidate verified.
    const bool salvaged = !verified && appendEoi && !insertDht &&
        !result.after.decoderAcceptedAllRows && result.after.verifiedPrefixRows &&
        result.after.verifiedPrefixRows<=result.before.height;
	std::wstring preferred = desiredStem + L"." + suffix +
		(verified || salvaged ? L"" : L".unverified") + L".jpg";
    if (destination) {
        const auto grade = verified ? modernrepair::Grade::verified :
            salvaged ? modernrepair::Coverage(result.after.verifiedPrefixRows, result.before.height) :
            modernrepair::Grade::unverified;
        preferred = destination(preferred, grade);
#ifdef _WIN32
        safeexport::detail::StageClosedRepair(candidate, preferred);
#endif
    }
	if (!PublishCandidate(candidate, preferred, result.outputPath)) {
		RemoveOwnFile(candidate);
		result.status = "IO_ERROR";
		result.detail = "Cannot publish repaired copy; original retained";
		return false;
	}
	cleanup.owned = false; // Publish moved/linked the fully checked private file.
    if (salvaged) {
        result.status="SALVAGED";
        result.detail="Damaged entropy tail retained. Verified leading rows: "+
            std::to_string(result.after.verifiedPrefixRows)+" of "+std::to_string(result.before.height);
        return true;
    }
	if (!verified) {
		result.status = "UNVERIFIED";
		result.detail = "Structurally improved copy retained separately; full pixel verification failed";
		return true;
	}
#if defined(_WIN32)
	result.status = "REPAIRED";
	result.detail = appendEoi ?
		"Decoder accepted all rows; missing EOI restored (lost picture data cannot be reconstructed)" :
		"Decoder accepted all rows after adding baseline Huffman tables";
#else
	if (result.pixels == PixelProof::complete) {
		result.status = "REPAIRED";
		result.detail = "Marker syntax and all native JPEG pixels verified";
	} else {
		result.status = "STRUCTURE_ONLY";
		result.detail = "Marker syntax verified; full pixel decoding unavailable on this platform";
	}
#endif
	return true;
}

} // namespace modernjpeg
