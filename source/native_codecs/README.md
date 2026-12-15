# P5.1 native codec foundation

This directory is an independent static library and bounded validation interface.
It does not change JPEGSnoop's existing decoder, recovery, renderer, build project,
workflow or fallback selection. Integration requires its own product qualification.

## Provenance and dependency closure

The codecs were independently authored for
[matedwq/Classic-Photo-Viewer-UI](https://github.com/matedwq/Classic-Photo-Viewer-UI),
pinned to commit
`a7a1686ba4ae2ded83943b6e7d5843cebe4f386cd328723a7e88f4b6e6199437`.
`PROVENANCE.json` records each upstream path, Git SHA-256 blob identity, exact byte
count, SHA-256 content identity, destination, and any local patch. It also records
the exact current-state documents used for this review.

The selected decoder/canvas dependency closure contains 51 files, originally
197,639 bytes. Forty-nine source files are copied byte for byte. Two files have
architecture-only changes recorded in `patches/arm64-portability.patch`, with
their exact original bytes retained in `patches/originals`. Thirty-four upstream
native tests and the small test dispatch declaration are also copied verbatim.
The test-only PNG/TIFF dispatch shim does not claim to qualify the viewer's
complete dispatcher.

`LICENSE` and `THIRD_PARTY_NOTICES.txt` are exact upstream copies: the original
code is MIT, with BSD-3-Clause libwebp notices for probability tables and animation
blend arithmetic. They must accompany reuse and distribution as applicable.
Existing JPEGSnoop licensing and attribution are not changed.

No viewer UI, artwork, icon, toolbar, Windows resource, metadata inspector, file
I/O wrapper, external codec implementation or runtime library is imported.
`asset_pack.hpp` is the unavoidable pure codec dependency providing byte-vector
and span aliases and the 64 MiB PNG/GIF/DEFLATE limit. The asset packing source,
asset entropy source and all packed assets are excluded.

## Upstream qualification evidence and actual scope

These are claims recorded by the pinned upstream project, not a new independent
replay of those historical Actions runs. The latest recorded FULL regression is
[49551011811](https://github.com/matedwq/Classic-Photo-Viewer-UI/actions/runs/49551011811),
132 Linux / 133 Windows CTests on the earlier
`e33fd61e86b8ad04b0393e6059870e43364febd9c29df7dad0f7c565b50407e9`
baseline. Some optional Linux JPEG oracles were skipped there; mandatory Windows
WIC checks remained required. The repository's current-state journal, TIFF scope
and AVIF scope take precedence over historical README status text.

| Family | Imported native scope | Material exclusions / qualification boundary |
| --- | --- | --- |
| BMP | BI_RGB 24/32-bit, top-down or bottom-up, opaque BGRA8 | Indexed/RLE/bitfields and older DIB profiles remain outside this codec. Upstream P1.1 scope. |
| PNG/APNG | Legal static colors/depths, Adam7, tRNS, 16-to-8-bit rounding; all animation rectangles, separate poster, blend/dispose | No ICC/gamut/HDR management. PNG/APNG input and individual raster cap 64 MiB, plus filtered-stream cap. Upstream P2.2 closure run 48340429836. |
| GIF | GIF87a/89a LZW, palettes, transparency, interlace, every frame, canvas/disposal | Plain Text rendering is deferred. Raw timing/loop fields are not exercised as a GUI playback timer here. Upstream P2.3 closure run 48352718226. |
| JPEG | 8-bit Huffman SOF0/SOF1 sequential, multiscan, SOF2 progressive, gray/RGB/YCbCr/CMYK/YCCK; scalar and guarded AVX2 | Arithmetic, lossless, other precision, DNL, hierarchical/other deferred modes; MPF graph coverage remains partial. No ICC color management. Upstream P2.1 closure run 48317575233. |
| TIFF | Classic/BigTIFF, II/MM, strips/tiles, allowed chunky/planar and gray/indexed/RGB/CMYK profiles; uncompressed, PackBits, LZW, DEFLATE, baseline JPEG7, CCITT2/3/4, orientation1..8 | Decoder returns first IFD only. More top-level pages or SubIFDs never receive whole-document FULL_DECODE. OJPEG6, float/signed/HDR, Predictor3, private compression and other excluded layouts need fallback. Upstream scope: `docs/TIFF_SCOPE.md`; closure run 48470178512 records 3412 exact direct/dispatch comparisons and 237 negatives. |
| WebP | VP8L, VP8 keyframes, ALPH, full animation rectangles and canvas blend/disposal | Canvas follows upstream transparent-black background policy; ANIM background is retained metadata. ICC/EXIF processing is separate. Upstream P3.1g closure run 48511823712 includes actual 2/4/8-partition VP8 and animation qualification. |
| HEIF | Not imported in P5.1; limited native implementation **exists** upstream | Upstream P3.2f has qualified Main/Main Still/Main10 and a narrow RExt profile, 8/10-bit 420/mono, supported transforms, flat grids and straight alpha. Other RExt, sequence/inter, 422/444, HDR/ICC, nested grids/overlay and premultiplied alpha are outside that profile. Qualification and dependency import are separate follow-up work. |
| AVIF | Not imported in P5.1; native AV1 reconstruction and direct AVIF implementation **exist** upstream | P3.3g.2a header reconciliation is FULL-qualified. P3.3g.2b direct SDR BGRA is **TESTING** in the pinned current-state document: local 96 positives / 51 negatives / 3,374,221 exact pixels are recorded, with fresh full Windows/Linux qualification pending. Alpha, grids, item graphs, transforms and ICC/HDR remain later scope; no production dispatch claim. |

Sources for the table are pinned `docs/STATUS.md`, `docs/CURRENT_STATE.md`,
`docs/DEVELOPMENT_STAGES.md`, `docs/TIFF_SCOPE.md`, `docs/AVIF_DIRECT_COLOR.md`,
the selected public headers, and the immutable upstream native tests. Historical
run numbers above are provenance, not new JPEGSnoop qualification verdicts.

## Validation interface and conservative failure semantics

`Validation.h` exposes synchronous, immutable-span `validate(bytes, options)`.
It does not read or write files, start threads, call a platform codec, or modify
recovery candidates. Returned rasters are consumed for validation; the underlying
native decoder APIs remain available separately for a future renderer adapter.

| Status | Evidence and intended interpretation |
| --- | --- |
| `FULL_DECODE` | Every declared primary visual frame was decoded and composited once; a separate APNG poster was also decoded. This means supported raster coverage, not universal metadata or color-management conformance. |
| `STRUCTURE_ONLY` | Requested structural preflight, or a successful primary raster with explicitly incomplete document coverage such as TIFF pages/SubIFDs, JPEG MPF or unexamined trailing bytes. |
| `CODEC_UNAVAILABLE` | Unknown/deferred family, known variant exclusion, explicit resource/work limit, invalid requested limit expansion, unavailable allocation, or an upstream rejection whose cause cannot be classified conclusively. Keep the qualified fallback eligible. |
| `DECODE_FAILED` | Positively identified malformed structural framing, such as an out-of-range required range, PNG CRC mismatch, missing mandatory terminal marker or TIFF IFD cycle. This is kept distinct from unsupported/limit failures. |

The imported BMP/PNG/GIF/TIFF implementations intentionally combine malformed
and unsupported conditions in generic `runtime_error`. Their exceptions **must
not** automatically become an invalid-candidate verdict. The adapter reports
`UPSTREAM_REJECTION_UNCLASSIFIED` with `decode_attempted` and diagnostic text;
this also applies to corrupt entropy whose formal cause has not been separated
from unsupported native profiles. A future typed upstream error taxonomy may
improve classification without weakening today's recovery fallback behavior.

Coverage records distinguish supplied bytes, a known leading container extent,
unexamined trailing bytes, known/unknown frame count, expected/returned/composited
frame counts, separate poster coverage, and untraversed image graphs. TIFF has no
declared whole-file byte extent, so none is invented. TIFF top-level directory
count is indexed, while only the first raster is decoded; SubIFD image graphs
remain explicitly unknown. Metadata thumbnails are not primary animation frames.
If an aggregate decoder throws, the adapter cannot observe its internal partial
frames and reports only the confirmed rasters returned to the caller.

Two FNV-1a 64-bit digests record rectangle and displayed-canvas bytes, including
LE32 dimensions for each raster. They are diagnostic parity values, not
cryptographic integrity checks. Provenance and external artifact integrity use
SHA-256. Animation loops are not repeated and playback timing is not validated.

## Bounds and architecture

The adapter accepts at most 256 MiB input, 256 MiB per BGRA raster, 128 MiB retained
animation rectangles/poster, 4096 frames, and 512 MiB aggregate displayed-canvas
work. Callers may lower these limits, never expand them. PNG/GIF and DEFLATE retain
their stricter 64 MiB input/raster/expanded-stream limits. JPEG has an inherited
256 MiB combined working budget and 512-scan cap. TIFF keeps its per-block/group,
fax, JPEG and expanded-work limits. WebP keeps its bounded entropy/groups and
frame limits. These are capability exclusions, not malformed-image verdicts.

These caps are **not** a whole-process peak-memory promise or a wall-time bound:
input, intermediate codec buffers, retained frames and compositing copies can
coexist. Multiplying them by worker count requires a separate admission/memory
policy before recovery integration. No hidden workers are created here.

Original CMake and `build_architecture.hpp` admitted x64 only. The two recorded
patches admit 64-bit x64/ARM64 and exclude CPUID headers when scalar is forced.
ARM64 forces `CPV_JPEG_FORCE_SCALAR`; no AVX2 object, x86 intrinsic or CPUID/XGETBV
probe is compiled. On x64, AVX2 objects have separate per-file ISA flags and are
called only after the original CPUID/OSXSAVE/XGETBV checks. Baseline objects do
not receive AVX2 flags. Floating-point contraction remains disabled/strict
(`/fp:strict`, `-ffp-contract=off`). No codec algorithm, table or rounding rule was
changed. Native Windows x64 and native Windows ARM64 qualification are separate
gates; an x64 scalar test is not an ARM64 execution claim.

## Reproducible isolated tests

The Python runner requires a fresh output directory. It verifies all imported
file identities, exact patches and dependency closure before and after testing,
builds the static archive, runs all 34 preserved upstream native tests, and runs
the independent adapter matrix. Three preserved tests use a clearly labelled
test-only PNG/TIFF dispatcher. The JPEG final test builds a separately named
scalar library for exact automatic/scalar comparison. Scalar-only test binaries
use throwing traps for guarded direct-AVX2 references; these traps are never part
of the production library. Existing upstream lossy-JPEG oracle tolerances are
preserved unchanged; the new analytical adapter pixel fixtures are exact.

```sh
python tests/P51NativeCodecs.py --provenance-only
python tests/P51NativeCodecs.py --out /fresh/p51-x64 --arch x64
python tests/P51NativeCodecs.py --out /fresh/p51-scalar --arch x64 --scalar --sanitize
python tests/P51NativeCodecs.py --verify /fresh/p51-x64/report.json
```

Windows uses the matching MSVC developer environment and explicit `--arch x64`
or `--arch ARM64`; its library/test targets use `/MT`. No external codec SDK is
downloaded. The portable non-recovering UBSan mode is test-only. `report.json` is a scoped
`PASS_FOUNDATION`, never a product, P5-wide or release verdict. `adapter.json`
contains deterministic observations suitable for exact cross-architecture
comparison. Upstream benchmark text is retained as evidence, without inventing a
new timing threshold.

`tests/P51FoundationEvidence.py` independently replays the reports and raw test
logs, checks archive/binary identities, and compares the exact adapter matrix
plus eight large generated baseline/progressive JPEG raster hashes across
configurations. The latter are a native cross-architecture parity control, not
an independently authored JPEG decoder. Native PE32+ machine types and the full
import table are checked separately, with no MFC/ATL, dynamic CRT, platform
image codec or external codec runtime admitted. A known source-file manifest and
the unchanged tracked product-source manifest must agree between runs. The
private prospective workflow adds native Windows x64 automatic/scalar, ARM64
scalar, Linux non-recovering UBSan, and an exact cross-run replay gate; its
publication and actual CI results are distinct from local qualification.

An independent CMake entry point is also provided:

```sh
cmake -S source/native_codecs -B /fresh/p51-cmake
cmake --build /fresh/p51-cmake --config Release
ctest --test-dir /fresh/p51-cmake -C Release --output-on-failure
```

Set `JPEGSNOOP_CODEC_AVX2=OFF` for a scalar x64 build and
`JPEGSNOOP_CODEC_TESTS=OFF` for the isolated archive only. No root product project
or workflow is changed by this entry point. CMake availability and native CI
execution must be reported separately from the direct compiler runner.
