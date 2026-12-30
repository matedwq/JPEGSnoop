# N5.2 · Native product measurements in 1.8.6.9.9

The experiment builds in a separate source directory, with the native
recovery verifier enabled and without restoring external codecs. The
ordinary Win32 executable runs under the existing desktop controller.
Training uses a different seed and disjoint stream hashes from the holdout.
No instrumentation enters either measured executable.

The OFF, INSTRUMENT and USE links must have identical object, resource,
archive and compiler records. Preserve the architecture-specific counter
policy, probe headroom check, raw counters and linker evidence. Linux
replays observations and independently checks both PE import directories,
the public linker maps, dispatch translation units, static CRT flags and
absence of external codec inputs. Runtime use is a separate N6 gate.

The four GUI comparisons cover JPEG at one and 128 workers, then JPEG
and mixed repairs at four. Each mode has one warm-up block and eight
balanced measured blocks with two invocations per position. Keep all
288 timing invocations, exact logs, exports and the private memory guard.
Both timing ratios and the median within-role spread must be at most 1.05.
The absolute caps remain 5,065,984 bytes on AMD64 and 5,993,574 on ARM64.
PGO must also fit 110% of its own control and be smaller or demonstrate
the required 5% benefit.

AMD64 LTCG is solely a measurement control. On ARM64 a reference image
within budget remains eligible for the separate three-way qualification
when PGO is ineligible. No selection from a development tree may be
published. N6 must repeat the experiment on the exact clean sources
and qualify the resulting binary identities against both stable baselines.

## Second experiment · longer held-out work

The first run [52712857356](https://github.com/matedwq/JPEGSnoop/actions/runs/52712857356)
remains ineligible. On AMD64 the JPEG control spreads for one worker
were 1.081385 and 1.059054. With 128 workers the spreads were 1.053293
and 1.151759. Neither timing ratio exceeded 1.05. Independent replay
rejected selection on repeatability. ARM64 passed its own four modes.

With 128 positive JPEG inputs and 128 workers, the first scheduling
interval can consume all the useful JPEG work. A single short batch is
therefore sensitive to the time to start workers and to host scheduling.
The following fixed experiment increases work per process and per
position. It cannot certify the first run or replace final qualification.

Use a new build and a fresh profile on each architecture. Keep training
unchanged. Use the same generator and independent seed for 512 JPEG
inputs and 16 complete mixed sets (128 positives). Also retain both
negative inputs for each corpus. Validate every original held-out input
and contained stream as a byte-identical subset, disjoint from training.
Four complete GUI invocations contribute to each position. Keep one
warm-up block and eight alternating ABBA / BAAB scored blocks. This gives
144 invocations per mode, 576 per architecture. No adaptive retry or
subsetting is allowed. Replay all position identities, per-process times,
file digests, exported streams and report bytes.

Keep the original 1.05 repeatability and slowdown tests, both size limits,
the benefit rule and the 300-second process and 768 MiB memory ceilings.
The longer outer CI time budget covers the eightfold increase in positive
input visits and artifact retention. No measurement or per-process limit
was extended. The final clean-source, three-way ordinary application
qualification remains separate.

## JPEG verification during recovery

The original native verification failed the separate application test in
[52714299261](https://github.com/matedwq/JPEGSnoop/actions/runs/52714299261).
The AMD64 four-worker repair cases took 5.775152 and 5.886648 times
the reference time. The profile comparison alone cannot cover this
regression. Keep the failing evidence, the same original workloads, the
5% spread and regression limits, and both independent JPEG engines.

The decoder now looks ahead at whole entropy bytes and uses a ten-bit
Huffman prefix when possible. Complete unconsumed bytes and their
stuffing are returned to the marker parser before alignment. Short
tails, long codes and refinement scans still require the exact remaining
bits. Centered 2:1 interpolation in both axes rounds just once and
replicates boundary samples. The independent raster, diagnostic and
repair checks apply to the optimized implementation.

Both engines can export the same JPEG more than once for a single input.
Each physical export keeps its own integrity inspection and byte read.
Reusing a completed pixel proof requires the same input lifetime, frame
budget and exact compressed bytes. Check the requested dimensions and
scan count again. A request for pixels always reconstructs its own image.
Retain at most one complete positive per input, eight slots process-wide,
2 MiB per slot and 8 MiB total within the existing decoder budget. Evict
before the next reservation would exceed that budget. The admission
probe also changes one byte without changing path or size, changes scan
count and budget, checks pressure eviction and crosses an input boundary.
The final qualification must still rerun the exact production images.
