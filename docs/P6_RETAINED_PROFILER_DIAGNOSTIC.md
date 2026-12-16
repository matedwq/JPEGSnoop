# Retained P6 profiler diagnostic — not release qualification

## Purpose and current status

This is a single fixed diagnostic of three already built x64 executables. It
neither builds a product nor changes P6, its 900-second training limit, its
corpus, its timing policy, its selected output, or any release decision.
Preparation is **NOT_RUN on Windows** until the reviewed branch is published.
Every resulting report keeps `acceptance: UNRESOLVED`, `release_ready: false`
and `profile_adoption: false`. An early completion is an observation, not PGO
or product qualification. A failed diagnostic remains failed; the protocol has
no retries, adaptive extensions, or additional roles.

The source base is `94077311ba485d235407f681093cbe6f2c3679c4`, the first complete
final attempt after the current MainFrame, SignatureDatabase, Validation and
PNG changes. Only the five diagnostic files listed by the controller may be
added to that base. Production files, existing helpers and existing workflows
must remain byte-identical before and after execution.

## Retained failure and comparison

The x64 profile job in final run **49807169918** failed during the first ordinary
GUI training mode, `jpeg-1`. It reached Batch `2/129`, with the visible status
`Stage: Video | 002-jpeg.bin`, and did not complete within 900 seconds. The
retained process measurement contains 893.546875 CPU seconds. There was no
visible failure modal. Outputs and partial reports are retained, and the
controller terminated its own process after the timeout. The final x64 product
was never selected; the ordinary UI and functional jobs were skipped. This
failed run is not promoted or rewritten by this diagnostic.

The same 130 physical input files (129 active nonempty inputs) were
byte-identical in the successful ARM64 training lane. A bounded local check on
unchanged VideoRecovery and the three existing benign JPEG files found zero
video candidates. That narrows the observed path to the outer scanner; it does
not establish Windows behavior or the timeout's cause.

An earlier x64 profile from run **49750524877**, source
`00829f544efcfe0f548caa05d953dc423b5b84b8`, completed the whole same JPEG corpus.
Its first training mode took 426.6501132 seconds and 423.890625 CPU seconds.
Both retained instrumented links request `/GENPROFILE:EXACT,COUNTER32`; their
response files contain no second overriding profile option. The frozen
CarveFile bodies both have 383 statically encoded `lock inc qword` probe sites.
Therefore those static widths alone do not explain the difference. There is no
retained sampled worker RIP, live R12 counter base, live probe encoding, or
profiling DLL file from either historical execution.

| Retained artifact | Run | Artifact ID | ZIP bytes | ZIP SHA-256 |
| --- | --- | --- | ---: | --- |
| Historical x64 profile | 49750524877 | 16979615775 | 149074928 | `74d59afc0d53751218ff97354a9cf3f9afcfebb6c233deb6398f08c757667f5c` |
| Current failed x64 profile | 49807169918 | 17006352495 | 119868379 | `e9f0bbc6627c00a969054d40ca80f21f8bdd3efa691a5089a2b44dc5bf087e06` |

The complete numeric plan, all executable and map hashes, function ranges and
known probe offsets are in `tests/P6ProfilerDiagnosticPlan.json`. The API
metadata, ZIP sizes, SHA-256 values, exact member counts, unique safe member
paths and every member CRC are checked before extraction. No image is regenerated with Pillow. The entire
retained current JPEG corpus is checked against its manifest and against the
historical ZIP's exact same input bytes.

## Frozen observation plan

The order is historical INSTRUMENT, current INSTRUMENT, current OFF. Each is
launched once, with its original `JPEGsnoop.exe` basename, and uses the entire
same 129-active-input JPEG corpus, one worker, all formats, recursive input and
no repair. Each has its own output, database and diagnostic profile directory.

Only the exact current `NativeUiDesktopRunner.cpp` and the new external sampler
are compiled. Neither is linked into a product. The desktop runner creates and
actually switches to its own desktop in the existing authenticated interactive
session; its original job object owns the observer, product and sampler. The
ordinary GUI route retains the same real menu, Batch controls, checkbox states,
Start action and worker-start checks as the existing P6 observer. No injected
observer, hidden product command, substituted parser or fabricated progress is
used.

An independent Python watchdog starts immediately after Popen returns, with its
deadline anchored conservatively just before that launch call. The observation
budget is **60 seconds from launch**, not a claimed exact process-creation
interval. Its termination request uses the original Popen creation handle. UI
message waits cannot extend the budget. Cleanup has separate bounded joins and
the unchanged runner's 180-second job deadline. The outer process waits at most
210 seconds for that proof and does not call an unproved desktop restored.

The sampler schedules at most 60 one-second slots from the same recorded tick
anchor. Late missed slots are retained as missed; no extra slot replaces one.
Early completion or process exit ends the observation. Suspension perturbs
execution, so CPU and wall times from this diagnostic are descriptive only.

Both instrumented roles use one newly observed current x64 `pgort140.dll`,
selected deterministically within the actual `VCToolsInstallDir`. The selected
file and both actual loaded module paths, hashes and numeric version resources
must match. The original profiling DLLs were deleted by their pipelines and
were not retained. Consequently this experiment cannot isolate a historical
host change from a historical runtime change. OS, CPUID leaves, compiler and
linker identities, toolchain environment and the common runtime bytes are kept.
The download credential is removed before compiling or launching the observer,
sampler or products. No affinity, priority, processor, system policy or product
code is changed.

## Thread ownership and bounded reads

The sampler receives only an inherited duplicate of the controller's actual
Popen process creation handle with query, VM-read and synchronization rights,
plus a synchronization-only stop-event handle. It never opens a process by an
arbitrary PID and receives no process-write or process-termination right.
Expected PID, creation FILETIME, full image path, PE machine, file hash and
mapped image size are checked. Each enumerated thread must belong to that
still-owned process, have a creation time no earlier than the process, and be
actually unsignaled before capture.

The C++ sampler uses the SDK's real `alignas(CONTEXT) CONTEXT`. After a successful
SuspendThread, its no-throw capture section performs GetThreadContext and, only
at a listed probe instruction, one bounded nine-byte code read. It allocates
nothing, writes no JSON, queries no modules and takes no target lock while the
thread is suspended. RAII makes the paired ResumeThread attempt on every path;
the actual prior and resumed suspend counts and errors are recorded. It never
resumes another owner's preexisting suspend count.

If the sampler cannot prove that its suspension was balanced, it emits a
critical marker and remains alive until the target has died. The controller
then terminates and joins the target before waiting for or terminating the
sampler. If the controller itself fails, the existing desktop job owns and
terminates both. The sampler cannot exit knowingly leaving a live target with
its unproved suspension. Live `lpExitTime` values are explicitly marked invalid;
only signaled handles or joined processes give an exit-time claim.

ReadProcessMemory is restricted to the exact pinned CarveFile body, its listed
probe bytes, and the fixed eight-byte `__PogoRuntimeVector[3]` slot in that same
pinned image. Every full live-code sample is saved without rewriting it. The
runtime vector's value is observed; arbitrary callback or counter memory is not
read. Stack memory is not read. Module enumeration only supplies names and
bounded RVA attribution for sampled RIPs.

Counter address alignment is derived only when a sampled RIP is exactly a
known probe start and the actual nine bytes decode as the supported live
R12-based locked increment. The actual live width and displacement are used.
Unknown encodings retain raw evidence and make no alignment claim. A computed
address is never dereferenced. An off-probe R12 value is never claimed to be a
counter base. Neither a static displacement nor a shared static width proves
an alignment or split-lock cause.

These API contracts follow Microsoft's [GetThreadContext](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getthreadcontext),
[SuspendThread](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-suspendthread),
[ResumeThread](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-resumethread),
[GetProcessIdOfThread](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocessidofthread)
and [ReadProcessMemory](https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-readprocessmemory) documentation.

## Evidence and failure behavior

All original ZIPs, selected EXEs, maps, source identities, original reports,
training progress, fixed input bytes, static and live code bytes, module facts,
FILETIME values, thread contexts, UI progress, stdout/stderr, partial or complete
exports, reports and diagnostic profile files are retained. No diagnostic
profile is imported into any product build.

The application profile is initially required to be absent. The inner owner
restores it and the default directory only after target and sampler joins are
proved. If inner cleanup fails, the outer owner may restore that same initial
absence only after the unchanged desktop runner proves zero live descendants;
it records this separately and preserves the inner failure. Unknown files in a
new default directory are not deleted. No next role starts without source,
executable, profile, directory and desktop cleanup proof.

Replay binds every role to the exact plan, sources, executable, creation
identity, runtime and desktop proof, verifies all retained live-code hashes and
independently recalculates each supported live-instruction alignment. It keeps
sampling errors and missed slots explicit. It does not invoke any PGO timing
analysis, acceptance predicate, product selection or release packaging.

The workflow's success can mean only that the fixed diagnostic evidence was
collected and bound. The prior final failure remains a failure. Any later
production or profiling-policy correction requires its own review and actual
qualification; it is not authorized or inferred by this experiment.

## Local preparation evidence

Before any Windows execution, preparation was checked against both actual
retained ZIPs. Their fixed SHA-256 values and all CRCs passed, all 130 JPEG input
files were byte-identical between the two runs, and all three pinned executable,
map and function-body identities matched. Probe discovery matched the frozen
383/383/0 lists exactly. This check launched zero product processes and zero
Windows processes. It is `PREPARED_NOT_EXECUTED`, not a sampler or product PASS.
