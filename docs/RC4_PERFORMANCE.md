# JPEGsnoop 1.8.7 RC4 performance qualification

The comparison target is the same 1.8.6.9 stable binary on each architecture.
The five percent slowdown and repeat spread limits still apply. The earlier
[RC3 recovery rules](RC3_RECOVERY.md) remain in effect. DIB and ICO both
follow BMP with automatic repair. No extra selection step is required.

## Recovery work

* The modern and legacy carvers can return different sequences of photos and
  thumbnails. A worker can retain up to four successful full JPEG proofs
  for one input. Reuse requires an exact byte comparison of a new complete
  read and the same frame limit. The caller still checks dimensions and scans.
  The shared compressed data limit stays at 8 MiB, each entry at most 2 MiB.
  On pressure remove just enough entries to admit the FIFO head. Whole-pool
  requests evict every entry. Repair candidates get independent verification.
* A long APP segment may push JPEG SOF beyond the original 4 KiB read.
  One additional window at the declared next marker can establish a
  sequential SOF. Verify both windows against the later immutable read
  before using this classification. Progressive and ambiguous streams
  retain conservative admission. The JPEG allocator still enforces its
  combined 256 MiB ceiling.
* The generic extra-image verifier resolves its input format from the bytes.
  A definitive malformed BMP or GIF from that same native verifier needs
  no second pass with an exclusive permit. Budget failures still retry.
* The SSE2 and ARM64 NEON prefilter matches two necessary bytes of each
  possible signature. The tail uses the original byte scanner. Full parsers
  still establish identity, extent and validity, including across block edges.
* Before reserving a decoder, reject out-of-range fixed-size DIB/ICO output
  after validating the header, extent and palette. RLE8 uses its actual
  final size. Small uncompressed resources reserve a bounded profile.
  Sharded locking keeps equal candidates together through the on-disk
  byte comparison, validation, readback and no-replace publication.
  The separate resource journal checks every write and flushes at 32 rows
  and after worker join, including Stop. Final flush or close errors fail
  the batch. A hard process kill can lose unflushed journal rows.

## Verification

The RC3 portable and native test adds long APP segments containing a false
SOF, a constrained sequential/progressive pair and four interleaved JPEGs.
The Windows run exercises 70 simultaneous resource occurrences with two
unique byte streams. The journal verifier reconstructs every entry from
the corresponding source offsets and compares the full output bytes.

Record the new decoder wait line along with wall time, worker CPU time,
Integrity, Repair, extra, reservations and queue counts. JPEG, PNG/APNG,
WebP and resource waits are sums across workers, and can overlap.
Compare elapsed time on the same collection, storage and worker count
with fresh destinations and matching size limits. Retain all output
groups when comparing, including partial repairs, DIB and ICO.

## Compatibility of repair copies

When auto repair is enabled, keep a structurally complete static PNG after
IEND completion or CRC correction, a WebP after RIFF length or pad repair,
a GIF after trailer completion and a BMP after size correction even if
pixel decoding rejects the candidate. This reproduces the container edits
of 1.8.6.9. The result is UNVERIFIED in !repair/<format>/04_unverified.
A valid prefix or independently decoded WebP or GIF may coexist with this
copy. The report records both paths in that case. Neither the unverified
copy nor the prefix counts as a verified recovery.

Candidates still undergo the size checks, a checked close, a structural
reparse and the pixel checks. Reject inconsistent lengths and structures.
Keep the original animation and APNG guards. Use private files for patches,
then publish without replacing any existing file. Standalone verification
without a repair directory router still discards rejected candidates.
No prior TSV is copied. Occurrence journals describe the current run only.

P0Recovery and RC3Recovery check unchanged standalone verdicts and exact
routed bytes. The tests exercise both scanners, two publications into the
same destination, the export size limits, disabled repair, and the separate
counters in the Windows batch. Only synthetic inputs are used in CI.
