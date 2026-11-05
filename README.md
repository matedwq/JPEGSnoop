# JPEGsnoop Modern 1.8.6.5.9a (x64, alpha test build)

Windows desktop image-recovery tool based on [Calvin Hass's JPEGsnoop](https://github.com/ImpulseAdventure/JPEGsnoop), with independent, complementary legacy and modern JPEG extraction engines and additional forensic image carvers.

**Alpha:** The `a` suffix identifies a test build. The user confirmed `1.8.6.5.4a` through `1.8.6.5.8a` preserved output counts and exact bytes on real-SSD Batch corpora. `1.8.6.5.9a` requires its own comparison, including the private 1,137/14,587-image reference sets. The stable `main` build retains version `1.8.6.5.2`.

## Features

- Batch extraction from nested input directories with 1 to 128 independent file workers.
- Two complementary JPEG recovery paths (legacy and modern), preserving incomplete images.
- PNG/APNG, WebP, TIFF/DNG, Camera RAW (NEF, CR2, ARW, RAF, ORF, RW2, PEF, SRW, CR3), HEIC/HEIF/AVIF, GIF, BMP, PSD/PSB, JP2/J2K and JXL extraction.
- Independent output folders per format; original exports are never intentionally overwritten or deduplicated.
- Optional Image Automatic Repair: the original export is preserved and a separately named repaired copy is created when verification permits it.
- Per-input JPEG decoder reports (`*_report.txt`); other image-family reports are disabled to avoid millions of small files.
- A compact `EXTRACTED/REPORTS/batch_manifest.csv` for each Batch run, containing one input row per source, engine counts, size-limit skips, errors and a final total. Additional runs use `batch_manifest.runNNNNNN.csv`.
- Adaptive signature indexing: at least 512 KiB with four or more selected image families, 1 MiB with three families, or 8 MiB with two families. A complete shared index skips auxiliary carvers only for provably absent signatures; saturated families and index failures always use their original exhaustive scanners. Both complementary JPEG engines always run unchanged.
- Exact per-family 1-MiB occupancy lookup avoids repeated binary searches over large signature indexes; arbitrary-range lookups still use exact offsets. Signature-free inputs avoid redundant image-family initialization and scans.
- Per-input stage durations in the manifest (`index_ms`, individual carver times, JPEG times, integrity and repair), with cumulative stage timing in the final row.
- Per-format integrity timing (`jpeg_integrity_ms`, `png_integrity_ms`, etc.) appended to the single Batch manifest. The total `integrity_ms` remains unchanged; timings are summed across workers. PNG verification now reuses each worker thread's Windows COM apartment, WIC factory and bounded scanline buffer while independently decoding every extracted file.
- PNG/APNG carving reuses the already validated IHDR header and reads the CRC field sequentially after each chunk's payload, avoiding redundant seeks while retaining full CRC/animation checks. WIC scanline allocation is capped by actual image height, including tiny images.
- GIF/BMP/PSD/PSB/JP2/J2K/JXL carving filters impossible signature positions using x64 SSE2 candidate-byte discovery (portable scalar fallback); every plausible candidate still uses its original forensic parser. Their Windows integrity checks now reuse a per-worker COM/WIC factory and height-bounded pixel buffer, independently decoding each image.
- HEIC/HEIF/AVIF integrity checks reuse the COM apartment, WIC factory, height-bounded scratch buffer, and reference-counted libheif initialization per worker. Each candidate still creates a fresh decoder/context and decodes its complete pixel content; the WIC-to-libheif fallback and original files are unchanged.
- Legacy JPEG output uses cached-span block copying when no overlay changes the bytes; the original byte-by-byte path remains for overlays, cache refills and truncated input. JPEG parsing/marker handling is unchanged.
- Legacy JPEG Batch SOI search compares three signature bytes directly only when the entire probe is already inside the valid unmodified file cache. Cross-window, overlay, EOF and interactive cases retain the original per-byte logic. The Batch manifest includes per-input and total legacy initial/search/parse/export/log timing, signature-search/parse call counts, and skipped non-FF bytes for targeted profiling.
- Legacy JPEG Batch keeps the same read-only input handle across embedded candidates while recreating the original initial buffer window and fully resetting the decoder for each candidate. Clean, in-window marker prefixes and big-endian 16-bit fields are read once; damaged markers, overlays, AVI synthetic tables, window boundaries and interactive processing use the original byte access and recovery logic. The exact outputs still require confirmation on private real-SSD corpora.
- Configurable minimum extracted file size (2048 B default) and maximum size (200 MiB default), each with selectable Bytes / KiB / MiB / GiB units. Files outside the inclusive range are skipped before writing; zero maximum is unlimited. Both bounds apply to all image carvers and automatically repaired copies. Existing Batch size settings are carried forward when possible. Extraction never modifies the source input.

## Build (Visual Studio 2022, Release x64)

1. Install Visual Studio 2022 with **Desktop development with C++**, MSVC v143, Windows SDK and **MFC/ATL for x64**.
2. In PowerShell from the repository root, run `./Restore_WebP.ps1`. This restores the *original* static x64 `libwebp.lib` losslessly from the included `libwebp.lib.gz`; it makes no network calls. `libwebpdemux.lib` and all required WebP headers are already included.
3. Optional for native HEIC/AVIF decoding without installed Windows codecs: run `./Setup_Codecs.cmd`. This downloads the pinned and checksum-verified vcpkg snapshot, builds libheif/de265/aom and places the local DLLs beside the Release executable. The program still compiles without these optional codec DLLs.
4. Open `JPEGsnoop.sln`, choose **Release | x64**, and build. Or run `msbuild JPEGsnoop.sln /m /p:Configuration=Release /p:Platform=x64` from a Visual Studio developer command prompt.

The Windows GitHub Actions workflow builds the x64 MFC release and checks actual extraction using independently generated examples for all portable carvers. The workflow restores the same compressed WebP archive and does not substitute another library. Downloadable build artifacts contain only the executable (`.exe`); Visual Studio debug-symbol `.pdb` files stay in the build environment. The initial automatic suite is a smoke/regression suite, **not** a replacement for testing damaged real-world disk images or the Windows Batch UI.

## Development / regression policy

For every performance change, compare output counts, byte hashes and recovery paths against the accepted user reference sets (1,137 and 14,587 JPEG images). Changes must not silently drop partial images, deduplicate, or change `export` naming. The reference corpora are not distributed in this repository.

### Compare the old and new Batch results

Before changing the legacy JPEG decoder, run the same inputs through the accepted build and a candidate build, selecting **different, empty output folders**. Keep the original extraction files unchanged. On Windows, double-click `tools/Compare_Batch_Exports.cmd` and enter the two `EXTRACTED` paths when prompted, or run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\Compare_Batch_Exports.ps1 -ReferenceDirectory "D:\reference\EXTRACTED" -CandidateDirectory "D:\candidate\EXTRACTED" -FailOnDifference
```

The read-only comparison hashes every `*.export.*` file with SHA-256 and checks its output family, bytes and **duplicate multiplicity**. Renaming a file does not create a false difference. A compact `BatchComparison_*.csv` is written beside the comparison script, never inside the inputs; differences list the affected format/engine and an example path. A missing duplicate or even a one-byte difference fails the comparison. The manifest `REPORTS/batch_manifest.csv` additionally records which *input files* were processed, errors, limits and stage times. Both artifacts are needed for a complete Batch regression.

**Release gate:** neither the generated CI fixtures nor this comparator substitute for running the private 1,137/14,587-image reference sets on Windows. Never declare a legacy JPEG performance change output-equivalent until both sets pass and their missing/partial-image cases are inspected.

## License

GNU GPL version 2.0 (see source file notices). This fork retains the upstream JPEGsnoop attribution and third-party license notices.
