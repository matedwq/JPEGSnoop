# Prospective mixed-w4 confirmation draft

This is a prospective protocol change for a future complete same-source run.
It does not qualify historical evidence or waive a failed measurement.
No Windows run has been made for this draft.

## Historical evidence remains unchanged

- Full run `49807169918`, source
  `94077311ba485d235407f681093cbe6f2c3679c4`, remains BLOCKED. ARM64 mixed-w4
  had control spreads 1.1092972262 / 1.0630434978, despite slowdown checks passing.
- The single retained-pair diagnostic `49825575322`, source
  `22ba8d9559ceb2cf281da3fcf3d0414ff998c214`, remains DIAGNOSTIC_ONLY /
  UNRESOLVED. Its 96-file, four-process observation still produced
  REVIEW_CONTROL_BIAS: reference spread 1.0210888154, candidate 1.0622661942.
- That diagnostic retained all 144 processes. Its actual creation-to-exit
  intervals also failed the candidate repeat control. Slow wall pairs did not
  consistently increase total CPU or fallback counts. No cause or production
  policy fix was established. Native admission, concurrency and memory policy
  are unchanged.

These old runs cannot acquire a new pre-build binding, confirmation receipt,
or positive qualification through this protocol.

## Fixed reference-only sizing

Preserve the original 24-file per-process workload. The original retained
reference median four-process observation was 0.76779295 seconds on ARM64 and
1.17006835 seconds on x64. Multiplying by twelve gives a fixed 48-process
observation target of 9.2135154 / 14.0408202 seconds. Their corresponding old
post-Popen intervals project to 8.9290992 / 13.8209850 seconds. Candidate
performance is not used to choose this count.

The prospective plan is identical on both architectures:

- 24 exact primary input files; workers 4; all formats; automatic repair on;
  repair-existing off; ordinary production dispatch and defaults.
- 48 complete ordinary-return processes per observation.
- One BAAB warmup block: 192 processes.
- Eight alternating ABBA/BAAB measured blocks: 1536 processes.
- Exactly 1728 processes per architecture, once, whether primary passed or
  produced a complete timing REVIEW. No adaptive resizing, replacement blocks,
  dropped samples, selected retries or new variant search.
- Unchanged `NativeApplicationTiming.analyze`, slowdown threshold 1.05 and
  direction-independent same-binary spread threshold 1.05.
- Reference median observation must reach 8 seconds. An insufficient duration
  blocks qualification; it does not trigger more work or a changed count.
- Original 300-second process limit and 768 MiB memory limit. A new fixed
  1800-second phase budget includes invocation, output/log verification and
  retention. It is checked between original invocations without changing their
  memory loop or timers; an in-flight process retains its original 300-second
  bound. The separate job retains a 45-minute timeout.

The full schedule and method identities are written before the first process.
Every raw observation survives. The existing invocation performs exact export,
input and public-log checks. The runner additionally binds each recorded raw
status, output/log/semantic manifest identity and native counter record. It
retains every actual public log and status. No test validation evidence
environment is enabled.

The existing invocation does not return whole-process CPU or child stdout.
This confirmation deliberately does not add another process collector:
`process_seconds` remains a parent-observed interval, not kernel/user CPU.
CPU observations from the historical diagnostic are descriptive only.

This protocol tests the fixed aggregate batch workload. It does not establish
that individual 24-file processes have no tail delay or explain a waiting
cause. A further REVIEW does not authorize another, longer cohort.

## No primary slowdown override

Mixed-w1 retains its original required PASS. For mixed-w4, the long cohort is
mandatory even if primary passed. A positive final decision requires all of:

1. Complete raw primary reports and their original exit code agree exactly.
2. Primary `slowdown_gate_pass` is true. A false value blocks even when primary
   also has REVIEW_CONTROL_BIAS.
3. Primary is either PASS with valid controls, or REVIEW_CONTROL_BIAS with
   invalid controls and a passing slowdown check.
4. Long raw analysis is PASS for both unchanged 1.05 checks.
5. The fixed reference duration eligibility is satisfied.

The decision is `PASS_PRIMARY_AND_LONG` or `PASS_LONGER_CONFIRMATION`.
The original primary status, raw controls, samples and actual process exit are
never replaced. A missing or incomplete result, a long REVIEW, a stale binding,
or a mismatched source/binary/fixture blocks the join.

## Explicitly unqualified producer and consumer pieces

The old measurement Python command and arguments are unchanged in the workflow.
PowerShell captures its actual `$LASTEXITCODE` immediately. `primary-exit`
requires a complete literal raw replay, exit 0 for PASS or exit 1 for the
original completed REVIEW, matching architecture/PE/owner identities and exact
current input bytes. It saves that exit, not a replacement success code, in
`qualification/mixed-primary-execution.json`. It copies the exact 24 inputs to
`qualification/mixed-inputs`; the existing artifact otherwise excludes the
primary work directory. No regenerated encoding supplies the confirmation.

The producer's new `seal` path preserves pre-build/post-build source, all PE,
build records and every required behavior/recovery/Stop/JPEG report binding.
Its only complete state is schema 2 `UNQUALIFIED_NATIVE_RESULTS`. A genuine
collection failure remains BLOCKED. The existing strict `finish`/lane replay
path is not widened to accept this pending type or a historical BLOCKED result.

The separate `mixed-confirmation` matrix downloads its producer artifact from
the same caller run. It validates the exact run, attempt, SHA, source manifest,
producer receipt, all producer PE/report/build identities and exact fixture.
It uses the already compiled reference/candidate EXEs and preserves basenames.
Both are read back after collection. There is no rebuild or compiler flag
change. Its complete receipt is `UNQUALIFIED_MIXED_CONFIRMATION`; this alone
also cannot qualify anything.

The cross job requires portable, both producer lanes and both confirmation
lanes. It replays all raw long observations/statuses/logs and the exact primary
reports, then derives the decision. The new compact bundle is schema 2 and
retains the raw primary/long reports and their plans and producer/consumer
bindings so the final consumer recomputes the mixed decision. Final
`verify_bundle` accepts only this complete schema-2 join. No pending object or
old schema-1 bundle can substitute for it.

The external reusable-workflow output names and final `PASS` constant are
unchanged; they are emitted only after the full new join succeeds. A measured
primary REVIEW can yield a successful *collection* job, while the final
qualification remains blocked unless the entire prescribed decision passes.
There is no blanket `continue-on-error`.

## Budget and dependencies

The retained native jobs took 29m30s on x64 and 40m42s on ARM64. Their standalone
mixed-w4 phases took about 57.083 / 51.606 seconds for 144 processes including
the existing verification. A twelvefold work estimate gives about 11.4 / 10.3
minutes for this fixed cohort; this is a planning estimate, not a guaranteed
deadline. It cannot be appended to the ARM64 45-minute job. The separate matrix
job adds no time to that producer's timeout and needs no compiler environment.

The change is restricted to the ownership workflow, qualification binder, new
confirmation runner, focused portable guard file and this ledger. Production
C++, frozen oracles, existing fixture generators, compiler flags, primary
measurement methods and their timer boundaries remain unchanged.

## Draft validation scope

Focused synthetic portable guards exercise the full 1728-record shape and
literal analysis, changed schedule/counts/analysis, reference-derived duration,
pending type misuse, BLOCKED producer rejection, stale run/attempt/SHA/repository,
source changes, consumer PE/producer mismatches, missing architecture, primary
slowdown (including concurrent control REVIEW), long REVIEW and w1 failures.
They build or execute no product and collect no timing sample.

Windows execution, source/PE receipt passage on an actual new producer, full
cross replay and final release qualification remain pending review and a future
authorized complete run. These portable checks are not Windows evidence.
