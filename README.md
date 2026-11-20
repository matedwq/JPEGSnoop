# JPEGsnoop Modern 1.8.6.6

Stable release of the field-tested 1.8.6.5.9b13. Recovery algorithms and output bytes are unchanged. The About dialog identifies the Modern x64 build as **by matedwq**; upstream copyright and GPL licensing remain.

- Main / RAW / Video selection; independent Video Export Range dialog.
- Images: existing settings retained, default **2048 bytes–200 MiB**.
- Video: default **2048 bytes–20 GiB per contiguous part**, with a part manifest and PowerShell joining tool.
- H.264/H.265 and popular video containers, including AV1/VP9 inside supported containers.
- No b5 diagnostic journals; existing recovery-issue and occurrence catalogs remain.

Download the executable and source from [GitHub Releases](https://github.com/matedwq/JPEGSnoop/releases/latest). Build on Windows with Visual Studio 2022 x64, MFC/ATL and Windows SDK: `./Build_1.8.6.6.ps1`.

[Release notes in Russian](CHANGES_1.8.6.6_RU.md). Historical development notes follow.

# JPEGsnoop Modern 1.8.6.5.9b13

Adds byte-preserving video recovery with a separate Video export range dialog (default 2048 bytes–20 GiB per part), Main / RAW / Video format groups and a part manifest. Image limits remain independent at their existing settings (default 2048 bytes–200 MiB). No video decoding or automatic repair runs during recovery.

Recognizes MP4/MOV, MKV/WebM, AVI, MPEG-TS/M2TS, MPEG-PS, FLV, ASF/WMV and IVF containers, plus header-bearing H.264/H.265, MPEG-1/2, MPEG-4 Visual and VC-1 elementary streams. AV1/VP9/VP8 are recovered inside recognizable containers/IVF. Exported fragments can be incomplete; arbitrary missing or reordered source fragments cannot be rebuilt automatically. [Russian usage and limits](CHANGES_1.8.6.5.9b13_RU.md).

Historical release notes follow.

# JPEGsnoop Modern 1.8.6.5.9b12

Skips a TIFF/DNG candidate before graph expansion when its first directory plus the mandatory minimum IFD size already exceeds the configured export maximum. Both current and historical partial exports need that first directory, so this proof preserves eligible outputs. Other signatures, including nested/later images, continue scanning. Inclusive limits, max=0 unlimited mode, configured workers and selected Repair remain.

The change addresses the 1.23-billion-pointer TIFF graph identified in a b11 thread snapshot. The original 12.9-GiB source was not supplied; tests reconstruct its header/array geometry in a sparse synthetic input. See [changes and validation](CHANGES_1.8.6.5.9b12_RU.md). No production diagnostic journals are introduced.

Historical release notes follow.

# JPEGsnoop Modern 1.8.6.5.9b11

TIFF/DNG directory traversal now keeps exact graph state in bounded RAM and spills larger queues to temporary disk storage. Completed shared pointer arrays are cached with exact descriptor checks. This extends the RAW memory work to the independent TIFF/DNG engine.

Batch status now retains the filename and stage of remaining active workers when another input finishes. No production diagnostic journals are added.

Default inclusive 2048 bytes–200 MiB export limits, selected Repair and configured workers are retained. This fixes a reproduced TIFF memory defect; it does not establish the cause of the reported 66-GB hang without another run. See [changes and validation](CHANGES_1.8.6.5.9b11_RU.md).

Historical release notes follow.

# JPEGsnoop Modern 1.8.6.5.9b10

Avoids repeated RAW SubIFD work on damaged TIFF-like input. A fixed exact-match memo remembers fully scanned pointer arrays across IFDs; an 8-KiB bitmap caches already admitted small targets before disk-backed queue/visited lookups. Cache collisions rescan, partial reads retry, and NextIFD repair ownership remains unchanged. No traversal count/time quota is introduced.

Source spans, classification, filenames, bounded JPEG copies, selected Repair, default inclusive 2048 bytes–200 MiB limits and configured workers are retained. No b5 diagnostic journals are added. See [CHANGES_1.8.6.5.9b10_RU.md](CHANGES_1.8.6.5.9b10_RU.md). [Windows build and validation](https://github.com/matedwq/JPEGSnoop/actions?query=branch%3Arelease%2F1.8.6.5.9b10).

Historical release notes follow.

# JPEGsnoop Modern 1.8.6.5.9b9

Uses bounded `memchr` searches in the existing 64-KiB JPEG Reader cache to skip bytes before the next FF in entropy and damaged-stream resynchronization. Immediate FF hits keep a scalar fast path. Marker interpretation, cache refill, source spans, filenames, bounded partial exports and selected integrity/Repair remain identical to b8.

The default inclusive 2048 bytes–200 MiB range and configured workers remain. This is a speed optimization; no additional findings or pixel changes are intended. See [CHANGES_1.8.6.5.9b9_RU.md](CHANGES_1.8.6.5.9b9_RU.md). [Windows build and validation](https://github.com/matedwq/JPEGSnoop/actions?query=branch%3Arelease%2F1.8.6.5.9b9).

Historical release notes follow.

# JPEGsnoop Modern 1.8.6.5.9b8

Adds an optional recovery result, `*.partial.bounded.jpg`, before the first suspicious boundary of a damaged JPEG stream. Every b7 primary export keeps its original bytes and filename; additional prefixes use their own numbering and the same inclusive export limits. A prefix can be saved even when the long primary exceeds the maximum. It is a heuristic recovery alternative, not a repaired or verified-complete image.

The default 2048 bytes–200 MiB range, selected integrity/Auto Repair, worker settings and all b7 fixes remain. No b5 diagnostic journals or modern entropy-search optimization is introduced. See [CHANGES_1.8.6.5.9b8_RU.md](CHANGES_1.8.6.5.9b8_RU.md). [Windows build and validation](https://github.com/matedwq/JPEGSnoop/actions?query=branch%3Arelease%2F1.8.6.5.9b8).

Historical release notes follow.

# JPEGsnoop Modern 1.8.6.5.9b7

First isolated JPEG performance change after b6: Batch workers omit the redundant legacy Huffman/IDCT pixel-preview pass. Marker parsing, modern and legacy source-byte extraction, WIC integrity and selected Repair operations remain active. The worker uses its own configuration copy; interactive pixel-decode preferences are preserved.

The inclusive 2048 bytes–200 MiB range, worker settings, RAW/HEIF fixes, JP2/J2K exact duplicate prevention and ordinary logs are retained. No b5 diagnostic journals, bounded partial exports or modern entropy-search changes are introduced. See [CHANGES_1.8.6.5.9b7_RU.md](CHANGES_1.8.6.5.9b7_RU.md). [Windows build and no-loss validation](https://github.com/matedwq/JPEGSnoop/actions?query=branch%3Arelease%2F1.8.6.5.9b7).

Historical release notes follow.

# JPEGsnoop Modern 1.8.6.5.9b6

HEIC/HEIF/AVIF traversal follow-up. Validated oversized box spans stop early while compatible historical partial prefixes and nested/later signatures remain eligible. A fixed metadata read cache, byte-for-byte brand recognition and exact zero-width `iloc` summation reduce unnecessary work. No new count or time quotas are introduced. The default inclusive 2048 bytes–200 MiB range and worker settings are retained.

The b5 JSONL journals, DIAGNOSTICS directory creation and collector tools are removed. On-screen RAW/HEIF progress and ordinary JPEG reports remain. See [CHANGES_1.8.6.5.9b6_RU.md](CHANGES_1.8.6.5.9b6_RU.md). Build/test status: [release/1.8.6.5.9b6 Actions](https://github.com/matedwq/JPEGSnoop/actions?query=branch%3Arelease%2F1.8.6.5.9b6). The actual 4.5-GiB source has not been provided or tested.

Historical release notes follow.

# JPEGsnoop Modern 1.8.6.5.9b5

Diagnostic build based on b4. Extraction decisions and the inclusive 2048 bytes–200 MiB default are retained. RAW processing automatically writes two live rotating JSONL parts in `EXTRACTED/DIAGNOSTICS` (8 MiB total per input). The header records the running build, executable, actual size limits, selected formats and Repair setting. The journal captures TIFF entry/header bytes, pointer outcomes, traversal queues, source and scratch I/O, CPU and memory. Journal failure does not control recovery.

Run `Collect_RAW_Diagnostics.cmd` while the problem is occurring and enter the EXTRACTED folder; send the resulting ZIP. The collector reads only diagnostic journals, including files still open by JPEGsnoop. The original large source and recovered images are not copied. See [CHANGES_1.8.6.5.9b5_RU.md](CHANGES_1.8.6.5.9b5_RU.md). Windows build/test status: [diagnostic/1.8.6.5.9b5 Actions](https://github.com/matedwq/JPEGSnoop/actions?query=branch%3Adiagnostic%2F1.8.6.5.9b5). The actual user source has not been tested.

Previous release notes follow.

# JPEGsnoop Modern 1.8.6.5.9b4

RAW export-range follow-up. Traversal of one RAW candidate can stop early only after a validated source span proves that the configured maximum is exceeded. A bounded far-IFD count/table lookahead adds proof only to the primary traversal; it never extends the historical legacy pass. Exact compatible partial-output bytes are retained, and an unfinished full classification is labelled partial and excluded from repair. This is not a directory/entry/time quota: later signatures and all other selected formats continue. The inclusive default **2048 bytes–200 MiB** range, worker settings, report/log settings and `OutputLogDirectory` remain unchanged.

Current Windows build and regression status: [GitHub Actions for release/1.8.6.5.9b4](https://github.com/matedwq/JPEGSnoop/actions?query=branch%3Arelease%2F1.8.6.5.9b4). The user's reference is **1688 outputs**, but the actual approximately **4.5 GiB input was not provided or tested**; parity on that input is not established. After successful Windows CI, validate all previously selected formats on that single problem input in a new output folder. See [CHANGES_1.8.6.5.9b4_RU.md](CHANGES_1.8.6.5.9b4_RU.md) for the proof condition, checks and optional read-only metadata capture.

The b3 and earlier release notes are retained below.

# JPEGsnoop Modern 1.8.6.5.9b3

Traversal performance and Batch progress follow-up. This version fixes repeated disk hash-table rebuilds at the half-capacity boundary and adds on-screen stage/RAW progress diagnostics. Exact traversal and source-byte exports are retained; pixel decoding is unchanged and no overlapping-candidate cache is added. The default inclusive **2048 bytes–200 MiB** export range, worker settings, report/log settings and `OutputLogDirectory` remain unchanged.

Current Windows build and regression results are published in [GitHub Actions for release/1.8.6.5.9b3](https://github.com/matedwq/JPEGSnoop/actions?query=branch%3Arelease%2F1.8.6.5.9b3). The user supplied a report; the main source of approximately **4.5 GiB was not provided or tested**, so this version does not establish its output parity, runtime or peak memory. See [CHANGES_1.8.6.5.9b3_RU.md](CHANGES_1.8.6.5.9b3_RU.md) for the fix and verification scope.

The b2 and earlier release notes are retained below.

# JPEGsnoop Modern 1.8.6.5.9b2

RAW recovery follow-up test build. The changes target selection of compatible RAW parsers before Parse and bounded memory for RAW metadata traversal, with exact disk-backed continuation rather than dropping later candidates. The inclusive default export range remains **2048 bytes–200 MiB**; Batch stage order, worker settings and report/log defaults are unchanged.

Implementation and validation for this build are in progress. **Final Windows CI and a new comparison on the owner's real RAW/disk corpus are pending**; output parity and a reduced RAM peak on that corpus have not yet been established. See [CHANGES_1.8.6.5.9b2_RU.md](CHANGES_1.8.6.5.9b2_RU.md) for the intended changes and acceptance checks.

The 1.8.6.5.9b and earlier release notes are retained below.

# JPEGsnoop Modern 1.8.6.5.9b

Recovery fixes and exact JPEG 2000 duplicate prevention. Default export range remains **2048 bytes–200 MiB**; worker settings are unchanged. See `CHANGES_1.8.6.5.9b_RU.md` for the changes, verification and Windows build instructions.

Windows builds and native Batch comparisons run in `.github/workflows/windows-ci.yml` on `release/1.8.6.5.9b`. The `VERIFICATION_1.8.6.5.9b.*` and `BASELINE_COMPARISON_1.8.6.5.9b.json` files preserve the initial Linux audit snapshot; current Windows evidence is attached to the GitHub Actions run.

The following notes describe the earlier releases.

# JPEGsnoop Modern 1.8.6.5.9 (x64, production candidate)

Windows desktop image-recovery tool based on [Calvin Hass's JPEGsnoop](https://github.com/ImpulseAdventure/JPEGsnoop), with independent, complementary legacy and modern JPEG extraction engines and additional forensic image carvers.

**Release candidate:** The owner confirmed identical extraction counts and byte contents through test build `1.8.6.5.9a`, including real-SSD Batch comparisons. This unsigned production candidate uses the same recovery engines, but disables all diagnostic CSV output. The complete `1.8.6.5.9a` source is retained separately for fault analysis. The `main` branch remains at `1.8.6.5.2` until side-by-side tests across several disks and millions of exports establish the final `1.8.6.6` baseline.

## Features

- Batch extraction from nested input directories with 1 to 128 independent file workers.
- Two complementary JPEG recovery paths (legacy and modern), preserving incomplete images.
- PNG/APNG, WebP, TIFF/DNG, Camera RAW (NEF, CR2, ARW, RAF, ORF, RW2, PEF, SRW, CR3), HEIC/HEIF/AVIF, GIF, BMP, PSD/PSB, JP2/J2K and JXL extraction.
- Independent output folders per format; original exports are never intentionally overwritten or deduplicated.
- Optional Image Automatic Repair: the original export is preserved and a separately named repaired copy is created when verification permits it.
- Per-input JPEG decoder reports (`*_report.txt`); other image-family reports are disabled to avoid millions of small files.
- No diagnostic CSV or `BatchSummary.txt` files are created by the production executable. Normal on-screen Batch progress and per-input JPEG `_report.txt` files remain available.
- Adaptive signature indexing: at least 512 KiB with four or more selected image families, 1 MiB with three families, or 8 MiB with two families. A complete shared index skips auxiliary carvers only for provably absent signatures; saturated families and index failures always use their original exhaustive scanners. Both complementary JPEG engines always run unchanged.
- Exact per-family 1-MiB occupancy lookup avoids repeated binary searches over large signature indexes; arbitrary-range lookups still use exact offsets. Signature-free inputs avoid redundant image-family initialization and scans.
- The diagnostic `1.8.6.5.9a` source preserves the per-input Batch manifest with indexing, per-carver, integrity and repair timings; the production executable never writes that manifest. PNG verification still reuses each worker's Windows COM apartment, WIC factory and bounded scanline buffer while independently decoding every extracted file.
- PNG/APNG carving reuses the already validated IHDR header and reads the CRC field sequentially after each chunk's payload, avoiding redundant seeks while retaining full CRC/animation checks. WIC scanline allocation is capped by actual image height, including tiny images.
- GIF/BMP/PSD/PSB/JP2/J2K/JXL carving filters impossible signature positions using x64 SSE2 candidate-byte discovery (portable scalar fallback); every plausible candidate still uses its original forensic parser. Their Windows integrity checks now reuse a per-worker COM/WIC factory and height-bounded pixel buffer, independently decoding each image.
- HEIC/HEIF/AVIF integrity checks reuse the COM apartment, WIC factory, height-bounded scratch buffer, and reference-counted libheif initialization per worker. Each candidate still creates a fresh decoder/context and decodes its complete pixel content; the WIC-to-libheif fallback and original files are unchanged.
- Legacy JPEG output uses cached-span block copying when no overlay changes the bytes; the original byte-by-byte path remains for overlays, cache refills and truncated input. JPEG parsing/marker handling is unchanged.
- Legacy JPEG Batch SOI search compares three signature bytes directly only when the entire probe is already inside the valid unmodified file cache. Cross-window, overlay, EOF and interactive cases retain the original per-byte logic. The diagnostic alpha source retains detailed legacy search/parse/export/log timing and candidate counts.
- Legacy JPEG Batch keeps the same read-only input handle across embedded candidates while recreating the original initial buffer window and fully resetting the decoder for each candidate. Clean, in-window marker prefixes and big-endian 16-bit fields are read once; damaged markers, overlays, AVI synthetic tables, window boundaries and interactive processing use the original byte access and recovery logic. Final parity remains subject to several-disk production validation.
- Configurable minimum extracted file size (2048 B default) and maximum size (200 MiB default), each with selectable Bytes / KiB / MiB / GiB units. Files outside the inclusive range are skipped before writing; zero maximum is unlimited. Both bounds apply to all image carvers and automatically repaired copies. Existing Batch size settings are carried forward when possible. Extraction never modifies the source input.

## Build (Visual Studio 2022, Release x64)

1. Install Visual Studio 2022 with **Desktop development with C++**, MSVC v143, Windows SDK and **MFC/ATL for x64**.
2. In PowerShell from the repository root, run `./Restore_WebP.ps1`. This restores the *original* static x64 `libwebp.lib` losslessly from the included `libwebp.lib.gz`; it makes no network calls. `libwebpdemux.lib` and all required WebP headers are already included.
3. Optional for native HEIC/AVIF decoding without installed Windows codecs: run `./Setup_Codecs.cmd`. This downloads the pinned and checksum-verified vcpkg snapshot, builds libheif/de265/aom and places the local DLLs beside the Release executable. The program still compiles without these optional codec DLLs.
4. Open `JPEGsnoop.sln`, choose **Release | x64**, and build. Or run `msbuild JPEGsnoop.sln /m /p:Configuration=Release /p:Platform=x64` from a Visual Studio developer command prompt.

The Windows GitHub Actions workflow builds the x64 MFC release and checks actual extraction using independently generated examples for all portable carvers. The workflow restores the same compressed WebP archive and does not substitute another library. Its production artifact includes only the executable (`.exe`) and a ZIP archive of the matching source; the separate alpha artifact contains only the `1.8.6.5.9a` source ZIP. Visual Studio debug-symbol `.pdb` files stay in the build environment. The initial automatic suite is a smoke/regression suite, **not** a replacement for testing damaged real-world disk images or the Windows Batch UI.

## Development / regression policy

For every performance change, compare output counts, byte hashes and recovery paths against the accepted user reference sets (1,137 and 14,587 JPEG images). Changes must not silently drop partial images, deduplicate, or change `export` naming. The reference corpora are not distributed in this repository.

### Compare the old and new Batch results

Before changing the legacy JPEG decoder, run the same inputs through the accepted build and a candidate build, selecting **different, empty output folders**. Keep the original extraction files unchanged. On Windows, double-click `tools/Compare_Batch_Exports.cmd` and enter the two `EXTRACTED` paths when prompted, or run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\Compare_Batch_Exports.ps1 -ReferenceDirectory "D:\reference\EXTRACTED" -CandidateDirectory "D:\candidate\EXTRACTED" -FailOnDifference
```

The read-only comparison hashes every `*.export.*` file with SHA-256 and checks its output family, bytes and **duplicate multiplicity**. Renaming a file does not create a false difference. A compact `BatchComparison_*.csv` is written beside the comparison script, never inside the inputs; differences list the affected format/engine and an example path. A missing duplicate or even a one-byte difference fails the comparison. This comparison CSV is generated by the **external test script**, not by the production executable. For detailed per-input diagnostics, use the archived `1.8.6.5.9a` source/build.

**Release gate:** neither the generated CI fixtures nor this comparator substitute for running the private 1,137/14,587-image reference sets on Windows. Never declare a legacy JPEG performance change output-equivalent until both sets pass and their missing/partial-image cases are inspected.

## License

GNU GPL version 2.0 (see source file notices). This fork retains the upstream JPEGsnoop attribution and third-party license notices.
