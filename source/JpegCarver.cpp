// JPEGsnoop Modern - 64-bit streaming JPEG search and recovery.
// Copyright (C) 2026 JPEGsnoop Modern contributors.
// Licensed under GPL-2.0-or-later (same as the upstream JPEGsnoop project).
#include "JpegCarver.h"
#include "JpegPerformance.h"

#include <algorithm>
#include <cerrno>
#include <cstdio>
#include <cwchar>
#include <cstring>
#include <limits>
#include <memory>
#include <vector>

#if defined(_MSC_VER)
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
	const std::size_t dot = preferred.find_last_of(L'.');
	for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
		std::wstring candidate = preferred;
		if (attempt) {
			wchar_t suffix[24] = {};
#if defined(_WIN32)
			swprintf_s(suffix, sizeof(suffix)/sizeof(suffix[0]), L".run%06u", attempt);
#else
			std::swprintf(suffix, sizeof(suffix)/sizeof(suffix[0]), L".run%06u", attempt);
#endif
			candidate.insert(dot == std::wstring::npos ? candidate.size() : dot, suffix);
		}
		int failure = 0;
		File file = OpenFile(candidate, L"wbx", &failure);
		if (file) { selected = candidate; return file; }
		if (failure != EEXIST) break;
	}
	return File(nullptr, &std::fclose);
}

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

enum class Quality { Invalid, Complete, Incomplete };

struct Image {
	Quality quality = Quality::Invalid;
	std::uint64_t end = 0;    // exclusive file offset
	unsigned width = 0;
	unsigned height = 0;
	unsigned segments = 0;
	unsigned scans = 0;
};

bool IsFrameMarker(int marker)
{
	return (marker >= 0xC0 && marker <= 0xCF && marker != 0xC4 && marker != 0xC8 && marker != 0xCC);
}

Image ParseImage(Reader& rd, std::uint64_t start)
{
	Image image;
	if (!rd.Seek(start) || rd.Read() != 0xFF || rd.Read() != 0xD8)
		return image;
	bool hasSof = false;
	bool inScan = false;
	std::uint64_t entropyStart = 0;
	while (rd.Pos() < rd.Size()) {
		int marker = -1;
		if (inScan) {
			// JPEG byte stuffing (FF 00) and RSTn markers are not boundaries.
			while (rd.Pos() < rd.Size()) {
				const int c = rd.Read();
				if (c < 0) break;
				if (c != 0xFF) continue;
				const std::uint64_t ffPos = rd.Pos() - 1;
				int next = rd.Read();
				while (next == 0xFF) next = rd.Read();
				if (next < 0) break;
				if (next == 0x00 || (next >= 0xD0 && next <= 0xD7))
					continue;
				if (next == 0xD8) { // A new JPEG begins before the previous EOI.
					image.quality = Quality::Incomplete;
					image.end = ffPos;
					return image;
				}
				if (next == 0xD9) {
					image.quality = Quality::Complete;
					image.end = rd.Pos();
					return image;
				}
				marker = next;
				break;
			}
			if (marker < 0) break;
		} else {
			if (rd.Read() != 0xFF) return image;
			marker = rd.Read();
			while (marker == 0xFF) marker = rd.Read();
		}
		if (marker < 0) break;
		if (marker == 0xD9) {
			if (hasSof && image.scans) {
				image.quality = Quality::Complete;
				image.end = rd.Pos();
			}
			return image;
		}
		if (marker == 0xD8 || marker == 0x00 || marker == 0x01 ||
			(marker >= 0xD0 && marker <= 0xD7))
			return image;
		if (++image.segments > 16384) return image;
		const int length = rd.Read16();
		if (length < 2 || rd.Pos() + static_cast<unsigned>(length - 2) > rd.Size())
			break;
		const std::uint64_t segmentEnd = rd.Pos() + static_cast<unsigned>(length - 2);
		if (IsFrameMarker(marker)) {
			if (length < 8) return image;
			const int precision = rd.Read();
			const int height = rd.Read16();
			const int width = rd.Read16();
			if (precision < 2 || precision > 16 || width <= 0 || height <= 0)
				return image;
			image.width = static_cast<unsigned>(width);
			image.height = static_cast<unsigned>(height);
			hasSof = true;
		}
		if (marker == 0xDA) {
			if (!hasSof || length < 6) return image;
			++image.scans;
			inScan = true;
			entropyStart = segmentEnd;
		}
		if (!rd.Seek(segmentEnd)) return image;
	}
	// Only retain a truncated segment if it had a credible SOF, SOS and data.
	if (hasSof && image.scans && rd.Size() > entropyStart + 32) {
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
	std::uint64_t begin, std::uint64_t end, std::wstring& actualOutput)
{
	if (!SeekTo(source, begin)) return false;
	File target = OpenUniqueFile(output, actualOutput);
	if (!target) return false;
	std::vector<unsigned char> buffer(1024 * 1024);
	while (begin < end) {
		const std::size_t amount = static_cast<std::size_t>(std::min<std::uint64_t>(buffer.size(), end - begin));
		if (std::fread(buffer.data(), 1, amount, source) != amount ||
			std::fwrite(buffer.data(), 1, amount, target.get()) != amount)
			return false;
		begin += amount;
	}
	return std::fflush(target.get()) == 0;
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
	std::uint64_t maxJpegBytes)
{
	stats = Statistics();
	ScopedMilliseconds totalTimer(stats.totalMs);
	File scan = OpenFile(source, L"rb");
	File probe = OpenFile(source, L"rb");
	File report = OpenUniqueFile(reportFile, stats.reportPath);
	if (!scan || !probe || !report) {
		stats.error = L"Cannot open source or recovery report";
		return false;
	}
	if (!FileSize(scan.get(), stats.inputBytes)) {
		stats.error = L"Cannot determine 64-bit source length";
		return false;
	}
	if (signatures && signatures->inputBytes != stats.inputBytes)
		signatures = nullptr; // The source changed; preserve exhaustive behavior.
	stats.avx2 = HasAvx2();
	std::fprintf(report.get(), "JPEGsnoop Modern 64-bit JPEG recovery\nInput size: %llu bytes\nCPU scan: %s\n",
		static_cast<unsigned long long>(stats.inputBytes), stats.avx2 ? "AVX2" : "SSE2/scalar");
	Reader reader(probe.get(), stats.inputBytes);
	const std::size_t chunkSize = 1024 * 1024;
	std::vector<unsigned char> buffer(chunkSize + 2);
	std::uint64_t base = 0;
	while (base < stats.inputBytes) {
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
			readOk = SeekTo(scan.get(), base) &&
				std::fread(buffer.data(), 1, amount, scan.get()) == amount;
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
				const std::uint64_t offset = base + pos;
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
					// A missing EOI in a multi-terabyte disk image must not
					// silently consume the entire destination volume.
					const std::uint64_t partialLimit = 8ULL * 1024 * 1024 * 1024;
					const bool capped = !complete && image.end - offset > partialLimit;
					if (capped) image.end = offset + partialLimit;
					if (maxJpegBytes && image.end - offset > maxJpegBytes) {
						++stats.skippedSize;
						std::fprintf(report.get(),
							"SKIPPED_JPG_SIZE_LIMIT start=%llu bytes=%llu limit=%llu\n",
							static_cast<unsigned long long>(offset),
							static_cast<unsigned long long>(image.end - offset),
							static_cast<unsigned long long>(maxJpegBytes));
						++pos;
						continue; // Continue seeking JPEGs; never write a truncated copy.
					}
					const unsigned number = static_cast<unsigned>(stats.recovered + stats.incomplete + 1);
					wchar_t suffix[64] = {};
#if defined(_WIN32)
					swprintf_s(suffix, sizeof(suffix)/sizeof(suffix[0]),
						L".%06u%ls.jpg", number, complete ? L"" : L".partial");
#else
					std::swprintf(suffix, sizeof(suffix)/sizeof(suffix[0]), L".%06u%ls.jpg", number, complete ? L"" : L".partial");
#endif
					const std::wstring dest = outputPrefix + suffix;
					std::wstring actualDestination;
					bool copied = false;
					{
						ScopedMilliseconds copyTimer(stats.copyMs);
						copied = CopyRange(probe.get(), dest, offset, image.end, actualDestination);
					}
					if (!copied) {
						stats.error = L"Cannot write recovered JPEG";
						return false;
					}
					stats.exportedBytes += image.end - offset;
					if (exportedPaths)
						exportedPaths->push_back(actualDestination);
					if (complete) ++stats.recovered;
					else ++stats.incomplete;
					std::fprintf(report.get(), "%s start=%llu end=%llu bytes=%llu size=%ux%u segments=%u scans=%u\n",
						complete ? "EOI_FOUND_NOT_PIXEL_VERIFIED" :
						(capped ? "TRUNCATED_CAPPED_8G" : "TRUNCATED"),
						static_cast<unsigned long long>(offset),
						static_cast<unsigned long long>(image.end),
						static_cast<unsigned long long>(image.end - offset),
						image.width, image.height, image.segments, image.scans);
				}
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
	std::fprintf(report.get(), "Candidates=%llu Rejected=%llu Complete=%llu Truncated=%llu\n",
		static_cast<unsigned long long>(stats.candidates),
		static_cast<unsigned long long>(stats.rejected),
		static_cast<unsigned long long>(stats.recovered),
		static_cast<unsigned long long>(stats.incomplete));
	if (stats.skippedSize)
		std::fprintf(report.get(), "JPEGsSkippedBySizeLimit=%llu\n",
			static_cast<unsigned long long>(stats.skippedSize));
	return std::fflush(report.get()) == 0;
}

} // namespace modernjpeg
