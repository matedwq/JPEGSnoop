# Third complete 1.8.6.9 candidate: preserved FAIL and next corrections

Updated 2026-12-17 (Asia/Yekaterinburg). All run timestamps below are UTC.

## Immutable completed attempt

[Full run 49866208742](https://github.com/matedwq/JPEGSnoop/actions/runs/49866208742),
attempt 1, is **FAIL**. It ran from 2026-12-16 18:00:21 to 18:41:53 UTC.

| Binding | Value |
| --- | --- |
| Candidate commit | b262158942cc151bc7e8a87a53e591ad3aed1811 |
| Candidate tree | 412f4761f8f2aa67419d77a26700bdc374461a67 |
| Direct parent | 94077311ba485d235407f681093cbe6f2c3679c4 |
| Tracked files | 867 |
| Final qualification branch | P7_Final_Candidate |
| Published main / Latest Stable | 1.8.6.8 at 941dc68b7c2b74b283e867c8e57e04f6bca5258a |

There is no 1.8.6.9 Stable tag, release or qualified owner package. A completed
component or artifact upload does not change the full run's failure.

## Completed gates and remaining blockers

| Gate | Recorded outcome |
| --- | --- |
| Clean source | Prepared and independently verified before the local workspace went offline: 220 files, consisting of 218 tracked files and two generated documents. |
| R5 portable / AMD64 / ARM64 / cross | PASS, including current P51/P52/P53 codec paths and sorted-key DICOM. The completed cross job verified all three downloaded ZIP hashes and replayed the exact-source reports. |
| Portable application ownership | PASS. Its original ZIP hash and all member CRCs were independently checked locally before the workspace became unavailable. |
| AMD64 / ARM64 ownership behavior | CLI, both recovery routes, native validation/output comparisons and active Stop passed. These results do not qualify the failing timing gates. |
| AMD64 ownership timing | FAIL: mixed one-worker slowdown and unresolved JPEG repeat controls. |
| ARM64 ownership timing | FAIL: unresolved JPEG repeat controls; primary mixed four-worker controls also require confirmation. |
| Mandatory long mixed confirmation | SKIPPED because both native ownership jobs failed. The new fixed 48-process protocol has no execution result in this run. |
| Ownership cross / collection | FAIL / BLOCKED because the required long-confirmation evidence is absent. The artifact named native-application-qualification is not a PASS. |
| AMD64 fresh product profile | PASS_EXPERIMENT; fresh PGO did not meet adoption criteria, so LTCG was selected. |
| ARM64 fresh product profile | FAIL during a bounded startup log observation in the first scored jpeg-128 reference slot. |
| Ordinary final UI / functional / profile replay | SKIPPED after the profile matrix failed. No final selected-product visual or functional PASS is inferred. |
| Owner package | SKIPPED. Owner high-DPI checks remain pending. |

The third run resolves the second run's DICOM and AMD64 instrumented-training
blockers for its own source. Earlier failed runs retain their original verdicts.
The proposed production change below requires a new exact-source qualification;
these component passes cannot be reused for its changed codec bytes.

## Preserved timing measurements

All candidate/reference limits and same-binary repeat-control limits remain
1.05. The table is rounded for readability; the retained JSON carries the full
floating-point values and every prescribed sample.

| Primary mixed case | Median B/A | Median block B/A | Reference spread | Candidate spread | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| AMD64, one worker | 1.066038 | 1.047844 | 1.038187 | 1.036207 | REVIEW_SLOWDOWN |
| AMD64, four workers | 0.974909 | 0.982154 | 1.041862 | 1.059653 | REVIEW_CONTROL_BIAS |
| ARM64, one worker | 0.949144 | 0.951380 | 1.008710 | 1.011724 | PASS |
| ARM64, four workers | 0.918256 | 0.913561 | 1.040437 | 1.074010 | REVIEW_CONTROL_BIAS |

The AMD64 one-worker failure is a real unmet slowdown criterion with passing
controls: medians are 1.2761714499999925 seconds for reference and
1.3604477500000485 seconds for candidate per four-process observation. Neither
the favorable block median nor a future four-worker confirmation can override it.

All twelve JPEG slowdown comparisons per architecture pass. Final JPEG
qualification nevertheless remains open in these cases:

| Architecture / case | Unresolved criterion |
| --- | --- |
| AMD64, repair0-w4-96 | Reference repeat spread 1.0604834852931888. This case is outside the existing four long-confirmation cases. |
| AMD64, repair0-w16-24 | Primary candidate spread 1.0842724330255584; its prescribed long confirmation still has reference spread 1.051552511212646. |
| ARM64, repair0-w4-96 | Reference repeat spread 1.060238207673161. |

AMD64 repair0-w4-24 and ARM64 repair0-w16-24 legitimately pass their already
prescribed long confirmations. Every primary result remains retained. No sample
is removed, no threshold is widened and no new favorable-only retry is used.

## ARM64 profile failure: retained evidence and correction

All four fresh training scenarios and the USE link completed. The jpeg-1
held-out comparisons and all 72 timing observations passed. Both jpeg-128
held-out comparisons and its eight warmups passed. The next slot,
timing/jpeg-128/b0-p0-s0/reference, failed with:

    AssertionError: ('analysis view count', 0)

The startup controller first enumerated one visible RichEdit with nonempty
text, then its shared full-text helper enumerated again and found zero visible
views. That observed gap is established. Its underlying window-visibility cause
is not established; it is not treated as proof of a product failure or a
specific redraw cause.

A source-reviewed correction changes only two P6 controller statements.
The bounded startup poll uses the helper's existing allow_missing=True path
and treats its zero-view result as an empty observation. The loop exits on the
existing Complete dialog only once the existing worker-start marker has also
been observed. The original 30-second startup deadline, actual worker/start
text, completion requirement, memory bound, duplicate-view checks and strict
final log read remain. Neither statement qualifies the failed old observation.

[Read-only inspection 49872140460](https://github.com/matedwq/JPEGSnoop/actions/runs/49872140460)
verified the original 135,261,146-byte ARM64 ZIP, all 12,390 member CRCs and
hashes, and all 867 source bindings. It reconstructed six bounded raw files
without launching a product, compiler or project test. The raw failure window
census later contains the start text and a summary for 129 files, 256 modern
and 256 legacy JPEG exports. The post-join manifests record all 129 reports
and 512 exports. The export sizes/hashes match the fixture's four copies
of each of the 128 JPEG payloads. The exported payload files themselves are
not included in that artifact and were not reread. The failed observation and
forced process exit remain FAIL; owned processes are drained and desktop,
profile and directory state is restored.

The exact observation is 151,997 bytes, SHA256
3fa5fd724ea40eec77407b6b247679fa25b13d823ca926237dcf2f482ca0995b.
This is retained failure analysis, not a replacement profile experiment.

AMD64 completed its actual fresh experiment and selected the 2,448,896-byte
LTCG EXE, SHA256
1fc921138abc65073ea061fe94e762ffd60ba6809105a8ab43306b0538eaee96.
Its PGO result has performance_pass=false and size_pass=true. NOEXACT training
is not reused as a diagnostic profile or represented as successful PGO adoption.

## Process completion observation

The shared Windows memory-sampling helper previously slept unconditionally for
0.01 seconds after each live-process sample. Its timed invocation therefore
could remain asleep after process termination. The reviewed correction waits
for the process handle with the same 0.01-second timeout, continuing on
TimeoutExpired. This uses the existing subprocess API and leaves the sampled
memory maxima, required positive sample count, timeout checks, timer endpoints,
output capture and failure cleanup unchanged.

The affected callers include JPEG and mixed timing and the existing RAW/TIFF/
HEIF memory checks. The path without memory sampling is unchanged. Windows
CPython 3.13.17 implements this wait with WaitForSingleObject on the process
handle. Source review establishes the observation change; the retained data
does not establish how much of any failed repeat spread arose from the old
sleep. No existing time is adjusted, and no runtime improvement is claimed
before the new run.

## Stored DEFLATE production correction

[Read-only inspection 49878362391](https://github.com/matedwq/JPEGSnoop/actions/runs/49878362391)
verified the original AMD64 ownership ZIP and all 9,223 member CRCs/hashes,
all 867 source bindings, the nine retained validation payload wrappers and the
exact reconstruction of all 24 mixed timing inputs.

The retained PNG is 23,188 bytes, SHA256
4e6547170eb0fd3e65082cafed1e0ec5d6855653bb2bba5346a8a04b1b20189e.
Its actual stream begins at byte 18 of each input. Its IDAT contains one fully
parsed DEFLATE block: BFINAL=1, BTYPE=0, LEN=23120, NLEN=42415. All padding,
PNG CRCs, zlib bounds, final consumption and Adler-32 pass. The 23,120 stored
bytes exactly equal the independently decompressed filtered scanline bytes.

The first inspection [49875769341](https://github.com/matedwq/JPEGSnoop/actions/runs/49875769341)
remains FAIL: the diagnostic script incorrectly expected the 18-byte prefix
to be 17 bytes and stopped before its PNG parser. Its correction changed that
constant, printed the actual prefix/stream, and updated the immutable controller
history guard. The inspected payloads and product qualification were unchanged.

This proves that the actual measured input exercises the proposed stored-block
path. It does not isolate the function's measured cost or attribute the entire
mixed slowdown to it. The proposed byte-copy change, exact original snapshot,
patch, provenance updates, strict component admission and P8 notices are
recorded in [the DEFLATE source ledger](P7_DEFLATE_STORED_BLOCK.md).
Only that bounded decoder branch changes in production. Shared PNG/APNG/TIFF
callers require the existing full component and product checks.

The primary mixed report was independently reconstructed from all 228 ordered
UTF-8 log chunks: 455,638 bytes, SHA256
e6a34b5014e68340e621b2485b4cea997417f3088b0210877f79944bc6e87ba2.
Its original REVIEW statuses and failed execution code remain unchanged.

## Selected artifact identities

These are retained evidence objects, not release downloads.

| Original artifact | ID | ZIP bytes | SHA256 |
| --- | ---: | ---: | --- |
| Clean source | 17032896162 | 3008831 | 56ac3513e348c15048b37cc98204085a430ba38efade5d626a426090ae1fde0d |
| Ownership AMD64 | 17032928303 | 70905604 | d2aae5928b518c2b9bc19ac48ff80276d315a9038d0fc68ed342f06d687306f4 |
| Ownership ARM64 | 17034129185 | 70865961 | 8f061a521b5e6a91b28ef5ddb9e5503aa3c382f4b62e2b24e2b872ba17f5b744 |
| Ownership collector, BLOCKED | 17036175808 | 145086 | 90de2d010ebfda3e72fc9b603645df4e2e1ad9960ec571af12bde17f99ba4d61 |
| Profile AMD64 | 17033466864 | 149099846 | cb49832ba9bcae6112271e22a44da0a2cabe1d468ac85a5e713b39f2d87c7087 |
| Profile ARM64 | 17031837713 | 135261146 | c30090a1132fdcc880378a682a1fcbe0096ffb9822c8e1c5e0eb6e490894d88b |

The clean inner package is 1,492,597 bytes, SHA256
4aa86cf2bcfd06bb65e2e6c748404f20a366bbb3932b0b0850954f0259351e1d.
Its 220-file result applies to b262158 only. Adding the new DEFLATE original
snapshot and patch requires a new clean package and exact manifest.

## Next complete candidate and release boundary

The next candidate composes the two-line P6 observation fix, the shared process
wait fix, and the bounded stored-DEFLATE change with its exact provenance and
admission updates. The final workflow, workloads, sample counts, 5% limits,
fixed longer-confirmation plan, size/import budgets, source binding, fallback
behavior and strict full-RGB comparisons remain unchanged.

Source review and remote byte readback have been performed. The local workspace
is offline, so no local Python execution, compiler or Windows run is claimed
for these new bytes. The next single complete workflow must build and execute
them, regenerate profiles, and pass all ownership, codec, clean-source, profile,
ordinary UI and functional gates at its own immutable source.

The earlier strict AMD64 Shell file-dialog rendering failure remains open.
Its separate caret-environment diagnostic correction is frozen locally and
unpublished because the offline workspace prevents reading its full bytes.
It is not silently incorporated in this candidate and is not treated as a fix
for the ordinary UI gate.

Only an automatically qualified candidate may produce the owner kit with
AUTOMATED_GATES_PASSED_PENDING_OWNER_DPI and release_ready=false. The owner has
accepted the real Windows 125%, 150% and 200% checks. Those checks, and the
unavailable private 1,137-/14,587-image corpora, have no invented result.
The Stable release remains blocked until the required final evidence exists.
