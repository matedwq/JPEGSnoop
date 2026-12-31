# Native WebP validation, development 1.8.6.9.3

N1.3 and scalar N1.4 use the pinned Classic-Photo-Viewer-UI implementation
in `source/native_codecs`. The source identity, original files and complete
patches are in PROVENANCE.json and patches. The license and attribution in
that tree still apply. The new local interface is Webp.h.

## Contract

A single parse bounds the RIFF object. Each offset refers to the original
immutable bytes. A successful result returns exact ICCP, EXIF and XMP ranges,
the ANIM BGRA background and total plays (zero is infinite), and each frame's
position, dimensions, raw delay, codec, alpha hint, blend and disposal.
Metadata is preserved as bytes. This path makes no color management claims.

The synchronous observer borrows a straight BGRA8 rectangle and its complete
displayed canvas. Callers must discard provisional output on any incomplete
result. One canvas and the current rectangle suffice for playback. Raster,
aggregate and compositing limits remain enforced before entropy decoding.
The canvas starts transparent black and disposal clears to transparent
black as in WebPAnimDecoder. Background color remains metadata. All ANMF
rectangles must decode. Bytes outside a valid RIFF produce partial coverage.

Batch now checks animation identity and the exact ANMF count against the
recovered container before accepting native pixels. A still has one raster
and zero ANMF chunks. A one-frame animation has one of each. Inconsistency
keeps the original verifier. A corrected RIFF is reopened and its length,
dimensions, animation identity and frame count must agree. Batch requests a
second native decode of that file. A failed result vetoes publication. The
original Windows verifier remains required even on native success. A legacy
simple still with appended XMP and no VP8X takes the unsupported-profile
route and still needs the original decoder for a pixel proof.

Each lane independently runs eight size and padding repairs twice. Five
pass the native decoder, one needs the legacy route and two with damaged
final frames must remain unverified. A disagreeing animation flag must
fail before decode on all eight. The test pins every output name and byte,
including the untouched original and partial extraction, for 28 files.

## Reproduction

- Build N13WebpTest with the other probes in the raster workflow. Run
  `python tests/N13Webp.py run --build _build --lane portable --out _evidence/webp`
  on Linux. Windows also requires the BMP step's frozen reference.
- N13WebpEncode.cpp produces the 224 frozen synthetic streams using libwebp
  1.5.0. N13WebpFixtures.py checks their SHA-256 and constructs 430 cases.
  No oracle library enters the new native decoding path.
- Both Windows runners exercise 26 double-embedded files, including two
  damaged final frames, with and without repair. The frozen Batch and native
  Batch must agree on names, offsets, counts, bytes and public reports.
  Extraction-only mode must not invoke image verification.
- N13Webp.py replays all three lanes and checks exact rectangles, displays,
  durations, controls, offsets, prefixes and dispatch. The corpus exercises
  1, 2, 4 and 8 VP8 partitions, all luma and chroma prediction modes, all ten
  subblock modes, both filters and unfiltered images, raw and compressed
  alpha with all four predictors, VP8L, disposal and hidden color.
- N13WebpReference.cpp links only the test host's libwebp and libwebpdemux.
  Its independent replay of the 359 complete inputs checks 709 frames,
  892065 rectangle pixels, 1021505 displayed pixels, 714253 planar YUV bytes,
  156 metadata offsets and lengths, 389 animated frames and loop reset.
  Prefixes from damaged animations and valid objects with suffixes are
  checked separately and never included in full decode counts.

This is the scalar coverage gate. The mixed integration job is a separate
measurement. It does not establish full native speed parity by itself.

## N1.4 VP8 dispatch

The product selects AVX2 only after CPUID, OSXSAVE and XGETBV checks.
ARM64 uses Advanced SIMD. The sanitizer lane retains the plain scalar
implementation. Conversion admits complete 16-pixel groups after the first
column. The left endpoint and tail use the original scalar formula, including
edge replication. Chroma interpolation has a single rounding step. The two
kernels preserve the fixed-point products and clipping.

N14Vp8Test compares all 16777216 YUV8 triples, then varying chroma, strides
and edge dimensions across 2322 geometries. It rejects three short planes.
The product probe uses this dispatcher for VP8, including ALPH and mixed
animations. Independent BGRA and planar YUV comparisons remain mandatory.

Each Windows lane compares scalar and dispatched conversion and the entire
native VP8 keyframe decoder on 112 frozen inputs. In each of 64 alternating
ABBA/BAAB blocks each position executes 1,152 color passes or 32 full decoder
passes. Bind the timed thread to the first processor allowed to the
test process to avoid migration across heterogeneous cores. Warm both
paths for half a position before measurement. The two runs per role have to produce the same output check value.
The existing balanced timing policy applies its 5% limit independently to
control spread and slowdown. This measures the VP8 change. It does not
qualify removing the verifier for files outside native Batch admission.


The initial Linux development measurements used eight blocks. The short
series passed. The second series with 32 full decode passes had a 6.20%
control spread for the selected path and did not pass. The committed
protocol uses a fixed 64 blocks for both groups and every target. It still
requires both 5% gates, with no sample selection or automatic retries.

The P0 run [52924062883](https://github.com/matedwq/JPEGSnoop/actions/runs/52924062883)
with 384 passes remains a failed control. Its x64 dispatched color position
took a median of 271 ms and the same-path spread reached 5.033%. The longer
measurement triples the color work per position equally for scalar and SIMD
on both machines. The raw record carries the actual pass count for each
position. Both the producer and the independent replay enforce the count,
all 64 blocks, identical proofs and the original two 5% gates. The full
decoder timing and all product code are unchanged by this adjustment.
