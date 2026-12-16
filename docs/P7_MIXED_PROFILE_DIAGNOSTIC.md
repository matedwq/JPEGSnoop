# P7 retained mixed-profile diagnostic plan

This prospective plan prepares one diagnostic measurement per architecture. It
does not qualify performance, change any gate, or replace a retained failure.
Every successful report remains `DIAGNOSTIC_ONLY`, with `acceptance` set to
`UNRESOLVED` and `release_ready` set to `false`. An API, integrity, process, or
exact-output failure leaves the report `UNRESOLVED` and fails the diagnostic job.

## Evidence that led to this plan

The original [ownership run 49768009688](https://github.com/matedwq/JPEGSnoop/actions/runs/49768009688)
is retained at source `8d91e40e5f1e3d0b25efbe19b2df0df256392dbd`, tree
`d0ec1199db8a2e33e203a5e93d1b25d39fccb486`. It contains the bounded signature
comparison change and the separately proved CLI-only reference version
alignment. No product file is changed for this diagnostic.

On x64, ownership, all 34 CLI cases, recovery, and active Stop completed
successfully. The mixed timing reports are still `REVIEW_CONTROL_BIAS`:

| Case | Median candidate/reference | Median block ratio | Reference control spread | Candidate control spread | Slowdown gate | Control gate |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| mixed, repair on, 1 worker | 1.1310039238578409 | 1.1376999913192005 | 1.0393622180780286 | 1.1784377708587983 | failed | failed |
| mixed, repair on, 4 workers | 0.9674069625636759 | 0.9724905645257484 | 1.116829727591758 | 1.0560623649669587 | passed | failed |

All eight original x64 JPEG cases and all four already prescribed longer
observations pass their slowdown checks. Five of the eight final JPEG modes
remain `REVIEW` because their control checks are not closed; three of the four
longer observations also retain control `REVIEW`. The complete short and long
raw reports remain part of the source artifact. No sample is discarded.

ARM64 also passes ownership, all 34 CLI cases, recovery, and active Stop. Its
mixed one-worker case passes (median ratio 0.9716269772126667, median block
ratio 0.9654168865075213). The four-worker case retains control `REVIEW`: ratio
0.9136728962674681, block ratio 0.916609976691049, reference/candidate control
spreads 1.0574462846879484 and 1.070352440449823. Its slowdown check passes.
All 12 original and longer JPEG observations pass their slowdown checks. The
remaining final JPEG `REVIEW` modes are repair-off/four-workers/96-inputs and
repair-off/16-workers/24-inputs. The latter's existing four-process confirmation
also retains control `REVIEW`; the other six final JPEG modes are qualified.

All four cross-architecture comparisons pass for input/output/dispatch/Stop
identity while explicitly retaining native timing statuses `REVIEW, REVIEW`.
These cross checks do not waive either architecture's performance controls.
Both source ZIPs were checked against the API size/SHA-256 and all member CRCs
before their identities were added to this plan.

Source inspection found no call from this Batch adapter to the changed
`SearchSignatureExactInternal` function: its `SignatureDatabase` starts empty
and the imported-database load path is not invoked. This does not establish a
cause for the observed timing gap. The diagnostic isolates each retained
format's actual process CPU and reported stages to supply additional evidence.

## Fixed retained binaries and input provenance

The diagnostic starts from the approved CLI-fix source tree, local commit
`ec9905d3efd0da0545750652e627256b235a959f`, remote commit above. It downloads
artifacts from that one ownership run and verifies the API artifact ID, branch,
head, run, size, SHA-256, and ZIP CRC before reading members. The primary frozen
executable remains the already built `.8` oracle; the native executable is the
already built current candidate. Neither is rebuilt or instrumented.

| x64 item | Bytes | SHA-256 |
| --- | ---: | --- |
| artifact 16985895563 | 68705122 | `b3cf7ca1d83dd4e29c6fdfd353a4e13f8ec53024fee8153e839411df9f259cbb` |
| original `LegacyForensic.exe` | 4769792 | `4a1a1d89c8da615d52079633220add152064436e6966eda66c1f37ad80eb5770` |
| native `NativeApplicationBatchCli.exe` | 2156544 | `8dd6e1b22a143b90e905507972fc961fb6459a1f38622b98ac2f1724451a69ea` |

| ARM64 item | Bytes | SHA-256 |
| --- | ---: | --- |
| artifact 16985719917 | 68687047 | `42d7ab47fb2859ca8610d8b73b04f596c2ee28f969a8ab365f998a671083322c` |
| original `LegacyForensic.exe` | 5563904 | `92beca1b07f70db5d9a69a360f7baa863f0cc4358373987e3cadcdb401a75ff5` |
| native `NativeApplicationBatchCli.exe` | 2212352 | `d0328929fe30467d81a26fe7dfbad20f5af4a25f2525ed7a744876dbe1df9e32` |

The nine profiles, in fixed order, are PNG, WebP, complete TIFF graph, BMP, GIF,
complete PSD, complete PSB, partial PSD, and partial TIFF graph. Each payload is
read from the retained `evidence/product-validation/<profile>/inputs/` member.
The complete original wrapper must equal `PREFIX + payload + GAP + payload`,
and both the wrapper and payload hashes must match their independently retained
records. There is no Pillow encoding or payload regeneration.

Reassembling all nine payloads with the exact existing mixed prefix and
separators must produce 247830 bytes with SHA-256
`4cdc62aec6ccb54f8bc47bf6423bcf354a44df6e1bede387fe596ff8f8418be0`.
Its hash, stream offsets, sizes, formats, and hashes must match all 24 retained
mixed input records. Every diagnostic input then contains one of these exact
payloads, the same prefix, and one separator.

## Prescribed observations

For each of the nine profiles, create 24 input files. Run with one worker,
`formats=*`, automatic repair enabled, and repair-existing disabled. `A` is the
frozen reference and `B` is the native candidate.

| Block | Order | Complete processes per position | Processes per profile |
| --- | --- | ---: | ---: |
| One warmup | BAAB | 4 | 16 |
| First measured block | ABBA | 4 | 16 |
| Second measured block | BAAB | 4 | 16 |

This is exactly 48 processes per profile and **432 processes per architecture**.
The two architectures use separate native runners. The per-process timeout is
the existing 300 seconds, private-memory cap is 768 MiB, and the diagnostic job
is bounded to 30 minutes. There are no retries, adaptive repetitions, outlier
removal, or changes to the existing performance acceptance thresholds.

Each invocation uses the same source and output paths within its profile. It
must return normally with exit code zero, preserve every input, and produce
exactly the independently expected 24 exports. Original/candidate output
paths, hashes, sizes, per-input log bytes, and semantic summary fields must
match literally, including across all warmup and measured repetitions.

For the native process, all 24 validations must be admitted with a maximum of
one native decoder. The seven complete profiles must each report 24 complete
results and no fallback; the two partial profiles must each report 24 partial
results and 24 fallbacks. Failed or unavailable results are not accepted as
coverage. `JPEGSNOOP_TEST_VALIDATION_EVIDENCE` must be absent: serializing its
optional per-validation observations would alter the measured work.

## Retained external measurements and interpretation

The controller keeps the real child process handle until after normal exit.
Before it can close, `GetProcessId`, `GetExitCodeProcess`, and `GetProcessTimes`
must succeed. Every creation, exit, kernel, and user FILETIME is retained as
both its two DWORDs and its exact 100 ns integer. PID, both exit-code readings,
kernel/user/total CPU, monotonic elapsed time, peak memory counters, and all raw
product stage times are recorded. Failure of any mandatory exit/CPU API is an
error; it is never converted to a zero CPU observation. As in the existing
memory monitor, a memory query that races with normal process exit is recorded
with its Win32 error and observed exit code; previously collected samples stay
intact and the mandatory CPU queries still run. A memory query failure while
the process remains alive is fatal, as is obtaining no live memory sample.

Every invocation retains stdout, stderr, its actual status file, every per-input
log, every actual export, and a manifest. Source ZIP, API provenance, executable
hashes, reconstruction proof, the original mixed and JPEG reports, and the
fixed plan are retained with the diagnostic. Four-process totals and medians
are descriptive only. Zero observed CPU denominators are explicit and yield
no ratio rather than a fabricated value.

Single-profile work repeats startup and caches nine times. Its nine deltas
cannot be summed and attributed directly to the original mixed workload.
Existing product stage clocks also retain their original decimal precision.
The diagnostic can identify candidate areas for a later reviewed change; it
cannot declare the current performance gate passed or establish final GUI
throughput.

## Isolation

Only the new helper, this plan, and its dedicated branch-bound workflow are
added. Their paths do not match the existing ownership or native R5 push
filters. The workflow has read-only repository/Actions permissions and no
build step. It does not alter production files, old oracles, historical timing
reports, flags, iterations, threshold logic, or final release selection.
