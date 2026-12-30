# N1.2 · Native JPEG Baseline in 1.8.6.9.2

## Scope

The first JPEG step exposes an in-memory, bounded SOF0 decoder for 8-bit
grayscale, RGB and YCbCr images. The product links the same codec library.
The two recovery engines, their public reports, document preview and the
existing WIC integrity and repair decisions keep their established routes.
The [roadmap](FULL_NATIVE_ROADMAP.md) requires additional profile, preview
and repair evidence before switching those decisions.

The input to `codecs::decode_baseline_jpeg` in
[`BaselineJpeg.h`](../source/native_codecs/BaselineJpeg.h) is an immutable
span. A complete result transfers ownership of the opaque, top-down BGRA8
buffer without a second decode or copy. The result includes dimensions,
byte counts, frame coverage and both digests from the shared validator.
A structure request, a failed decode, an unsupported profile or a partial
document returns an empty pixel buffer. MPF and unexamined suffixes keep
primary-image evidence with incomplete coverage. The generic validator
retains extended sequential, progressive and four-component support.

## Changes to the pinned decoder

Original Classic-Photo-Viewer-UI sources, the license and historical hashes
are retained. The two local changes to `jpeg.cpp` and `jpeg.hpp` are
reproducible from the snapshots and patches recorded in PROVENANCE.json.
The current-revision checks separately bind the adapter, new interface,
drivers and evidence. Historical default admissions remain strict.

- Check DHT destinations and 8-bit DQT precision even for definitions before
  SOF0. Enforce DC and AC selectors 0 or 1, correct component order within a
  scan and signed 11-bit DC predictors. Missing external tables remain
  outside the standalone profile. No default tables are invented.
- Validate the first scan header before allocating component planes. Limit
  interleaved MCUs to ten blocks. A noninterleaved MCU contains a single
  block, including for large frame sampling factors. The existing 256 MiB
  combined component-plane and output bound remains in force.
- On blocks supported entirely on frequencies 0 and 4 along each axis,
  T.81 Annex A reduces the inverse transform to a signed sum in eighths.
  Use exact integer rounding at half steps. All other blocks use the existing
  scalar or dispatched IDCT. No epsilon, masks or JPEG tolerance changes.
- Typed errors distinguish confirmed data damage, unsupported profiles and
  capacity limits. Generic exceptions remain unclassified. The new mapping
  is confined to the specified standalone Baseline profile.

## Verification

The [workflow](../.github/workflows/n11-indexed-bmp.yml) retains the complete
N1.1 raster suite and the original upstream tests. After building the
`N12JpegTest` target under `source/native_runtime`, the portable command is

```sh
python tests/N12Jpeg.py run --build _build --lane portable --out _evidence/jpeg
```

Windows uses the matching AMD64 or ARM64 build and the same frozen reference
and current executables as the preceding raster tests. The separate replay
job regenerates all fixtures and calls `python tests/N12Jpeg.py cross _cross`.

- 343 inputs cover 278 full images, 55 malformed inputs, five unsupported
  profiles, two size limits and three partial documents. Check 172,357
  truncated prefixes plus exact and one-byte-short admission bounds.
- Compare every BGRA byte for 546,690 pixels. For 433,538 pixels the reference
  works directly from known frequency planes, a high-precision matrix built
  from half-angle radicals, centered triangle interpolation and rational color
  conversion. The other 113,152 pixels use Pillow/libjpeg on eight independent
  standard and optimized streams with controlled AC and chroma patterns.
  Exact agreement on these fixtures does not imply identical rounding between
  all JPEG implementations on arbitrary input.
- Include both signs at every AC position, every 11-bit DC value, ZRL, byte
  stuffing, 16-bit Huffman codes, restart wraparound, separate and paired
  scans, uneven extents, six YCbCr sampling layouts and 255/256/257 widths.
- In each Batch mode, pair two distinct streams per carrier and require 16
  original JPEGs from each engine at the exact offsets. Recheck output names,
  sizes, SHA-256, per-input report bytes, modern scan ranges and summary
  against the frozen reference. The 32 repair-mode checks retain the
  original verifier. Direct JPEG service counters stay zero.
- The separate ownership integration workflow retains repair regressions,
  Stop with one and 128 workers and both 5% timing gates.

[JPEG Progressive](N1_2_JPEG_PROGRESSIVE.md) extends the same pixel checks
to SOF2 and adds scan and restart coverage. [CMYK and YCCK](N1_2_JPEG_CMYK_YCCK.md)
cover four-component streams. Preview and repair verification remain open.
External decoder removal remains gated on full coverage.
