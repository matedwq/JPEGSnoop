# Proposed fixed-96 mixed-w4 measurement protocol

Status: PROPOSAL_ONLY / UNIMPLEMENTED / NO_RUNTIME_AUTHORIZATION.

This document records the fourth full candidate's ownership failure and proposes
one separately reviewed measurement design. Its commit adds only this document.
It does not change a runner, a constant, a workflow, a product, or any historical
result. The existing fixed-48 protocol remains the implemented policy until an
explicit implementation review and a separate runtime authorization.

## 1. Preserved fourth-run facts

Full run [49881042943](https://github.com/matedwq/JPEGSnoop/actions/runs/49881042943),
attempt 1, completed FAILURE on 2026-12-16. Source is
`6a1120d8450ddd5f404ed5cfab4a6072c38a32d2`, tree
`b58c5b20957e89604f33ff17404831a78bc77ccf`. The branch is
`P7_Final_Candidate`; main and LatestStable 1.8.6.8 are not changed by this
proposal.

Portable ownership and both native producer jobs completed successfully.
Behavior, CLI, recovery, active Stop and their output checks passed. Both
architectures passed all eight primary JPEG cases and the four prescribed JPEG
confirmations. The producers correctly sealed UNQUALIFIED_NATIVE_RESULTS;
their successful collection jobs did not grant mixed performance qualification.

| Architecture / mixed case | Median B/A | Median block B/A | Reference spread | Candidate spread | Native analysis |
| --- | ---: | ---: | ---: | ---: | --- |
| x64 primary w1 | 0.9763715833641606 | 0.9680911640465859 | 1.0119125603269423 | 1.0226998722436775 | PASS |
| x64 primary w4 | 0.9506876325143424 | 0.9490509940586711 | 1.046945960898547 | 1.0629601186832311 | REVIEW_CONTROL_BIAS |
| ARM64 primary w1 | 0.946199396532658 | 0.9487623516616495 | 1.0135632626324191 | 1.0117879077503766 | PASS |
| ARM64 primary w4 | 0.9563686887203638 | 0.9482604259429741 | 1.0841801269449327 | 1.0786954487491174 | REVIEW_CONTROL_BIAS |
| x64 mandatory 48 | 0.9492800018471906 | 0.9601075092632377 | 1.0244957133882313 | 1.0658575576713685 | REVIEW_CONTROL_BIAS |
| ARM64 mandatory 48 | 0.8946887097229163 | 0.9032465022761953 | 1.034606511138322 | 1.0189825663797878 | PASS |

Both fixed-48 jobs nevertheless failed the required combined predicate:
analysis PASS and reference-median duration at least 8 seconds.

| Architecture | Reference median seconds | Candidate median seconds | Duration eligible |
| --- | ---: | ---: | --- |
| x64 | 7.444925350000091 | 7.0673187500002825 | false |
| ARM64 | 5.97458590000025 | 5.345394549999952 | false |

All 16 scored reference observations were below 8 seconds: x64
7.195032300000207--7.728610000000117; ARM64
5.635135499999933--6.3678924999995274. No slower observation is substituted for
the prescribed median. ARM64's passing relative analysis is not a qualified
long-cohort PASS. x64 has a separate unresolved candidate repeat-control
failure; insufficient duration does not erase it.

The cross job passed 24 timing-corpus/output checks, 3 Stop checks and 61 codec
dispatch/pixel checks. The mixed join and final ownership collector were
BLOCKED on both architectures. Semantic cross-checks did not override native
timing verdicts.

Completed-log audit independently reconstructed all 36 full-precision elapsed
observations per architecture (4 warmup and 32 scored), then exactly recomputed
all medians, block ratios, drift, direction-independent spreads, statuses and
duration eligibility. This audit did not independently open the current ZIPs
while the workspace was offline, so it does not claim a local CRC or individual
1728-process replay.

### Immutable evidence identities

| Evidence | Job or artifact ID | Bytes | SHA256 |
| --- | ---: | ---: | --- |
| x64 producer ZIP | 17040337688 | 70916320 | 4eb5ed10f720671cab7cac444aaf3c8d60d6bd92c187b719f99e37848c0dfab2 |
| ARM64 producer ZIP | 17042186606 | 70886058 | 168ec176d16d610c1917f6e2f2029faf085a84f44fe2f1a947c57dd8ba8ee09d |
| x64 long ZIP | 17042257792 | 20865835 | f71bb55bb493384747942926e8461b5f4fce5f1ceeb01f60d178a6ba19680b4f |
| ARM64 long ZIP | 17043540804 | 21077518 | 62f98d403ec233ea68c5b6df3d10fd8b9007ac91bd8d0e93e1e2cc9dd3b44adf |
| Cross ZIP | 17042677257 | 1709 | e3cda5c52c88cb2343c2132347f0b26970b058a64e173c9e72948c0b07347643 |
| BLOCKED qualification ZIP | 17044216773 | 333422 | 59e5458dbac4e185f26e2b7dfd0147fbbb87fc0ff24552d842cd85e0eccb27f5 |
| x64 long completed log | 153747194730 | 30890 | 0081a04d8dbaf48779d440c5168cdee38dda89b522237d93034683170a30287a |
| ARM64 long completed log | 153747194879 | 30933 | eba981e681d9370df1ac5c0d982b1fbaed474e461ac10d79e560b8e864b014e0 |
| Cross completed log | 153752638597 | 45666 | 8850c098990a01f06c7ccf39fc98344468f465e497f54d80c440a2d4d4442455 |

ZIP identities above are GitHub artifact/upload identities. Full completed
logs and the reconstructed elapsed rows are retained in the cloud work record.
The independent completed-log arithmetic audit is 19852 bytes, SHA256
`2f243e9cb9b9cba6aa6aac87847e921478d03cd9b82af0e182fe074169dbb176`.
The source/methodology review is 3023 bytes, SHA256
`8a98f1bfb1e1ab59b5a8128ed35c1f28e4cf77e5fe2b12b427769a13e923cea9`.

## 2. Why an explicit new design review is needed

The implemented plan explicitly says that insufficient duration does not
trigger more work or a changed count, and that a further REVIEW does not
authorize another longer cohort. Those commitments remain applicable. This
proposal is not an authorization inferred from the failure and is not a
correction that makes the fourth result green.

The original 48 count was based on actual reference-only primary observations
from full run
[49807169918](https://github.com/matedwq/JPEGSnoop/actions/runs/49807169918),
source `94077311ba485d235407f681093cbe6f2c3679c4`:

| Architecture | Original job | Four-process reference median | Original 48-process projection |
| --- | ---: | ---: | ---: |
| x64 | 153454237815 | 1.1700683499999514 | approximately 14.0408202 seconds |
| ARM64 | 153454237638 | 0.7677929499999436 | approximately 9.2135154 seconds |

The exact historical `NativeApplicationValidationTiming.py` has COUNT=24 and
REPEATS=4 (Git blob `2779342df2816dfa5ea906a9969763b437072f01`).
These values did not come from the separate 96-file diagnostic
[49825575322](https://github.com/matedwq/JPEGSnoop/actions/runs/49825575322):
that diagnostic's reference median was 2.33628740000006 seconds.
No 24/96 workload confusion or arithmetic implementation error was found.

The fixed-48 ledger and analyzer are byte-identical between b262 and 6a. The
plan therefore predates this later collector change inside both measured
invocation intervals:

```python
# b262
time.sleep(0.01)

# 6a
try:
    process.wait(timeout=0.01)
except subprocess.TimeoutExpired:
    pass
```

Reverse replacement exactly reproduces the old
`tests/WindowsNativeBatchRegression.py`: old Git blob
`56fb2524037387837f07a2809c3012aec8e9f435`, current blob
`f53d53215021978f640192f37d860dfe944574fb`.
The process wait can return when the child exits; the old sleep was
unconditional. Timer endpoints, memory sampling, limits, ordinary shutdown and
output validation were preserved.

Historical sizing therefore used a different completion observer. This is a
source-backed reason to reconsider the calibration, independently of candidate
control results. It is not proof that the wait change caused the full duration
shortfall or the x64 repeat bias. Nominal 48 times 10 milliseconds is 0.48
seconds, whereas the differences from the old projections are approximately
6.596 seconds x64 and 3.239 seconds ARM64. Scheduler overshoot is not established
or bounded by that nominal interval in the retained evidence. Different hosted
jobs also prevent a causal before/after claim.

The existing duration check correctly rejected the new observations. No
implementation bug in that check has been identified. The candidate bias is
still unexplained, including two late x64 blocks with block B/A above 1.05;
every such observation remains retained and scored by the original analyzer.

## 3. Proposed prospective design, fixed before any new execution

Proposed version name: FIXED96_V2. This is a change in observation work, not a
change in accepted slowdown, repeat spread, or minimum duration.

Use only the completed fourth run's reference medians to set one fixed doubling:

- x64: 2 times 7.444925350000091 = 14.889850700000182 seconds.
- ARM64: 2 times 5.97458590000025 = 11.9491718000005 seconds.

Both reference repeat controls passed. Candidate elapsed values, ratios and
control spreads do not determine the count. No search over 64, 96, 128 or other
counts is proposed. The factor of two is declared once for both architectures;
it is a planning margin over the unchanged 8-second requirement, not a
guarantee of future duration or repeat stability. This run is already visible,
so it is development evidence for a new protocol, not an independent blind
calibration or a success claim.

| Parameter | Existing fixed-48 | Proposed FIXED96_V2 |
| --- | ---: | ---: |
| Files per complete process | 24 | 24 |
| Workers | 4 | 4 |
| Complete processes per observation | 48 | 96 |
| Warmup observations, one BAAB block | 4 | 4 |
| Warmup processes per architecture | 192 | 384 |
| Scored blocks, alternating ABBA/BAAB | 8 | 8 |
| Scored observations | 32 | 32 |
| Scored processes per architecture | 1536 | 3072 |
| Total processes per architecture | 1728 | 3456 |
| Total processes across both architectures | 3456 | 6912 |
| Required reference median observation | at least 8 seconds | at least 8 seconds |
| Maximum slowdown statistic | 1.05 | 1.05 |
| Maximum same-binary median spread | 1.05 | 1.05 |
| Phase budget | 1800 seconds | 1800 seconds |
| Existing process timeout | 300 seconds | 300 seconds |
| Existing private-memory bound | 768 MiB | 768 MiB |
| Separate matrix job timeout | 45 minutes | 45 minutes |

The exact 24 inputs are copied from the fresh same-run producer receipt.
All nine profiles, all formats, automatic repair on, repair-existing off,
ordinary production dispatch and the 216 exact exports per process stay the
same. The original invocation, both timers, memory loop and handle-wait behavior
stay the same. Neither output verification nor status retention is timed
differently.

There is no early stop when 8 seconds is reached: all 3456 processes and all
eight scored blocks are required. There is no adaptive per-architecture count,
new block, replacement observation, discarded sample, changed ordering,
reselected host, selected retry or second protocol alternative.

The existing phase limit remains checked around the original invocations and
validation. An in-flight process retains its original 300-second bound; no
timeout is stretched. A phase timeout, missing output, failed process, too-short
reference duration or further REVIEW blocks qualification. Such a result
authorizes no additional work or resizing.

## 4. Qualification and provenance remain strict

Primary w1 must still PASS. Primary w4 must have
`slowdown_gate_pass == true`; a primary slowdown cannot be overridden even
when its control also fails. The new mandatory cohort must independently pass
the unchanged analyzer's slowdown and repeat controls and the unchanged
reference-duration predicate on each architecture.

Producer, confirmation, cross and final consumer must retain and verify exact
repository, run, attempt, source SHA, tracked-source bytes, EXE identities,
primary raw report, unchanged input bytes, per-process status/log/output
identities, plan and method hashes before and after collection.
The new serialized policy must state 96/384/3072/3456 explicitly. Its exact
policy equality plus new source/method hashes must reject a fixed-48 report,
a stale result, another run or a missing architecture. A pending collection
receipt still cannot substitute for a qualified final join.

The original four-process primary cases are unchanged. The fixed-48 historical
policy remains reproducible from source 6a and its retained archives. It must
not be relabelled as FIXED96_V2, have its durations adjusted, have its blocks
combined with a future run, or receive new successful receipts.

All historical full-run failures remain failures, including
[49750524877](https://github.com/matedwq/JPEGSnoop/actions/runs/49750524877),
[49807169918](https://github.com/matedwq/JPEGSnoop/actions/runs/49807169918),
[49866208742](https://github.com/matedwq/JPEGSnoop/actions/runs/49866208742)
and the fourth run recorded above. Unrelated PSD provenance, PNG fixture and UI
corrections do not establish ownership performance.

## 5. Implementation scope for a later reviewed change

This section is a proposed change map, not an applied patch.

1. In `tests/NativeApplicationMixedConfirmation.py`, update the explanatory
   observation count, REPEATS 48 to 96, TOTAL_PROCESSES 1728 to 3456, and the
   serialized warmup/measured counts 192/1536 to 384/3072. Keep the schedule
   construction, analyzer, duration predicate, qualification function, timers,
   process/work/phase limits and replay entry points otherwise unchanged.
2. In `tests/NativeApplicationMixedConfirmationGuards.py`, update only the
   synthetic observation shape, its division/repetition count, total and
   descriptive positive-case name. The synthetic codec counter values
   `partial=48` and `fallbacks=48` describe one process and must NOT be
   mechanically replaced. Retain all existing negatives and add an explicit
   fixed-48 report/policy rejection under the new policy.
3. Add an adopted-protocol ledger only if this proposal is approved. Preserve
   the original ledger as historical fixed-48 evidence, with explicit current
   and historical labels. Do not overwrite the old failed report or guard
   receipts.
4. Read the existing qualification binder and final consumer to confirm the
   new exact policy and method hashes flow through without a weakened status,
   source, run or input check. No generic acceptance of an older schema or
   pending result is proposed. No C++, CMake, compiler option, fixture generator
   or workflow timeout change is proposed.

Because the current policy already serializes all these work counts and is
compared literally, no version-field or report-schema relaxation is necessary.
The immutable implementation commit and exact policy distinguish FIXED96_V2.

## 6. Budget, retention and review boundaries

The proposal doubles complete processes and per-process evidence; it does not
double statistical block count. It evaluates aggregate complete-process work,
not individual process tail latency or a CPU-only metric. More aggregation
may or may not make repeat controls stable. In particular, it does not explain
or promise to remove the current x64 candidate bias.

The old long upload logs reported 43231 retained files per architecture,
consistent with 25 status/public-log files per process plus 31 common files.
With unchanged retention the proposed count is 86431 per architecture. This is
an explicit capacity consequence, not permission to truncate logs, remove
inconvenient records or waive archive/path/hash checks. Existing old ZIPs remain
retained. Any later inspection tool must declare enough capacity to read the
actual new inventory; it must not silently skip members.

The fixed 1800-second phase and 45-minute job remain acceptance boundaries.
Reference-only projections estimate the scored invocation work, not all
verification/serialization/retention overhead. They are not proof that the
whole phase fits. This proposal deliberately offers no timeout increase if the
estimate fails.

Before implementation, root must explicitly review this as a new measurement
design rather than a routine retry of fixed-48. Before any runtime, root must
review the exact small implementation diff, immutable hashes, focused portable
positive/rejection evidence, and one declared future same-source full-candidate
schedule. The collector revision used for sizing must stay frozen; another
measurement-method change requires review before execution.

No standalone trial, product execution, new CI run, branch creation or ref
update is authorized by this document. Only one future fixed cohort per
architecture could be authorized under the reviewed new design. A further
FAIL, ineligible duration or REVIEW remains a terminal result for that declared
attempt. It does not authorize another longer cohort.
