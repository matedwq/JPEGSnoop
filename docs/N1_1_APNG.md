# N1.1 · Native APNG frame validation in 1.8.6.9.2

## Frame contract

The [PNG third edition](https://www.w3.org/TR/png-3/#animation-information)
defines a separate static image when no frame control precedes IDAT.
Validate that poster and include it first in the rectangle digest. Exclude
it from the animation frame count, the initial canvas and the display work.
An IDAT frame must instead cover the full canvas at (0,0). Its fcTL and
acTL must both precede IDAT. Either may appear first.

The production verifier preflights the complete container before inflation.
It checks 31-bit counts, frame dimensions, offsets, operations, chunk CRCs,
the shared fcTL/fdAT sequence, the IDAT interval and the start of a separate
zlib stream per image. Empty fdAT payloads after the sequence field are
allowed. A frame without a stream fails. The full PNG decoder still verifies
DEFLATE, Adler-32, filters, palette indices, transparency and Adam7 on each
rectangle. Bytes following IEND remain visible as partial input coverage.

The [Classic-Photo-Viewer-UI import](../source/native_codecs/PROVENANCE.json)
keeps its [MIT license](../source/native_codecs/LICENSE). The local
[decoder](../source/native_codecs/patches/apng.cpp.patch) and
[interface](../source/native_codecs/patches/apng.hpp.patch) patches share
one parser between the aggregate API and a synchronous borrowed-frame sink.
The verifier consumes each completed rectangle immediately. The imported
canvas is unchanged. Its SOURCE operation overwrites straight BGRA8, including
hidden color under zero alpha. OVER composites onto the existing canvas.
NONE preserves the displayed result, BACKGROUND clears only the previous
rectangle to transparent black and PREVIOUS restores the saved rectangle.
First-frame PREVIOUS is normalized to BACKGROUND.

[Playback](../source/native_codecs/ApngPlayback.h) clears the canvas at the
start of the next play, ignores pending disposal on a finished animation
and holds the last displayed image. The play count includes the first pass.
Zero requests unlimited plays. The decoder retains the delay fraction,
normalizing a zero denominator to 100. Validation checks one complete play
regardless of the count. It never sleeps, schedules GUI timers or repeatedly
decodes an untrusted number of plays.

The file service retains 8 MiB each for input, individual raster and aggregate
decoded rectangles including the poster, 16 MiB for displayed canvases, 64
frames and one active native decoder. A failed structural preflight returns
no pixels. A later pixel error preserves previous completed observations
without qualifying the file. A diagnosed malformed filter or palette index
fails explicitly. Unclassified upstream exceptions still request fallback.
The original verifier may check only the default image. Its result cannot
grant native coverage of missing or damaged frames.

## Verification

The [N1.1 workflow](../.github/workflows/n11-indexed-bmp.yml) retains the
[previous BMP, GIF and static PNG results](https://github.com/matedwq/JPEGSnoop/actions/runs/52463419563)
and adds a separate APNG suite on Linux with ASan and UBSan, Windows AMD64
and Windows ARM64. With the portable runtime and dependencies from the
[PNG instructions](N1_1_PNG.md), run the following from the repository root.

```sh
cmake --build _build --target N11ApngTest
python tests/N11Apng.py run --build _build --lane portable --out _evidence/apng
```

- 370 APNG cases include 229 complete streams with 1,196 displayed frames
  and 112 separate posters, 84 diagnosed failures, 44 unclassified rejects,
  six limit checks, one unknown critical chunk and six inputs with suffixes.
- Compare every returned rectangle, poster, delay, operation, displayed
  canvas and both digests. Include 1,340 frames and 140 posters in total,
  54 failures after confirmed earlier frames and 363,934 truncated prefixes.
- Exercise all 15 PNG sample layouts with and without Adam7, both poster
  arrangements, 72 combinations of successive frame operations, all
  65,536 pairs of 8-bit source and destination alpha values, empty and
  split chunk payloads, three DEFLATE block types and each Adam7 pass.
  Recheck exact input, raster, retention, display and frame budgets.
- Generate source pixels independently. Recheck the images with PyPNG.
  Model composition with exact fractions and full snapshots of the old
  canvas. Replay twelve complete binary-alpha animations in Pillow 11.3.0.
  Check plays 0, 1, 2, 3, 4 and 2,147,483,647 using at most three passes,
  including the stopped state for each short finite case.
- On each Windows architecture compare both modes of Batch with the frozen
  product at `a3b71686340c479512bf4e1a47ba5fc873fcc6d7`. Require two exact
  APNG exports from each of 85 inputs, all original reports, summary counts
  and each native validation record. With repair on, expect 134 complete
  outcomes, 30 diagnosed failures, six unavailable outcomes and 36 original
  verifier calls. Extraction alone must issue no validation requests.
- Cross-platform replay regenerates the inputs and independently checks
  native observations, captures and the Windows Batch manifests. The separate
  integration workflow retains Stop, both JPEG engines and both 5% limits.

## Scope

This stage covers the accepted animation raster path, including compositing
after the established [static PNG](N1_1_PNG.md) conversion to straight BGRA8.
It does not add a viewer, change forensic repair policy or remove external
decoders. The [roadmap](FULL_NATIVE_ROADMAP.md) continues with N1.2 JPEG.
