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

## Windows ARM64 control desktop

[Run 53100689352](https://github.com/matedwq/JPEGSnoop/actions/runs/53100689352)
is rejected. The first historical control in the PGO group selected Home
on the first Open and Gallery on the next Open. Exactly 6,193 pixels
differed at x=58..194, y=212..259. F5 left each selection intact. The
candidate cannot correct a discrepancy in the reference process.

The ARM64 controller now enumerates Quick Access, Home and Gallery before
the cohort. On every isolated desktop the same STA resolves and retains
the six visible Known Folders, their PIDLs, folder interfaces and small
icons, in addition to the four pre-existing roots. Receipts cover all
namespace identifiers, counts, icon dimensions, script hashes and cleanup.
No path from an enumeration goes into the receipt. There are no changes
to either executable, its input directory, the pane contents or the method
used to compare observations. All 324 navigation traces, the first stable
pair, single refresh, control state and complete image checks still apply.

The [namespace-only experiment](https://github.com/matedwq/JPEGSnoop/actions/runs/53111528728)
still had inconsistent selections. The [six-folder test](https://github.com/matedwq/JPEGSnoop/actions/runs/53111981669)
and the [additional open-icon test](https://github.com/matedwq/JPEGSnoop/actions/runs/53112374645)
each recorded the same selected tree index in 96 of 96 controls. Each
experiment still failed its separate all-process RGB comparison on one
host. Both Opens or both Saves in the affected process agreed. Preloading
the additional open icon did not fix that difference and is excluded.
None of those diagnostics qualifies a product. There is no ARM64 icon
exception. A new full qualification must pass independently.

### Per-desktop enumeration of navigation children

[Run 53113490743](https://github.com/matedwq/JPEGSnoop/actions/runs/53113490743)
remains rejected. The same 6,193 pixels differed in the first reference
control of ARM64 PGO. Binding folders on the isolated desktop and enumerating
their children in the parent had left initialization on the active desktop
incomplete. On each isolated ARM64 desktop, synchronously enumerate Home,
Gallery and Quick Access in the actual STA using the bound IShellFolder
interfaces. Read IEnumIDList to completion, free each child immediately
and record only counts. The replay checks all three namespaces, their
bounds, the script, desktop identity and cleanup. AMD64 keeps its existing
configuration. Nothing selects or hides a node, adds an Open, changes
the first stable observations or accepts any additional pixel difference.

The [paired startup diagnostic](https://github.com/matedwq/JPEGSnoop/actions/runs/53125695195)
used the actual historical build and the same ARM64 PGO image. Both
single-processor probes failed. Thumbnail requests left the pre-refresh
layout transition intact. Neither treatment is included. The two desktop
enumeration cohorts passed, with the same selected index across 160
readings. Four [fresh C drive cohorts](https://github.com/matedwq/JPEGSnoop/actions/runs/53127005351)
then used the final scripts. All four passed their complete startup controls
and restoration. In 320 readings two other selections occurred in the
original shell-cold diagnostic. The 192 readings of the two hot controls
all agreed. Both preparatory pairs retain their existing requirements.
This evidence covers startup only. The full qualification still requires
all eight desktops, ordinary controls, full comparisons and Linux replay.

## ARM64 profile control spread

[Run 53128301940](https://github.com/matedwq/JPEGSnoop/actions/runs/53128301940)
cannot qualify. The ARM64 JPEG repair profile with four workers had a
PGO/LTCG median ratio of 0.974950 and a median block ratio of 0.984252.
The two positions of the same LTCG control had a median spread of
1.053635, above 1.05. The PGO control spread was 1.028781. In block 5,
the two four-launch LTCG sums took 14.27 and 16.75 seconds, with 47.5 and
50.5 seconds of process CPU respectively. Both CPU and elapsed time rose.
This evidence does not establish which part of the host caused the change.

On native and Linux replay, report all four positions of each block, with
process CPU, elapsed time and both same-binary ratios. Independently check
the two median spreads and the existing 5% control verdict. Report warmup
separately as block -1. The frozen measurement controller, product, inputs,
timing boundaries, ABBA/BAAB schedule and all 576 invocations on each
architecture are unchanged. There is no sample deletion, timing adjustment,
conditional wait or reuse of any measurement in the new run.

## Real pointer readiness and desktop thumbnail providers

[Run 53137711762](https://github.com/matedwq/JPEGSnoop/actions/runs/53137711762)
remains rejected. On ARM64 PGO the historical reference had processed
6 of 512 files before the physical drag. Its Batch completion window
was visible after the external drag source timed out. The candidate
completed the same interaction, with 7 files before and 53 after. A
visible external source alone could not establish that it had handled
the pointer move or the press. The old record cannot establish which
message was outstanding.

The controller now requires a receipt from its own external drag source
after the real pointer reaches the client center on the foreground window,
inside the original 15-second readiness budget. Require a second receipt
for the physical press within the existing 200 ms hold, before moving the
pointer away. Check both acknowledgments again during editing and Batch
replay. This adds no product hook, extra input, retry or pause after the
hold. The path, destination, single release, 20-second exit timeout, real
OLE data, active worker and document checks remain intact.

On ARM64 LTCG, the two preparation Opens differed in the familiar 6,193
navigation pixels in failed-open and batch-drop-complete. The 305 retained
PGO traces up to the independent drag failure had no selection drift.
The ARM64 test STA now also requests the two actual input thumbnails
through IShellItemImageFactory before either role. Require both 64 by 48
results and release them. This initializes the thumbnail provider for the
actual input folder. No thumbnail is supplied to a dialog or used as
comparison data. Keep all original captures before and after the sole F5,
both complete startup controls and every subsequent RGB gate.

The [independent diagnostic](https://github.com/matedwq/JPEGSnoop/actions/runs/53152190579)
confirmed all twelve real drops of one or two files on each Windows
architecture with a separate receiving window. Three fresh ARM64 hosts
passed the paired startup controls and restoration. Only the full workflow
can qualify the ordinary product with active Batch and Stop.
