# N1.2 · Extended sequential JPEG and line counts

The shared [in-memory JPEG entry point](../source/native_codecs/Jpeg.h)
returns one opaque top-down BGRA8 image and a scan count only on complete
coverage. SOF0, SOF1 and SOF2 share the same width, height, input and work
limits. The three narrower entry points retain their process and component
restrictions. Existing Baseline, Progressive and CMYK/YCCK result streams
are pinned by SHA-256.

## Admission

- SOF1 with 8-bit samples uses any of four DC and four AC destinations.
  Validate the component order inside each scan, enforce ten blocks per
  interleaved MCU and constrain the reconstructed DC predictor to
  −1024 through 1023. Single-component scans use one block even when the
  frame declares larger sampling factors.
- ITU-T T.81 B.2.4.1 requires Pq zero for 8-bit sample precision. The
  application checks every definition, including overwritten, unused and
  late ones. The original CPV arithmetic saturation and wide-table tests
  still exercise the raw function. Only the checked function supplies
  application evidence. The separate scalar test copy renames both symbols.
- Reject conflicting or incomplete Adobe interpretations. Unknown or late
  color transforms and contradictory JFIF/Adobe RGB have no full-decode claim.
- T.81 B.2.5 allows the line count to be defined or redefined by DNL
  immediately after the first scan. The bounded marker walk accounts for
  segment lengths, stuffing and restarts. It checks the effective height
  against the limit before allocation. The entropy decoder independently
  requires the right number of MCUs, padding, marker position and value.
  A zero SOF height without DNL remains unavailable.
- Twelve-bit samples, arithmetic coding, lossless SOFs, abbreviated input
  and secondary images in MPF have no new admission here.

## Reproduction

Build the N12JpegTest target under source/native_runtime. Run
`python tests/N12Extended.py run --lane portable --build _build --out _evidence/extended`.
Windows uses the same executable and reference setup as the preceding
raster suites. The full matrix is in [the workflow](../.github/workflows/n11-indexed-bmp.yml).

The 405 cases include 322 complete images, 62 damaged inputs, 15 unavailable
profiles, 3 limits and 3 partial-coverage cases. Check 540 scans, 186,861
truncated prefixes, exact input/frame/work budgets and one-byte shortfalls.
Eight carriers with two different streams each exercise both Batch engines.

The Linux replay uses libjpeg to recover 19,990 coefficient blocks and
the independent reconstruction oracle to compare 615,054 pixels on each
lane. For 28 DNL inputs the reference uses the equivalent original frame
height because libjpeg cannot decode a zero-height SOF. The encoded
coefficients and scan selectors are unchanged. The tested application
always receives the original DNL file. A separate Pillow comparison covers
113,152 pixels directly.

Relative to 50004ca the new suite detects 15 previous false successes,
including 11 data errors and 4 unsupported color interpretations. Thirty
previously rejected valid images now pass. No release selection follows
from individual codec tests.
