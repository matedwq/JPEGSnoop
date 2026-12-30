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
keeps the original verifier. The unmodified repair verifier, original
fallback and their libraries remain until the remaining accepted-input,
dispatch and speed gates pass.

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
