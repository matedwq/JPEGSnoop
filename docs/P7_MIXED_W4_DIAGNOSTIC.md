# Prospective retained ARM64 mixed w4 diagnostic

This is one fixed diagnostic, not a performance qualification. Every complete
result remains DIAGNOSTIC_ONLY, acceptance=UNRESOLVED, release_ready=false.
There is no publication or Windows execution before root review.

## Retained finding and immutable inputs

The final run 49807169918, attempt 1, head
94077311ba485d235407f681093cbe6f2c3679c4, retained mixed w4 as
REVIEW_CONTROL_BIAS. Reference and candidate same-binary median spreads were
1.109297226190598 and 1.0630434977778966; seven of eight reference controls and
six of eight candidate controls exceeded 1.05. Both slowdown conditions passed
(median ratio 0.9783011813276079; block median 0.9544210925588268).
The native ownership qualification remains BLOCKED.

The producer job is 153454237638. Its artifact is 17009591225,
68,793,366 bytes, SHA256
beb77f06d1064a9f727d96fa5c53fd85f882f706706c7d9cc33ff2842dd6494e.
The exact retained binaries, with their original basenames, are:

| Role | Bytes | SHA256 |
| --- | ---: | --- |
| LegacyForensic.exe | 5,563,904 | 670b03fe16c117c70f7be302a00c9c2a51a6105bebf6e8e911a81c4b80f70497 |
| NativeApplicationBatchCli.exe | 2,213,888 | b0f35e41ae5a6d37b9794e95cfb87a79c28fc9861aa8c69f9ea1675dabc1650f |

No binary, native source, old timing helper, acceptance threshold, build flag,
or 45-minute native job is modified. All 860 retained source identities must
match the checkout; only this document, its helper and its workflow may be added.
The old artifact's source/EXE/ownership bindings and original blocked verdict
are retained as data, without creating a new qualification chain.

## Fixed plan before any execution

The diagnostic uses ARM64 only, workers 4, formats *, automatic repair on,
repair-existing off, and the ordinary existing product defaults. The nine
mixed payloads are read from the retained source wrappers. Every wrapper and
payload must match the retained independent fixture metadata. The reconstructed
247,830-byte mixed file must reproduce all 24 historical input identities:
SHA256 4cdc62aec6ccb54f8bc47bf6423bcf354a44df6e1bede387fe596ff8f8418be0.
It is copied byte-for-byte to 96 named input files, totaling 23,791,680 bytes.
No image encoder or new payload generator is used.

One BAAB warmup and eight alternating ABBA/BAAB measured blocks are fixed.
Each of four positions contains four fresh, sequential complete processes:
144 total, 16 warmup and 128 measured. There are 64 measured processes per role.
Each process must produce exactly 864 exported streams and 96 public reports.
Every input, export, public report and semantic count is checked. Original
filenames, lengths, offsets, digests, raw status/stdout/stderr and every actual
native admission/complete/partial/unavailable/failure/fallback counter are kept.
The full EXTRACTED manifest includes sidecars (.txt, .csv and .tsv), in addition
to the independent expected media-stream manifest; both compare literally.
No process, observation, block or outlier is removed or rerun.

The single 600-second phase includes all 144 processes, their full verification,
cleanup and per-process evidence retention. It excludes artifact download and
preparation. The bound is checked at observation/verification boundaries and
inside the ordinary memory polling loop. A deadline failure stops further
launches and retains an incomplete diagnostic. The previous 300-second process
timeout and 768-MiB private-memory limit remain; a fifteen-minute diagnostic
CI job bounds download/setup/retention overhead separately.

The exact existing NativeApplicationTiming.analyze() is imported unchanged:
both slowdown ratios and the direction-independent per-binary repeat spread
use the existing 1.05 limit across all eight blocks. Its output is descriptive
inside this diagnostic and cannot turn the old BLOCKED into qualification.

## Clock and CPU boundaries

The command arguments, PIPE output channels, post-Popen parent interval,
10-ms memory polling, communicate, status read and existing invoke assertions
follow the old Batch invocation. Both old wall intervals stop before CPU queries.
The original Popen object stays alive until GetProcessId, GetExitCodeProcess
and GetProcessTimes have read that same handle after normal exit.
No live-process exit FILETIME, new process lookup, observer, monkeypatch
or forced native-dispatch environment is used.

All four raw FILETIME values (creation, exit, kernel, user), PID and exit code
are retained. CPU seconds are descriptive only; CPU is not a replacement wall
gate, and 100-ns units do not assert 100-ns measurement precision. API failure
is fatal and is never replaced by a zero. Kernel API initialization occurs
before the measured phase. The GitHub read token is removed from the child
environment; the remaining inherited environment is preserved.

The larger work unit may reduce the relative startup/polling contribution.
It may also change filesystem pressure or bounded busy-fallback distribution.
No cause of the existing instability and no expected Windows speedup is assumed.
The previous 24-file observations and all failures remain unchanged.

## Execution and review boundary

The workflow is restricted to one ARM64 job, the diagnostic branch and attempt 1.
It downloads the exact approved artifact through read-only GitHub APIs, verifies
producer run/attempt/head/job, artifact bytes/SHA256 and every ZIP member CRC,
and records the fixed plan before the first process. A full result may contain
descriptive REVIEW; this is not a failed diagnostic collection or a release
PASS. An API, byte, semantic, source, deadline or process failure remains
incomplete and fails the diagnostic job.

Local approval preparation is limited to Python syntax and the preflight
command's source/ZIP/fixture binding. That command does not query GitHub or
execute any retained Windows program. Publication and the one Windows run
remain pending root review.
