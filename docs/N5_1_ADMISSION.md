# N5.1 · Process admission in 1.8.6.9.9

The ordinary ownership integration now builds the native recovery option
on both Windows targets and portable Linux. The raster workflow still runs
the separate older verifier controls before building the native-only path.
No external restore is required by the new integration build.

## Worker lifetime and Stop

A worker acquires its process slot before creating the legacy decoder or
claiming work. Up to 128 slots are available across Batch owners. Each
reserves a 64 KiB spill buffer and two 64 KiB equality buffers. The eight
shared copy buffers preserve the ordinary 1 MiB transaction size and the
existing allocation-failure cleanup test. Each has a nonblocking lease.
This bounds those buffers to 32 MiB for active workers. The slots do not
include the thread stacks, object graphs or OS filesystem cache.

Waiters are FIFO. A pending Stop withdraws a queued worker and wakes the
next eligible job. Polling is limited to cancellable waits with an 8 ms
interval. The existing checks before and after the atomic file claim stay
in force. An accepted file still receives full extraction, revalidation,
publication and reporting. Stopping cannot turn a rejected repair into a
partial success. The original active Stop and exact replay tests remain
mandatory for the actual Batch.

## Native pixel work

A separate process pool admits at most eight active decoders. The charge
ceilings are 768 MiB of estimated storage and 512 MiB of work expressed in
bytes. A charge describes scheduling pressure. Measure peak resident and
private memory separately. The primary service still has exactly one
nonblocking admission and retains all previous limits. Its reservation is
192 MiB of storage and 64 MiB of work. Full unknown graphs, compatibility
envelopes and large decode jobs reserve the complete pool. For JPEG the
cost includes 8 MiB of fixed scratch, twice the input and twelve times
the maximum allowed BGRA frame. A smaller marker-based frame reservation
also narrows the decoder limit. Arithmetic is checked before multiplication.
A whole-pool request never increases the individual decoder limits.

## Verification

N51AdmissionTest checks byte and work exhaustion separately, overflow,
exceptions, nested acquisition, FIFO order, removal of the head waiter,
and Stop before a claim. It holds cohorts of 1, 2, 4, 8, 16, 32, 64 and 128
workers, checks all 510 native JPEG calls and tests Stop behind a full
cohort. Waiting for an unclaimed slot must end within two seconds in this
probe. This is separate from the full Batch Stop deadline. N51Admission.py
verifies the unchanged fixtures, every balance, the JPEG pixel digest,
the 2 GiB process peak guard and thirteen negative controls on every lane.

## Concurrent verification of small recovered rasters

On the first full 1.8.7 measurements with all native decoders, the
AMD64 PGO mixed repair workload in run 52720014994 took 1.611 times the
Stable median. Under contention, requests that missed the single
nonblocking primary service would each reserve the entire decoder pool,
including small images. That serialized the full verification work.

The primary service still takes one nonblocking permit. The full
verifier now starts eligible recovered rasters at the same bounded
profile. This permits up to four such jobs within the existing 768 MiB
storage and 512 MiB work budgets. It reuses the same limits on decoded
bytes, animation and graph traversal. A result must still cover the full
declared raster and match geometry and timeline. When it cannot do so,
drop the reservation and all temporary data before joining the FIFO for
the full profile. Read the same open file again. Never promote a partial
result. ISO images, large sources, compatibility envelopes and unknown
graphs require the full reservation before decoding outside that profile.

The additional pressure test leaves exactly one 192 MiB and 64 MiB work
reservation available. Check complete BMP, GIF, PNG, WebP, TIFF, PSD and
PSB images against a fixed pixel digest. The last BMP fits the input limit
but exceeds the allowed frame by one row. Check the pending exclusive
request, release the other capacity and require a full decode with its
own digest. Reject inconsistent geometry and animation metadata. Retain
every previous JPEG request, admission guard and Stop test.

## Repeated raster exports in one accepted file

In [52752176952](https://github.com/matedwq/JPEGSnoop/actions/runs/52752176952)
the ordinary AMD64 PGO executable exceeded the mixed repair limit with
a median 5.97% above Stable. Repeated compressed images in one input
were each decoded from scratch. Every export must still be opened, read
in full and checked before its verdict is recorded.

A worker can retain one complete bounded still result for this input.
It compares every byte from the new export with the original compressed
bytes. Require the same format, requested dimensions and still timeline.
Both the primary and full services use the same bounded profiles.
Check each reservation before use and count each read normally. Skip
retention on incomplete results, multiple frames, APNG, animated WebP
and full-profile retries. Repairs use independent checks.

The JPEG and raster proofs together use up to eight compressed buffers,
at most 2 MiB each and 8 MiB in total within the existing 768 MiB.
A pending reservation can evict them immediately. The bounded full
verifier charges the known byte length of its input in place of the
8 MiB maximum. Keep all other scratch, pixel and work budgets unchanged.
The primary reservation remains 192 MiB. The proof owner dies at the
end of the current Batch input, even on exception.

Exercise both verification orders, all seven formats, another filename,
a one-byte change at constant length, metadata changes, an exclusive
reservation, another input and a two-frame GIF. Check the count on every
platform and reject a record with any family missing.
