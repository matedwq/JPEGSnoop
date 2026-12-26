// JPEGsnoop Modern - 64-bit streaming JPEG search and recovery.
// Copyright (C) 2026 JPEGsnoop Modern contributors.
// Licensed under GPL-2.0-or-later (same as the upstream JPEGsnoop project).
#include "JpegCarver.h"
#include "ExportSizeRange.h"
#include "JpegPerformance.h"
#include "SafeExport.h"

#include <algorithm>
#include <cerrno>
#include <cstdarg>
#include <cstdio>
#include <cwchar>
#include <cstring>
#include <limits>
#include <memory>
#include <vector>

#if defined(_MSC_VER) && defined(_M_X64)
#include <intrin.h>
#include <emmintrin.h>
extern "C" std::size_t JpegFindFFAvx2(const unsigned char*, std::size_t, std::size_t);
#endif

namespace modernjpeg {
namespace {

using File = std::unique_ptr<FILE, int(*)(FILE*)>;

File OpenFile(const std::wstring& path, const wchar_t* mode, int* error = nullptr)
{
	FILE* file = nullptr;
#if defined(_WIN32)
	const errno_t failure = _wfopen_s(&file, path.c_str(), mode);
	if (error) *error = static_cast<int>(failure);
#else
	const std::string narrow(path.begin(), path.end());
	const std::wstring wmode(mode);
	const std::string nmode(wmode.begin(), wmode.end());
	file = std::fopen(narrow.c_str(), nmode.c_str());
	if (error) *error = file ? 0 : errno;
#endif
	return File(file, &std::fclose);
}

// Exclusive creation: no existing recovered file or report is ever truncated.
// When processing the same source again, retain every new output as .run000001,
// .run000002, ... immediately before the extension.
File OpenUniqueFile(const std::wstring& preferred, std::wstring& selected)
{
	const std::wstring wanted = safeexport::detail::FitComponentName(preferred);
	const std::size_t dot = wanted.find_last_of(L'.');
	const std::size_t slash = wanted.find_last_of(L"\\/");
	for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
		std::wstring candidate = wanted;
		if (attempt) {
			wchar_t suffix[24] = {};
#if defined(_WIN32)
			swprintf_s(suffix, sizeof(suffix)/sizeof(suffix[0]), L".run%06u", attempt);
#else
			std::swprintf(suffix, sizeof(suffix)/sizeof(suffix[0]), L".run%06u", attempt);
#endif
			candidate.insert(dot == std::wstring::npos ||
				(slash != std::wstring::npos && dot < slash) ? candidate.size() : dot, suffix);
		}
		int failure = 0;
		File file = OpenFile(candidate, L"wbx", &failure);
		if (file) { selected = candidate; return file; }
		if (failure != EEXIST) break;
	}
	return File(nullptr, &std::fclose);
}

// Diagnostic output is optional: unavailable reports must not discard photos.
class RecoveryReport {
public:
	RecoveryReport(const std::wstring& path, Statistics& stats)
		: file_(OpenUniqueFile(path, stats.reportPath)), stats_(stats) {
		if (!file_) stats_.reportError = L"Cannot create recovery report; image extraction continued";
	}
	~RecoveryReport() { Finish(); }
	void Write(const char* format, ...) {
		if (!file_) return;
		va_list args;
		va_start(args, format);
		const int result = std::vfprintf(file_.get(), format, args);
		va_end(args);
		if (result < 0) {
			stats_.reportError = L"Cannot write recovery report; image extraction continued";
			file_.reset();
		}
	}
	void Finish() {
		if (!file_) return;
		const bool flushed = std::fflush(file_.get()) == 0;
		FILE* handle = file_.release();
		const bool closed = std::fclose(handle) == 0;
		if (!flushed || !closed)
			stats_.reportError = L"Cannot finish recovery report; extracted images were retained";
	}
private:
	File file_;
	Statistics& stats_;
};

bool SeekTo(FILE* file, std::uint64_t offset)
{
	if (offset > static_cast<std::uint64_t>(std::numeric_limits<std::int64_t>::max()))
		return false;
#if defined(_WIN32)
	return _fseeki64(file, static_cast<__int64>(offset), SEEK_SET) == 0;
#else
	return fseeko(file, static_cast<off_t>(offset), SEEK_SET) == 0;
#endif
}

bool FileSize(FILE* file, std::uint64_t& size)
{
#if defined(_WIN32)
	if (_fseeki64(file, 0, SEEK_END) != 0)
		return false;
	const __int64 value = _ftelli64(file);
#else
	if (fseeko(file, 0, SEEK_END) != 0)
		return false;
	const off_t value = ftello(file);
#endif
	if (value < 0)
		return false;
	size = static_cast<std::uint64_t>(value);
	return SeekTo(file, 0);
}

class Reader {
public:
	Reader(FILE* file, std::uint64_t size)
		: file_(file), size_(size), pos_(0), start_(0), count_(0) {}
	bool Seek(std::uint64_t pos) {
		if (pos > size_) return false;
		pos_ = pos;
		return true;
	}
	std::uint64_t Pos() const { return pos_; }
	std::uint64_t Size() const { return size_; }
	int Read() {
		if (pos_ >= size_) return -1;
		if (pos_ < start_ || pos_ - start_ >= count_) {
			if (!SeekTo(file_, pos_)) return -1;
			start_ = pos_;
			count_ = std::fread(buffer_, 1, sizeof(buffer_), file_);
			if (!count_) return -1;
		}
		return buffer_[static_cast<std::size_t>(pos_++ - start_)];
	}
	// Match the scalar Read loop exactly: consume through the first FF,
	// leaving its following byte to the unchanged marker parser. Search only
	// initialized bytes in the current cache, including short final reads.
	bool SkipToFF() {
		while (pos_ < size_) {
			if (pos_ < start_ || pos_ - start_ >= count_) {
				const int first = Read();
				if (first < 0) return false;
				if (first == 0xFF) return true;
				continue;
			}
			const std::size_t relative = static_cast<std::size_t>(pos_ - start_);
			const unsigned char* begin = buffer_ + relative;
			// Dense FF00/RST data needs no library call for an immediate hit.
			if (*begin == 0xFF) { ++pos_; return true; }
			const std::size_t available = static_cast<std::size_t>(
				std::min<std::uint64_t>(count_ - relative, size_ - pos_));
			const void* found = std::memchr(begin + 1, 0xFF, available - 1);
			if (found) {
				pos_ += static_cast<const unsigned char*>(found) - begin + 1;
				return true;
			}
			pos_ += available;
		}
		return false;
	}
	int Read16() {
		const int hi = Read();
		const int lo = Read();
		return hi < 0 || lo < 0 ? -1 : (hi << 8) | lo;
	}
private:
	FILE* file_;
	std::uint64_t size_, pos_, start_;
	std::size_t count_;
	unsigned char buffer_[64 * 1024];
};

enum class Quality { Invalid, Complete, Incomplete, Dubious };

struct Image {
	Quality quality = Quality::Invalid;
	std::uint64_t end = 0;    // exclusive file offset
	std::uint64_t boundedEnd = 0; // Optional prefix; never replaces end.
	unsigned width = 0;
	unsigned height = 0;
	unsigned segments = 0;
	unsigned scans = 0;
};

bool IsFrameMarker(int marker)
{
	return (marker >= 0xC0 && marker <= 0xCF && marker != 0xC4 && marker != 0xC8 && marker != 0xCC);
}

bool CredibleBetweenScans(int marker)
{
	return marker == 0xC4 || marker == 0xCC || marker == 0xDA ||
		marker == 0xDB || marker == 0xDC || marker == 0xDD;
}

Image ParseImage(Reader& rd, std::uint64_t start)
{
	Image image;
	if (!rd.Seek(start) || rd.Read() != 0xFF || rd.Read() != 0xD8)
		return image;
	bool hasSof = false;
	bool inScan = false;
	std::uint64_t entropyStart = 0;
	const auto rememberBound = [&](std::uint64_t boundary) {
		if (!image.boundedEnd && hasSof && image.scans &&
			boundary > entropyStart && boundary - start > 32)
			image.boundedEnd = boundary;
	};
	// Structural damage after a frame/scan must not silently discard the
	// original. Keep it explicitly dubious, independently of decoder support.
	const auto damaged = [&](std::uint64_t boundary) {
		rememberBound(boundary);
		if (hasSof && image.scans && rd.Size() > entropyStart) {
			image.quality = Quality::Dubious;
			image.end = rd.Size();
			// Retain the previous tolerant parser's raw span: after a bad
			// transition, stop at EOI or the next SOI rather than swallowing
			// unrelated trailing data and then failing an export size bound.
			while (rd.Pos() < rd.Size()) {
				const int c = rd.Read();
				if (c < 0) break;
				if (c != 0xFF && !rd.SkipToFF()) break;
				const std::uint64_t ffPos = rd.Pos() - 1;
				int next = rd.Read();
				while (next == 0xFF) next = rd.Read();
				if (next == 0xD9) { image.end = rd.Pos(); break; }
				if (next == 0xD8) { image.end = ffPos; break; }
				if (next < 0) break;
			}
		}
		return image;
	};
	while (rd.Pos() < rd.Size()) {
		std::uint64_t markerOffset = rd.Pos();
		int marker = -1;
		if (inScan) {
			while (rd.Pos() < rd.Size()) {
				const int c = rd.Read();
				if (c < 0) break;
				if (c != 0xFF && !rd.SkipToFF()) break;
				const std::uint64_t ffPos = rd.Pos() - 1;
				int next = rd.Read();
				while (next == 0xFF) next = rd.Read();
				if (next < 0) break;
				if (next == 0x00 || (next >= 0xD0 && next <= 0xD7)) continue;
				if (next == 0x01) continue; // TEM has no length or payload.
				if (next == 0xD8) {
					image.quality = Quality::Incomplete;
					image.end = ffPos;
					return image;
				}
				if (next == 0xD9) {
					image.quality = image.height ? Quality::Complete : Quality::Dubious;
					image.end = rd.Pos();
					return image;
				}
				marker = next;
				markerOffset = ffPos;
				if (!CredibleBetweenScans(marker)) rememberBound(ffPos);
				break;
			}
			if (marker < 0) break;
			inScan = false;
		} else {
			if (rd.Read() != 0xFF) return damaged(markerOffset);
			marker = rd.Read();
			while (marker == 0xFF) marker = rd.Read();
		}
		if (marker < 0) break;
		if (marker == 0xD9) {
			if (hasSof && image.scans) {
				image.quality = image.height ? Quality::Complete : Quality::Dubious;
				image.end = rd.Pos();
			}
			return image;
		}
		if (marker == 0x01) continue;
		if (marker == 0xD8 && hasSof && image.scans) {
			image.quality = Quality::Incomplete;
			image.end = markerOffset;
			return image;
		}
		if (marker == 0xD8 || marker == 0x00 || (marker >= 0xD0 && marker <= 0xD7))
			return damaged(markerOffset);
		// Every length-bearing segment advances the reader by at least two
		// bytes. Do not reject valid metadata solely for an arbitrary count.
		if (image.segments != (std::numeric_limits<unsigned>::max)()) ++image.segments;
		const int length = rd.Read16();
		if (length < 2 || static_cast<std::uint64_t>(length - 2) > rd.Size() - rd.Pos()) {
			rememberBound(markerOffset);
			break;
		}
		const std::uint64_t segmentEnd = rd.Pos() + static_cast<unsigned>(length - 2);
		if (IsFrameMarker(marker)) {
			if (length < 8) return damaged(markerOffset);
			const int precision = rd.Read();
			const int height = rd.Read16();
			const int width = rd.Read16();
			if (precision < 2 || precision > 16 || width <= 0 || height < 0)
				return damaged(markerOffset);
			image.width = static_cast<unsigned>(width);
			image.height = static_cast<unsigned>(height);
			hasSof = true; // A zero height may be supplied later by DNL.
		}
		if (marker == 0xDC && hasSof && length == 4) {
			const int height = rd.Read16();
			if (height > 0) image.height = static_cast<unsigned>(height);
			// DNL occurs within the first entropy-coded scan.
			inScan = image.scans != 0;
		}
		if (marker == 0xDA) {
			if (!hasSof || length < 6) return damaged(markerOffset);
			++image.scans;
			inScan = true;
			entropyStart = segmentEnd;
		}
		if (!rd.Seek(segmentEnd)) return damaged(markerOffset);
	}
	// A short entropy payload can be a real small photo. Keep its bytes;
	// verification and repair operate on separate copies after extraction.
	if (hasSof && image.scans && rd.Size() > entropyStart) {
		image.quality = Quality::Incomplete;
		image.end = rd.Size();
	}
	return image;
}

std::size_t FindNextFF(const unsigned char* data, std::size_t size,
	std::size_t begin, bool avx2)
{
#if defined(_MSC_VER) && defined(_M_X64)
	if (avx2) return JpegFindFFAvx2(data, size, begin);
	const __m128i ff = _mm_set1_epi8(static_cast<char>(0xFF));
	std::size_t pos = begin;
	for (; pos + 16 <= size; pos += 16) {
		const __m128i block = _mm_loadu_si128(
			reinterpret_cast<const __m128i*>(data + pos));
		const unsigned mask = static_cast<unsigned>(_mm_movemask_epi8(_mm_cmpeq_epi8(block, ff)));
		if (mask) {
			unsigned long index;
			_BitScanForward(&index, mask);
			return pos + index;
		}
	}
	begin = pos;
#else
	(void)avx2;
#endif
	const void* found = std::memchr(data + begin, 0xFF, size - begin);
	return found ? static_cast<const unsigned char*>(found) - data : size;
}

bool CopyRange(FILE* source, const std::wstring& output,
	std::uint64_t begin, std::uint64_t end, std::wstring& actualOutput,
	safeexport::Failure& failure)
{
	return end > begin && safeexport::CopyRange(source, begin,
		end - begin, output, actualOutput, &failure);
}

} // namespace

bool HasAvx2()
{
#if defined(_MSC_VER) && defined(_M_X64)
	int cpu[4] = {};
	__cpuid(cpu, 1);
	if (!(cpu[2] & (1 << 27)) || !(cpu[2] & (1 << 28))) return false;
	if ((_xgetbv(0) & 0x6) != 0x6) return false;
	__cpuidex(cpu, 7, 0);
	return (cpu[1] & (1 << 5)) != 0;
#else
	return false;
#endif
}

bool RecoverFile(const std::wstring& source, const std::wstring& outputPrefix,
	const std::wstring& reportFile, Statistics& stats,
	std::vector<std::wstring>* exportedPaths,
	const modernscan::Index* signatures,
	std::uint64_t maxJpegBytes, std::uint64_t minJpegBytes)
{
	stats = Statistics();
	ScopedMilliseconds totalTimer(stats.totalMs);
	File probe = OpenFile(source, L"rb");
	if (!probe) {
		stats.error = L"Cannot open source for recovery";
		return false;
	}
	if (!FileSize(probe.get(), stats.inputBytes)) {
		stats.error = L"Cannot determine 64-bit source length";
		return false;
	}
	// Scanning, parser refills, and export copying each seek explicitly.
	// Their independent memory buffers do not require independent FILEs.
	// One input + report + temporary export stays below the default CRT
	// stream limit with all 128 batch workers active (3 * 128, not 4 * 128).
	if (signatures && signatures->inputBytes != stats.inputBytes)
		signatures = nullptr; // The source changed; preserve exhaustive behavior.
	RecoveryReport report(reportFile, stats);
	stats.avx2 = HasAvx2();
	report.Write("JPEGsnoop Modern 64-bit JPEG recovery\nInput size: %llu bytes\nCPU scan: %s\n",
		static_cast<unsigned long long>(stats.inputBytes), stats.avx2 ? "AVX2" : "SSE2/scalar");
	Reader reader(probe.get(), stats.inputBytes);
	const auto recoverBounded = [&](std::uint64_t offset, const Image& image) {
		if (image.quality == Quality::Complete || image.boundedEnd <= offset + 32 ||
			image.boundedEnd >= image.end)
			return true;
		const std::uint64_t bytes = image.boundedEnd - offset;
		if (modernexport::OutsideRange(bytes, minJpegBytes, maxJpegBytes)) {
			++stats.boundedSkippedSize;
			return true;
		}
		// A separate sequence keeps every pre-b8 primary filename unchanged,
		// including when an oversized primary is skipped but its prefix fits.
		const unsigned number = static_cast<unsigned>(stats.bounded + stats.boundedFailed + 1);
		wchar_t suffix[64] = {};
		std::swprintf(suffix, sizeof(suffix)/sizeof(suffix[0]),
			L".%06u.partial.bounded.jpg", number);
		std::wstring actualDestination;
		safeexport::Failure failure;
		bool copied = false;
		{
			ScopedMilliseconds copyTimer(stats.copyMs);
			copied = CopyRange(probe.get(), outputPrefix + suffix,
				offset, image.boundedEnd, actualDestination, failure);
		}
		if (!copied) {
			++stats.boundedFailed;
			stats.error = L"Cannot write additional bounded JPEG; search continued: " +
				safeexport::DescribeFailure(failure);
			report.Write("BOUNDED_WRITE_FAILED start=%llu end=%llu bytes=%llu\n",
				static_cast<unsigned long long>(offset),
				static_cast<unsigned long long>(image.boundedEnd),
				static_cast<unsigned long long>(bytes));
			report.Write("EXPORT_IO_FAILURE stage=%s errno=%d dos_error=%lu win32_error=%lu offset=%llu requested=%llu actual=%llu\n",
				failure.stage.c_str(), failure.error, failure.dosError, failure.win32Error,
				static_cast<unsigned long long>(failure.offset),
				static_cast<unsigned long long>(failure.requested),
				static_cast<unsigned long long>(failure.actual));
			return true;
		}
		++stats.bounded;
		++stats.incomplete;
		stats.exportedBytes += bytes;
		if (exportedPaths) exportedPaths->push_back(actualDestination);
		report.Write("TRUNCATED_BOUNDED start=%llu end=%llu bytes=%llu size=%ux%u segments=%u scans=%u\n",
			static_cast<unsigned long long>(offset),
			static_cast<unsigned long long>(image.boundedEnd),
			static_cast<unsigned long long>(bytes),
			image.width, image.height, image.segments, image.scans);
		return true;
	};
	const auto recoverCandidate = [&](std::uint64_t offset) {
		++stats.candidates;
		Image image;
		{
			ScopedMilliseconds parseTimer(stats.parseMs);
			image = ParseImage(reader, offset);
		}
		if (image.quality == Quality::Invalid || image.end <= offset + 32) {
			++stats.rejected;
		} else {
			stats.maxWidth = std::max(stats.maxWidth, image.width);
			stats.maxHeight = std::max(stats.maxHeight, image.height);
			const bool complete = image.quality == Quality::Complete;
			const bool dubious = image.quality == Quality::Dubious;
			// A missing EOI in a multi-terabyte disk image must not
			// silently consume the entire destination volume.
			const std::uint64_t partialLimit = 8ULL * 1024 * 1024 * 1024;
			const bool capped = !complete && image.end - offset > partialLimit;
			if (capped) image.end = offset + partialLimit;
			if (modernexport::OutsideRange(image.end - offset,
				minJpegBytes, maxJpegBytes)) {
				++stats.skippedSize;
				report.Write(
					"SKIPPED_JPG_SIZE_LIMIT start=%llu bytes=%llu min=%llu max=%llu\n",
					static_cast<unsigned long long>(offset),
					static_cast<unsigned long long>(image.end - offset),
					static_cast<unsigned long long>(minJpegBytes),
					static_cast<unsigned long long>(maxJpegBytes));
				return recoverBounded(offset, image);
			}
			const unsigned number = static_cast<unsigned>(stats.recovered + stats.incomplete - stats.bounded + 1);
			wchar_t suffix[64] = {};
#if defined(_WIN32)
			swprintf_s(suffix, sizeof(suffix)/sizeof(suffix[0]),
				L".%06u%ls.jpg", number, complete ? L"" : (dubious ? L".dubious" : L".partial"));
#else
			std::swprintf(suffix, sizeof(suffix)/sizeof(suffix[0]), L".%06u%ls.jpg", number, complete ? L"" : (dubious ? L".dubious" : L".partial"));
#endif
			const std::wstring dest = outputPrefix + suffix;
			std::wstring actualDestination;
			safeexport::Failure failure;
			bool copied = false;
			{
				ScopedMilliseconds copyTimer(stats.copyMs);
				copied = CopyRange(probe.get(), dest, offset, image.end, actualDestination, failure);
			}
			if (!copied) {
				stats.error = L"Cannot write recovered JPEG: " + safeexport::DescribeFailure(failure);
				report.Write("EXPORT_IO_FAILURE stage=%s errno=%d dos_error=%lu win32_error=%lu offset=%llu requested=%llu actual=%llu\n",
					failure.stage.c_str(), failure.error, failure.dosError, failure.win32Error,
					static_cast<unsigned long long>(failure.offset),
					static_cast<unsigned long long>(failure.requested),
					static_cast<unsigned long long>(failure.actual));
				return false;
			}
			stats.exportedBytes += image.end - offset;
			if (exportedPaths)
				exportedPaths->push_back(actualDestination);
			if (complete) ++stats.recovered;
			else { ++stats.incomplete; if (dubious) ++stats.dubious; }
			report.Write("%s start=%llu end=%llu bytes=%llu size=%ux%u segments=%u scans=%u\n",
				complete ? "EOI_FOUND_NOT_PIXEL_VERIFIED" :
				(capped ? "TRUNCATED_CAPPED_8G" : (dubious ? "DUBIOUS_RAW" : "TRUNCATED")),
				static_cast<unsigned long long>(offset),
				static_cast<unsigned long long>(image.end),
				static_cast<unsigned long long>(image.end - offset),
				image.width, image.height, image.segments, image.scans);
			recoverBounded(offset, image);
		}
		return true;
	};
	const bool exactIndex = signatures &&
		!signatures->saturated[static_cast<unsigned>(modernscan::Family::Jpeg)];
	if (exactIndex) {
		// The shared scanner already enumerated every SOI, including nested
		// photos. Probe exact offsets without rereading occupied 1-MiB blocks.
		for (std::uint64_t offset : signatures->offsets[static_cast<unsigned>(modernscan::Family::Jpeg)])
			if (!recoverCandidate(offset)) return false;
	}
	const std::size_t chunkSize = 1024 * 1024;
	std::vector<unsigned char> buffer(exactIndex ? 0 : chunkSize + 2);
	std::uint64_t base = 0;
	while (!exactIndex && base < stats.inputBytes) {
		if (signatures && !signatures->MayContain(modernscan::Family::Jpeg,
			base, std::min<std::uint64_t>(stats.inputBytes, base + chunkSize))) {
			base += static_cast<std::uint64_t>(chunkSize);
			continue;
		}
		const std::size_t amount = static_cast<std::size_t>(
			std::min<std::uint64_t>(buffer.size(), stats.inputBytes - base));
		bool readOk = false;
		{
			ScopedMilliseconds readTimer(stats.readMs);
			readOk = SeekTo(probe.get(), base) &&
				std::fread(buffer.data(), 1, amount, probe.get()) == amount;
		}
		if (!readOk) {
			stats.error = L"Read error in input stream";
			return false;
		}
		const std::size_t valid = amount >= 3 ? std::min(chunkSize, amount - 2) : 0;
		const PerfClock::time_point scanStart = PerfClock::now();
		const double parseBefore = stats.parseMs;
		const double copyBefore = stats.copyMs;
		std::size_t pos = 0;
		while ((pos = FindNextFF(buffer.data(), valid, pos, stats.avx2)) < valid) {
			if (buffer[pos + 1] == 0xD8 && buffer[pos + 2] == 0xFF) {
				if (!recoverCandidate(base + pos)) return false;
			}
			++pos;
		}
		// The loop's remaining time includes the fast signature search and
		// inexpensive marker-result bookkeeping; timers are NOT placed around
		// every FF byte, which would distort throughput on huge inputs.
		stats.scanMs += std::max(0.0, ElapsedMilliseconds(scanStart) -
			(stats.parseMs - parseBefore) - (stats.copyMs - copyBefore));
		base += static_cast<std::uint64_t>(chunkSize);
	}
	report.Write("Candidates=%llu Rejected=%llu Complete=%llu Truncated=%llu\n",
		static_cast<unsigned long long>(stats.candidates),
		static_cast<unsigned long long>(stats.rejected),
		static_cast<unsigned long long>(stats.recovered),
		static_cast<unsigned long long>(stats.incomplete));
	if (stats.skippedSize)
		report.Write("JPEGsSkippedBySizeLimit=%llu\n",
			static_cast<unsigned long long>(stats.skippedSize));
	if (stats.bounded || stats.boundedSkippedSize || stats.boundedFailed)
		report.Write("BoundedPartialCopies=%llu BoundedSkippedSize=%llu BoundedWriteFailed=%llu\n",
			static_cast<unsigned long long>(stats.bounded),
			static_cast<unsigned long long>(stats.boundedSkippedSize),
			static_cast<unsigned long long>(stats.boundedFailed));
	report.Finish();
	return stats.boundedFailed == 0;
}

} // namespace modernjpeg
