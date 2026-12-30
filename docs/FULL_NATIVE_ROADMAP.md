# Full native implementation roadmap after 1.8.6.9

Baseline: qualified 1.8.6.9, aefaaf0913e7ae0c322ed316d038287ba2112039, run 50254542254 (23/23). Owner reports extraction equality with 1.8.6.6 on 500,000 files.

## Definition of completion

Own C++23 application, recovery, repair and supported pixel/metadata paths. Remove external media codec runtime and build restoration dependencies only with coverage proof. Windows Win32/GDI/Shell/COM OS integration and static CRT/STL remain legitimate. WIC, libheif, libwebp and independent codecs may remain test oracles, not hidden runtime fallbacks at the final gate. Preserve applicable licenses and exact provenance for reused Classic-Photo-Viewer-UI implementations. Do not equate native with written from scratch. Structural extraction is not full pixel decode; do not require video transcoding or arbitrary RAW sensor demosaic merely to carve byte ranges. No silent feature loss.

| Stage | Implementation | Required exit |
| --- | --- | --- |
| N0.1 | Actual imports, delay imports, linker maps, optional LoadLibrary/COM paths, build inputs and per-family dispatch/fallback census | Complete coverage matrix and pinned references |
| N0.2 | Typed result taxonomy, immutable bounded I/O, independent conformance/fuzz/sanitizer oracles, memory and Stop budgets | No ambiguous FULL_DECODE, exact baseline manifests |
| N1.1 | BMP indexed/bitfields/RLE and admitted DIB variants; complete GIF/PNG/APNG accepted color/frame paths | Independent raster/canvas parity and malformed negatives |
| N1.2 | Native JPEG entropy, pixels, preview and repair validation, preserve both extraction engines; baseline/progressive/restart/CMYK/YCCK and remaining accepted profiles | Exact extracted and established repaired bytes, qualified independent pixels |
| N1.3 | WebP RIFF, VP8L, alpha, animation blend/dispose/loop and metadata | Complete libwebp/demux oracle parity |
| N1.4 | WebP VP8 lossy, partitions, prediction/filter, YUV/alpha; qualify scalar then SIMD | Actual dispatcher parity and speed; remove libwebp/demux/sharpyuv and Restore_WebP only after full coverage |
| N2.1 | TIFF/BigTIFF accepted compression, strip/tile, predictors, endianness, sample layouts, pages and NextIFD/SubIFD | Independent page/graph and pixel proof, padded-tile bounds |
| N2.2 | DNG/RAW structure, metadata and previews, all existing RAW families | Exact source spans; distinguish optional sensor decode |
| N2.3 | PSD/PSB merged and required layer/channel/resource validation, RLE/ZIP/predictor | Full composite and declared document coverage |
| N3.1 | Native HEIF/AVIF ISO BMFF item graph, extents, properties, grids, alpha, transforms | Exact container recovery and item graph fixtures |
| N3.2 | Import qualified native HEVC viewer core with pinned provenance; expand required Main/Main Still/Main10/RExt, alpha/grid/transform | Independent conformance and pixels on actual accepted profiles |
| N3.3 | First qualify viewer AV1/AVIF, then adopt reconstruction, color, grids, alpha and required bit depths | Full declared native AVIF coverage; remove libheif/WIC paths only when qualified |
| N4.1 | JP2/J2K boxes, codestream, entropy, wavelet, progression, precision, components and tiling | Independent JPEG 2000 pixel and extraction conformance |
| N4.2 | JPEG XL native container, modular/VarDCT, alpha/color and animation required by supported inputs | Independent full declared decode, no installed codec reliance |
| N4.3 | Audit remaining encoder/export/repair/metadata and media loading paths; preserve native video carving/parts | No remaining required external media path |
| N5.1 | Weighted process-wide native byte/work admission, bounded per-worker scratch, cancellation | 1–128 workers, no memory multiplication or Stop regression |
| N5.2 | Scalar hotspots, x64 AVX2 and ARM64 NEON dispatch, tables/buffers, PGO/LTCG holdout | Same-host balanced performance and size gates |
| N6.1 | Remove final codec dependencies and build-time restoration; audit imports and actual dispatch | Offline clean build and one EXE per arch, no external codec libraries, legal notices |
| N6.2 | Full fresh qualification, all 49 historical cases plus expanded corpus, both arch, Linux replay, fuzz/sanitizers, sparse >4 GiB, GUI/DPI and owner corpus | All required gates pass; explicit support coverage |
| N7 | Publish exact qualified EXEs, clean source root, EXE-only ZIPs and checksums; archive evidence | Verified stable publication |

## Version and architecture policy (owner, 2026-12-18)

Final fully native release: **1.8.7** (Windows PE numeric version 1.8.7.0). Intermediate milestones use **1.8.6.9.1, 1.8.6.9.2, ...**, sequentially; no 1.8.7.x intermediate series or 1.8.8.0 target. Intermediate labels are public development/release labels, not five-component Windows PE fields: when packaging is first needed, define and test a separate valid four-component numeric FileVersion/ProductVersion and the full textual release identity without claiming Windows supports five numeric components. N0.1 is inventory-only and does not change current production version fields.

Prospective milestone mapping:
- 1.8.6.9.1: N0 inventory, baseline, typed validation and budgets.
- 1.8.6.9.2: N1.1/N1.2 core raster and JPEG.
- 1.8.6.9.3: N1.3/N1.4 WebP.
- 1.8.6.9.4: N2 TIFF/DNG/RAW/PSD.
- 1.8.6.9.5: N3.1/N3.2 HEIF/HEVC.
- 1.8.6.9.6: N3.3 AVIF/AV1.
- 1.8.6.9.7: N4.1 JPEG 2000.
- 1.8.6.9.8: N4.2/N4.3 JPEG XL and remaining media.
- 1.8.6.9.9: N5/N6.1 admission, optimization and final dependency elimination.
- Further 1.8.6.9.N increments as needed for qualification; 1.8.7 only when N6.2/N7 pass.

Public release names, archive filenames, About and visible architecture labels for new versions use **AMD64** and **ARM64**, e.g. JPEGsnoop-1.8.6.9.1-AMD64.exe. Existing 1.8.6.9 and historical assets remain immutable. Internal MSVC/CMake/runner architecture identifiers may remain x64 where required; translate at the public boundary. Do not change historical reference filenames or CI identifiers by global replacement. Release ZIPs contain exactly one corresponding EXE. Preserve all existing functional/performance/ownership gates.

## Mandatory stage invariants

- Pin 1.8.6.6 and 1.8.6.9; exact count, name, size, SHA-256, source offset and public reports for extraction; preserve both JPEG engines, repair and duplicate semantics. No input modification.
- Native codec unit tests are not product dispatch proof. Measure real fallback reasons and typed FULL_DECODE/STRUCTURE_ONLY/CODEC_UNAVAILABLE/DECODE_FAILED coverage. Preserve acceptance until qualified replacement; no false complete-decode claim.
- Native AMD64 and ARM64, independent Linux/sanitizer and conformance tests, bounded malformed input, large offsets, memory and Stop. Keep exact established repairs; for lossy pixels use separately declared standard-based independent rounding oracle where justified.
- Same-host balanced repeat-spread and slowdown limits of 5%; no result selection or blanket waivers. Measure actual full EXE separately from harness. No UPX; justified size growth only for coverage or repeatable benefit.
- Keep official license notices and provenance. Keep clean production source only in Main; tests/docs/archive elsewhere. No new runtime DLL, PDB, auxiliary executable.
- Freeze candidate and select PGO/LTCG per architecture using held-out corpus; qualify exact binary, no rebuild after selection.

The raster work through [APNG](N1_1_APNG.md) is followed by
[N1.2 JPEG Baseline](N1_2_JPEG_BASELINE.md),
[JPEG Progressive](N1_2_JPEG_PROGRESSIVE.md),
[JPEG CMYK and YCCK](N1_2_JPEG_CMYK_YCCK.md) and
[extended sequential JPEG and DNL](N1_2_JPEG_EXTENDED.md). The
[display and repair checks](N1_2_JPEG_PRODUCT.md) cover the document and
both Batch repair routes. Retain Windows verification pending complete
accepted-profile and dispatch qualification.

[Native WebP](N1_3_WEBP.md) covers N1.3 and the VP8 scalar and dispatched
paths of N1.4. Keep the existing verifier pending independent performance,
broader admission and product dispatch qualification.

[N2.1 TIFF and BigTIFF](N2_1_TIFF.md) extends the P5.2 validator with
product checks and independent block, page, graph and repair evidence.
[N2.2 DNG and camera RAW](N2_2_RAW.md) separates a structural index of
the recovered document from independent preview pixel evidence.
[N2.3 PSD and PSB](N2_3_PSD.md) checks merged and layer channels, masks,
thumbnail images and exact recovered spans. Opaque content remains partial.
[N3.1 and N3.2](N3_2_HEVC.md) cover immutable HEIF and AVIF item ranges,
HEVC sample reconstruction and Win32 display. The earlier Batch verifier
remains until independent replacement qualification.
[N3.3 AVIF](N3_3_AVIF.md) checks the isolated viewer before application
admission and independently verifies AV1 samples, grids, alpha and transforms.
[N4.1 JPEG 2000](N4_1_JPEG2000.md) covers native JP2 and J2K display,
exact duplicate handling and independent component reconstruction.
[N4.2 JPEG XL](N4_2_JXL.md) covers fragments and complete composited
sequences with frozen and live independent reconstruction.
[N4.3 media audit](N4_3_MEDIA.md) builds the independent recovery
configuration alongside the original verification controls.
[N5.1 worker and decode admission](N5_1_ADMISSION.md) exercises shared
resource limits, exact recovery under pressure and Stop before work claims.
[N5.2 product PGO](N5_2_PROFILE.md) compares fresh native GUI links and
retains independent dependency and timing evidence on each architecture.
[N6.1 offline source](N6_1_OFFLINE.md) isolates a reproducible production
tree and audits the actual object archives, imports, dispatch and build inputs.
[N6.2 fresh qualification](N6_2_QUALIFICATION.md) binds the same source
archive and exact profile images to every ordinary application check.
