// JPEGsnoop Modern - independent RIFF/WebP forensic carving.
// Container reference: https://developers.google.com/speed/webp/docs/riff_container
// Copyright (C) 2026 JPEGsnoop Modern contributors. GPL-2.0-or-later.
#ifdef JPEGSNOOP_NATIVE_VERIFICATION
#include "native_app/RecoveredMedia.h"
namespace mediaapp=jpegsnoop::app;
#endif
#include "WebpRecovery.h"
#include "ExportSizeRange.h"
#include "SafeExport.h"

#include <algorithm>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <cwchar>
#include <limits>
#include <memory>
#include <vector>

#ifdef WEBP_BUNDLED_CODEC
#include "../third_party/libwebp/include/webp/decode.h"
#include "../third_party/libwebp/include/webp/demux.h"
#endif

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

namespace modernwebp {
namespace {

using File = std::unique_ptr<FILE, int(*)(FILE*)>;
constexpr std::size_t kStep = 1024 * 1024;
constexpr std::uint64_t kMaxRiffFile = 0xFFFFFFFEULL;
constexpr std::uint64_t kMaxPartial = 256ULL * 1024 * 1024;

File Open(const std::wstring& path, const wchar_t* mode, int* error = nullptr)
{
	FILE* file = nullptr;
#ifdef _WIN32
	const errno_t result = _wfopen_s(&file, path.c_str(), mode);
	if (error) *error = static_cast<int>(result);
#else
	const std::string narrow(path.begin(), path.end());
	const std::wstring wmode(mode);
	const std::string m(wmode.begin(), wmode.end());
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

bool Size(FILE* file, std::uint64_t& bytes)
{
#ifdef _WIN32
	if (_fseeki64(file, 0, SEEK_END) != 0) return false;
	const __int64 end = _ftelli64(file);
#else
	if (fseeko(file, 0, SEEK_END) != 0) return false;
	const off_t end = ftello(file);
#endif
	if (end < 0) return false;
	bytes = static_cast<std::uint64_t>(end);
	return Seek(file, 0);
}

bool Read(FILE* file, std::uint64_t offset, unsigned char* buffer, std::size_t len)
{
	return Seek(file, offset) && std::fread(buffer, 1, len, file) == len;
}

std::uint32_t U32(const unsigned char* b)
{
	return static_cast<std::uint32_t>(b[0]) |
		(static_cast<std::uint32_t>(b[1]) << 8) |
		(static_cast<std::uint32_t>(b[2]) << 16) |
		(static_cast<std::uint32_t>(b[3]) << 24);
}

unsigned U24(const unsigned char* b)
{
	return static_cast<unsigned>(b[0]) |
		(static_cast<unsigned>(b[1]) << 8) |
		(static_cast<unsigned>(b[2]) << 16);
}

void Put32(unsigned char* b, std::uint32_t n)
{
	b[0] = static_cast<unsigned char>(n);
	b[1] = static_cast<unsigned char>(n >> 8);
	b[2] = static_cast<unsigned char>(n >> 16);
	b[3] = static_cast<unsigned char>(n >> 24);
}

bool Tag(const unsigned char* header, const char* type)
{
	return std::memcmp(header, type, 4) == 0;
}

bool PrintableTag(const unsigned char* b)
{
	for (unsigned i = 0; i < 4; ++i)
		if (b[i] < 0x20 || b[i] > 0x7e) return false;
	return true;
}

bool ImageDimensions(FILE* file, std::uint64_t payload,
	std::uint32_t length, bool lossless, unsigned& width, unsigned& height)
{
	unsigned char h[10] = {};
	if (lossless) {
		if (length < 5 || !Read(file, payload, h, 5) || h[0] != 0x2f ||
			(h[4] & 0xe0) != 0) return false;
		width = 1u + static_cast<unsigned>(h[1]) +
			(static_cast<unsigned>(h[2] & 0x3f) << 8);
		height = 1u + (static_cast<unsigned>(h[2]) >> 6) +
			(static_cast<unsigned>(h[3]) << 2) +
			(static_cast<unsigned>(h[4] & 0x0f) << 10);
	} else {
		if (length < 10 || !Read(file, payload, h, 10) || (h[0] & 1) ||
			h[3] != 0x9d || h[4] != 0x01 || h[5] != 0x2a) return false;
		width = (static_cast<unsigned>(h[6]) | (static_cast<unsigned>(h[7]) << 8)) & 0x3fff;
		height = (static_cast<unsigned>(h[8]) | (static_cast<unsigned>(h[9]) << 8)) & 0x3fff;
	}
	return width != 0 && height != 0;
}

bool FrameImage(FILE* file, std::uint64_t frameStart, std::uint32_t frameBytes,
	unsigned canvasWidth, unsigned canvasHeight)
{
	if (frameBytes < 16 + 8 + 5) return false;
	unsigned char control[16] = {};
	if (!Read(file, frameStart, control, sizeof(control))) return false;
	const std::uint64_t x = static_cast<std::uint64_t>(U24(control)) * 2;
	const std::uint64_t y = static_cast<std::uint64_t>(U24(control + 3)) * 2;
	const unsigned width = U24(control + 6) + 1;
	const unsigned height = U24(control + 9) + 1;
	if (x + width > canvasWidth || y + height > canvasHeight ||
		(control[15] & 0xfc) != 0) return false;
	const std::uint64_t frameEnd = frameStart + frameBytes;
	std::uint64_t pos = frameStart + sizeof(control);
	bool imageSeen = false;
	for (unsigned steps = 0; steps < 100000 && pos + 8 <= frameEnd; ++steps) {
		unsigned char h[8] = {};
		if (!Read(file, pos, h, sizeof(h)) || !PrintableTag(h)) return false;
		const std::uint32_t n = U32(h + 4);
		const std::uint64_t chunk = static_cast<std::uint64_t>(n) + 8 + (n & 1u);
		if (chunk > frameEnd - pos) return false;
		if (Tag(h, "VP8 ") || Tag(h, "VP8L")) {
			unsigned w = 0, hgt = 0;
			if (!ImageDimensions(file, pos + 8, n, Tag(h, "VP8L"), w, hgt) ||
				w != width || hgt != height || imageSeen) return false;
			imageSeen = true;
		} else if (!Tag(h, "ALPH")) return false;
		pos += chunk;
	}
	return imageSeen && pos == frameEnd;
}

File OpenUnique(const std::wstring& wanted, std::wstring& actual)
{
	const std::size_t dot = wanted.find_last_of(L'.');
	for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
		std::wstring name = wanted;
		if (attempt) {
			wchar_t suffix[24] = {};
#ifdef _WIN32
			swprintf_s(suffix, sizeof(suffix) / sizeof(suffix[0]), L".run%06u", attempt);
#else
			std::swprintf(suffix, sizeof(suffix) / sizeof(suffix[0]), L".run%06u", attempt);
#endif
			name.insert(dot == std::wstring::npos ? name.size() : dot, suffix);
		}
		int error = 0;
		File out = Open(name, L"wbx", &error);
		if (out) { actual = name; return out; }
		if (error != EEXIST) break;
	}
	return File(nullptr, &std::fclose);
}

bool Copy(FILE* source, std::uint64_t from, std::uint64_t bytes,
	const std::wstring& preferred, std::wstring& written)
{
	return safeexport::CopyRange(source, from, bytes, preferred, written);
}

Inspection Parse(FILE* file, std::uint64_t start, std::uint64_t size,
	bool deepCheck)
{
	Inspection r;
	r.sourceOffset = start;
	unsigned char h[16] = {};
	if (start > size || size - start < 25 ||
		!Read(file, start, h, 12) || !Tag(h, "RIFF") ||
		!Tag(h + 8, "WEBP")) return r;
	r.declaredRiffSize = U32(h + 4);
	const std::uint64_t declaredEnd = start + 8 + r.declaredRiffSize;
	// RIFF size is a 32-bit value, even though a source disk may be huge.
	r.webpHeader = true;
	if ((r.declaredRiffSize & 1u) != 0) r.riffLengthMismatch = true;
	const std::uint64_t scanEnd = std::min<std::uint64_t>(size, start + kMaxRiffFile);
	std::uint64_t pos = start + 12;
	bool valid = true;
	bool extended = false;
	bool first = true;
	bool animControl = false;
	bool hasStatic = false;
	bool foundIncomplete = false;
	for (unsigned index = 0; index < 200000; ++index) {
		if (pos == declaredEnd && r.chunks != 0) break;
		if (pos + 8 > scanEnd) {
			// All chunks may have ended exactly at EOF with only the RIFF
			// size field damaged. That is repairable, unlike a cut chunk.
			if (pos < declaredEnd && pos != scanEnd) foundIncomplete = true;
			break;
		}
		if (!Read(file, pos, h, 8) || !PrintableTag(h)) {
			if (pos < declaredEnd) r.riffLengthMismatch = true;
			break;
		}
		const std::uint32_t n = U32(h + 4);
		const std::uint64_t chunkBytes = 8ULL + n + (n & 1u);
		if (first && !(Tag(h, "VP8 ") || Tag(h, "VP8L") || Tag(h, "VP8X"))) {
			r.webpHeader = false;
			return r;
		}
		first = false;
		if (chunkBytes > scanEnd - pos) {
			if ((n & 1u) && r.hasImageData &&
				static_cast<std::uint64_t>(n) + 8 == scanEnd - pos) {
				// The final chunk's payload is complete; only the one-byte
				// RIFF alignment padding is missing at physical EOF.
				r.missingPad = true;
				++r.chunks;
				pos = scanEnd;
				break;
			}
			if ((Tag(h, "VP8 ") && n >= 10) ||
				(Tag(h, "VP8L") && n >= 5)) {
				unsigned w = 0, ht = 0;
				if (ImageDimensions(file, pos + 8, n, Tag(h, "VP8L"), w, ht)) {
					r.hasImageData = true;
					r.width = w; r.height = ht;
				}
			}
			foundIncomplete = true;
			break;
		}
		if (n & 1u) {
			unsigned char padding = 0;
			if (!Read(file, pos + 8 + n, &padding, 1)) break;
			if (padding != 0) valid = false;
		}
		if (Tag(h, "VP8X")) {
			unsigned char feature[10] = {};
			if (index != 0 || n != 10 || !Read(file, pos + 8, feature, 10)) {
				valid = false;
			} else {
				extended = true;
				r.animated = (feature[0] & 0x02) != 0;
				r.width = U24(feature + 4) + 1;
				r.height = U24(feature + 7) + 1;
				if ((feature[0] & 0xc1) || feature[1] || feature[2] || feature[3] ||
					static_cast<std::uint64_t>(r.width) * r.height > 0xffffffffULL)
					valid = false;
			}
		} else if (Tag(h, "VP8 ") || Tag(h, "VP8L")) {
			unsigned w = 0, ht = 0;
			if (!ImageDimensions(file, pos + 8, n, Tag(h, "VP8L"), w, ht) ||
				(r.width && (r.width != w || r.height != ht)) || hasStatic || r.animated)
				valid = false;
			else {
				r.width = w; r.height = ht;
				hasStatic = true; r.hasImageData = true;
			}
		} else if (Tag(h, "ANIM")) {
			if (n != 6 || !extended || !r.animated || animControl) valid = false;
			animControl = true;
		} else if (Tag(h, "ANMF")) {
			if (!extended || !r.animated || !animControl ||
				!FrameImage(file, pos + 8, n, r.width, r.height)) valid = false;
			else { ++r.frames; r.hasImageData = true; }
		}
		++r.chunks;
		pos += chunkBytes;
		if (pos > declaredEnd) { r.riffLengthMismatch = true; break; }
		if (!deepCheck && r.chunks > 100000) break;
	}
	if (r.animated && (!animControl || !r.frames)) valid = false;
	if (!r.animated && !hasStatic) valid = false;
	r.containerOk = valid && r.hasImageData;
	r.bytes = pos - start;
	if (foundIncomplete) {
		const std::uint64_t available = scanEnd - start;
		if (r.hasImageData && available <= kMaxPartial) r.bytes = available;
		else if (r.hasImageData && r.bytes < 24) r.bytes = 24;
	}
	if (r.bytes > kMaxRiffFile) r.bytes = kMaxRiffFile;
	r.riffLengthMismatch = r.riffLengthMismatch ||
		(start + r.bytes != declaredEnd);
	r.complete = !foundIncomplete && r.containerOk &&
		!r.riffLengthMismatch && r.bytes >= 25;
	if (foundIncomplete) {
		r.verdict = "TRUNCATED";
		r.detail = "WebP payload is incomplete; original candidate retained";
	} else if (!r.containerOk) {
		r.verdict = "STRUCTURE_ERROR";
		r.detail = "WebP frame or chunk structure is inconsistent";
	} else if (r.riffLengthMismatch) {
		r.verdict = "RIFF_LENGTH_ERROR";
		r.detail = "Chunk boundary and declared RIFF size differ";
	} else {
		r.verdict = deepCheck ? "STRUCTURE_OK" : "STRUCTURE_ONLY";
		r.detail = "RIFF and WebP image/frame headers parsed";
	}
	return r;
}

} // anonymous namespace

bool CarveFile(const std::wstring& source, const std::wstring& outputPrefix,
	const std::wstring& reportFile, bool deepCheck, Statistics& stats,
	std::vector<Recovered>* exported,
	const modernscan::Index* signatures, std::uint64_t maxExportBytes,
	std::uint64_t minExportBytes)
{
	stats = Statistics();
	File stream = Open(source, L"rb");
	File probe = Open(source, L"rb");
	File report = reportFile.empty() ? File(nullptr, &std::fclose) :
		OpenUnique(reportFile, stats.reportPath);
	if (!stream || !probe || (!reportFile.empty() && !report) ||
		!Size(stream.get(), stats.inputBytes)) {
		stats.error = "Cannot read input or create per-input WebP report";
		return false;
	}
	if (signatures && signatures->inputBytes != stats.inputBytes)
		signatures = nullptr;
	if (report) std::fprintf(report.get(), "JPEGsnoop WebP forensic recovery\nInput bytes: %llu\n",
		static_cast<unsigned long long>(stats.inputBytes));
	if (report && std::fflush(report.get()) != 0) return false;
	std::vector<unsigned char> window(kStep + 11);
	for (std::uint64_t base = 0; base < stats.inputBytes; base += kStep) {
		if (signatures && !signatures->MayContain(modernscan::Family::Webp,
			base, std::min<std::uint64_t>(stats.inputBytes, base + kStep)))
			continue;
		const std::size_t length = static_cast<std::size_t>(
			std::min<std::uint64_t>(window.size(), stats.inputBytes - base));
		if (!Read(stream.get(), base, window.data(), length)) {
			stats.error = "WebP scan input read failure";
			return false;
		}
		const std::size_t valid = length >= 12 ?
			std::min<std::size_t>(kStep, length - 11) : 0;
		const unsigned char* cursor = window.data();
		const unsigned char* end = window.data() + valid;
		while (cursor < end) {
			const unsigned char* found = static_cast<const unsigned char*>(
				std::memchr(cursor, 'R', end - cursor));
			if (!found) break;
			cursor = found + 1;
			if (std::memcmp(found, "RIFF", 4) != 0 ||
				std::memcmp(found + 8, "WEBP", 4) != 0) continue;
			const std::uint64_t absolute = base + (found - window.data());
			++stats.candidates;
			Inspection info = Parse(probe.get(), absolute, stats.inputBytes, deepCheck);
			if (!info.webpHeader || info.bytes < 24 || !info.hasImageData) {
				++stats.rejected;
				continue;
			}
			if (modernexport::OutsideRange(info.bytes, minExportBytes, maxExportBytes)) {
				++stats.skippedSize;
				if (report) std::fprintf(report.get(),
					"SKIPPED_SIZE_LIMIT type=WEBP offset=%llu bytes=%llu min=%llu max=%llu\n",
					static_cast<unsigned long long>(absolute),
					static_cast<unsigned long long>(info.bytes),
					static_cast<unsigned long long>(minExportBytes),
					static_cast<unsigned long long>(maxExportBytes));
				continue;
			}
			if (report && stats.recovered + stats.partial == 0) {
				std::fprintf(report.get(), "First candidate offset=%llu\n",
					static_cast<unsigned long long>(absolute));
				if (std::fflush(report.get()) != 0) return false;
			}
			const unsigned number = static_cast<unsigned>(
				stats.recovered + stats.partial + 1);
			wchar_t suffix[96] = {};
#ifdef _WIN32
			swprintf_s(suffix, sizeof(suffix) / sizeof(suffix[0]),
				L".%ls.export.%06u%ls.webp", info.animated ? L"animated" : L"webp",
				number, info.complete ? L"" : L".partial");
#else
			std::swprintf(suffix, sizeof(suffix) / sizeof(suffix[0]),
				L".%ls.export.%06u%ls.webp", info.animated ? L"animated" : L"webp",
				number, info.complete ? L"" : L".partial");
#endif
			std::wstring saved;
			if (!Copy(probe.get(), absolute, info.bytes, outputPrefix + suffix, saved)) {
				stats.error = "Failed to write the original WebP candidate";
				return false;
			}
			stats.exportedBytes += info.bytes;
			if (info.complete) ++stats.recovered;
			else ++stats.partial;
			if (report) std::fprintf(report.get(), "%s offset=%llu bytes=%llu %ux%u frames=%u chunks=%u verdict=%s declared=%u\n",
				info.animated ? "ANIMATED_WEBP" : "WEBP",
				static_cast<unsigned long long>(absolute),
				static_cast<unsigned long long>(info.bytes), info.width, info.height,
				info.frames, info.chunks, info.verdict.c_str(), info.declaredRiffSize);
			if (exported) exported->push_back({saved, std::move(info)});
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

std::string VerifyImage(const std::wstring& path, unsigned width,
	unsigned height, bool animated, unsigned expectedFrames,
    [[maybe_unused]] jpegsnoop::app::admission::RasterMemo* repeated)
{
#ifdef JPEGSNOOP_NATIVE_VERIFICATION
    mediaapp::MediaRequest request{mediaapp::ValidationRoute::webp,width,height,expectedFrames,animated};
    request.repeated=repeated;
    return mediaapp::VerifyMedia(path,request).Status();
#else
#ifdef WEBP_BUNDLED_CODEC
	File source = Open(path, L"rb");
	std::uint64_t bytes = 0;
	if (!source || !Size(source.get(), bytes)) return "DECODE_FAILED";
	// Avoid unbounded allocations when running 128 parallel workers. Carving
	// always keeps the original, even if a giant image exceeds this decode cap.
	constexpr std::uint64_t kMaxInput = 1024ULL * 1024 * 1024;
	constexpr std::uint64_t kMaxPixels = 1024ULL * 1024 * 1024;
	if (bytes > kMaxInput || !width || !height ||
		static_cast<std::uint64_t>(width) * height * 4 > kMaxPixels)
		return "DECODE_SKIPPED_SIZE";
	std::vector<std::uint8_t> encoded(static_cast<std::size_t>(bytes));
	if (encoded.empty() || std::fread(encoded.data(), 1, encoded.size(),
		source.get()) != encoded.size()) return "DECODE_FAILED";
	WebPBitstreamFeatures features = {};
	if (WebPGetFeatures(encoded.data(), encoded.size(), &features) != VP8_STATUS_OK ||
		features.width != static_cast<int>(width) ||
		features.height != static_cast<int>(height) ||
		static_cast<bool>(features.has_animation) != animated)
		return "DECODE_FAILED";
	if (animated) {
		WebPData data = {};
		data.bytes = encoded.data();
		data.size = encoded.size();
		WebPAnimDecoderOptions options = {};
		if (!WebPAnimDecoderOptionsInit(&options)) return "DECODE_FAILED";
		options.color_mode = MODE_RGBA;
		WebPAnimDecoder* decoder = WebPAnimDecoderNew(&data, &options);
		if (!decoder) return "DECODE_FAILED";
		WebPAnimInfo info = {};
		bool okay = WebPAnimDecoderGetInfo(decoder, &info) != 0 &&
			info.canvas_width == width && info.canvas_height == height &&
			(!expectedFrames || info.frame_count == expectedFrames);
		unsigned count = 0;
		while (okay && WebPAnimDecoderHasMoreFrames(decoder)) {
			std::uint8_t* decoded = nullptr;
			int timestamp = 0;
			if (!WebPAnimDecoderGetNext(decoder, &decoded, &timestamp) || !decoded) {
				okay = false;
				break;
			}
			++count;
			if (count > 100000 || (expectedFrames && count > expectedFrames)) {
				okay = false;
				break;
			}
		}
		WebPAnimDecoderDelete(decoder);
		return okay && count && (!expectedFrames || count == expectedFrames) ?
			"DECODE_OK" : "DECODE_FAILED";
	}
	const std::uint64_t stride64 = static_cast<std::uint64_t>(width) * 4;
	const std::uint64_t pixelBytes = stride64 * height;
	if (stride64 > std::numeric_limits<int>::max()) return "DECODE_SKIPPED_SIZE";
	std::vector<std::uint8_t> pixels(static_cast<std::size_t>(pixelBytes));
	return WebPDecodeRGBAInto(encoded.data(), encoded.size(), pixels.data(),
		pixels.size(), static_cast<int>(stride64)) ? "DECODE_OK" : "DECODE_FAILED";
#elif defined(_WIN32)
	const HRESULT initialized = ::CoInitializeEx(NULL, COINIT_MULTITHREADED);
	const bool uninitialize = SUCCEEDED(initialized);
	IWICImagingFactory* factory = nullptr;
	IWICBitmapDecoder* decoder = nullptr;
	IWICBitmapFrameDecode* frame = nullptr;
	IWICFormatConverter* converter = nullptr;
	std::string status = "DECODE_FAILED";
	do {
		if (FAILED(::CoCreateInstance(CLSID_WICImagingFactory, NULL,
			CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&factory)))) break;
		const HRESULT create = factory->CreateDecoderFromFilename(path.c_str(), NULL,
			GENERIC_READ, WICDecodeMetadataCacheOnDemand, &decoder);
		if (create == WINCODEC_ERR_COMPONENTNOTFOUND ||
			create == WINCODEC_ERR_UNKNOWNIMAGEFORMAT) {
			status = "CODEC_UNAVAILABLE";
			break;
		}
		if (FAILED(create)) break;
		if (FAILED(decoder->GetFrame(0, &frame))) break;
		UINT w = 0, h = 0;
		if (FAILED(frame->GetSize(&w, &h)) || w != width || h != height) break;
		if (FAILED(factory->CreateFormatConverter(&converter))) break;
		if (FAILED(converter->Initialize(frame, GUID_WICPixelFormat32bppBGRA,
			WICBitmapDitherTypeNone, NULL, 0, WICBitmapPaletteTypeCustom))) break;
		const std::uint64_t stride64 = static_cast<std::uint64_t>(w) * 4;
		if (!stride64 || stride64 > 8ULL * 1024 * 1024) break;
		const UINT stride = static_cast<UINT>(stride64);
		const UINT rows = std::max(1u, (8u * 1024u * 1024u) / stride);
		std::vector<BYTE> pixels(static_cast<std::size_t>(stride) * rows);
		bool okay = true;
		for (UINT y = 0; y < h; y += rows) {
			const UINT count = std::min(rows, h - y);
			const WICRect rect = {0, static_cast<INT>(y),
				static_cast<INT>(w), static_cast<INT>(count)};
			if (FAILED(converter->CopyPixels(&rect, stride, stride * count,
				pixels.data()))) { okay = false; break; }
		}
		if (okay) status = "DECODE_OK";
	} while (false);
	if (converter) converter->Release();
	if (frame) frame->Release();
	if (decoder) decoder->Release();
	if (factory) factory->Release();
	if (uninitialize) ::CoUninitialize();
	return status;
#else
	(void)path; (void)width; (void)height;
	return "CODEC_UNAVAILABLE";
#endif
#endif
}

bool AttemptRepair(const Recovered& original, const std::wstring& outputPrefix,
	RepairResult& result, std::uint64_t maxExportBytes,
	std::uint64_t minExportBytes, modernrepair::Observer verification,
    CandidateVerifier verifyPixels, modernrepair::Destination destination)
{
	result = RepairResult();
	const Inspection& info = original.inspection;
	if (!info.webpHeader || !info.hasImageData || !info.containerOk ||
		!info.riffLengthMismatch || info.bytes < 24 ||
		info.bytes + (info.missingPad ? 1 : 0) > kMaxRiffFile)
		return true;
	if (maxExportBytes && (info.bytes > maxExportBytes ||
		(info.missingPad ? 1ULL : 0ULL) > maxExportBytes - info.bytes)) {
		result.status = "SKIPPED_SIZE_LIMIT";
		result.detail = "Repaired WebP would exceed the batch export limit";
		return true;
	}
	if (modernexport::BelowMinimumAfterAppend(info.bytes,
		info.missingPad ? 1ULL : 0ULL, minExportBytes)) {
		result.status = "SKIPPED_SIZE_LIMIT";
		result.detail = "Repaired WebP would fall below the minimum export size";
		return true;
	}
	File source = Open(original.path, L"rb");
	std::uint64_t length = 0;
	if (!source || !Size(source.get(), length) || length != info.bytes) {
		result.status = "IO_ERROR";
		return false;
	}
    const auto wanted = outputPrefix + L".riff_size.export.webp";
    std::wstring candidatePath;
    safeexport::detail::TemporaryCleanup cleanup(candidatePath);
    const auto newLength = length + (info.missingPad ? 1 : 0);
    const auto patch = [&](FILE* file) {
        const unsigned char pad = 0;
        if (info.missingPad && std::fwrite(&pad, 1, 1, file) != 1) return false;
        unsigned char size[4] = {};
        Put32(size, static_cast<std::uint32_t>(newLength - 8));
        return Seek(file, 4) && std::fwrite(size, 1, sizeof(size), file) == sizeof(size);
    };
    if (!safeexport::detail::WritePrivateRange(source.get(), 0, length, wanted,
                                               candidatePath, cleanup, nullptr, patch)) {
        result.status = "IO_ERROR";
        return false;
    }
	File proof = Open(candidatePath, L"rb");
	std::uint64_t finalSize = 0;
	Inspection after;
	if (proof && Size(proof.get(), finalSize))
		after = Parse(proof.get(), 0, finalSize, true);
	proof.reset();
	if (!after.complete || !after.containerOk || after.width != info.width ||
		after.height != info.height || after.animated != info.animated ||
		after.frames != info.frames || after.bytes != newLength || finalSize != newLength) {
		result.status = "UNVERIFIED";
		result.detail = "RIFF size fix failed WebP structural revalidation";
		return true;
	}
    if (verifyPixels) result.pixels = verifyPixels(candidatePath, after);
    // The original decoder remains mandatory on Windows. A positive native
    // failure cannot be overridden by an otherwise permissive decoder.
	std::string decode = VerifyImage(candidatePath, after.width,
		after.height, after.animated, after.frames);
    if (result.pixels == PixelProof::failed) decode = "DECODE_FAILED";
#if !defined(_WIN32) && !defined(WEBP_BUNDLED_CODEC)
    if (result.pixels == PixelProof::complete && decode == "CODEC_UNAVAILABLE") decode = "DECODE_OK";
#endif
    verification.Emit("WEBP", modernrepair::Phase::candidate, original.path, candidatePath, decode.c_str());
    const bool rejected = decode == "DECODE_FAILED";
    result.method = info.missingPad ? "FIX_RIFF_LENGTH+APPEND_PADDING" : "FIX_RIFF_LENGTH";
    if (rejected) {
        result.status = "UNVERIFIED";
        result.detail = "Decoder rejected RIFF size repair";
        if (!destination) return true;
    }
    using G = modernrepair::Grade;
    const auto grade = rejected ? G::unverified :
        decode == "DECODE_OK" ? G::verified : G::structureOnly;
    const auto path = destination ? destination(wanted, grade) : wanted;
    if (!safeexport::detail::PublishRepair(candidatePath, cleanup, path, result.outputPath)) {
        result.status = "IO_ERROR";
        result.detail = "Unable to publish WebP repair";
        return false;
    }
    if (rejected) return true;
    result.status = decode == "DECODE_OK" ? "REPAIRED" : "REPAIRED_STRUCTURE_ONLY";
	result.detail = decode == "DECODE_OK" ?
		"RIFF corrected; decoded image and all animation frames" :
		"RIFF corrected and structurally validated; pixel decode unavailable or skipped";
#if !defined(_WIN32) && !defined(WEBP_BUNDLED_CODEC)
    if (result.pixels == PixelProof::complete)
        result.detail = "RIFF corrected and all frames decoded natively";
#endif
	return true;
}

} // namespace modernwebp
