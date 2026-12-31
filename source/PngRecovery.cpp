// JPEGsnoop Modern - streaming PNG/APNG signature carving and conservative repair.
// Copyright (C) 2026 JPEGsnoop Modern contributors. GPL-2.0-or-later.
// PNG (Third Edition): https://www.w3.org/TR/png/
#ifdef JPEGSNOOP_NATIVE_VERIFICATION
#include "native_app/RecoveredMedia.h"
namespace mediaapp=jpegsnoop::app;
#endif
#include "PngRecovery.h"
#include "JpegPerformance.h"
#include "ExportSizeRange.h"
#include "SafeExport.h"

#include <algorithm>
#include <array>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <cwchar>
#include <limits>
#include <memory>
#include <vector>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#ifndef JPEGSNOOP_NATIVE_VERIFICATION
#include <objbase.h>
#include <wincodec.h>
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "windowscodecs.lib")
#endif
#endif

namespace modernpng {
namespace {

using File = std::unique_ptr<FILE, int(*)(FILE*)>;
constexpr unsigned char kSignature[8] = {0x89,'P','N','G',0x0D,0x0A,0x1A,0x0A};
constexpr unsigned char kIend[12] = {0,0,0,0,'I','E','N','D',0xAE,0x42,0x60,0x82};
constexpr std::uint64_t kMaxPartialBytes = 8ULL * 1024 * 1024 * 1024;

File Open(const std::wstring& path, const wchar_t* mode, int* error = nullptr)
{
	FILE* file = nullptr;
#ifdef _WIN32
	const errno_t err = _wfopen_s(&file, path.c_str(), mode);
	if (error) *error = static_cast<int>(err);
#else
	const std::string narrow(path.begin(), path.end());
	const std::wstring wm(mode);
	const std::string m(wm.begin(), wm.end());
	file = std::fopen(narrow.c_str(), m.c_str());
	if (error) *error = file ? 0 : errno;
#endif
	return File(file, &std::fclose);
}

bool Seek(FILE* file, std::uint64_t offset)
{
	if (offset > static_cast<std::uint64_t>(std::numeric_limits<std::int64_t>::max()))
		return false;
#ifdef _WIN32
	return _fseeki64(file, static_cast<__int64>(offset), SEEK_SET) == 0;
#else
	return fseeko(file, static_cast<off_t>(offset), SEEK_SET) == 0;
#endif
}

bool FileSize(FILE* file, std::uint64_t& bytes)
{
#ifdef _WIN32
	if (_fseeki64(file, 0, SEEK_END)) return false;
	const __int64 position = _ftelli64(file);
#else
	if (fseeko(file, 0, SEEK_END)) return false;
	const off_t position = ftello(file);
#endif
	if (position < 0) return false;
	bytes = static_cast<std::uint64_t>(position);
	return Seek(file, 0);
}

bool ReadAt(FILE* file, std::uint64_t offset, unsigned char* output, std::size_t amount)
{
	return Seek(file, offset) && std::fread(output, 1, amount, file) == amount;
}

std::uint32_t U32(const unsigned char* p)
{
	return (static_cast<std::uint32_t>(p[0]) << 24) |
		(static_cast<std::uint32_t>(p[1]) << 16) |
		(static_cast<std::uint32_t>(p[2]) << 8) | p[3];
}

void Put32(unsigned char* p, std::uint32_t v)
{
	p[0] = static_cast<unsigned char>(v >> 24);
	p[1] = static_cast<unsigned char>(v >> 16);
	p[2] = static_cast<unsigned char>(v >> 8);
	p[3] = static_cast<unsigned char>(v);
}

bool Type(const unsigned char* h, const char* text)
{
	return std::memcmp(h + 4, text, 4) == 0;
}

bool TypeLooksValid(const unsigned char* h)
{
	for (unsigned i = 4; i < 8; ++i)
		if (!((h[i] >= 'a' && h[i] <= 'z') || (h[i] >= 'A' && h[i] <= 'Z')))
			return false;
	return true;
}

bool ValidColorDepth(unsigned color, unsigned bits)
{
	switch (color) {
	case 0: return bits == 1 || bits == 2 || bits == 4 || bits == 8 || bits == 16;
	case 2: return bits == 8 || bits == 16;
	case 3: return bits == 1 || bits == 2 || bits == 4 || bits == 8;
	case 4: case 6: return bits == 8 || bits == 16;
	default: return false;
	}
}

bool ValidHeader(const unsigned char* ihdr)
{
	const std::uint32_t width = U32(ihdr);
	const std::uint32_t height = U32(ihdr + 4);
	return width && height && width <= 0x7FFFFFFF && height <= 0x7FFFFFFF &&
		ValidColorDepth(ihdr[9], ihdr[8]) && ihdr[10] == 0 &&
		ihdr[11] == 0 && ihdr[12] <= 1;
}

// PNG's IEEE CRC32, computed incrementally so a 2 GiB IDAT chunk never
// requires a 2 GiB allocation. No external library or global mutable state.
std::uint32_t CrcUpdate(std::uint32_t crc, const unsigned char* data, std::size_t size)
{
	static const std::array<std::uint32_t, 256> table = []() {
		std::array<std::uint32_t, 256> generated = {};
		for (unsigned i = 0; i < 256; ++i) {
			std::uint32_t value = i;
			for (unsigned bit = 0; bit < 8; ++bit)
				value = (value >> 1) ^ (0xEDB88320u & (0u - (value & 1u)));
			generated[i] = value;
		}
		return generated;
	}();
	for (std::size_t i = 0; i < size; ++i)
		crc = table[(crc ^ data[i]) & 0xFFu] ^ (crc >> 8);
	return crc;
}

bool ChunkCrc(FILE* file, std::uint64_t pos, std::uint32_t length,
	std::uint32_t& result, unsigned char* stored = nullptr)
{
	if (!Seek(file, pos + 4)) return false;
	unsigned char buffer[65536];
	std::uint64_t left = static_cast<std::uint64_t>(length) + 4;
	std::uint32_t crc = 0xFFFFFFFFu;
	while (left) {
		const std::size_t amount = static_cast<std::size_t>(
			std::min<std::uint64_t>(left, sizeof(buffer)));
		if (std::fread(buffer, 1, amount, file) != amount) return false;
		crc = CrcUpdate(crc, buffer, amount);
		left -= amount;
	}
	result = crc ^ 0xFFFFFFFFu;
	// The CRC field follows the chunk data. Read it sequentially while the
	// stream is already positioned there, avoiding a seek for every chunk.
	return !stored || std::fread(stored, 1, 4, file) == 4;
}

File OpenUnique(const std::wstring& preferred, std::wstring& actual)
{
	const std::wstring fitted = safeexport::detail::FitComponentName(preferred);
	const std::size_t dot = fitted.find_last_of(L'.');
	for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
		std::wstring path = fitted;
		if (attempt) {
			wchar_t suffix[24] = {};
#ifdef _WIN32
			swprintf_s(suffix, sizeof(suffix)/sizeof(suffix[0]), L".run%06u", attempt);
#else
			std::swprintf(suffix, sizeof(suffix)/sizeof(suffix[0]), L".run%06u", attempt);
#endif
			path.insert(dot == std::wstring::npos ? path.size() : dot, suffix);
		}
		int error = 0;
		File f = Open(path, L"wbx", &error);
		if (f) { actual = path; return f; }
		if (error != EEXIST) break;
	}
	return File(nullptr, &std::fclose);
}

bool CopyRange(FILE* input, const std::wstring& wanted,
	std::uint64_t start, std::uint64_t end, std::wstring& written)
{
	return end > start && safeexport::CopyRange(input, start,
		end - start, wanted, written);
}

Inspection Parse(FILE* file, std::uint64_t start, std::uint64_t size,
	bool crcChecks)
{
	Inspection r;
	unsigned char signature[8] = {}, h[8] = {}, data[13] = {};
	if (size < start || size - start < 33 ||
		!ReadAt(file, start, signature, sizeof(signature)) ||
		std::memcmp(signature, kSignature, sizeof(signature)) != 0)
		return r;
	if (!ReadAt(file, start + 8, h, sizeof(h)) ||
		U32(h) != 13 || !Type(h, "IHDR") ||
		!ReadAt(file, start + 16, data, sizeof(data)) || !ValidHeader(data))
		return r;
	r.pngHeader = true;
	r.width = U32(data);
	r.height = U32(data + 4);
	std::uint64_t pos = start + 8;
	std::uint64_t lastEnd = pos;
	bool sawIdat = false;
	bool sawAnimation = false;
	bool seenAnimationControl = false;
	bool seenFrameControl = false;
	std::uint32_t nextSequence = 0;
	for (std::uint64_t count = 0; pos < size; ++count) {
        // Remember the old parser's exact boundary only as a range-overflow
        // fallback. Normal recovery continues through every remaining chunk.
        if (count == 1000000) r.legacyLimitPrefixBytes = lastEnd - start;
		// The first IHDR header was validated above; do not read it twice.
		if (size - pos < sizeof(h)) {
            // Keep the surviving end of an incomplete next chunk as evidence.
            // Never fabricate a CRC or silently discard source bytes.
            if (count) {
                r.repairPrefixBytes = lastEnd - start;
                r.completePrefixBytes = lastEnd - start;
                lastEnd = size;
                r.truncatedChunk = true;
            }
            break;
        }
        if (count != 0 && !ReadAt(file, pos, h, sizeof(h))) break;
		const std::uint32_t length = U32(h);
		const std::uint64_t chunkBytes = static_cast<std::uint64_t>(length) + 12;
		if (length > 0x7FFFFFFF || !TypeLooksValid(h)) {
			if (r.errorOffset == UINT64_MAX) r.errorOffset = pos - start;
			break;
		}
        if (chunkBytes > size - pos) {
            // The chunk header is credible but its payload/CRC was cut off.
            // Preserve all available bytes, including the first partial IDAT.
            r.errorOffset = pos - start;
            r.truncatedChunk = true;
            r.completePrefixBytes = lastEnd - start;
            lastEnd = size;
            if (Type(h, "IDAT") && size - pos > 8) r.hasImageData = true;
            break;
        }
		if (count == 0 && (!Type(h, "IHDR") || length != 13)) break;
		if (count > 0 && Type(h, "IHDR")) {
			r.errorOffset = pos - start;
			break;
		}
		if (crcChecks) {
			std::uint32_t crc = 0;
			unsigned char stored[4] = {};
			if (!ChunkCrc(file, pos, length, crc, stored)) break;
			if (crc != U32(stored)) {
				++r.crcErrors;
				if (Type(h, "fdAT")) ++r.animationDataCrcErrors;
				if (r.errorOffset == UINT64_MAX) r.errorOffset = pos - start;
				r.corrections.push_back({pos + 8 + length - start, crc, U32(stored)});
			}
		}
		if (Type(h, "acTL") && !sawIdat) {
			if (length == 8 && !seenAnimationControl) {
				unsigned char animationData[8] = {};
				if (!ReadAt(file, pos + 8, animationData, sizeof(animationData))) break;
				r.declaredFrames = U32(animationData);
				seenAnimationControl = true;
				sawAnimation = true;
				if (r.declaredFrames == 0) r.apngSequenceOk = false;
			} else {
				r.apngSequenceOk = false;
			}
		}
		if (Type(h, "IDAT")) { sawIdat = true; r.hasImageData = true; }
		if (Type(h, "fcTL") || Type(h, "fdAT")) {
			if ((Type(h, "fcTL") && length != 26) ||
				(Type(h, "fdAT") && length < 4)) r.apngSequenceOk = false;
			else {
				unsigned char frameData[26] = {};
				const std::size_t needed = Type(h, "fcTL") ? 26 : 4;
				if (!ReadAt(file, pos + 8, frameData, needed)) break;
				if (U32(frameData) != nextSequence) r.apngSequenceOk = false;
				++nextSequence;
				if (Type(h, "fcTL")) {
					++r.frames;
					seenFrameControl = true;
					const std::uint32_t width = U32(frameData + 4);
					const std::uint32_t height = U32(frameData + 8);
					const std::uint32_t x = U32(frameData + 12);
					const std::uint32_t y = U32(frameData + 16);
					if (!width || !height || width > r.width || height > r.height ||
						x > r.width - width || y > r.height - height ||
						frameData[24] > 2 || frameData[25] > 1)
						r.apngSequenceOk = false;
				} else if (!seenFrameControl) {
					r.apngSequenceOk = false;
				}
			}
			if (!seenAnimationControl) r.apngSequenceOk = false;
		}
		++r.chunks;
		lastEnd = pos + chunkBytes;
		if (Type(h, "IEND")) {
			if (length == 0 && sawIdat) r.complete = true;
			else r.errorOffset = pos - start;
			break;
		}
		pos = lastEnd;
	}
	r.animated = sawAnimation;
	if (r.animated && r.frames != r.declaredFrames)
		r.apngSequenceOk = false;
	r.bytes = lastEnd - start;
	// Never consume a terabyte-scale disk image to salvage an indefinite tail.
	if (!r.complete && r.bytes > kMaxPartialBytes) r.bytes = kMaxPartialBytes;
    if (r.repairPrefixBytes > r.bytes) r.repairPrefixBytes = 0;
	if (!r.hasImageData && r.chunks < 2) {
		// Keep even a severely truncated PNG if its IHDR CRC proves that
		// the header is genuine. Otherwise avoid speculative false positives.
		std::uint32_t crc = 0;
		unsigned char stored[4] = {};
		if (!ChunkCrc(file, start + 8, 13, crc, stored) ||
			crc != U32(stored)) {
			r.verdict = "REJECTED_NO_IDAT";
			return r;
		}
		r.verdict = "TRUNCATED_NO_IDAT";
		r.detail = "Genuine PNG header retained; image data is missing";
		return r;
	}
	if (r.complete && r.crcErrors == 0 && r.apngSequenceOk) {
		r.verdict = crcChecks ? "STRUCTURE_OK" : "STRUCTURE_ONLY";
		r.detail = crcChecks ?
			(r.animated ? "APNG chunks and CRC parsed" : "PNG chunks and CRC parsed") :
			"Chunk boundaries parsed; CRC not checked (Automatic Repair disabled)";
	} else if (r.crcErrors) {
		r.verdict = "CRC_ERROR";
		r.detail = "Chunk CRC mismatches; original bytes retained";
	} else if (!r.complete) {
		r.verdict = "TRUNCATED";
		r.detail = "No valid IEND; partial original retained";
	} else {
		r.verdict = "APNG_SEQUENCE_ERROR";
		r.detail = "APNG frame control sequence is inconsistent";
	}
	return r;
}

} // namespace

bool CarveFile(const std::wstring& source, const std::wstring& outputPrefix,
	const std::wstring& reportFile, bool selectPng, bool selectApng,
	bool deepCheck, Statistics& stats, std::vector<Recovered>* exported,
	const modernscan::Index* signatures, std::uint64_t maxExportBytes,
	std::uint64_t minExportBytes)
{
	stats = Statistics();
	File scan = Open(source, L"rb");
	File probe = Open(source, L"rb");
	File report = reportFile.empty() ? File(nullptr, &std::fclose) :
		OpenUnique(reportFile, stats.reportPath);
	if (!scan || !probe || (!reportFile.empty() && !report) ||
		!FileSize(scan.get(), stats.inputBytes)) {
		stats.error = "Cannot open input or per-source PNG report";
		return false;
	}
	if (signatures && signatures->inputBytes != stats.inputBytes)
		signatures = nullptr;
	if (report) std::fprintf(report.get(), "JPEGsnoop PNG/APNG forensic recovery\nInput bytes: %llu\n",
		static_cast<unsigned long long>(stats.inputBytes));
	// Preserve the report header even if a later malformed input triggers a
	// process failure; stdio is otherwise fully buffered for file output.
	if (report && std::fflush(report.get()) != 0) {
		stats.error = "Cannot flush per-source PNG report";
		return false;
	}
	constexpr std::size_t kStep = 1024 * 1024;
	std::vector<unsigned char> window(kStep + 7);
	for (std::uint64_t base = 0; base < stats.inputBytes; base += kStep) {
		if (signatures && !signatures->MayContain(modernscan::Family::Png,
			base, std::min<std::uint64_t>(stats.inputBytes, base + kStep)))
			continue;
		const std::size_t size = static_cast<std::size_t>(
			std::min<std::uint64_t>(window.size(), stats.inputBytes - base));
		if (!ReadAt(scan.get(), base, window.data(), size)) {
			stats.error = "Input read failed";
			return false;
		}
		const std::size_t valid = size >= 8 ? std::min(kStep, size - 7) : 0;
		const unsigned char* cursor = window.data();
		const unsigned char* const end = window.data() + valid;
		while (cursor < end) {
			// CRT memchr uses vectorized CPU paths when available. On binary
			// source blocks without PNG signatures this avoids a per-byte loop.
			const unsigned char* found = static_cast<const unsigned char*>(
				std::memchr(cursor, kSignature[0], end - cursor));
			if (!found) break;
			cursor = found + 1;
			if (std::memcmp(found, kSignature, sizeof(kSignature)) != 0) continue;
			const std::size_t offset = static_cast<std::size_t>(found - window.data());
			const std::uint64_t absolute = base + offset;
			++stats.candidates;
			Inspection info = Parse(probe.get(), absolute, stats.inputBytes, deepCheck);
			if (!info.pngHeader || info.bytes < 33 ||
				info.verdict == "REJECTED_NO_IDAT" ||
				(info.animated && !selectApng) || (!info.animated && !selectPng)) {
				++stats.rejected;
				continue;
			}
            std::uint64_t rangePrefix = 0;
            if (maxExportBytes && info.bytes > maxExportBytes) {
                // Prefer the exact historical boundary when both apply.
                // No fallback is used while the full candidate fits.
                if (info.legacyLimitPrefixBytes &&
                    !modernexport::OutsideRange(info.legacyLimitPrefixBytes,
                        minExportBytes, maxExportBytes))
                    rangePrefix = info.legacyLimitPrefixBytes;
                else if (info.completePrefixBytes &&
                    !modernexport::OutsideRange(info.completePrefixBytes,
                        minExportBytes, maxExportBytes))
                    rangePrefix = info.completePrefixBytes;
            }
            if (rangePrefix >= 33) {
                // Retaining a surviving chunk tail must not remove an export
                // that fitted the user's range before this recovery fix.
                // Reparse the exact old boundary, never an arbitrary byte cap.
                const std::uint64_t fullBytes = info.bytes;
                Inspection prefix = Parse(probe.get(), absolute,
                    absolute + rangePrefix, deepCheck);
                if (prefix.pngHeader && prefix.bytes == rangePrefix &&
                    prefix.verdict != "REJECTED_NO_IDAT") {
                    prefix.verdict = "EXPORT_RANGE_FALLBACK";
                    prefix.detail = "Full candidate exceeds maximum; "
                        "original parser prefix retained, full bytes=" +
                        std::to_string(fullBytes);
                    prefix.complete = false;
                    prefix.truncatedChunk = true;
                    prefix.exportRangeFallback = true;
                    prefix.repairPrefixBytes = 0;
                    prefix.completePrefixBytes = prefix.bytes;
                    info = std::move(prefix);
                    if (report) std::fprintf(report.get(),
                        "EXPORT_RANGE_FALLBACK offset=%llu bytes=%llu full_bytes=%llu max=%llu\n",
                        static_cast<unsigned long long>(absolute),
                        static_cast<unsigned long long>(info.bytes),
                        static_cast<unsigned long long>(fullBytes),
                        static_cast<unsigned long long>(maxExportBytes));
                }
            }
			if (modernexport::OutsideRange(info.bytes, minExportBytes, maxExportBytes)) {
				++stats.skippedSize;
				if (report) std::fprintf(report.get(),
					"SKIPPED_SIZE_LIMIT type=%s offset=%llu bytes=%llu min=%llu max=%llu\n",
					info.animated ? "APNG" : "PNG",
					static_cast<unsigned long long>(absolute),
					static_cast<unsigned long long>(info.bytes),
					static_cast<unsigned long long>(minExportBytes),
					static_cast<unsigned long long>(maxExportBytes));
				continue;
			}
			const unsigned number = static_cast<unsigned>(
				stats.recovered + stats.partial + 1);
			// The first discovered candidate is particularly useful when a
			// user reports an early crash and has no extracted files.
			if (report && stats.recovered == 0 && stats.partial == 0) {
				std::fprintf(report.get(), "First candidate offset=%llu type=%s\n",
					static_cast<unsigned long long>(absolute),
					info.animated ? "APNG" : "PNG");
				if (std::fflush(report.get()) != 0) {
					stats.error = "Cannot flush PNG candidate report";
					return false;
				}
			}
			wchar_t suffix[80] = {};
#ifdef _WIN32
			swprintf_s(suffix, sizeof(suffix)/sizeof(suffix[0]),
				L".%ls.export.%06u%ls.png", info.animated ? L"apng" : L"png",
				number, info.complete ? L"" : L".partial");
#else
			std::swprintf(suffix, sizeof(suffix)/sizeof(suffix[0]),
				L".%ls.export.%06u%ls.png", info.animated ? L"apng" : L"png",
				number, info.complete ? L"" : L".partial");
#endif
			std::wstring path;
			if (!CopyRange(probe.get(), outputPrefix + suffix,
				absolute, absolute + info.bytes, path)) {
				stats.error = "Cannot write original extracted PNG";
				return false;
			}
			stats.exportedBytes += info.bytes;
			if (info.complete) ++stats.recovered;
			else ++stats.partial;
			if (report) std::fprintf(report.get(), "%s offset=%llu bytes=%llu size=%ux%u chunks=%u frames=%u crc_errors=%u verdict=%s\n",
				info.animated ? "APNG" : "PNG",
				static_cast<unsigned long long>(absolute),
				static_cast<unsigned long long>(info.bytes),
				info.width, info.height, info.chunks, info.frames,
				info.crcErrors, info.verdict.c_str());
			if (exported) exported->push_back({path, std::move(info)});
		}
	}
	if (report) std::fprintf(report.get(), "Candidates=%llu Rejected=%llu Complete=%llu Partial=%llu\n",
		static_cast<unsigned long long>(stats.candidates),
		static_cast<unsigned long long>(stats.rejected),
		static_cast<unsigned long long>(stats.recovered),
		static_cast<unsigned long long>(stats.partial));
	if (report && stats.skippedSize) std::fprintf(report.get(),
		"SkippedBySizeLimit=%llu\n", static_cast<unsigned long long>(stats.skippedSize));
	return !report || std::fflush(report.get()) == 0;
}

#ifndef JPEGSNOOP_NATIVE_VERIFICATION
#ifdef _WIN32
namespace {
// A Batch worker checks many PNGs in sequence. Keep its COM apartment, WIC
// factory and bounded scanline buffer alive for the lifetime of that thread.
// The decoder, frame and converter are still created per image: their state
// must never be shared between distinct exported files or worker threads.
struct PngWicThreadState {
	HRESULT initialized;
	IWICImagingFactory* factory = nullptr;
	std::vector<BYTE> pixels;

	PngWicThreadState() : initialized(::CoInitializeEx(NULL, COINIT_MULTITHREADED)) {}
	~PngWicThreadState() {
		if (factory) factory->Release();
		if (SUCCEEDED(initialized)) ::CoUninitialize();
	}
	IWICImagingFactory* Factory() {
		if (!factory && (SUCCEEDED(initialized) || initialized == RPC_E_CHANGED_MODE))
			::CoCreateInstance(CLSID_WICImagingFactory, NULL,
				CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&factory));
		return factory;
	}
};

PngWicThreadState& WicThreadState()
{
	static thread_local PngWicThreadState state;
	return state;
}
} // namespace
#endif
#endif

#ifdef JPEGSNOOP_NATIVE_VERIFICATION
static mediaapp::MediaProof VerifyNativePng(const std::wstring& file,
        mediaapp::MediaRequest request, std::string& detail)
{
    const auto proof=mediaapp::VerifyMedia(file,request);
    detail=proof.evidence.complete() ? "All PNG images decoded natively" : proof.Status();
    return proof;
}
#endif

bool VerifyDefaultImage(const std::wstring& file, unsigned width,
	unsigned height, std::string& detail,
    [[maybe_unused]] jpegsnoop::app::admission::RasterMemo* repeated)
{
#ifdef JPEGSNOOP_NATIVE_VERIFICATION
    mediaapp::MediaRequest request{mediaapp::ValidationRoute::png,width,height};
    request.repeated=repeated;
    return VerifyNativePng(file,request,detail).evidence.complete();
#else
#ifdef _WIN32
	PngWicThreadState& context = WicThreadState();
	IWICImagingFactory* factory = context.Factory();
	IWICBitmapDecoder* decoder = nullptr;
	IWICBitmapFrameDecode* frame = nullptr;
	IWICFormatConverter* converter = nullptr;
	bool okay = false;
	do {
		if (!factory) break;
		if (FAILED(factory->CreateDecoderFromFilename(file.c_str(), NULL,
			GENERIC_READ, WICDecodeMetadataCacheOnDemand, &decoder))) break;
		if (FAILED(decoder->GetFrame(0, &frame))) break;
		UINT w = 0, h = 0;
		if (FAILED(frame->GetSize(&w, &h)) || w != width || h != height) break;
		if (FAILED(factory->CreateFormatConverter(&converter))) break;
		if (FAILED(converter->Initialize(frame, GUID_WICPixelFormat32bppBGRA,
			WICBitmapDitherTypeNone, NULL, 0, WICBitmapPaletteTypeCustom))) break;
		const std::uint64_t stride64 = static_cast<std::uint64_t>(w) * 4;
		if (!stride64 || stride64 > 8ULL * 1024 * 1024) break;
		const UINT stride = static_cast<UINT>(stride64);
		// Never allocate 8 MiB just to decode a tiny image. The number of
		// CopyPixels calls and the decoded bytes remain exactly the same.
		const UINT rows = std::min(h,
			std::max(1u, (8u * 1024u * 1024u) / stride));
		context.pixels.resize(static_cast<std::size_t>(stride) * rows);
		okay = true;
		for (UINT y = 0; y < h; y += rows) {
			const UINT count = std::min(rows, h - y);
			WICRect rect = {0, static_cast<INT>(y), static_cast<INT>(w), static_cast<INT>(count)};
			if (FAILED(converter->CopyPixels(&rect, stride, stride * count,
				context.pixels.data()))) {
				okay = false;
				break;
			}
		}
	} while (false);
	if (converter) converter->Release();
	if (frame) frame->Release();
	if (decoder) decoder->Release();
	detail = okay ? "WIC default image fully decoded" : "WIC default image decode failed/unsupported";
	return okay;
#else
	(void)file; (void)width; (void)height;
	detail = "STRUCTURE_ONLY (Windows WIC unavailable)";
	return true;
#endif
#endif
}

bool AttemptRepair(const Recovered& original, const std::wstring& outputPrefix,
	RepairResult& result, std::uint64_t maxExportBytes,
	std::uint64_t minExportBytes, modernrepair::Observer verification,
    modernrepair::Destination destination, const std::wstring* previousOutput)
{
	result = RepairResult();
	const Inspection& initial = original.inspection;
    if (initial.exportRangeFallback) {
        result.detail = "Export-range fallback keeps the original prefix; repair not attempted";
        return true;
    }
	const bool fixCrc = initial.crcErrors != 0;
	const bool addIend = !initial.complete && initial.hasImageData &&
        (!initial.truncatedChunk || initial.repairPrefixBytes != 0);
    // A partial next-chunk header is kept in the original. A separate repair
    // may use only complete preceding chunks, then must pass Parse and pixel verification.
    const std::uint64_t repairBytes = addIend && initial.repairPrefixBytes ?
        initial.repairPrefixBytes : initial.bytes;
	if ((!fixCrc && !addIend) || !initial.pngHeader ||
		(initial.animated && !initial.apngSequenceOk)) return true;
	if (initial.animationDataCrcErrors) {
		// Rewriting a damaged fdAT CRC
		// would conceal potentially corrupt animation pixels. Leave it alone.
		result.status = "UNSUPPORTED";
		result.detail = "APNG frame payload CRC is damaged; full frame decode unavailable";
		return true;
	}
	const std::uint64_t repairExtra = addIend ? 12 : 0;
	if (modernexport::BelowMinimumAfterAppend(repairBytes, repairExtra,
		minExportBytes)) {
		result.status = "SKIPPED_SIZE_LIMIT";
		result.detail = "Repaired PNG/APNG would fall below the minimum export size";
		return true;
	}
	if (maxExportBytes && (repairBytes > maxExportBytes ||
		repairExtra > maxExportBytes - repairBytes)) {
		result.status = "SKIPPED_SIZE_LIMIT";
		result.detail = "Repaired PNG/APNG would exceed the batch export limit";
		return true;
	}
    const auto stageStart = modernjpeg::PerfClock::now();
	File source = Open(original.path, L"rb");
	std::uint64_t bytes = 0;
	if (!source || !FileSize(source.get(), bytes) || bytes != initial.bytes) {
		result.status = "IO_ERROR";
		result.detail = "Extracted source length changed";
		return false;
	}
    std::wstring wanted = outputPrefix +
        (addIend ? L".iend.export.png" : L".crc.export.png");
    // No image filename is published before patching and full verification.
    // A crash can leave only an identifiable .writing file, plus the raw export.
    std::wstring candidatePath;
    safeexport::detail::TemporaryCleanup cleanup(candidatePath);
    const auto patch = [&](FILE* candidate) {
        for (const auto& correction : initial.corrections) {
            unsigned char crc[4];
            Put32(crc, correction.calculated);
            if (correction.offset > repairBytes || repairBytes - correction.offset < sizeof(crc) ||
                !Seek(candidate, correction.offset) ||
                std::fwrite(crc, 1, sizeof(crc), candidate) != sizeof(crc)) return false;
        }
        return !addIend || (Seek(candidate, repairBytes) &&
            std::fwrite(kIend, 1, sizeof(kIend), candidate) == sizeof(kIend));
    };
    if (!safeexport::detail::WritePrivateRange(source.get(), 0, repairBytes, wanted,
                                                candidatePath, cleanup, nullptr, patch,
                                                destination ? previousOutput : nullptr)) {
        result.status = "IO_ERROR";
        result.detail = "Unable to create, patch or close private repair candidate";
        return false;
    }
    result.stageMs=modernjpeg::ElapsedMilliseconds(stageStart);
    const auto verifyStart = modernjpeg::PerfClock::now();
	File proof = Open(candidatePath, L"rb");
	std::uint64_t candidateBytes = 0;
	Inspection verified;
	if (proof && FileSize(proof.get(), candidateBytes))
		verified = Parse(proof.get(), 0, candidateBytes, true);
	proof.reset();
	if (!verified.complete || verified.bytes!=candidateBytes || verified.crcErrors ||
		!verified.apngSequenceOk || verified.width != initial.width ||
		verified.height != initial.height) {
		result.status = "UNVERIFIED";
        result.verifyMs=modernjpeg::ElapsedMilliseconds(verifyStart);
		result.detail = "Repair did not pass PNG/APNG structural checks";
		return true;
	}
	std::string decode;
    bool salvaged=false;
#ifdef JPEGSNOOP_NATIVE_VERIFICATION
    mediaapp::MediaRequest request{mediaapp::ValidationRoute::png,initial.width,initial.height};
    request.bytes=candidateBytes;
    if (!initial.animated && !verified.animated) {
        if (addIend) request.pngReview=mediaapp::MediaRequest::PngReview::appendedEnd;
        else if (initial.complete && candidateBytes==initial.bytes && initial.crcErrors==1 &&
                 initial.corrections.size()==1)
            request.pngReview=mediaapp::MediaRequest::PngReview::correctedCrc;
    }
    const auto pixels=VerifyNativePng(candidatePath,request,decode);
    const bool accepted=pixels.evidence.complete();
    if (!accepted && pixels.pngPrefixSamples) {
        salvaged=true;
        result.prefixSamples=pixels.pngPrefixSamples;
    }
    if (!accepted && !salvaged && !addIend && initial.complete && candidateBytes==initial.bytes &&
        initial.crcErrors==1 && initial.corrections.size()==1 &&
        verified.animated==initial.animated && verified.declaredFrames==initial.declaredFrames) {
        const auto& change=initial.corrections.front();
        salvaged=mediaapp::CheckPngDamage(candidatePath,candidateBytes,initial.width,initial.height,
            initial.declaredFrames,change.offset,change.previous);
    }
#else
    const bool accepted = VerifyDefaultImage(candidatePath, initial.width, initial.height, decode);
#endif
#if defined(_WIN32) || defined(JPEGSNOOP_NATIVE_VERIFICATION)
    verification.Emit(initial.animated ? "APNG" : "PNG", modernrepair::Phase::candidate, original.path,
        candidatePath, accepted ? "DECODE_OK" : "DECODE_FAILED");
#else
    verification.Emit(initial.animated ? "APNG" : "PNG", modernrepair::Phase::candidate, original.path,
        candidatePath, "STRUCTURE_ONLY");
#endif
    result.verifyMs=modernjpeg::ElapsedMilliseconds(verifyStart);
	if (!accepted && !salvaged) {
		result.status = "UNVERIFIED";
		result.detail = decode;
		return true;
	}
    modernjpeg::ScopedMilliseconds publishTimer(result.publishMs);
    if (destination) {
        const auto grade = accepted ? modernrepair::Grade::verified :
            modernrepair::Coverage(result.prefixSamples, std::uint64_t(initial.width)*initial.height);
        wanted = destination(wanted, grade);
#ifdef _WIN32
        safeexport::detail::StageClosedRepair(candidatePath, wanted);
#endif
    }
    std::wstring published;
    const auto fitted = safeexport::detail::FitComponentName(wanted);
    for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
        const std::wstring target = safeexport::detail::CandidateName(fitted, attempt);
        bool exists = false;
        if (safeexport::detail::Publish(candidatePath, target, exists)) {
            cleanup.owned = false;
            published = target;
            break;
        }
        if (!exists) break;
    }
    if (published.empty()) {
        result.status = "IO_ERROR";
        result.detail = "Unable to publish verified PNG/APNG repair";
        return false;
    }
	result.status = salvaged ? "SALVAGED" : "REPAIRED";
	result.method = fixCrc ? "FIX_CHUNK_CRC" : "APPEND_IEND";
	if (fixCrc && addIend) result.method = "FIX_CHUNK_CRC+APPEND_IEND";
	result.outputPath = published;
	result.defaultImageDecoded = accepted;
#ifdef JPEGSNOOP_NATIVE_VERIFICATION
    if (result.prefixSamples) {
        result.detail="Damaged PNG retained for review. Pixels in complete pass rows: "+
            std::to_string(result.prefixSamples)+" of "+
            std::to_string(std::uint64_t(initial.width)*initial.height)+". Full verification failed";
    } else result.detail=salvaged ?
        "Single damaged IDAT byte confirmed. All frames checked privately. Export retains Adler mismatch" : decode;
#else
	result.detail = initial.animated ?
		"APNG structure checked; WIC verified default frame only" : decode;
#endif
    if (repairBytes < initial.bytes) {
        result.detail += "; short incomplete next-chunk header excluded from repair; "
            "all original bytes retained in raw export";
    }
	return true;
}

} // namespace modernpng
