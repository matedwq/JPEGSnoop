# N1.2 · Native JPEG Progressive in 1.8.6.9.2

## Supported input and output

The [SOF2 interface](../source/native_codecs/ProgressiveJpeg.h) accepts an
immutable span containing an 8-bit Huffman progressive JPEG. It supports
grayscale, RGB and YCbCr. A complete result transfers the opaque top-down
BGRA8 buffer and the scan count after the native validator has verified the
container and reconstructed all components. Each scan adds information to
one image. A stream ending at EOI with all components' DC scans present
can have omitted AC bands or missing low-order bits. Missing EOI, a
truncated scan or a missing component cannot produce a complete result.

A structure request, an unsupported profile, a limit, a failed decode or
partial coverage returns no pixels and zero scans. MPF and trailing data
retain evidence about the primary image while keeping coverage incomplete.
The [Baseline](N1_2_JPEG_BASELINE.md) and Progressive APIs each reject
the other coding process. The general validator retains its wider profile.

## Decoder changes

The pinned Classic-Photo-Viewer-UI decoder already handled SOF2 entropy
and successive approximation. The local patch and provenance retain the
original source and license. The updated decoder follows
[ITU-T T.81](https://www.w3.org/Graphics/JPEG/itu-t81.pdf).

- Check component order, table availability, band history and bit positions
  before allocating coefficient planes for the first scan. Apply the ten
  block limit to interleaved MCUs. A single-component scan uses one block
  per MCU even at high sampling factors (B.2.3).
- Validate quantizer precision even before SOF2. Reject redefinition of a
  component's quantization destination between its scans, including an
  overwrite followed by restoration. A later component can reuse a
  destination after the preceding component's last scan (B.2.2, B.2.4.1).
- Check the signed 11-bit range on DC predictors, inserted AC values and
  refinements. Preserve the sign extension of negative DC values shifted
  right by more than ten bits. AC uses magnitude division (A.4, F.1.1.4, G).
- Reject an EOB run across a restart or the scan end, invalid ZRL and AC
  insertions, inconsistent refinement and corrupt padding. Distinguish
  data errors from abbreviated streams, unsupported profiles and limits.
  Keep the 512-scan and 256 MiB combined coefficient, plane and output bounds.

## Verification

Build the existing `N12JpegTest` target under `source/native_runtime`.
The [workflow](../.github/workflows/n11-indexed-bmp.yml) runs the previous
raster suites, including the exact Baseline results from run 52525478843.
The portable command for Progressive is

```sh
python tests/N12Progressive.py run --build _build --lane portable --out _evidence/progressive
```

- 312 inputs cover 231 complete images, 68 malformed streams, seven
  unsupported cases, three limits and three partial documents. Check
  130,649 truncated prefixes and exact and one-byte-short budgets.
- Check all 3,319 scans across complete inputs and compare all 531,573
  pixels byte for byte. The fixtures include all AC positions, all signed
  11-bit DC values, split and merged bands, 22 separately terminated
  stages, changing restart intervals, EOB runs, stuffing, six YCbCr sampling
  layouts, odd dimensions and all three component grouping strategies.
- Reconstruct pixels from known frequency planes using the direct
  high-precision inverse transform, centered interpolation and rational
  color conversion. Eight Pillow/libjpeg streams also have direct pixel
  references with controlled AC terms and chroma (113,152 pixels).
- The separate Linux replay uses libjpeg to read all 16,629 coefficient
  blocks and their component quantizers from the complete streams. Any
  warning fails that test. Reconstruct pixels from these independent
  coefficients and compare every BGRA byte with the expected references
  and with portable, AMD64 and ARM64 captures. This tests entropy decoding
  independently while specifying one rounding and upsampling convention.
  JPEG implementations can round differently on arbitrary images.

```sh
python tests/N12Progressive.py cross _cross
g++ -std=c++23 -O2 -Wall -Wextra -Werror tests/N12ProgressiveCoefficients.cpp -ljpeg -o _coefficients
python tests/N12ProgressiveReference.py _cross ./_coefficients
```

The reference program is confined to tests. The product gains no runtime
dependency. In each Windows Batch mode eight carriers contain 16 distinct
JPEG streams. Require both engines to recover all 16 at the expected
offsets with the frozen names, sizes, bytes and reports. Repair mode also
checks all 32 original integrity verdicts. The separate ownership workflow
retains Stop at one and 128 workers and both 5% performance gates.

[CMYK and YCCK](N1_2_JPEG_CMYK_YCCK.md) extend the tests to four components.
The [roadmap](FULL_NATIVE_ROADMAP.md) keeps N1.2 open for other
accepted profiles, preview and repair verification. Existing preview,
integrity and repair routes remain in place until qualified.
