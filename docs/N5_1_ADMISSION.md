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
the 2 GiB process peak guard and ten negative controls on every lane.
