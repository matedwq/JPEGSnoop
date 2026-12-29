# N1.1 · Native GIF verification in 1.8.6.9.2

## Validation contract

The existing C++23 Win32 file service verifies a GIF87a or GIF89a image
before accepting the native route. The framing pass bounds the logical
screen, color tables, rectangles, extensions, compressed sub-blocks, frame
count and total raster work. Graphic controls apply once to the next image,
including across comments and application metadata. A local palette overrides
the global table. Validate background and transparency against the applicable
table. Check loop blocks, reserved flags, sub-block lengths and terminators.
Plain Text, unknown extensions, external palettes and reserved disposal
methods require the original verifier.

The GIF decoder visits one rectangle at a time. It requires a clear code,
valid variable-width LZW, the exact pixel count and an end code. Unused
high bits in the last byte are permitted. An extra whole byte in the image
stream, even in a separate sub-block, is a positive malformed-data finding.
The adapter hashes each straight BGRA8 rectangle and each displayed canvas
in file order. It counts each frame once irrespective of the loop count.
A late entropy error leaves evidence for earlier frames and requires fallback.
An undifferentiated upstream error stays `UPSTREAM_REJECTION_UNCLASSIFIED`.
Bytes following the GIF trailer leave only partial coverage of the input.
No prefix, structure-only request or partial result can claim `FULL_DECODE`.

The initial canvas is transparent when the first frame declares transparency
or there is no global table. Otherwise it starts with the global background.
Transparent pixels skip painting. Disposal 0/1 retains the display, 2 clears
the previous rectangle to the initial color and 3 restores the saved region.
The existing playback helper treats 0–1 centiseconds as 100 ms, preserves
longer delays and resets the screen on repeat. An absent loop count means
one play, zero means indefinite repeat and positive counts specify additional
passes. The checks exercise deterministic playback state without a GUI timer.

Keep the existing application ceilings of 8 MiB each for input, single
raster and accumulated rectangle bytes, 16 MiB of canvas work and 64 frames.
Streaming does not raise these bounds. The service retains the existing
fallback and one active native decode across Batch workers.

## Source and verification

The [import manifest](../source/native_codecs/PROVENANCE.json) pins the
[Classic-Photo-Viewer-UI](https://github.com/matedwq/Classic-Photo-Viewer-UI)
decoder, [MIT license](../source/native_codecs/LICENSE), unmodified originals
and exact local patches to `gif.cpp` and `gif.hpp`. The canvas and playback
sources are unchanged. The admission suite reconstructs the original manifest
and checks original and revised bytes, git blob hashes and patch contents.
Six GIF substitution tests extend the 24 existing negative controls.

The [workflow](../.github/workflows/n11-indexed-bmp.yml) builds the test-only
`N11GifTest` alongside the BMP probe. Run both from the repository root after
configuring the native runtime. The Windows lane also builds the product and
Batch CLI. Its GIF check reuses the frozen Batch binary and checks its digest
against the BMP run on the same runner.

```sh
cmake --build _build --target N11IndexedBmpTest N11GifTest
python tests/N11IndexedBmp.py run --build _build --lane portable --out _evidence
python tests/N11Gif.py run --build _build --lane portable --out _evidence/gif
```

The 305 fixtures cover 238 valid inputs including 133 animations, 33 malformed
inputs, 32 unavailable results and two partial inputs. Compare all 719 returned
frames, including 692 in fully decoded files, using independent source grids
and full-screen snapshots. Compare raw metadata, rectangle and canvas bytes,
then independently derive both production digests. Use Pillow 11.3.0 for
additional interlace, dictionary and multi-frame checks. Exercise 128
overlapping disposal sequences, local and global palettes, GCE reset, LZW
widths through 12 bits, dictionary saturation, reset and special next-code
references. Reject 42,505 truncated prefixes. Exercise exact and reduced
budgets, first/middle/last frame failures, and all fallback counts.

On AMD64 and ARM64 the Batch test embeds two copies of 38 GIFs. Compare all
76 exports and 38 per-input reports in each mode against the frozen product
at `a3b71686340c479512bf4e1a47ba5fc873fcc6d7`. With repair enabled require
42 complete results and 34 fallbacks. Extraction alone issues zero validation
requests. Replay the evidence independently on Linux, including the exact 989
BMP observations from [the DIB run](https://github.com/matedwq/JPEGSnoop/actions/runs/52311937696).
The independent integration workflow retains both JPEG engines, Stop at 128
workers and the 5% performance gates.

## Next steps

The [static PNG checks](N1_1_PNG.md) retain all 305 GIF observations.
Continue [N1.1](FULL_NATIVE_ROADMAP.md) with APNG posters, frame rectangles
and displayed canvases. Keep external decoders
until the remaining format and release gates are satisfied.
