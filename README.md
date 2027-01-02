# JPEGsnoop Modern 1.8.7 development

[1.8.7 RC5](docs/RC5_PERFORMANCE.md) checks repeated large JPEG exports against previously verified bytes and reports decoder work for each batch.

[1.8.7 RC4](docs/RC4_PERFORMANCE.md) speeds up batch verification and resource scans with the same formats, recovery settings and output checks.

[1.8.7 RC3](docs/RC3_RECOVERY.md) updates decoder reservations, WebP and GIF review copies, and extraction of Windows bitmap and icon resources.

N1.1 includes [native BMP validation for CORE, Windows and OS/2 DIB headers](docs/N1_1_INDEXED_BMP.md),
[frame-by-frame GIF decoding and compositing](docs/N1_1_GIF.md),
[static PNG across all legal sample depths, transparency and Adam7](docs/N1_1_PNG.md)
and [APNG posters, frames, compositing, disposal and loops](docs/N1_1_APNG.md).
N1.2 covers [Baseline](docs/N1_2_JPEG_BASELINE.md),
[Progressive](docs/N1_2_JPEG_PROGRESSIVE.md),
[CMYK and YCCK](docs/N1_2_JPEG_CMYK_YCCK.md),
[SOF1 and DNL](docs/N1_2_JPEG_EXTENDED.md) and
[interactive display and repair verification](docs/N1_2_JPEG_PRODUCT.md).
N1.3 and N1.4 add [WebP frames, metadata and scalar/SIMD verification](docs/N1_3_WEBP.md).
N2.1 checks [TIFF and BigTIFF pages, block budgets and repairs](docs/N2_1_TIFF.md).
N2.2 adds [camera metadata spans and embedded JPEG previews](docs/N2_2_RAW.md).
N2.3 checks [PSD and PSB composites, layers, masks and thumbnails](docs/N2_3_PSD.md).
N3.1 and N3.2 add [ISO BMFF image graphs and native HEVC previews](docs/N3_2_HEVC.md).
N3.3 covers [native AVIF stills with independent AV1 reconstruction](docs/N3_3_AVIF.md).
N4.1 adds [JPEG 2000 tile, codestream and pixel verification](docs/N4_1_JPEG2000.md).
N4.2 adds [JPEG XL display, frame blending and conformance](docs/N4_2_JXL.md).
N4.3 checks [native recovery verification and remaining media paths](docs/N4_3_MEDIA.md).
N5.1 adds [process-wide resource admission and Stop tests](docs/N5_1_ADMISSION.md).
N5.2 measures [native GUI PGO and LTCG controls](docs/N5_2_PROFILE.md).
N6.1 verifies the [isolated offline source archive and application links](docs/N6_1_OFFLINE.md).
[N6.2](docs/N6_2_QUALIFICATION.md) tests the intended 1.8.7 identity before any release.
The [roadmap](docs/FULL_NATIVE_ROADMAP.md) tracks remaining coverage.
Stable is 1.8.6.9. The [1.8.6.9.1 release candidate](https://github.com/matedwq/JPEGSnoop/actions/runs/52160770602)
remains separate and awaits owner DPI review. The development Windows resource
uses numeric version 1.8.7.0 and public names AMD64 and ARM64.
The legacy MFC project and Build_1.8.6.8.ps1 retain JPEGsnoop Modern 1.8.6.8
as the historical comparison build. The Win32 product uses NativeJPEGsnoop.rc.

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
- Independent default export ranges: images 2,048 bytes–200 MiB; video 2,048 bytes–20 GiB per contiguous part, with an ordered manifest for joining parts.
- AVX2 acceleration on supported AMD64 processors, bounded scanning and offline operation.

Recovery depends on the surviving file structure. Format recognition does not guarantee full pixel or frame decoding; HEIC/HEIF/AVIF pixel validation may require optional codecs. Arbitrarily fragmented video cannot be reconstructed by simply concatenating parts.

## Build

The native candidate uses Visual Studio 2026 with the v145 C++ toolset, the
Windows SDK, CMake and Ninja. From the corresponding Developer PowerShell:

```powershell
./Restore_WebP.ps1 -Platform x64
./BuildNativeProduct.ps1 -Platform x64 -OutputDirectory ./out/x64
```

For native ARM64, use ARM64 Developer PowerShell and `-Platform ARM64`.
Production compilation uses C++23, static CRT and LTCG without MFC/ATL. The
preserved static WebP fallback remains; ARM64 restoration downloads and
verifies its pinned source before building. The delivered EXE operates offline.
Historical source and tests remain here for qualification; the separate clean
source package includes only actual native build inputs and their notices.

## License

[GNU General Public License v2 or later](LICENSE.txt). Original copyright and [third-party acknowledgements](README-FILES.txt) are retained.
