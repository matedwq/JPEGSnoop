# Mandatory same-run native application qualification

## Why the final workflow needs this gate

The final candidate workflow previously required R5 modules, profile selection,
49 ordinary-product functional cases and 18 ordinary-product UI modes, but did
not require the application ownership workflow. Its four cross-architecture
reports establish semantic parity. In particular, the JPEG and mixed-family
cross reports explicitly retain native timing verdicts without qualifying them.
A semantic cross report can therefore pass while a native lane reports REVIEW.

Run `49798017801` retains that concrete distinction. The x64 mixed one-worker
case has candidate/reference median ratio about `1.01556` and median block ratio
about `1.02147`, both within the unchanged 5% limit, but its reference same-binary
spread is about `1.05348`. The candidate spread is about `1.01916`. The existing
verdict is `REVIEW_CONTROL_BIAS`; the four-worker mixed case and final JPEG
qualification pass. The failed run remains failed. No additional confirmation,
sample change, threshold change or replacement of that verdict is introduced.

The next planned full release attempt is the first complete attempt after the
MainFrame, SignatureDatabase, Validation and PNG production revisions. It also
needs the current R5 route, historical functional contracts and the full 18 UI
modes / 49 functional cases on one composed commit. This change closes the
missing mandatory ownership/performance binding in that single full attempt.
It does not launch a standalone timing retry. The previously observed 32-pixel
Shell variation, including original-self evidence, remains an unresolved strict
UI failure; ownership qualification cannot waive it.

## Unchanged executions and policies

`native-application-integration.yml` is additionally callable by the final
workflow. Its existing portable/native runners, matrices, dependencies within
the native lane, 45-minute native timeout, build/run commands, pip commands,
fixtures, eight balanced blocks, warmups, four-process observations, fixed JPEG
confirmations and 5% limits remain unchanged. All four existing semantic cross
commands and reports remain required and unmodified.

No application, C++, ownership, recovery, Stop, validation or timing driver is
changed. `NativeApplicationQualification.py` executes no product or benchmark.
It records identities and re-evaluates retained observations through the actual
existing `NativeApplicationTiming.analyze` and `qualify` functions.

## Fresh pre-build and post-test bindings

Every checkout is pinned to `github.sha`. A lane's `begin` call occurs before
restore/configure/build and refuses any existing output directory. It binds:

- Actual Git HEAD and GitHub SHA, repository, caller run ID and run attempt.
- Every tracked file's exact size and SHA-256, including source, build files,
  fixtures, test drivers and qualification/workflow policy.
- The lane name and a recorded pre-build timestamp.

Tracked modifications and untracked qualification inputs are rejected. Generated
Python `__pycache__/*.pyc` files are excluded from the untracked-input check;
tracked inputs never receive that exclusion.

The always-run finalizer records the same context and source hashes, the precise
before-file identity, compiler/configuration logs and metadata, all required
report identities and actual compiled executable identities. The native
artifact already retains its four candidate executables and both frozen
reference observers. The portable artifact additionally retains its two small
owner/validation executables because its build tree is otherwise excluded.
PE/ELF architecture readback remains mandatory during cross replay.

The post-test result is BLOCKED if an earlier job step failed, any source changed,
a report or binary is missing, or a required contract fails. It retains available
identities and failure details even when the original report fails. A failed
historical artifact cannot acquire a fresh pre-build record through this path.

## Mandatory collector and final aggregate

The cross job now requires portable and both native lanes. Downloads use the
current caller run; there are no historical artifact IDs in this binding.
Native and portable job outcomes and all preceding cross steps must succeed.
The collector requires the same run, attempt, repository, actual HEAD and exact
source manifest in all three lane records, then verifies physical report/binary
bytes and replays the required contracts:

| Scope | Mandatory evidence |
| --- | --- |
| Portable | Real owner output and typed validation contract; no Windows claim |
| Native ownership | All eight existing behavior groups |
| CLI | All 23 parser cases and 11 execution cases, window/file-error checks, exact CLI-only version alignment/restoration and both actual executable identities |
| Recovery | All eight existing recovery groups |
| Stop | Eight real Stop scenarios, both fresh replays and every existing subset/comparison result |
| Native validation | All 14 declared profiles, actual 128-worker result and extraction-only result |
| JPEG timing | All eight original cases and four fixed confirmations; complete warmup/scored rows; stored analyses must equal the existing raw re-analysis; final existing `qualify` result must pass |
| Mixed timing | Both existing worker counts; all fixed warmup/scored four-process observations; both exact existing analyses must be PASS |
| Cross architecture | All four unchanged semantic reports, with native timing statuses required to be PASS |

Missing lanes, stale commits/attempts, unknown source bytes, missing reports,
incomplete fixed plans, mismatched raw analysis and any native REVIEW block the
qualification. A cross semantic PASS cannot override a failed native result.

Only a successful collector exports `PASS_NATIVE_APPLICATION_QUALIFICATION`,
the same source SHA and the `native-application-qualification` artifact name.
That bundle retains before/after records, compiled/report identities and the
four exact cross reports. The final owner-candidate job requires the reusable
workflow's success and outputs, downloads this mandatory bundle and checks it
before creating any package. The final qualification records its identity and
lane bindings alongside the existing R5, profile, UI and functional evidence.

`release_ready=false` and the owner DPI `PENDING_OWNER` gate remain unchanged.
No main branch, stable tag, release or publication is performed by this change.

## Validation boundary

Local checks are limited to syntax/workflow review and focused guards over
retained observations. The failed x64 mixed raw from `49798017801` must still be
rejected for its actual control-bias verdict. Pure timing replay may use the
retained passing ARM64 observations from `49783912589`; that is not a new
ownership or final qualification of those old artifacts. No complete synthetic
or historical PASS chain is generated. The complete positive chain requires
the one upcoming same-commit full final CI execution.

The prepared diff's local guard review completed with 22 rejected negative
controls, zero runtime processes and zero positive whole-qualification chains.
The actual x64 mixed REVIEW was rejected both directly and after the complete
retained required-report checks; its JPEG raw still re-evaluated to the existing
PASS. The old ARM64 pure JPEG/mixed timing replay passed without a new lane
binding. Missing/forged timing data, missing artifacts/lanes, stale run/attempt/
commit/repository, unknown source bytes and failed job outcomes were rejected.
Every previous YAML run command, runner, matrix and timeout remained unchanged.
`P7FinalCandidate` still imports without site packages for the dependency-free
clean-source preparation step; the new Pillow-dependent ownership collector is
imported only inside final aggregation, whose existing job installs Pillow.
The actual Windows/caller/artifact positive chain remains NOT_RUN locally.
