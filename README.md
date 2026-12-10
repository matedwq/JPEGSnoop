# JPEGsnoop Modern 1.8.6.7

JPEGsnoop Modern is a native Windows C++ application for JPEG forensic analysis, image and video carving, and recovery from damaged or embedded media data. Modern version by **matedwq**, based on JPEGsnoop by Calvin Hass.

## Supported platforms

| Platform | Architecture |
| --- | --- |
| Windows 10 / 11 | AMD64 (x64) |
| Windows on ARM | ARM64 (native) |

Download the portable executables from [GitHub Releases](https://github.com/matedwq/JPEGSnoop/releases/latest). The current release targets 64-bit Windows; no Linux, macOS or 32-bit release is provided.

## Features

- JPEG marker, quantization, Huffman, EXIF and compression-signature analysis; image preview and forensic inspection.
- Legacy and modern JPEG recovery engines, integrity validation and optional automatic JPEG repair.
- Recursive batch scanning of input files regardless of filename extension; separate export destinations, format selection, size limits and configurable parallel workers (1–128).
- Images: JPEG, PNG, APNG, BMP, HEIC, HEIF, AVIF, WebP, TIFF/BigTIFF, GIF, JPEG 2000, JPEG XL, PSD and PSB.
- Camera RAW: DNG, NEF, CR2, CR3, ARW, RAF, ORF, RW2, PEF and SRW.
- Video containers: MP4/MOV (including fragmented MP4), MKV/WebM, AVI/OpenDML, MPEG-TS/M2TS, MPEG-PS, FLV, ASF/WMV and IVF.
- Video codecs: H.264/AVC, H.265/HEVC, AV1, VP9, VP8, MPEG-1/2, MPEG-4 Visual, VC-1/WMV9, Motion JPEG and other container codecs. Recovery preserves recognized source byte ranges and tracks, rather than transcoding.
- Independent default export ranges: images 2,048 bytes–200 MiB; video 2,048 bytes–20 GiB per contiguous part, with an ordered manifest for joining parts using `tools/Assemble-VideoParts.ps1`.
- AVX2 acceleration on supported AMD64 processors, bounded scanning and offline operation.

CR3 recovery distinguishes adjacent recognized containers and preserves plausible truncated boxes. Recovery depends on the surviving file structure. Format recognition does not guarantee full pixel or frame decoding; HEIC/HEIF/AVIF pixel validation may require optional codecs. Arbitrarily fragmented video cannot be reconstructed by simply concatenating parts.

## Build

Visual Studio 2022 or newer with C++ MFC/ATL, the Windows SDK and the selected target architecture. ARM64 WebP builds additionally require CMake and Ninja. Run `./Build_1.8.6.7.ps1 -Platform x64` or `./Build_1.8.6.7.ps1 -Platform ARM64` from the corresponding Developer PowerShell. See [codec setup](third_party/libheif/README.md).

## License

[GNU General Public License v2 or later](LICENSE.txt). Original copyright and [third-party acknowledgements](README-FILES.txt) are retained.
