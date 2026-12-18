// Runtime HEIF/AVIF pixel decoder. Does not depend on WIC / Microsoft Store.
// Dynamically loads a libheif build with HEVC and AV1 decoder backends.
// JPEGsnoop Modern 1.8.6.4.6.7 - GPL-2.0-or-later.
#pragma once

#include <string>

namespace modernheif {

struct BuiltinDecodeResult {
    std::string status = "CODEC_UNAVAILABLE";
    std::string backend = "NONE";
    std::string detail;
};

// Decode and check all pixels in the primary image. No output file is written.
// On Windows the DLL is loaded ONLY from <JPEGsnoop.exe>\\codecs\\libheif.dll.
BuiltinDecodeResult DecodeWithBuiltin(const std::wstring& path);

} // namespace modernheif
