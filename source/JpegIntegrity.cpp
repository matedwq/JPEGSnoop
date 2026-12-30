// JPEGsnoop Modern - JPEG structural and full decoder integrity checks.
// Copyright (C) 2026 JPEGsnoop Modern contributors. GPL-2.0-or-later.
#ifdef JPEGSNOOP_NATIVE_VERIFICATION
#include "native_app/RecoveredMedia.h"
namespace mediaapp=jpegsnoop::app;
#endif
#include "JpegIntegrity.h"
#include "JpegPerformance.h"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <limits>
#include <memory>
#include <vector>

#if defined(_WIN32)
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#ifndef JPEGSNOOP_NATIVE_VERIFICATION
#include <wincodec.h>
#include <objbase.h>
#pragma comment(lib, "windowscodecs.lib")
#pragma comment(lib, "ole32.lib")
#endif
#endif

namespace modernjpeg {
namespace {

using File = std::unique_ptr<FILE, int(*)(FILE*)>;

File Open(const std::wstring& name)
{
	FILE* source = nullptr;
#if defined(_WIN32)
	_wfopen_s(&source, name.c_str(), L"rb");
#else
	const std::string narrow(name.begin(), name.end());
	source = std::fopen(narrow.c_str(), "rb");
#endif
	return File(source, &std::fclose);
}

bool Seek(FILE* f, std::uint64_t offset)
{
	if (offset > static_cast<std::uint64_t>(std::numeric_limits<std::int64_t>::max()))
		return false;
#if defined(_WIN32)
	return _fseeki64(f, static_cast<__int64>(offset), SEEK_SET) == 0;
#else
	return fseeko(f, static_cast<off_t>(offset), SEEK_SET) == 0;
#endif
}

bool Size(FILE* f, std::uint64_t& size)
{
#if defined(_WIN32)
	if (_fseeki64(f, 0, SEEK_END)) return false;
	const __int64 position = _ftelli64(f);
#else
	if (fseeko(f, 0, SEEK_END)) return false;
	const off_t position = ftello(f);
#endif
	if (position < 0) return false;
	size = static_cast<std::uint64_t>(position);
	return Seek(f, 0);
}

class Reader {
public:
	Reader(FILE* f, std::uint64_t bytes)
		: file_(f), bytes_(bytes), position_(0), blockStart_(0), filled_(0), ioError_(false) {}
	std::uint64_t Pos() const { return position_; }
	std::uint64_t Length() const { return bytes_; }
	bool IoError() const { return ioError_; }
	bool SkipTo(std::uint64_t p) {
		if (p > bytes_) return false;
		position_ = p;
		return true;
	}
	int Get() {
		if (position_ >= bytes_) return -1;
		if (position_ < blockStart_ || position_ - blockStart_ >= filled_) {
			if (!Seek(file_, position_)) { ioError_ = true; return -1; }
			blockStart_ = position_;
			filled_ = std::fread(buffer_, 1, sizeof(buffer_), file_);
			if (!filled_) { ioError_ = true; return -1; }
		}
		return buffer_[static_cast<std::size_t>(position_++ - blockStart_)];
	}
	// Locate the next entropy marker without scanning bytes outside the
	// already-read buffer or beyond the original file length. Get() owns
	// refill/error handling; consume the FF itself just as the old loop did.
	int NextEntropyFF() {
		while (position_ < bytes_) {
			if (position_ < blockStart_ || position_ - blockStart_ >= filled_) {
				const int value = Get();
				if (value < 0) return -1;
				if (value == 0xFF) return 1;
				continue;
			}
			const auto offset = static_cast<std::size_t>(position_ - blockStart_);
			const auto count = static_cast<std::size_t>(std::min<std::uint64_t>(
				filled_ - offset, bytes_ - position_));
			const auto* start = buffer_ + offset;
			const auto* found = static_cast<const unsigned char*>(std::memchr(start, 0xFF, count));
			if (found) {
				position_ += static_cast<std::size_t>(found - start) + 1;
				return 1;
			}
			position_ += count;
		}
		return 0;
	}
	int Get16() {
		const int hi = Get();
		const int lo = Get();
		return hi < 0 || lo < 0 ? -1 : (hi << 8) | lo;
	}
private:
	FILE* file_;
	std::uint64_t bytes_, position_, blockStart_;
	std::size_t filled_;
	bool ioError_;
	unsigned char buffer_[65536];
};

bool Fail(IntegrityResult& r, std::uint64_t offset, const char* message,
	const char* verdict = "CORRUPT")
{
	r.errorOffset = offset;
	r.detail = message;
	r.verdict = verdict;
	return false;
}

bool FrameMarker(int marker)
{
	return marker >= 0xC0 && marker <= 0xCF &&
		marker != 0xC4 && marker != 0xC8 && marker != 0xCC;
}

bool CheckDQT(Reader& reader, std::uint64_t end, IntegrityResult& r, std::uint64_t offset)
{
	while (reader.Pos() < end) {
		const int info = reader.Get();
		if (info < 0 || (info >> 4) > 1 || (info & 15) > 3)
			return Fail(r, offset, "Invalid quantization table identifier/precision");
		const unsigned bytes = (info >> 4) ? 128u : 64u;
		if (end - reader.Pos() < bytes)
			return Fail(r, reader.Pos(), "Quantization table is truncated");
		for (unsigned i = 0; i < 64; ++i) {
			const int value = (info >> 4) ? reader.Get16() : reader.Get();
			if (value <= 0)
				return Fail(r, reader.Pos(), "Invalid zero quantization coefficient");
		}
		++r.quantizationTables;
	}
	return true;
}

bool CheckDHT(Reader& reader, std::uint64_t end, IntegrityResult& r, std::uint64_t offset)
{
	while (reader.Pos() < end) {
		const int info = reader.Get();
		if (info < 0 || (info >> 4) > 1 || (info & 15) > 3 || end - reader.Pos() < 16)
			return Fail(r, offset, "Invalid Huffman table header");
		unsigned symbols = 0;
		int available = 1;
		for (unsigned i = 0; i < 16; ++i) {
			const int count = reader.Get();
			if (count < 0) return Fail(r, reader.Pos(), "Truncated Huffman code lengths");
			symbols += static_cast<unsigned>(count);
			available = available * 2 - count;
			if (available < 0)
				return Fail(r, reader.Pos(), "Oversubscribed Huffman table");
		}
		if (symbols == 0 || symbols > 256 || end - reader.Pos() < symbols)
			return Fail(r, reader.Pos(), "Invalid/truncated Huffman symbols");
		for (unsigned i = 0; i < symbols; ++i)
			reader.Get();
		++r.huffmanTables;
	}
	return true;
}

bool InspectMarkers(Reader& reader, IntegrityResult& result)
{
	IntegrityResult& r = result;
	if (reader.Get() != 0xFF || reader.Get() != 0xD8)
		return Fail(r, 0, "Missing JPEG SOI marker");
	bool hasFrame = false;
	bool inScan = false;
	unsigned expectedRestart = 0;
	while (reader.Pos() < reader.Length()) {
		std::uint64_t markerOffset = reader.Pos();
		int marker = -1;
		const bool endsScan = inScan;
		if (inScan) {
			while (reader.Pos() < reader.Length()) {
				const int found = reader.NextEntropyFF();
				if (found < 0)
					return Fail(r, reader.Pos(), "Cannot read JPEG entropy data", "IO_ERROR");
				if (!found) break;
				const std::uint64_t ffOffset = reader.Pos() - 1;
				marker = reader.Get();
				while (marker == 0xFF) marker = reader.Get();
				if (marker < 0)
					return Fail(r, ffOffset, "Truncated entropy marker", "TRUNCATED");
				if (marker == 0x00 || marker == 0x01) { marker = -1; continue; } // Stuffing / standalone TEM.
				if (marker >= 0xD0 && marker <= 0xD7) {
					++r.restartMarkers;
					if (static_cast<unsigned>(marker - 0xD0) != expectedRestart)
						return Fail(r, ffOffset, "Restart marker order mismatch");
					expectedRestart = (expectedRestart + 1) % 8;
					marker = -1;
					continue;
				}
				if (marker == 0xD8)
					return Fail(r, ffOffset, "New JPEG SOI before the previous EOI", "TRUNCATED");
				markerOffset = ffOffset;
				break;
			}
			if (marker < 0) break;
			inScan = false;
		} else {
			if (reader.Get() != 0xFF)
				return Fail(r, markerOffset, "Unexpected byte outside JPEG scan");
			marker = reader.Get();
			while (marker == 0xFF) marker = reader.Get();
		}
		if (marker < 0) break;
		if (marker == 0xD9) {
			r.hasEndMarker = true;
			if (!hasFrame || r.scans == 0 || !r.height)
				return Fail(r, markerOffset, "EOI without JPEG frame/scan");
			r.structureComplete = true;
			r.verdict = "STRUCTURE_OK";
			r.detail = "Marker structure and DQT/DHT syntax accepted; compressed pixels not yet verified";
			return true;
		}
		if (marker == 0x01) continue; // TEM standalone marker.
		if (marker == 0x00 || marker == 0xD8 || (marker >= 0xD0 && marker <= 0xD7))
			return Fail(r, markerOffset, "Unexpected standalone JPEG marker");
		if (r.markerSegments != (std::numeric_limits<unsigned>::max)()) ++r.markerSegments;
		const int length = reader.Get16();
		if (length < 2 || reader.Pos() > reader.Length() ||
			static_cast<std::uint64_t>(length - 2) > reader.Length() - reader.Pos())
			return Fail(r, markerOffset, "Truncated JPEG marker segment", "TRUNCATED");
		const std::uint64_t end = reader.Pos() + static_cast<unsigned>(length - 2);
		if (FrameMarker(marker)) {
			if (length < 11)
				return Fail(r, markerOffset, "Frame header too short");
			const int precision = reader.Get();
			const int h = reader.Get16();
			const int w = reader.Get16();
			const int comps = reader.Get();
			if (precision < 2 || precision > 16 || h < 0 || w <= 0 ||
				comps < 1 || comps > 4 || length != 8 + 3 * comps)
				return Fail(r, markerOffset, "Invalid JPEG frame dimensions/components");
			r.width = static_cast<unsigned>(w);
			r.height = static_cast<unsigned>(h);
            r.deferredHeight = h==0;
			hasFrame = true;
		} else if (marker == 0xDB) {
			if (!CheckDQT(reader, end, r, markerOffset)) return false;
		} else if (marker == 0xC4) {
			if (!CheckDHT(reader, end, r, markerOffset)) return false;
		} else if (marker == 0xDA) {
			if (length < 8 || !hasFrame)
				return Fail(r, markerOffset, "Missing frame or invalid SOS header");
			const int comps = reader.Get();
			if (comps < 1 || comps > 4 || length != 6 + 2 * comps)
				return Fail(r, markerOffset, "Invalid SOS scan component count");
			++r.scans;
			inScan = true;
			expectedRestart = 0;
		} else if (marker == 0xDC) {
			if (length != 4 || !hasFrame || !endsScan || r.scans != 1)
				return Fail(r, markerOffset, "Invalid DNL segment");
			const int height = reader.Get16();
			if (height <= 0) return Fail(r, markerOffset, "Invalid DNL height");
			r.height = static_cast<unsigned>(height);
			// DNL terminates the first scan. Only another SOS can
			// start an entropy segment (T.81 B.2.5).
		} else if (marker == 0xDD && length != 4) {
			return Fail(r, markerOffset, "Invalid restart interval segment");
		}
		if (!reader.SkipTo(end))
			return Fail(r, markerOffset, "Marker segment exceeds file size", "TRUNCATED");
	}
	return Fail(r, reader.Pos(), hasFrame && r.scans ?
		"JPEG stream ended before EOI" : "JPEG header ended before image data",
		"TRUNCATED");
}

#ifndef JPEGSNOOP_NATIVE_VERIFICATION
#if defined(_WIN32)
template<typename T> class ComObject {
public:
	T* p = nullptr;
	~ComObject() { if (p) p->Release(); }
	T** Put() { return &p; }
	T* operator->() const { return p; }
};

class DecoderApartment {
public:
	const HRESULT result;
	DecoderApartment() : result(Initialize()) {}
	~DecoderApartment() { if (SUCCEEDED(result)) CoUninitialize(); }
private:
	static HRESULT Initialize() {
		const HRESULT initialized = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
		if (initialized == RPC_E_CHANGED_MODE) {
			// A UI/STA caller already owns another apartment. Hold our own
			// compatible reference while its thread-local WIC factory lives,
			// even if the caller balances its earlier initialization first.
			const HRESULT sta = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
			if (SUCCEEDED(sta)) return sta;
		}
		// Preserve the existing second-opinion fallback for other apartment
		// contexts; a failed initialization never owns an uninitialize call.
		return initialized;
	}
};

struct DecoderContext {
	// Declaration order releases COM objects before balancing initialization.
	DecoderApartment apartment;
	ComObject<IWICImagingFactory> factory;
	std::vector<BYTE> strip;
	HRESULT EnsureFactory() {
		return factory.p ? S_OK : CoCreateInstance(CLSID_WICImagingFactory, nullptr,
			CLSCTX_INPROC_SERVER, IID_PPV_ARGS(factory.Put()));
	}
};

void DecodeScanlines(const std::wstring& path, IntegrityResult& r)
{
	thread_local DecoderContext context;
	r.decoder.clear();
	if (FAILED(context.apartment.result) && context.apartment.result != RPC_E_CHANGED_MODE) {
		r.decoder = "WIC_UNAVAILABLE";
		return;
	}
	HRESULT hr = context.EnsureFactory();
	{
		ComObject<IWICBitmapDecoder> decoder;
		ComObject<IWICBitmapFrameDecode> frame;
		ComObject<IWICFormatConverter> converter;
		if (SUCCEEDED(hr)) hr = context.factory->CreateDecoderFromFilename(path.c_str(), nullptr,
			GENERIC_READ, WICDecodeMetadataCacheOnDemand, decoder.Put());
		if (SUCCEEDED(hr)) hr = decoder->GetFrame(0, frame.Put());
		UINT width = 0, height = 0;
		if (SUCCEEDED(hr)) hr = frame->GetSize(&width, &height);
		if (SUCCEEDED(hr) && (width != r.width || height != r.height)) {
			r.decoder = "WIC_DIMENSIONS_MISMATCH";
			hr = E_FAIL;
		}
		if (SUCCEEDED(hr)) hr = context.factory->CreateFormatConverter(converter.Put());
		if (SUCCEEDED(hr)) hr = converter->Initialize(frame.p,
			GUID_WICPixelFormat24bppBGR, WICBitmapDitherTypeNone, nullptr,
			0.0, WICBitmapPaletteTypeCustom);
		const std::uint64_t stride = static_cast<std::uint64_t>(width) * 3u;
		if (SUCCEEDED(hr) && (stride > 0xFFFFFFFFULL || stride > 8ULL * 1024 * 1024)) {
			r.decoder = "WIC_STRIP_TOO_WIDE";
			hr = E_FAIL;
		}
		if (SUCCEEDED(hr)) {
			const UINT rowsPerStrip = std::min<UINT>(height, std::max<UINT>(1,
				static_cast<UINT>((8u * 1024u * 1024u) / stride)));
			context.strip.resize(static_cast<std::size_t>(rowsPerStrip * stride));
			for (UINT y = 0; y < height; ) {
				const UINT lines = std::min(rowsPerStrip, height - y);
				WICRect area = { 0, static_cast<INT>(y), static_cast<INT>(width), static_cast<INT>(lines) };
				hr = converter->CopyPixels(&area, static_cast<UINT>(stride),
					static_cast<UINT>(stride * lines), context.strip.data());
				if (FAILED(hr)) break;
				y += lines;
				r.decodedRows = y;
			}
			if (SUCCEEDED(hr)) r.decoderAcceptedAllRows = true;
		}
	}
	if (r.decoderAcceptedAllRows) {
		r.decoder = "WIC_OK";
	} else if (r.decoder.empty()) {
		char message[48] = {};
		std::snprintf(message, sizeof(message), "WIC_FAILED_0x%08X",
			static_cast<unsigned>(hr));
		r.decoder = message;
	}
}
#endif
#endif

} // namespace

bool AnalyzeIntegrity(const std::wstring& path, IntegrityResult& r,
                      [[maybe_unused]] jpegsnoop::app::admission::JpegMemo* sameInput,
                      [[maybe_unused]] bool inspectPrefix)
{
	r = IntegrityResult();
	ScopedMilliseconds totalTimer(r.totalMs);
	r.decoder = "NOT_RUN";
	File source = Open(path);
	if (!source || !Size(source.get(), r.bytes)) {
		r.verdict = "IO_ERROR";
		r.detail = "Cannot open or stat extracted JPEG";
		return false;
	}
	Reader reader(source.get(), r.bytes);
	{
		ScopedMilliseconds structureTimer(r.structureMs);
		InspectMarkers(reader, r);
	}
	if (reader.IoError()) {
		r.verdict = "IO_ERROR";
		r.detail = "Cannot read JPEG source; integrity verification incomplete";
		r.errorOffset = reader.Pos();
		return false;
	}
	// Verify the complete JPEG bitstream. Marker syntax
	// alone cannot establish that the compressed pixel data is decodable.
	if (r.structureComplete) {
#ifdef JPEGSNOOP_NATIVE_VERIFICATION
        ScopedMilliseconds decoderTimer(r.decoderMs);
        mediaapp::MediaRequest request{mediaapp::ValidationRoute::jpeg,r.width,r.height,0,false,r.scans,r.bytes};
        request.sameInput=sameInput;
        if (!r.huffmanTables) request.defaultTables=BaselineDefaults(source.get(),request.sos);
        const auto proof=mediaapp::VerifyMedia(path,request);
        r.decoderAcceptedAllRows=proof.evidence.complete();
        r.decodedRows=r.decoderAcceptedAllRows ? r.height : 0;
        r.decoder=r.decoderAcceptedAllRows ? (request.defaultTables.empty() ? "NATIVE_OK" : "NATIVE_MJPEG_OK")
                                          : std::string("NATIVE_")+proof.Status();
        r.verdict=r.decoderAcceptedAllRows ? "DECODE_OK" : "SUSPECT";
        if (!r.decoderAcceptedAllRows || r.deferredHeight) {
            const auto damage=mediaapp::InspectJpegDamage(path,r.bytes,r.width,r.height,
                inspectPrefix && proof.evidence.status==jpegsnoop::codecs::Status::DECODE_FAILED &&
                !r.decoderAcceptedAllRows && r.scans==1);
            r.verifiedPrefixRows=damage.prefixRows;
            // Preserve the public single-pass diagnostic stream separately
            // from the strict result (which can resolve DNL in a second pass).
            using Warning=mediaapp::JpegDamage;
            switch (damage.warning) {
            case Warning::truncated:
                std::fputs("Corrupt JPEG data: premature end of data segment\n",stderr);
                break;
            case Warning::badCode:
                std::fputs("Corrupt JPEG data: bad Huffman code\n",stderr);
                break;
            case Warning::undefinedTable:
                std::fprintf(stderr,"Huffman table 0x%02x was not defined\n",damage.index);
                break;
            case Warning::unsupportedMarker:
                std::fprintf(stderr,"Unsupported marker type 0x%02x\n",damage.index);
                break;
            case Warning::deferredHeight:
                std::fputs("Empty JPEG image (DNL not supported)\n",stderr);
                break;
            case Warning::none: break;
            }
        }
#else
#if defined(_WIN32)
		{
			ScopedMilliseconds decoderTimer(r.decoderMs);
			DecodeScanlines(path, r);
		}
		if (r.decoderAcceptedAllRows)
			r.verdict = "DECODE_OK";
		else
			r.verdict = "SUSPECT";
#else
		r.decoder = "WIC_UNAVAILABLE";
#endif
#endif
	}
	return true;
}

} // namespace modernjpeg
