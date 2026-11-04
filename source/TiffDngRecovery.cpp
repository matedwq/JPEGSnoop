// JPEGsnoop Modern - TIFF / BigTIFF / DNG forensic stream carver.
// References: TIFF 6.0, Adobe DNG 1.7.1, LibTIFF BigTIFF design.
// Copyright (C) 2026 JPEGsnoop Modern contributors. GPL-2.0-or-later.
#include "TiffDngRecovery.h"

#include <algorithm>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <cwchar>
#include <limits>
#include <memory>
#include <set>
#include <vector>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <objbase.h>
#include <wincodec.h>
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "windowscodecs.lib")
#endif

namespace moderntiff {
namespace {

using File = std::unique_ptr<FILE, int(*)(FILE*)>;
constexpr std::size_t kStep = 1024 * 1024;
constexpr std::uint64_t kMaxTiff = 64ULL * 1024 * 1024 * 1024;
constexpr unsigned kMaxIfds = 1024;
constexpr std::uint64_t kMaxEntries = 8192;
constexpr std::uint64_t kMaxArray = 500000;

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

bool FileSize(FILE* file, std::uint64_t& bytes)
{
#ifdef _WIN32
	if (_fseeki64(file, 0, SEEK_END)) return false;
	const __int64 end = _ftelli64(file);
#else
	if (fseeko(file, 0, SEEK_END)) return false;
	const off_t end = ftello(file);
#endif
	if (end < 0) return false;
	bytes = static_cast<std::uint64_t>(end);
	return Seek(file, 0);
}

bool ReadAt(FILE* file, std::uint64_t offset,
	unsigned char* dst, std::size_t bytes)
{
	return Seek(file, offset) && std::fread(dst, 1, bytes, file) == bytes;
}

std::uint64_t Number(const unsigned char* p, unsigned len, bool little)
{
	std::uint64_t result = 0;
	for (unsigned i = 0; i < len; ++i) {
		const unsigned index = little ? len - 1 - i : i;
		result = (result << 8) | p[index];
	}
	return result;
}

unsigned TypeBytes(unsigned type)
{
	switch (type) {
	case 1: case 2: case 6: case 7: return 1;
	case 3: case 8: return 2;
	case 4: case 9: case 11: case 13: return 4;
	case 5: case 10: case 12: case 16: case 17: case 18: return 8;
	default: return 0;
	}
}

bool IntegralType(unsigned type)
{
	return type == 1 || type == 3 || type == 4 || type == 13 ||
		type == 16 || type == 18;
}

struct Reader {
	FILE* file;
	std::uint64_t start;
	std::uint64_t limit;
	bool little;
	bool big;
	Reader(FILE* f, std::uint64_t s, std::uint64_t available,
		bool l, bool b) : file(f), start(s),
		limit(std::min<std::uint64_t>(available, kMaxTiff)), little(l), big(b) {}
	bool Get(std::uint64_t rel, unsigned char* dst, std::size_t len) const {
		return rel <= limit && len <= limit - rel &&
			ReadAt(file, start + rel, dst, len);
	}
	std::uint64_t Num(const unsigned char* b, unsigned width) const {
		return Number(b, width, little);
	}
};

struct Follow {
	std::uint64_t rel;
	std::uint64_t linkRel;
	unsigned linkBytes;
	bool next;
};

void MarkEnd(Inspection& r, std::uint64_t& end,
	std::uint64_t offset, std::uint64_t length, std::uint64_t limit)
{
	if (offset > limit || length > limit - offset) {
		r.otherDamage = true;
		return;
	}
	end = std::max(end, offset + length);
}

bool ReadIntegralArray(const Reader& reader, const unsigned char* entry,
	unsigned type, std::uint64_t count, std::uint64_t bytes,
	std::uint64_t valueOffset, unsigned inlineSize,
	std::vector<std::uint64_t>& output)
{
	if (!IntegralType(type) || count > kMaxArray || !count) return false;
	const unsigned unit = TypeBytes(type);
	if (!unit || count > std::numeric_limits<std::uint64_t>::max() / unit ||
		count * unit != bytes) return false;
	std::vector<unsigned char> raw(static_cast<std::size_t>(bytes));
	if (bytes <= inlineSize) {
		std::memcpy(raw.data(), entry + (reader.big ? 12 : 8), raw.size());
	} else if (!reader.Get(valueOffset, raw.data(), raw.size())) return false;
	output.reserve(static_cast<std::size_t>(count));
	for (std::uint64_t i = 0; i < count; ++i)
		output.push_back(reader.Num(raw.data() + i * unit, unit));
	return true;
}

void AccountSegments(Inspection& r, std::uint64_t& end,
	const std::vector<std::uint64_t>& offsets,
	const std::vector<std::uint64_t>& lengths, std::uint64_t limit)
{
	if (offsets.empty() && lengths.empty()) return;
	if (offsets.empty() || offsets.size() != lengths.size()) {
		r.otherDamage = true;
		return;
	}
	for (std::size_t i = 0; i < offsets.size(); ++i) {
		if (offsets[i] == 0 || lengths[i] == 0) continue;
		if (offsets[i] >= limit) {
			r.otherDamage = true;
			continue;
		}
		if (lengths[i] > limit - offsets[i]) {
			// The input ends inside a referenced strip/tile. Keep every
			// surviving byte as a partial original for forensic examination.
			r.otherDamage = true;
			r.hasImageData = true;
			++r.segments;
			end = std::max(end, limit);
			continue;
		}
		MarkEnd(r, end, offsets[i], lengths[i], limit);
		r.hasImageData = true;
		++r.segments;
	}
}

Inspection Parse(FILE* file, std::uint64_t start, std::uint64_t size,
	bool /*deepCheck*/)
{
	Inspection r;
	r.sourceOffset = start;
	if (start > size || size - start < 8) return r;
	unsigned char header[16] = {};
	if (!ReadAt(file, start, header, 8)) return r;
	if ((header[0] == 'I' && header[1] == 'I')) r.littleEndian = true;
	else if (header[0] == 'M' && header[1] == 'M') r.littleEndian = false;
	else return r;
	const unsigned magic = static_cast<unsigned>(Number(header + 2, 2, r.littleEndian));
	if (magic != 42 && magic != 43) return r;
	r.bigTiff = magic == 43;
	const unsigned headerSize = r.bigTiff ? 16 : 8;
	if (r.bigTiff) {
		if (size - start < 16 || !ReadAt(file, start, header, 16) ||
			Number(header + 4, 2, r.littleEndian) != 8 ||
			Number(header + 6, 2, r.littleEndian) != 0) return r;
	}
	const std::uint64_t firstIfd = Number(header + (r.bigTiff ? 8 : 4),
		r.bigTiff ? 8 : 4, r.littleEndian);
	Reader reader(file, start, size - start, r.littleEndian, r.bigTiff);
	if (firstIfd < headerSize || firstIfd >= reader.limit) return r;
	r.tiffHeader = true;
	std::vector<Follow> pending;
	pending.push_back({firstIfd, 0, 0, false});
	std::set<std::uint64_t> visited;
	std::uint64_t maxEnd = headerSize;
	const unsigned countBytes = r.bigTiff ? 8 : 2;
	const unsigned entryBytes = r.bigTiff ? 20 : 12;
	const unsigned offsetBytes = r.bigTiff ? 8 : 4;
	const unsigned inlineBytes = r.bigTiff ? 8 : 4;
	while (!pending.empty() && r.ifds < kMaxIfds) {
		const Follow job = pending.back();
		pending.pop_back();
		unsigned char countRaw[8] = {};
		const bool duplicate = !visited.insert(job.rel).second;
		const bool countRead = !duplicate && reader.Get(job.rel, countRaw, countBytes);
		const std::uint64_t entries = countRead ? reader.Num(countRaw, countBytes) : 0;
		const bool bound = countRead && entries >= 1 && entries <= kMaxEntries &&
			job.rel <= reader.limit &&
			entries <= (reader.limit - job.rel - countBytes) / entryBytes &&
			(reader.limit - job.rel - countBytes - entries * entryBytes) >= offsetBytes;
		if (!bound) {
			if (job.next && !r.invalidNextIfd) {
				r.invalidNextIfd = true;
				r.brokenNextPointerOffset = job.linkRel;
				r.brokenNextPointerBytes = job.linkBytes;
			} else r.otherDamage = true;
			continue;
		}
		const std::size_t tableLength = static_cast<std::size_t>(
			entries * entryBytes + offsetBytes);
		std::vector<unsigned char> table(tableLength);
		if (!reader.Get(job.rel + countBytes, table.data(), table.size())) {
			r.otherDamage = true;
			continue;
		}
		++r.ifds;
		MarkEnd(r, maxEnd, job.rel,
			countBytes + tableLength, reader.limit);
		std::vector<std::uint64_t> strips, stripSizes, tiles, tileSizes;
		std::uint64_t jpegPos = 0, jpegLength = 0;
		for (std::uint64_t i = 0; i < entries; ++i) {
			const unsigned char* e = table.data() + i * entryBytes;
			const unsigned tag = static_cast<unsigned>(reader.Num(e, 2));
			const unsigned type = static_cast<unsigned>(reader.Num(e + 2, 2));
			const unsigned unit = TypeBytes(type);
			const std::uint64_t count = reader.Num(e + 4, r.bigTiff ? 8 : 4);
			const std::uint64_t offset = reader.Num(e + (r.bigTiff ? 12 : 8), inlineBytes);
			if (!unit || !count) continue;
			if (count > std::numeric_limits<std::uint64_t>::max() / unit) {
				r.otherDamage = true;
				continue;
			}
			const std::uint64_t bytes = count * unit;
			if (bytes > inlineBytes)
				MarkEnd(r, maxEnd, offset, bytes, reader.limit);
			if (tag == 50706 && type == 1 && count == 4) {
				const unsigned char* v = e + (r.bigTiff ? 12 : 8);
				if (v[0] >= 1 && v[0] <= 2) r.dng = true;
			}
			if ((tag == 256 || tag == 257 || tag == 513 || tag == 514) &&
				IntegralType(type) && count == 1) {
				std::vector<std::uint64_t> v;
				if (ReadIntegralArray(reader, e, type, count, bytes, offset,
					inlineBytes, v)) {
					if (tag == 256 && v[0] <= 0xffffffffULL) r.width =
						static_cast<unsigned>(v[0]);
					if (tag == 257 && v[0] <= 0xffffffffULL) r.height =
						static_cast<unsigned>(v[0]);
					if (tag == 513) jpegPos = v[0];
					if (tag == 514) jpegLength = v[0];
				}
			}
			if (tag == 273 || tag == 279 || tag == 324 || tag == 325 ||
				tag == 330 || tag == 34665 || tag == 34853) {
				std::vector<std::uint64_t> v;
				if (!ReadIntegralArray(reader, e, type, count, bytes, offset,
					inlineBytes, v)) {
					r.otherDamage = true;
					continue;
				}
				switch (tag) {
				case 273: strips = std::move(v); break;
				case 279: stripSizes = std::move(v); break;
				case 324: tiles = std::move(v); break;
				case 325: tileSizes = std::move(v); break;
				default:
					for (std::uint64_t rel : v) {
						if (rel) pending.push_back({rel, 0, 0, false});
					}
					break;
				}
			}
		}
		AccountSegments(r, maxEnd, strips, stripSizes, reader.limit);
		AccountSegments(r, maxEnd, tiles, tileSizes, reader.limit);
		if (jpegPos && jpegLength) {
			MarkEnd(r, maxEnd, jpegPos, jpegLength, reader.limit);
			if (jpegPos <= reader.limit && jpegLength <= reader.limit - jpegPos) {
				r.hasImageData = true;
				++r.segments;
			}
		}
		const std::uint64_t linkRelative = job.rel + countBytes + entries * entryBytes;
		const unsigned char* p = table.data() + entries * entryBytes;
		const std::uint64_t next = reader.Num(p, offsetBytes);
		if (next) pending.push_back({next, linkRelative, offsetBytes, true});
	}
	if (!pending.empty()) r.otherDamage = true;
	r.bytes = maxEnd;
	r.complete = r.hasImageData && r.ifds && !r.invalidNextIfd &&
		!r.otherDamage && r.width != 0 && r.height != 0;
	if (r.invalidNextIfd) {
		r.verdict = "BAD_NEXT_IFD";
		r.detail = "Dangling TIFF directory chain pointer; original preserved";
	} else if (r.otherDamage || !r.hasImageData) {
		r.verdict = "STRUCTURE_ERROR";
		r.detail = "Damaged IFD, referenced data or image segment";
	} else if (r.complete) {
		r.verdict = "STRUCTURE_OK";
		r.detail = r.dng ? "DNG IFD, subdirectories and pixel spans parsed" :
			"TIFF IFD and image strips/tiles parsed";
	} else {
		r.verdict = "PARTIAL";
		r.detail = "Some metadata or image dimensions are missing";
	}
	return r;
}

File OpenUnique(const std::wstring& wanted, std::wstring& actual)
{
	const std::size_t dot = wanted.find_last_of(L'.');
	for (unsigned attempt = 0; attempt < 1000000; ++attempt) {
		std::wstring path = wanted;
		if (attempt) {
			wchar_t suffix[24] = {};
#ifdef _WIN32
			swprintf_s(suffix, sizeof(suffix) / sizeof(suffix[0]), L".run%06u", attempt);
#else
			std::swprintf(suffix, sizeof(suffix) / sizeof(suffix[0]), L".run%06u", attempt);
#endif
			path.insert(dot == std::wstring::npos ? path.size() : dot, suffix);
		}
		int error = 0;
		File stream = Open(path, L"wbx", &error);
		if (stream) { actual = path; return stream; }
		if (error != EEXIST) break;
	}
	return File(nullptr, &std::fclose);
}

bool Copy(FILE* source, std::uint64_t from, std::uint64_t length,
	const std::wstring& desired, std::wstring& written)
{
	if (!Seek(source, from)) return false;
	File out = OpenUnique(desired, written);
	if (!out) return false;
	// Heap only: the batch worker stack must remain small.
	std::vector<unsigned char> buffer(kStep);
	while (length) {
		const std::size_t n = static_cast<std::size_t>(
			std::min<std::uint64_t>(length, buffer.size()));
		if (std::fread(buffer.data(), 1, n, source) != n ||
			std::fwrite(buffer.data(), 1, n, out.get()) != n) return false;
		length -= n;
	}
	return std::fflush(out.get()) == 0;
}

bool Remove(const std::wstring& path)
{
#ifdef _WIN32
	return _wremove(path.c_str()) == 0;
#else
	return std::remove(std::string(path.begin(), path.end()).c_str()) == 0;
#endif
}

} // anonymous namespace

bool CarveFile(const std::wstring& input, const std::wstring& outputPrefixTiff,
	const std::wstring& outputPrefixDng, const std::wstring& reportFile,
	bool selectTiff, bool selectDng, bool deepCheck, Statistics& stats,
	std::vector<Recovered>* exported,
	const modernscan::Index* signatures, std::uint64_t maxExportBytes)
{
	stats = Statistics();
	File scan = Open(input, L"rb");
	File probe = Open(input, L"rb");
	File report = reportFile.empty() ? File(nullptr, &std::fclose) :
		OpenUnique(reportFile, stats.reportPath);
	if (!scan || !probe || (!reportFile.empty() && !report) ||
		!FileSize(scan.get(), stats.inputBytes)) {
		stats.error = "Cannot open input or output TIFF/DNG report";
		return false;
	}
	if (signatures && signatures->inputBytes != stats.inputBytes)
		signatures = nullptr;
	if (report) std::fprintf(report.get(), "JPEGsnoop TIFF/DNG recovery\nInput bytes: %llu\n",
		static_cast<unsigned long long>(stats.inputBytes));
	if (report && std::fflush(report.get()) != 0) return false;
	std::vector<unsigned char> window(kStep + 15);
	for (std::uint64_t base = 0; base < stats.inputBytes; base += kStep) {
		if (signatures && !signatures->MayContain(modernscan::Family::Tiff,
			base, std::min<std::uint64_t>(stats.inputBytes, base + kStep)))
			continue;
		const std::size_t length = static_cast<std::size_t>(
			std::min<std::uint64_t>(window.size(), stats.inputBytes - base));
		if (!ReadAt(scan.get(), base, window.data(), length)) {
			stats.error = "Input read failed";
			return false;
		}
		const std::size_t valid = length >= 8 ?
			std::min<std::size_t>(kStep,
				length == window.size() ? length - 15 : length - 7) : 0;
		for (std::size_t i = 0; i < valid; ++i) {
			const unsigned char* b = window.data() + i;
			if (!((b[0] == 'I' && b[1] == 'I') ||
				(b[0] == 'M' && b[1] == 'M'))) continue;
			if (!((b[0] == 'I' && b[2] == 42 && b[3] == 0) ||
				(b[0] == 'I' && b[2] == 43 && b[3] == 0) ||
				(b[0] == 'M' && b[2] == 0 && (b[3] == 42 || b[3] == 43))))
				continue;
			const std::uint64_t offset = base + i;
			++stats.candidates;
			Inspection info = Parse(probe.get(), offset, stats.inputBytes, deepCheck);
			if (!info.tiffHeader || info.bytes < 8 ||
				(!info.hasImageData && !info.dng) ||
				(info.dng ? !selectDng : !selectTiff)) {
				++stats.rejected;
				continue;
			}
			if (maxExportBytes && info.bytes > maxExportBytes) {
				++stats.skippedSize;
				if (report) std::fprintf(report.get(),
					"SKIPPED_SIZE_LIMIT type=%s offset=%llu bytes=%llu limit=%llu\n",
					info.dng ? "DNG" : "TIFF",
					static_cast<unsigned long long>(offset),
					static_cast<unsigned long long>(info.bytes),
					static_cast<unsigned long long>(maxExportBytes));
				continue;
			}
			const bool selectedDng = info.dng;
			if (report && stats.recovered + stats.partial == 0) {
				std::fprintf(report.get(), "First candidate offset=%llu type=%s\n",
					static_cast<unsigned long long>(offset),
					selectedDng ? "DNG" : "TIFF");
				if (std::fflush(report.get()) != 0) return false;
			}
			const unsigned number = static_cast<unsigned>(
				stats.recovered + stats.partial + 1);
			wchar_t suffix[96] = {};
#ifdef _WIN32
			swprintf_s(suffix, sizeof(suffix) / sizeof(suffix[0]),
				L".%ls.export.%06u%ls.%ls", selectedDng ? L"dng" : L"tiff",
				number, info.complete ? L"" : L".partial",
				selectedDng ? L"dng" : L"tif");
#else
			std::swprintf(suffix, sizeof(suffix) / sizeof(suffix[0]),
				L".%ls.export.%06u%ls.%ls", selectedDng ? L"dng" : L"tiff",
				number, info.complete ? L"" : L".partial",
				selectedDng ? L"dng" : L"tif");
#endif
			std::wstring saved;
			if (!Copy(probe.get(), offset, info.bytes,
				(selectedDng ? outputPrefixDng : outputPrefixTiff) + suffix, saved)) {
				stats.error = "Cannot save extracted TIFF/DNG original";
				return false;
			}
			stats.exportedBytes += info.bytes;
			if (info.complete) ++stats.recovered;
			else ++stats.partial;
			if (report) std::fprintf(report.get(), "%s offset=%llu bytes=%llu size=%ux%u ifds=%u segments=%u verdict=%s\n",
				selectedDng ? "DNG" : (info.bigTiff ? "BIGTIFF" : "TIFF"),
				static_cast<unsigned long long>(offset),
				static_cast<unsigned long long>(info.bytes), info.width, info.height,
				info.ifds, info.segments, info.verdict.c_str());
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
	unsigned height)
{
#ifdef _WIN32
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
		if (FAILED(frame->GetSize(&w, &h)) ||
			(width && w != width) || (height && h != height)) break;
		if (FAILED(factory->CreateFormatConverter(&converter))) break;
		if (FAILED(converter->Initialize(frame, GUID_WICPixelFormat32bppBGRA,
			WICBitmapDitherTypeNone, NULL, 0, WICBitmapPaletteTypeCustom))) break;
		const std::uint64_t stride64 = static_cast<std::uint64_t>(w) * 4;
		if (!stride64 || stride64 > 8ULL * 1024 * 1024) {
			status = "DECODE_SKIPPED_SIZE";
			break;
		}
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
}

bool AttemptRepair(const Recovered& original,
	const std::wstring& outputPrefix, RepairResult& result,
	std::uint64_t maxExportBytes)
{
	result = RepairResult();
	const Inspection& info = original.inspection;
	if (!info.tiffHeader || !info.hasImageData || !info.invalidNextIfd ||
		info.otherDamage || info.brokenNextPointerBytes == 0 ||
		info.brokenNextPointerOffset > info.bytes ||
		info.brokenNextPointerBytes > info.bytes - info.brokenNextPointerOffset)
		return true;
	if (maxExportBytes && info.bytes > maxExportBytes) {
		result.status = "SKIPPED_SIZE_LIMIT";
		result.detail = "Repaired TIFF/DNG would exceed the batch export limit";
		return true;
	}
	File source = Open(original.path, L"rb");
	std::uint64_t bytes = 0;
	if (!source || !FileSize(source.get(), bytes) || bytes != info.bytes) {
		result.status = "IO_ERROR";
		return false;
	}
	std::wstring candidatePath;
	if (!Copy(source.get(), 0, bytes,
		outputPrefix + L".ifd_link.export." + (info.dng ? L"dng" : L"tif"),
		candidatePath)) {
		result.status = "IO_ERROR";
		return false;
	}
	File candidate = Open(candidatePath, L"r+b");
	unsigned char zero[8] = {};
	const bool wrote = candidate && Seek(candidate.get(), info.brokenNextPointerOffset) &&
		std::fwrite(zero, 1, info.brokenNextPointerBytes, candidate.get()) ==
		info.brokenNextPointerBytes && std::fflush(candidate.get()) == 0;
	candidate.reset();
	if (!wrote) {
		Remove(candidatePath);
		result.status = "IO_ERROR";
		return false;
	}
	File proof = Open(candidatePath, L"rb");
	std::uint64_t candidateBytes = 0;
	Inspection after;
	if (proof && FileSize(proof.get(), candidateBytes))
		after = Parse(proof.get(), 0, candidateBytes, true);
	proof.reset();
	if (!after.complete || after.otherDamage || after.invalidNextIfd ||
		after.dng != info.dng || after.width != info.width ||
		after.height != info.height || after.segments != info.segments) {
		Remove(candidatePath);
		result.status = "UNVERIFIED";
		result.detail = "Directory-chain repair did not pass structural recheck";
		return true;
	}
	const std::string decode = VerifyImage(candidatePath, after.width, after.height);
	if (decode == "DECODE_FAILED") {
		Remove(candidatePath);
		result.status = "UNVERIFIED";
		result.detail = "Decoded pixels could not be verified after IFD repair";
		return true;
	}
	result.status = decode == "DECODE_OK" ? "REPAIRED" : "REPAIRED_STRUCTURE_ONLY";
	result.method = "ZERO_DANGLING_NEXT_IFD";
	result.detail = decode == "DECODE_OK" ?
		"Invalid NextIFD link removed; WIC decoded first image" :
		"Invalid NextIFD link removed; structure verified, pixel decode unavailable";
	result.outputPath = candidatePath;
	return true;
}

} // namespace moderntiff
