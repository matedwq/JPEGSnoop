# JPEGsnoop Modern 1.8.6.8

JPEGsnoop Modern is a native Windows C++ application for JPEG forensic analysis, image and video carving, and recovery from damaged or embedded media data. Modern version by **matedwq**, based on JPEGsnoop by Calvin Hass.

## Supported platforms

| Platform | Architecture |
| --- | --- |
| Windows 10 / 11 | AMD64 (x64) |
| Windows on ARM | ARM64 (native) |

Download the portable executables from [GitHub Releases](https://github.com/matedwq/JPEGSnoop/releases/latest). The current release targets 64-bit Windows; no Linux, macOS or 32-bit release is provided.

## Features

- JPEG marker, quantization, Huffman, EXIF, DICOM metadata and compression-signature analysis; image preview and forensic inspection.
- Legacy and modern JPEG recovery engines, integrity validation and optional automatic JPEG repair.
- Recursive batch scanning of input files regardless of filename extension; separate export destinations, format selection, size limits and configurable parallel workers (1–128).
- Images: JPEG, PNG, APNG, BMP, HEIC, HEIF, AVIF, WebP, TIFF/BigTIFF, GIF, JPEG 2000, JPEG XL, PSD and PSB.
- Camera RAW: DNG, NEF, CR2, CR3, ARW, RAF, ORF, RW2, PEF and SRW.
- Video containers: MP4/MOV (including fragmented MP4), MKV/WebM, AVI/OpenDML, MPEG-TS/M2TS, MPEG-PS, FLV, ASF/WMV and IVF.
- Video codecs: H.264/AVC, H.265/HEVC, AV1, VP9, VP8, MPEG-1/2, MPEG-4 Visual, VC-1/WMV9, Motion JPEG and other container codecs. Recovery preserves recognized source byte ranges and tracks, rather than transcoding.
- Independent default export ranges: images 2,048 bytes–200 MiB; video 2,048 bytes–20 GiB per contiguous part, with an ordered manifest for joining parts using the video-part joining utility included in the release ZIP.
- AVX2 acceleration on supported AMD64 processors, compact built-in signature database, indexed DICOM metadata lookup, bounded scanning and offline operation.

CR3 recovery distinguishes adjacent recognized containers and preserves plausible truncated boxes. Recovery depends on the surviving file structure. Format recognition does not guarantee full pixel or frame decoding; HEIC/HEIF/AVIF pixel validation may require optional codecs. Arbitrarily fragmented video cannot be reconstructed by simply concatenating parts.

## Build from source

The main branch contains the application source, Visual Studio project files, Windows resource definitions, third-party headers and legal notices. It does not store precompiled libraries, build automation, development tools, or test data.

Use Visual Studio 2022 or newer with C++ MFC/ATL, the Windows SDK and the selected target architecture. WebP 1.6.0 static libraries are required for Release builds:

- AMD64: obtain the original static /MT `libwebp.lib` and `libwebpdemux.lib` from the unchanged [1.8.6.7 source distribution](https://github.com/matedwq/JPEGSnoop/releases/tag/v1.8.6.7) (the first library is supplied in gzip form) or the [official WebP 1.6.0 Windows x64 package](https://storage.googleapis.com/downloads.webmproject.org/releases/webp/libwebp-1.6.0-windows-x64.zip). Place them in `third_party/libwebp/lib/`.
- ARM64: build the official [WebP 1.6.0 source archive](https://storage.googleapis.com/downloads.webmproject.org/releases/webp/libwebp-1.6.0.tar.gz) (SHA-256 `e4ab7009bf0629fd11982d4c2aa83964cf244cffba7347ecd39019a9e38c4564`) using MSVC, CMake, Ninja and static /MT runtime. Place `libwebp.lib`, `libwebpdemux.lib` and `libsharpyuv.lib` in `third_party/libwebp/lib/ARM64/`.

Open `JPEGsnoop.sln` and build Release for x64 or ARM64, or run `msbuild JPEGsnoop.sln /m /p:Configuration=Release /p:Platform=x64` (replace x64 with ARM64 for native ARM64).

The [development archive](https://github.com/matedwq/JPEGSnoop/tree/archive/1.8.6.8-development) retains the original build helpers, pinned dependency restoration and optional HEIF codec setup. The portable application requires no build tools.

## License

[GNU General Public License v2 or later](LICENSE.txt). Original copyright and [third-party acknowledgements](README-FILES.txt) are retained.
