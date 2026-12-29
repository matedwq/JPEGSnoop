# N1.1 · Static PNG verification in 1.8.6.9.2

## Raster contract

The production file service uses the native C++ decoder for all 15 legal
PNG color and depth combinations, with both sequential and Adam7 rows.

| Color type | Sample depths | Transparency |
| --- | --- | --- |
| 0, grayscale | 1, 2, 4, 8, 16 | Optional grayscale key |
| 2, RGB | 8, 16 | Optional RGB key |
| 3, indexed | 1, 2, 4, 8 | Optional palette alpha, omitted entries opaque |
| 4, grayscale and alpha | 8, 16 | Explicit alpha |
| 6, RGBA | 8, 16 | Explicit alpha |

The output is straight BGRA8 in top-down order. Compare transparent keys
at the original precision before rounding 16-bit samples to 8 bits. Preserve
color under zero alpha. Apply the five PNG row filters to bytes, including
packed sub-byte rows. Each nonempty Adam7 pass starts with an empty row
history. Ignore unused low bits at the end of each packed row.

The service checks the IHDR methods and depth matrix, PLTE, tRNS, sBIT,
bKGD, hIST, IDAT continuity and the zlib header across chunk boundaries.
Every chunk CRC, the zlib Adler-32 and the image extent are checked. A static PNG
followed by other bytes yields partial coverage and calls the original
verifier. An illegal filter or a decoded index outside PLTE now has a
specific malformed-data diagnosis. Generic upstream errors, including
undifferentiated DEFLATE failures, retain the existing fallback contract.
No failing or partial result supplies complete pixel evidence.

The codec checks the filtered stream against 64 MiB before inflation,
including per-pass padding and filter bytes. The file service keeps its
8 MiB input and raster ceilings, 16 MiB canvas work limit and the existing
single active native validation. The original verifier remains available.
This stage covers stored sample values. It does not perform ICC conversion,
gamma correction, HDR rendering or a full metadata audit.

The [manifest](../source/native_codecs/PROVENANCE.json) identifies the
Classic-Photo-Viewer-UI sources, [MIT license](../source/native_codecs/LICENSE),
original snapshots and exact patches. The PNG source patch includes the
existing CRC table and the new typed scanline errors. The header patch
defines the error shared with the application adapter. The imported
DEFLATE source is unchanged. The subsequent [APNG stage](N1_1_APNG.md)
records its own decoder and interface changes.

## Independent verification

The [N1.1 workflow](../.github/workflows/n11-indexed-bmp.yml) runs on Linux
with ASan and UBSan and on native Windows AMD64 and ARM64. To run the
portable probes from the repository root with a configured runtime build,
use Python 3.13, Pillow 11.3.0 and PyPNG 0.20220715.0. These Python packages
are test dependencies only.

```sh
cmake --build _build --target N11IndexedBmpTest N11GifTest N11PngTest
python tests/N11IndexedBmp.py run --build _build --lane portable --out _evidence
python tests/N11Gif.py run --build _build --lane portable --out _evidence/gif
python tests/N11Png.py run --build _build --lane portable --out _evidence/png
```

The 916 PNG cases include 738 valid files (572 Adam7), 155 malformed
structures or raster errors, 20 unavailable results and three trailing
streams. The fixture writer uses source grids, the specification's 8×8
pass map, independent filtering and deterministic DEFLATE streams. PyPNG
expands tRNS and palettes at source precision. Compare all 2,547,840 valid
BGRA bytes with both independent results and recalculate both native
digests. Exercise every 16-bit channel value in all four applicable color
types in both interlace modes. The tests include sub-byte padding, empty
passes, all dimensions from 1×1 through 9×9 on five selected profiles,
late errors in each pass and all 233,919 selected truncated prefixes.
Lower each applicable input, raster and canvas budget by one byte.

Windows Batch embeds two copies of each of 69 PNGs. Require 138 exports
and 69 per-input reports per mode to match the frozen product at
`a3b71686340c479512bf4e1a47ba5fc873fcc6d7`. With repair enabled require
108 complete native results, 24 identified failures, six unavailable
results and exactly 30 fallback calls. Extraction alone issues no validation
requests. Cross-platform replay regenerates the fixtures and compares the
full observations and raw rasters. Retain all 989 BMP and 305 GIF records
from [the previous run](https://github.com/matedwq/JPEGSnoop/actions/runs/52346825466).
The separate integration workflow retains both JPEG engines, Stop at one
and 128 workers, and the 5% timing and control-spread limits.

## Animation coverage

The [APNG checks](N1_1_APNG.md) cover separate posters, frame order,
offsets, blending, disposal, repeat behavior and late failures.
Keep external decoders until the [roadmap](FULL_NATIVE_ROADMAP.md) coverage
and release checks are complete.

## Prospective control for mixed four-worker timing

The [first integration run](https://github.com/matedwq/JPEGSnoop/actions/runs/52443897386)
at `bfbdbc0` did not qualify. On AMD64 the candidate/reference median and
paired ratios were 0.954861 and 0.963895. The candidate repeat spread was
1.061883, above 1.05. The log records separate contiguous groups of 96
launches. In scored block 6, the two observations of the same reference
binary took 16.009 and 22.437 seconds. The observations demonstrate a
repeatability problem, without identifying a particular device or service.

For a fresh run, MIXED_CONFIRMATION_V3 uses the same balanced ordering as
the JPEG confirmations. In each block, execute all four positions once
before starting the next repetition. Keep BAAB for warmup, then eight
alternating ABBA/BAAB blocks. Each position sums its own 96 complete calls.
The plan is bound before execution. Replay checks strict monotonic invocation
boundaries from warmup through the last position, including no overlap and
containment of the original timer. The outer clocks never contribute to the
score. A position-first run cannot be relabelled as interleaved.

Retain all 384 warmups and 3,072 measured launches on each architecture,
the original primary tests, 24 inputs and 216 exact exports per invocation,
unchanged reports, original wall time, 8-second reference minimum, memory
and phase limits, primary slowdown veto and both 1.05 thresholds. No retry,
resizing, filtering, or rescoring previous measurements. Preserve the
complete raw artifact and an additional compact set of JSON records for
independent inspection even if a gate fails. The product source tree is
unchanged by the measurement revision.
