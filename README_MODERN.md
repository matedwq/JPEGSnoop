# JPEGsnoop Modern — version 1.8.6.5.2 x64 (production, universal export size limit)

**1.8.6.5.2:** The single Batch Processing `Max export (MiB, 0=unlimited)`
setting (default 200 MiB) now applies to **every selected image format** and
every automatic repair copy, not just to JPEG. The six independent extraction
modules reject structurally discovered oversized originals **before writing**;
the two JPEG engines retain their existing size checks. Repair engines check
the prospective output size before creating additional recovered versions.
`0` still disables every cap; the previous JPG setting is migrated from
1.8.6.5.1. Stopping Batch, original TXT reports and the disabled CSV reporting
policy are unchanged. See `ALL_FORMATS_EXPORT_LIMIT_1.8.6.5.2.md`.

**1.8.6.5.1:** `File -> Stop Batch Process` requests a safe stop: the active
input files finish, but no new files are started. Batch Processing now offers
`JPG limit (MB, 0=unlimited)` with a default of 200 MiB; the preference is
saved. This filters JPEG exports from **both** modern and legacy JPEG engines,
without truncating them or limiting other image formats. Standalone Repair
is unaffected. A count of size-skipped candidates is shown at the end.
All original source TXT reports stay enabled; optional REPORTS CSV files
remain disabled. See `BATCH_STOP_AND_JPG_LIMIT_1.8.6.5.1.md`.

**PRODUCTION 1.8.6.5:** Built directly from the user-verified
**1.8.6.4.7.2** reference, NOT from experimental 1.8.6.4.7.3.
Disable only the experimental `EXTRACTED/REPORTS/unified_signature_report.csv`.
All historical optional `REPORTS/*.csv` reports remain disabled. The
per-input `<source_name>_report.txt` created by the modern JPEG carver in
the selected log directory is **preserved without changes**. Shared
signature scanning, both JPEG engines, all other image families, export
names, no-overwrite protection, Automatic Repair and batch threading are
identical to 1.8.6.4.7.2. See `PRODUCTION_1.8.6.5.md`.

**NEW 1.8.6.4.7.2:** A single shared signature discovery pass builds
a conservative family index. All modern carvers skip empty 1 MiB windows;
the independent legacy JPEG search remains fully intact. Temporary test
diagnostics are written only to `EXTRACTED/REPORTS/unified_signature_report.csv`
(exclusive naming, no overwriting). See
`UNIFIED_SIGNATURE_1.8.6.4.7.2.md`. Automatic Repair extensions from
1.8.6.4.7.1 remain included.

**NEW 1.8.6.4.7.1:** Automatic Repair now has three additional conservative
corrections: HEIC/HEIF/AVIF open-ended `mdat` bounded by a valid `iloc`
extent, Fuji RAF raw-data lengths that exceed surviving file bytes, and
cyclic TIFF NextIFD links in NEF/CR2/ARW-family RAW. Originals always remain
untouched; a recovered version is kept only after structural revalidation.
This changes neither JPEG extraction nor the single `*_report.txt` policy
introduced in 1.8.6.4.7. See `REPAIR_HEIF_RAW_1.8.6.4.7.1.md`.

**NEW 1.8.6.4.7:** high-volume Batch Processing now creates only the
modern 64-bit JPEG decoder's per-input `<original_name>_report.txt` when
JPG extraction is selected. Legacy JPEG, PNG/APNG, WebP, TIFF/DNG,
camera RAW, HEIC/HEIF/AVIF and extra-format TXT files are disabled;
all custom `REPORTS/*.csv` diagnostics are disabled. Counts and repair
progress remain visible in Batch Processing. No existing files are deleted
and the exported/repaired image bytes are unchanged. A second run reserves
`_report.runNNNNNN.txt` without overwriting the first. See
`COMPACT_REPORTS_1.8.6.4.7.md` for details and tests.

**Base version 1.8.6.4.6.7** and its independent local HEIF pixel decoder
are retained, including `Setup_Codecs.cmd` and all format selectors.

**NEW 1.8.6.4.6.7:** HEIC, HEIF and AVIF pixel verification no longer
depends on Windows Store WIC codecs. A separate `HeifBuiltinDecoder.cpp`
tries a local libheif build (libde265 for HEVC; libaom for AV1) when WIC
cannot decode the image. Run `Setup_Codecs.cmd` **once before building** in
Visual Studio; it creates local DLLs from official open-source ports. The
runtime never downloads anything and original exports are never changed.
See `HEIF_BUILTIN_1.8.6.4.6.7.md` for setup, limitations and tests.

This branch is a work-in-progress modernization of Calvin Hass's JPEGsnoop
1.8.0. The existing MFC application interface and JPEG forensic decoder are
preserved. Modifications are offered under the same GPLv2-or-later terms;
see `LICENSE.txt` and the upstream project at
https://github.com/ImpulseAdventure/JPEGsnoop.

## Current implementation status

Implemented in source:

- **Version 1.8.6.4.6.6** adds a completely independent carver for
  GIF, BMP, Photoshop PSD/PSB, JPEG 2000 JP2/J2K, and JPEG XL JXL.
  These were previously listed in Format Selection but not extracted.
  It identifies formats by internal signatures and validates family-specific
  blocks, stores unmodified originals and per-source `.extra.txt` reports,
  and optionally checks each recovered image under the shared Automatic
  Repair checkbox. The repair engine conservatively reconstructs a missing
  GIF trailer or a demonstrably wrong BMP file-length header into a separate
  revalidated copy; no bitstream or layered PSD reconstruction is claimed.
  Embedded JPEG 2000 codestreams are exported independently when J2K is
  selected, even inside JP2 (no deduplication). A standalone raw `.jxl`
  codestream is preserved in full, but its compressed end is unverified;
  embedded raw JXL requires a full reference decoder and is not carved.
  All earlier decoders are unchanged. See `EXTRA_IMAGE_1.8.6.4.6.6.md`.
- **Version 1.8.6.4.6.5** improves the independent HEIC/HEIF/AVIF module
  without touching JPEG, PNG, WebP, TIFF/DNG or Camera RAW decoders.
  An underreported final `mdat` size can now be detected when a validated
  `iloc` extent requires bytes beyond that box, but still inside the input.
  The full original candidate is retained as `partial`; an additional
  recovered copy is written only if a corrected box size passes the complete
  ISO BMFF structure check. The existing repair of overreported `mdat` size
  also remains. No other output format or user setting has changed.
  Regression tests include real FFmpeg AVIF altered to simulate this damage,
  a second adjacent AVIF, no overwrites and sparse files above 4 GiB.
  See `HEIC_HEIF_AVIF_1.8.6.4.6.5.md`.
- **Version 1.8.6.4.6.4** adds independent ISO BMFF carving for HEIC,
  generic HEIF and AVIF, selected separately or together. It validates
  top-level boxes, image metadata/iloc item extents and image data,
  preserves extracted bytes and partial containers, and may fix an invalid
  final mdat size in a new copy. The shared Automatic Repair checkbox uses
  Windows WIC when a compatible HEVC/AV1 codec is installed. Decoder absence
  and first-frame-only validation are reported rather than falsely claiming
  complete AV1/HEVC pixel recovery. User-facing Print/Preview/Setup commands
  and shortcuts have been removed. Obsolete update and JPEG signature
  transmission code is excluded from compilation; the binary no longer
  links WinINet. User-clicked attribution links in About may still launch
  a browser. All previous image carvers and their outputs remain unchanged.
  See `HEIC_HEIF_AVIF_1.8.6.4.6.4.md`.
- **Version 1.8.6.4.6.3** adds independent camera RAW scanning for
  NEF, CR2, ARW, RAF, ORF, RW2, PEF, SRW and CR3. TIFF-derived RAWs
  are identified by compression/CFA/Make information or proprietary
  headers; RAF and CR3 have their own container scanners. One Batch pass
  can select these formats individually or all together. Originals never
  change or overwrite existing exports; damaged candidates may receive
  `.partial` names. The shared Automatic Repair checkbox performs optional
  WIC first-frame decode and can correct one verified dangling TIFF NextIFD
  pointer in a separate recovered copy. It cannot reconstruct destroyed
  proprietary mosaic data and must not be mistaken for full RAW pixel repair.
  The obsolete Configuration > Processing Options group is removed; both
  automatic UI reprocessing and online JPEG fingerprint submission are
  disabled, including saved legacy preferences. All previous image decoder
  modules and reports are unchanged. See `CAMERA_RAW_1.8.6.4.6.3.md`.
- **Version 1.8.6.4.6.2.1** removes the obsolete Software Updates panel
  from Configuration and its first-run enrollment; no automatic update
  requests are issued, including when an older registry setting enabled
  them. Processing Options, Report Settings, Coach Reset, JPEG/PNG/WebP/TIFF
  extraction and all existing logs remain unchanged.
- **Version 1.8.6.4.6.2** adds independent TIFF (both byte orders),
  BigTIFF and DNG extraction from arbitrary binary streams. It follows
  directory, SubIFD, tile, strip and thumbnail references to estimate the
  embedded file boundary. A TIFF file does not declare its total byte size,
  so embedded files may have undecidable trailing unreferenced bytes.
  The common Image Automatic Repair option checks structure and attempts a
  Windows WIC pixel decode; it only creates a separate repaired copy for a
  dangling NextIFD pointer that can be verified. Camera DNG pixel decoding
  may require an installed Windows codec. The Options → Check for Updates
  menu item is removed. JPEG, PNG and WebP decoder modules are untouched.
  See `TIFF_DNG_1.8.6.4.6.2.md` for limitations and detailed tests.
- **Version 1.8.6.4.6.1** adds independent WebP RIFF carving for VP8, VP8L,
  VP8X and animated ANIM/ANMF streams, Google's official statically linked
  libwebp 1.6.0 decoder for **Release x64** (no Windows codec needed),
  conservative RIFF size/padding repair and a separate WebP CSV report.
  Deep checking decodes the full still image or **all animation frames**,
  with a bounded per-file allocation limit. Original WebP bytes stay intact;
  `REPAIRED_STRUCTURE_ONLY` is explicit when pixel decoding exceeds that
  guard. JPEG and PNG/APNG modules are unchanged. See
  `WEBP_1.8.6.4.6.1.md` for limits and test instructions.
- **Version 1.8.6.4.6.0.1** fixes a reproducible PNG/APNG extraction crash
  caused by a 1 MiB copy buffer on a batch worker's thread stack. The buffer
  now lives on the heap and the PNG report header/first-candidate offset are
  flushed immediately, so an early failure leaves useful forensic context.
  The new regression test runs carving with only a 256 KiB thread stack.
  JPEG modules and all output bytes remain unchanged.
  See `PNG_APNG_STACK_HOTFIX_1.8.6.4.6.0.1.md`.
- **Version 1.8.6.4.6.0** introduces a separate `PngRecovery.cpp` module for
  PNG and APNG from arbitrary binary inputs. The legacy JPEG decoder, the
  64-bit JPEG carver, the JPEG integrity/repair engines and all JPEG names
  remain **byte-for-byte identical to the verified 1.8.6.4.4.1 source**.
  PNG and APNG are separate choices in the format selector; both types are
  stored under `EXTRACTED/PNG/` (APNG originals retain an `apng` filename
  component and `.png` extension), and optional additional repaired copies
  go under `PNG_RECOVERED/`. The existing JPEG Automatic Repair checkbox is
  now labelled **JPEG / Image Automatic Repair**; both JPEG and PNG/APNG use
  it without adding another manual post-processing step. Detailed per-input
  PNG logs are `*.png.txt`. When repair is enabled, every exported PNG/APNG
  is checked and reported in `REPORTS/png_integrity_report.csv`.
  Repair only attempts CRC metadata correction or a missing IEND marker,
  and original extracted files are never modified. Windows WIC decoding
  checks the default PNG image; it does **not** fully verify the remaining
  APNG frames. The test instructions are in `PNG_APNG_1.8.6.4.6.0.md`.
- **Version 1.8.6.4.4.1** fixes the original decoder's confirmed x64
  `0xC0000005` access violation in `CjfifDecode::DecodeDHT()` (formerly
  line 3564) when a damaged JPEG declares thousands of Huffman symbols.
  The old decoder stored at most 256 symbols but subsequently indexed
  the 257-element scratch buffer at index 2756. Now the segment length,
  the available symbol bytes and the maximum 256-symbol count are validated
  before the buffer is used. A malformed candidate is reported and its
  marker decode aborts safely; `Extract All` can continue searching for the
  next `FF D8 FF` without deleting or deduplicating other exports.
  Valid DHT processing, AVX2, both export engines, auto repair, file-worker
  limits and all earlier acceleration remain unchanged. The **1.8.6.2.1**
  branch receives exactly the same crash guard, but none of the newer legacy
  optimizations. See `LEGACY_DHT_CRASH_FIX_1.8.6.4.4.1.md`.
- **Version 1.8.6.4.4** removes an unnecessary legacy JPEG marker parse
  between finding a candidate `FF D8 FF` and reopening that candidate for
  actual export. The previous code analyzed each candidate immediately
  after finding it, closed the file, reopened it and analyzed it again before
  `ExportJpegPrepare()` / `ExportJpegDo()`. The candidate is now parsed once,
  in its original mandatory position immediately before export. The
  signature search, two independent extractors, report saving, filenames,
  automatic repair and the dirty-image flag governing full pixel decoding
  are unchanged. The old code did **not** perform full pixel decoding twice
  in the usual case, so this is an optimization of repeated marker parsing,
  **not a promised 2× end-to-end speedup**. The new source regression and
  all previous portable differential tests pass; a Windows build and full
  binary comparison on both control datasets are still required. See
  `LEGACY_SINGLE_PARSE_1.8.6.4.4.md`.
- **Version 1.8.6.4.3** accelerates a second legacy bottleneck: the forward
  search for an embedded `FF D8 FF` JPEG signature. It uses the previous
  `SkipNonFF` cache-window helper to avoid repeated `Buf()` calls for ordinary
  bytes, but still checks **every `FF` candidate with the unmodified original
  triple-byte comparison**. No new JPEG plausibility filter is introduced;
  the parser still examines every candidate that the old search could find.
  For the interactive/status-bar path, overlays, backward searches and other
  signatures, the byte-by-byte algorithm is retained without changes.
  `performance_report.csv` gains eight appended per-source columns splitting
  the legacy stage into initial analysis, exact signature search, image parsing,
  export, log saving, search calls, parse calls, and non-FF bytes safely skipped.
  A portable **557,524-case** differential test checks first-match offsets,
  unsuccessful-search positions and buffer status against the original loop;
  The user has since confirmed bit-for-bit identical exports on both Windows
  control datasets.
  See `LEGACY_SIGNATURE_1.8.6.4.3.md`.
- **Version 1.8.6.4.2** accelerates the original decoder's *first pass*
  through JPEG entropy-coded scan data. For ordinary data bytes, it searches
  the already cached input window with the C runtime's optimized `memchr`
  rather than calling `Buf()` once per byte. The existing code still reads
  and interprets every `FF` prefix, `FF 00` byte-stuffing sequence, restart
  marker, and end/error condition. It also still handles every cache-window
  refill, preserving disk error behavior. Byte-by-byte decoding remains in
  use for scan dumps, recovery overlays, and fake Motion-JPEG Huffman tables.
  The second full decoding pass, both independent extractors, AVX2 IDCT,
  repair behavior, reports and export naming are unchanged. A portable
  differential test compared **517,524** cases (including truncated files)
  against the original scan logic. The user subsequently verified **exact
  byte-for-byte output agreement** on both the 1,137-file and legacy baseline
  control groups; no numerical end-to-end speedup has been established.
  Details are in `LEGACY_SCAN_1.8.6.4.2.md`.
- **Version 1.8.6.4.1** introduces a faster AVX2 kernel for the original
  decoder's floating-point 8×8 JPEG inverse DCT (IDCT). Its 64×64 lookup
  table is transposed once per decoder instance; processing eight output
  pixels in SIMD lanes preserves the **original per-pixel coefficient order**.
  A 64-case runtime bit-for-bit self-check runs once when a decoder is
  constructed. Only supported AVX2 systems with a passing check use SIMD;
  otherwise the **untouched original scalar loop** runs. AVX2 is still
  restricted to a separate compilation unit, so x64 CPUs without it work.
  The performance CSV gains a final field `legacy_idct_avx2` (1 = in use).
  No SOI/EOI scanning, legacy extraction, reports, filenames, repair rules
  or saved original JPEG bytes are changed. See `LEGACY_DECODER_1.8.6.4.1.md`
  for the comparison method and remaining risks.
- **Version 1.8.6.4** expands the `Parallel files` limit from 32 to **128**;
  the default remains **1** and existing saved choices (1–32) remain valid.
  The actual pool never starts more workers than the number of input files.
  For x64 Windows systems with more than 64 logical CPUs, suspended MFC child
  workers are distributed among available processor groups with each group's
  actual active-CPU mask. If an affinity call fails, extraction continues with
  Windows' normal scheduling and reports how many assignments succeeded.
  On regular PCs with a single CPU group, processor affinity is unchanged.
  The original Win32 target retains its previous Windows SDK target version.
  The x64 SDK compatibility macros now consistently target Windows 7+
  (`WINVER=0x0601`, `_WIN32_WINNT=0x0601`) and Common Controls 6
  (`_WIN32_IE=0x0600`), avoiding MFC v143 C2065 errors in its inline headers.
  The real user measurements and interpretation are in
  `PERFORMANCE_RESULTS_1.8.6.4.md`.
- **Version 1.8.6.3 Performance Diagnostics** runs automatically for every
  batch (regular extraction or standalone JPEG Repair); no extra option needs
  to be enabled. It writes a new, **never-overwritten** UTF-8 CSV under
  `EXTRACTED/REPORTS/performance_report.csv` (or `.run000001.csv`, etc.).
  There is one row per input file, including skipped/empty files, with the
  file size, worker thread ID, file counts, candidate counts, AVX2 usage,
  carver read/scan/parse/copy durations, legacy decoder duration,
  structural/WIC analysis, repair/write duration, thread CPU time and total
  file wall time. The main log prints a summary and the exact CSV path.
- Measurements are observational: **all legacy and modern exports remain
  independent**, with the exact same unique naming and no content filtering.
  Stage totals in the summary add times across parallel workers, so they are
  not mutually exclusive parts of batch wall time. A separate static audit
  appears in `PERFORMANCE_AUDIT_1.8.6.3.md` with recommended optimizations
  pending measured evidence and regression checks.

- Added Visual Studio 2022 (`v143`) x64 Debug/Release configurations alongside
  the unmodified Win32 configurations.
- Extended the original Batch Processing dialog with a separate output
  directory for recovered files.
- Added a format-selection dialog offering **all formats** (`*`) or any
  combination of 20 image extensions. This selection is persisted in settings.
- Added a configurable worker count **1–128 (default 1)**, persisted in settings.
  Version 1.8.3 migrates the prior saved four-worker default to one worker
  using a new `BatchWorkersV2` setting; later user changes persist normally.
- Existing JPEG extraction is mandatory in batch mode when JPG is selected
  (or all formats are selected), and its output is placed in `JPG/` under the
  new extraction directory instead of the log directory.
- **Every newly exported JPEG filename contains `export`**, including the
  64-bit AVX2/SSE2 carver outputs and the legacy batch extractor outputs.
  Version **1.8.5.1 fixes the 1.8.5 collision**: examples are
  `00000001_photo.jpg.carver.export.000001.jpg` and
  `00000001_photo.jpg.legacy.export.000001.jpg`. No content-based deduplication
  is used; both recovery methods' results are preserved separately.
- **Never overwrite an existing recovered JPEG**: both extraction paths now
  reserve output names with exclusive creation (Windows `CREATE_NEW` / CRT
  `wbx`). If a destination already exists, the new output is named with a
  `.run000001`, `.run000002`, etc. suffix before `.jpg`. Reprocessing into the
  same folder therefore preserves existing images and all newly created ones.
- Repeated batch runs preserve text logs and integrity CSV reports as well:
  existing names get the same incremental `.runNNNNNN` suffix. The main batch
  window reports the actual unique integrity CSV path.
- **Version 1.8.6.2** has one **JPEG Automatic Repair** checkbox in the
  original Batch Processing dialog (**off by default**). When enabled, both
  legacy and AVX2/SSE2 extractors return their exact non-overwriting JPEG
  output paths. Each file is Deep-inspected then offered to the conservative
  repair engine within its original batch worker: this is a **single pass over
  the input files**, with no subsequent manual scan of the exported folder.
  The initial inspection result is reused during repair, avoiding an extra
  full JPEG decode. Intact JPEGs are left alone. Extraction of each original
  is unconditional, including visually damaged files.
- The original separate **JPEG Integrity Analysis** checkbox is removed: a
  Deep check is inherently part of JPEG Automatic Repair when enabled.
  With Automatic Repair off, no extra WIC scanline check or repair occurs, and
  the previous fast extraction path remains unchanged (the separate lightweight
  performance CSV is still written in version 1.8.6.3). Its saved setting
  `BatchAutoRepair` defaults to off independently of the old `BatchJpegIntegrity`
  registry setting: upgrading cannot silently turn on extra processing.
- `EXTRACTED/REPORTS/integrity_report.csv` (or an incrementally suffixed name
  if that file already exists) is written as UTF-8 CSV when Automatic Repair
  is enabled, with input and output filenames, verdict, original JPEG
  dimensions, DQT/DHT counts, marker offsets, decoded rows and error details.
  Individual per-source logs still go to the separately configured log folder.
- New standalone 64-bit streaming integrity parser validates JPEG marker grammar,
  segment bounds, quantization values, Huffman tree oversubscription, SOS/SOF,
  byte stuffing, restart marker order and missing EOI. On Windows, it also
  requests full JPEG image decoding from the system Windows Imaging Component
  (WIC) decoder in strips of up to 8 MiB of output pixel memory. This second
  check covers the compressed scan data beyond mere start/end signatures.
  Unsupported images or WIC failures are marked **SUSPECT**, not automatically
  "corrupt". A successfully decoded JPEG may still contain visible artifacts
  if its corrupted bytes form a syntactically valid compressed stream; no
  statistical/pixel-anomaly classifier is included yet.
- **Version 1.8.6** also provides an independent **JPEG Repair** checkbox to the
  original Batch Processing dialog. It reads already extracted `.jpg`/`.jpeg`
  files, including subfolders, instead of reprocessing a raw image or disk
  dump. Choose the existing `EXTRACTED/JPG` folder as **Input Image Directory**
  and the parent `EXTRACTED` folder as **Extracted Image Directory**. The
  Output Log Directory is unused in this mode; a blank log path is accepted.
  If the input is `EXTRACTED` itself, the program automatically uses its `JPG`
  subfolder when present. Previous results inside `JPG_RECOVERED` are excluded
  when scanning a wider source tree.
- JPEG Repair attempts two targeted **lossless compressed-byte edits**:
  adding a missing JPEG EOI marker (`FF D9`) after apparently complete scan
  data, and inserting the standard baseline JPEG Huffman tables when all DHT
  tables are absent (commonly Motion JPEG). Both can be applied together.
  The source JPEG is always opened read-only. No recompression or pixel edits
  are made, and files that already decode successfully are left alone.
- **On Windows, only save a repaired copy if the candidate passes complete
  WIC scanline decoding** with matching image dimensions and valid marker
  structure. A candidate that fails is deleted and marked `UNVERIFIED` in
  the report. Unsupported problems produce `UNSUPPORTED`, while intact JPEGs
  produce `NO_CHANGE`. Even a successful decode does not prove that all
  visual damage was repaired: missing image bits cannot be invented.
- Repaired outputs go to `EXTRACTED/JPG_RECOVERED/` with names such as
  `00000042_photo.jpg.carver.export.000001.jpg.recovered.export.eoi.jpg`.
  Existing originals and recovered results are **never overwritten**; repeat
  output filenames gain `.run000001` etc. The independent UTF-8 CSV report
  is `EXTRACTED/REPORTS/recovery_report.csv`, also exclusively created and
  suffixed on repeat runs. One CSV row per attempted nonempty JPEG gives
  status, repair method, before/after verdicts and the actual output path.
- Automatic Repair also writes `EXTRACTED/REPORTS/recovery_report.csv` for
  each **newly exported JPEG** (one row per export, including intact, unsupported
  and unsuccessful cases), along with the integrity report above. Both CSVs
  reserve unique names across repeated runs. Reports may be produced even when
  no additional recovered JPEG files qualify for saving.
- The repair mode retains the 1-128 independent-file worker pool and does not
  reread the original raw data array. File type selection and Automatic Repair
  apply only to the original extraction mode; the standalone JPEG Repair option
  takes precedence if selected.
- Existing per-file JPEG analysis and text logs remain available.
- The bundled Win32 manifest now uses an architecture-neutral identity for
  both the application and Common Controls, so the x64 EXE no longer declares
  an x86-only side-by-side dependency (startup hotfix after the first x64 build).
- Batch Processing now defaults to scanning subdirectories.
- Batch processing runs on a dedicated MFC worker thread. Progress and completion
  are posted to the UI thread, allowing the main window to paint and minimize.
  The current file count and percentage are also written to the window title,
  which remains visible in the Windows taskbar when minimized.
  The File/menu commands and window close are blocked during the batch.
- Added `JpegCarver.cpp`: an independent **64-bit streaming** JPEG SOI/SOF/SOS/EOI
  scanner and extractor which reads raw sources, including `.img`, `.dd`, and
  `.bin`, without loading the source or uncompressed photo into memory.
  Recovered JPEGs are written to `JPG/`; structurally plausible files with a
  missing EOI are preserved as `.partial.jpg` (8 GiB output safety limit for
  an incomplete candidate). Every input gets a corresponding `.modern.txt`
  report listing 64-bit offsets, dimensions, marker counts, status and totals.
- Added runtime CPU detection: AVX2 signature scanning when the CPU **and OS**
  support AVX2; SSE2 fallback on x64. AVX2 code is isolated in its own
  translation unit so older CPUs can still launch the application.
- Up to 128 independent source files may now be **fully analyzed and carved
  concurrently**, using a separate legacy decoder, thread-local configuration,
  and thread-local diagnostics for each worker. Version 1.8.2 serialized the
  old decoder, limiting acceleration; version 1.8.3 removed that bottleneck,
  but mistakenly failed to copy the requested worker count into the job.
  **Version 1.8.4 fixes this missing assignment.** The main batch log now
  reports requested vs actually created workers for each run.
  The signature database is initialized by the UI and only read by workers.
  One input file still uses only one worker, even if 128 are selected; no
  single-image chunk parallelism has been implemented.
- Legacy extraction still runs on files at most 4 GiB, so **some images may
  be recovered twice** under different names. Keep both results when checking
  damaged files; deduplication is not yet implemented.
- Zero-byte inputs are excluded from recursive discovery and checked again
  before decoding in case they became empty during a batch run.
- Large sources over 4 GiB are handled by the new carver; the legacy analysis
  for those sources is replaced by a pointer to the `.modern.txt` report.
  The old single-file UI analyzer still has its original 32-bit offsets.
- Added overflow checks and memory limits for large in-memory bitmap previews.
  A SOF with 30,000 x 30,000 dimensions can be recognized and extracted **as
  compressed JPEG bytes**, but full-color bitmap rendering is intentionally
  skipped for images too large for the old renderer.
- The About dialog and Windows version strings show version 1.8.6.4.6.4 x64,
  with original author attribution and a separate 2026 modernization label.

**Test status:** Versions through **1.8.5.1 x64** compiled and ran on Windows
(user confirmed). AVX2 improves throughput; the 1.8.4 fix improved the user's
100-file batch from 2m55s (one worker) to 1m51s (four workers). JPEGs larger
than 10,000 x 10,000 have also been successfully exported. The user's 1.8.5
Deep report exposed 564 duplicated output paths because the two extractors
were writing to matching names, potentially destroying distinct output bytes.
The user confirmed **all 1137 extracted JPEGs were preserved in 1.8.5.1**.
The user confirmed 1.8.6.2 x64 runs correctly with one and four workers,
with a major throughput advantage from four. The user also supplied four
**1.8.6.3** performance reports showing 100 input files, 573 modern and 564
legacy JPEGs each time, plus three verified extra repairs with Automatic
Repair enabled. The user confirmed version **1.8.6.4** compiles and runs with
8 workers. The user also tested **1.8.6.4.1**, noticed faster operation and
used independent software to verify **no byte differences in the extracted
JPG files**. Version **1.8.6.4.2 x64** then passed the Windows test with
**1,137 exact original exports + 3 repaired**,
byte-for-byte identical to the previous build and also matching the independent
legacy controls from 1.8.4.1. The user has now confirmed that
**1.8.6.4.3 x64** produces byte-for-byte identical original JPEG exports on
both control datasets: 1,137 originals + 3 repaired in the 100-input group,
and 122 originals in the separate 40-input group, also matching outputs from
versions before optimizing the old decoder. The user then confirmed that
**1.8.6.4.4** exported both control groups bit-for-bit unchanged, with a
measured approximately 1–2% aggregate per-file time improvement. A new large
input (1,415,089,642 bytes) nevertheless reproduced an old **legacy DHT
out-of-bounds crash** in both 1.8.6.2 and 1.8.6.4.4, with and without auto
repair and with one, four or eight workers. The Windows debugger identified
an out-of-bounds symbol-array index **2756** in `DecodeDHT()`. The new
**1.8.6.4.4.1** crash guard was subsequently confirmed on Windows: both
1.8.6.4.4.1 and the matching 1.8.6.2.1 control build exported 14,587 JPEGs
plus 30 repaired copies with byte-for-byte identical results. The user also
confirmed that 1.8.6.4.5 preserved the previous JPEG outputs bit for bit.
The user also confirmed 1.8.6.4.6.0.1 runs on Windows. Two PNG integrity
reports show 10,145 extracted PNGs per run, with 19 CRC discrepancies:
10 structurally and pixel-verified repaired copies and 9 unverified repair
candidates deliberately rejected. A JPEG report still records 1,137 exports
and 3 repaired copies.
The user confirmed 1.8.6.4.6.1 works on Windows. Version 1.8.6.4.6.2
still requires a Windows Release x64 build and control-group comparison.
Portable Linux checks cover
repeated extraction into identical output paths without overwriting, marker integrity,
truncation, bad Huffman tables and 30,000 x 30,000 headers. New 1.8.6 portable
repair tests also verify that stripped EOI markers and canonical DHT can be
restored from real baseline JPEGs, and Pillow decodes the result to **exactly
the same RGB pixels** as the original. Linux uses structural-only acceptance
in tests (`STRUCTURE_ONLY`); **Windows WIC gatekeeping requires on-device
verification**. The 1.8.6.2 portable integration smoke test exercises the
same-pass pipeline from a raw disk-image byte stream through JPEG carving,
Deep analysis and additional recovered-copy creation, checking that neither
the raw input nor the original exported JPEG changes.
The portable new JPEG-carver module passed Linux native tests and ASan/UBSan:
complete/rejected/truncated SOI candidates, 30,000 x 30,000 metadata, and
extracting a JPEG whose byte offset is beyond 4 GiB in a sparse input file.
The 1.8.6.4.2 legacy scanner passed 517,524 randomized/exhaustive differential
cases with identical marker offsets and truncation status, including an
ASan/UBSan run (leak detection disabled on this restricted host). The previous
AVX2 IDCT self-test and 10,000-block equality check also passed again.

**NOT YET IMPLEMENTED:** Full AV1/HEVC image-bitstream reconstruction, complete
HEIF collection/sequence pixel verification, camera RAW mosaic pixel
reconstruction, and some proprietary/fragmented RAW variants. Full APNG animation-frame decode
verification, recovery of missing
PNG IDAT compressed bytes, missing entropy reconstruction, fragment stitching, restart-based
salvage, pixel-by-pixel artifact scoring, recovery from overwritten bytes,
and preview rendering of huge bitmaps. `EOI_FOUND_NOT_PIXEL_VERIFIED` means a
plausible JPEG structure terminated with EOI; it is **not** proof of intact
pixels or a completely decodable file. This development version must be
verified on disposable test copies before serious recovery work.

The existing JPEG decoder is not guaranteed to extract every corrupted JPEG.
More advanced reconstruction may eventually attempt damaged fragments, but
bytes that were overwritten cannot be recovered from this JPEG alone.

## Windows build (developer preview)

1. Install Visual Studio 2022 with **Desktop development with C++**,
   **MSVC v143**, **Windows SDK**, and **MFC for latest v143 build tools**.
2. Open `JPEGsnoop.sln`.
3. Select `Release | x64` and build the solution.
4. First test with `Parallel files = 1` and a small copy of input. Then try
   `2` and `4`, and only then increase concurrency if useful. Saving logs and
   recovered files on a different physical disk from the read-only source is
   recommended. The 1.8.6.4.6.4 Windows build still needs your test. Windows Task
   Manager shows one JPEGsnoop.exe **process** with multiple threads; use
   its Threads column and CPU logical-processor view to observe activity.

## Confirmed target behavior

- Native C++/Windows x64 executable, with the original main window and menu.
- Scan folders of arbitrary files as well as `.img`, `.dd`, `.bin` image files.
- Choice of all supported image families in one pass, or a custom subset.
- Attempt recovery regardless of file damage; label partial results rather
  than silently discarding them.
- Independent source, logs, and recovery directories.
- Sort recovered files into directories named by their validated format.
- 1–128 concurrent source files (one by default); each now owns a legacy decoder.
- Preserve JPEGsnoop's detailed JPEG structure, DQT, EXIF and forensic reports.
- Support large 30,000 x 30,000 images without requiring full bitmap decoding
  merely to extract compressed bytes.

## Recovery safety

Operate on a forensic image or read-only source. Store the output on a
different volume. A new engine should record byte offsets, outcome details,
checksums, and warnings; it must not modify the source data.
