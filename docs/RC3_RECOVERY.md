# 1.8.7 RC3 recovery qualification

RC3 retains the 1.8.7.0 PE version, the two JPEG engines and the PGO
qualification on native AMD64 and ARM64 Windows. It is a candidate for
comparison against 1.8.6.9. The five percent performance limit, the
historical byte observers and the original extraction paths still apply.

## Admission and repeated work

The first 4 KiB of a sufficiently large JPEG can establish a sequential
SOF0 or SOF1 at a marker boundary. APP contents are skipped by length.
The read under the decoder permit must match that prefix. A changed
header fails verification. A short or inconclusive prefix keeps the
progressive allowance. Pixel buffers and up to four sequential channel
planes together need at most twice the BGRA frame size. The native JPEG
decoder enforces its own 256 MiB combined allocation bound, including
progressive coefficients. Cropped baseline checks enforce their new
frame size inside the decoder. Every final candidate gets its own decode.

Waiting workers can evict stored inputs. A queue alone no longer
disables exact reuse between the two JPEG verifiers. An equal checksum
cannot establish equality. The worker must read and compare all bytes
with the same frame budget. The process retains at most 8 MiB for this
purpose and charges retained bytes to the same 768 MiB pool.

A static PNG above 2 and up to 8 megapixels (binary units) can use a
32 MiB frame profile on its first full verification. Budget and resource
failures still take the larger route. Structural rejection of a malformed
GIF, BMP or WebP stays a rejection. Decoder reservations and waits are
reported separately. Worker seconds can overlap. Compare elapsed time
using identical inputs, export limits, worker counts and storage.

## Supplemental recovery

Enable auto repair and the relevant source formats. All proposed outputs
must satisfy the configured file size range. The original export and its
verdict stay intact. The new paths require a byte comparison after close,
complete pixel verification and a no-replace publication.

* WEBP/02_partial/unknown under !repair contains copies with missing
  metadata declarations cleared in VP8X. A redundant alpha flag can be
  removed only for opaque VP8 frames without ALPH. The RIFF length is
  recalculated. Animation, frame count and dimensions must agree.
* GIF/02_partial/unknown holds the contiguous leading sequence of complete
  frames through the first damaged frame boundary. A single zero byte
  following the LZW end code can be removed only if exact decoding then
  succeeds. The complete animation is validated again with its trailer.
  These copies and WebP review copies are excluded from verified totals.
* BMP also looks for 40-byte Windows DIB headers. It accepts bounded
  BI_RGB bitmaps and RLE8. An explicit zero alignment pixel in every
  RLE8 row can be converted to row padding after checking every command.
  A standard BMP belongs to the original carver. Reconstructed bitmaps
  go to !repair/BMP/01_verified.
* Square icon resources up to 256 pixels need the double-height DIB,
  matching size, complete palette when indexed, XOR pixels and every
  AND row. The single-image ICO is written to !repair/ICO/01_verified.
  Truncated masks and invisible images are rejected. A complete icon
  library or a PNG-backed icon is outside this resource recognizer.
* !repair/dib_occurrences.tsv records original paths, offsets, lengths
  and exact duplicate reuse within the run. Keep this file private.

The supplemental probes are limited to 16 MiB input, 8 Mi pixels and
256 frames, with separate animation memory and work limits. An omitted
or incomplete asset is never counted as a verified copy.

## Reproduction

The raster qualification runs tests/RC3Recovery.py after the native
runtime rebuild. It covers direct and indexed scans, cross-block DIB
headers, malformed data, output limits, byte equality, independent
Pillow decoding and a held-permit JPEG test. Windows also runs the
production Batch driver in parallel and serial modes into the same
directory and checks the result with auto repair disabled.

For a full owner comparison use separate empty output directories.
Compare primary bytes independently of new !repair entries, record the
new journal counts locally, and compare wall time and decoder queue
statistics. The single-worker qualification kit has its own fixed
settings and cannot establish the timing of a different worker count.
