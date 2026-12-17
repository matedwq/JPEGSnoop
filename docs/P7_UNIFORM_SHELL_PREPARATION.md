# Prospective uniform Shell preparation for all later UI modes

## Status and source boundary

This is a prospective fixture-scope revision, prepared and portable-checked
before a new full run. It has not run Windows, launched either product, or
qualified the proposed 45-start cohort. The sixth full run and every retained
failure keep their original result.

The parent source is commit
0ea8d4f1aacf4ede9d0d76a0b44e71b88156ffda, tree
6fea73e6283cb9074a65166f165d3b9d4ae674a7. This separate layer sits on the frozen
MRU-output proposal described in P7_STARTUP_MRU_OUTPUT_PROTOCOL.md. Its input
Shell helper was 140,547 bytes with SHA-256
f5f9173b692460ac8a16016acb7cd5b006ef19db1ca5ed41583803826798eecb; its input
preflight was 89,556 bytes with SHA-256
64958169e91f5c4a3d3b92e95c7a4b3948b855f274f62ab7e2fd69e211cac6f4.
That earlier protocol and its 163-case result describe the separate MRU layer.
Its statement about the six later modes is superseded by the scope below.

The current layer changes only tests/P7ShellEnvironment.py,
tests/P7ShellEnvironmentPreflight.py, and this document. Product source,
ordinary observation actions, capture implementations, phase sequencing,
timeouts, and comparison bodies are unchanged. The helper changes its fixed
mode and prefix maps, matching replay counts, and one admission predicate
whose concrete defect was exposed by the expanded existing guard loop.

## Why the preparation scope changes

All twelve nonstartup modes use the real Common Open dialog through
P44NativeProductGui.Probe.choose or the Editing Open route. The former six-mode
preparation scope therefore omitted document, both ordinary Batch modes,
direct drop, failed open, and the modeless-owner scenario even though those
routes also observe Shell UI. The fixed preparatory input is now applied to
both roles for every later mode. This is a source-based consistency correction;
it does not identify Shell cache, keyboard history, MRU order, or application
code as the cause of any old pixel difference.

The seven later phases remain in the existing FINAL_PHASES order:

| Existing phase | Prepared modes in that phase | Ordinary prefix starts | Prepared original/native roles |
| --- | --- | ---: | ---: |
| document-batch | document, batch-complete, batch-stop | 1 | 6 |
| dirty-new-open | edit-new, edit-open | 1 | 4 |
| dirty-close-save | edit-close, edit-save-as | 1 | 4 |
| direct-drop-admission | file-drop, failed-open | 1 | 4 |
| dirty-modeless-owner | edit-modeless-owner | 1 | 2 |
| active-drop-complete | batch-drop-complete | 1 | 2 |
| active-drop-stop | batch-drop-stop | 1 | 2 |
| Total | 12 modes | 7 | 24 |

Each prefix remains a separate ordinary-original process on the same phase
desktop. It must finish its fixed two Open/Cancel actions, exit normally, and
produce the existing held-process and report-identity proof before any linked
role is admitted. Its four states and all three complete RGB samples per state
are retained. Prefix-to-preparation comparisons remain explicitly descriptive;
the prefix is not substituted for an A/A control or selected after looking at
pixels.

Each actual original or native role reuses the existing Role context and
prepare_process body. The preparation still consists of one checked caption
precondition, the two fixed Open/Cancel actions, complete frames, raw control
trees, readiness observations, and the strict intra-process Open comparison.
Each mode retains its strict cross-role second-Open control and full-RGB
comparison. No mode receives an extra retry or an adaptive number of Opens.

## Exact proposed counts and bounds

| Quantity | Former six-mode/four-prefix scope | Proposed twelve-mode/seven-prefix scope |
| --- | ---: | ---: |
| Existing mode-role observations | 36 | 36 |
| Existing accepted-profile relaunches | 2 | 2 |
| Separate ordinary prefix processes | 4 | 7 |
| Total real application starts | 42 | 45 |
| Later role preparations | 12 | 24 |
| Startup hot-role preparations | 4 | 4 |
| Prefix Open/Cancel cycles | 8 | 14 |
| Later-role Open/Cancel cycles | 24 | 48 |
| Startup hot-role Open/Cancel cycles | 8 | 8 |
| Total fixed preparation Open/Cancel cycles | 40 | 70 |
| Mandatory prefix states | 16 | 28 |
| Mandatory prefix complete RGB samples, excluding readiness | 48 | 84 |
| Prefix-to-role admission links | 12 | 24 |
| Later-role strict intra-process Open pairs | 12 | 24 |
| Later-mode strict original/native second-Open pairs | 6 | 12 |

The 70 cycles above are preparatory actions, separate from the original
scenario actions. The seven prefixes plus four startup hot roles plus 24 later
roles have 35 dedicated caption preconditions and 70 corresponding mouse
button events. Existing activation fallback clicks are a separate recorded
mechanism and are not included in that fixed count.

The eight existing desktop phases, 18 modes, per-preparation 60-second bound,
per-phase 600-second bound, and outer runner 630-second bound remain exact.
More fixed work must fit those same bounds; the proposal makes no runtime-cost
or success guarantee and does not extend a deadline to accommodate it.

## Registry and evidence boundaries

The new MRU-output proposal remains confined to startup. Its four hot-role
inputs, one owned BagMRU root value, two full output matrices, normal join
proofs, restoration journal, and parent fallback are unchanged by this layer.
Later Role contexts still restore only the existing COMMON snapshot and
retain their VIEWS packets without adding writes to those trees. Extending the
mode list does not establish equality of every unobserved Shell cache or of
all registry inputs across later processes.

All 24 role preparations and seven prefix records are required in replay.
The exact map, order, role links, per-process identities, report hashes, and
new counts are checked. Missing roles or preparation records remain failures.
The inherited full-frame and control comparisons retain their original
failure behavior. This layer does not change how dynamic Batch backdrop
evidence is classified; any separate composite-capture proposal requires its
own source review and explicit contract.

## Concrete admission defect and portable evidence

The initial scope-expanded preflight failed on the synthetic
document-duplicate case. The old owner predicate counted the number of phases
containing a mode. It did not count a duplicate occurrence within one phase's
tuple. Thus a second document entry in document-batch passed that predicate
and reached directory creation. The failed run exited with FileNotFoundError
before the deliberately prohibited Registry constructor; it did not produce a
PASS report. The 925-byte original log is retained as _uniform_preflight.log,
SHA-256 0b4f7159bef3817d1afd86a9f6828d4d627d490a0b2f1ee949df5cd5520b45dc.

The authorized correction counts every tuple occurrence, requiring exactly
one occurrence of each fixed mode before directory creation or registry
access. The same counting rule is used in the positive configuration guard.
The duplicate fixture was preserved. No invalid mode was moved to a different
phase just to make the old predicate reject it.

One changed-source portable run then completed with
PASS_PORTABLE_PROTOCOL_ONLY: **183 cases**. The previous 163-case coverage is
retained with truthful scope/count metadata; the existing missing/duplicate
loop now supplies 24 pre-registry rejections across all twelve modes, adding
20 cases to its former four. The actual wrapper is exercised over all 18
modes. The existing positive mouse test makes one synthetic call for each of
24 later role preparations; the existing prefix test admits seven receipts
and 24 role links. No new test framework was introduced.

The passing report is _uniform_preflight_v2/preflight.json, 17,576 bytes,
SHA-256 74b1082cc97f28379c3e135216d8f547d9cc2c6e892dd29b22b8ba7e849343fe.
The frozen uniform-only helper is 140,853 bytes, SHA-256
1e2c430fbd534195e8a1fcfc65c8b6c40287529dfbc21671f3fdf8662af355b7.
Its preflight is 89,932 bytes, SHA-256
b469703419ec138386908901bc9d3d37e59aa4978d541a3c070c4055020b903f.
These checks exercised real portable fixture methods with declared synthetic
backends and receipts. Products, compilers, Windows GUI, and the real registry
were not executed. Windows effectiveness, complete qualification, and any
future candidate result remain unmeasured.

## Source-declared failed-open profile admission

Review of the newly included modes found one separate admission mismatch.
The unchanged `P44NativeProductGui.observe` deliberately seeds a retained
Shell shortcut as the sole `Recent File List/File1` REG_SZ value before
starting `failed-open`. Its separate phase prefix starts the plain profile
used by the first `file-drop` mode. Requiring those two complete input
profiles to be identical would reject the intended source-declared fixture.

The follow-up admission preserves the complete plain prefix and constructs
exactly that one additional subtree for `failed-open`. It binds the literal
shared workspace path to the retained `creation.json`, shortcut bytes,
target JPEG identity, declared Shell-link method and successful HRESULTs.
Every original profile field remains compared, and both product roles must
have identical complete before profiles. For the other eleven modes, the
entire plain prefix profile still must match. No profile key is ignored or
removed, and no scenario or fixture producer changes.

The source-reviewed follow-up helper is 144,074 bytes, SHA256
`958a72d48e8f616246c0322d780623b77bdf7a0b70cbe0b461187095a957765d`.
Its preflight is 98,333 bytes, SHA256
`82772ae9945ef045850280d4fd1e8e918e2d2a8c683b2e5c76d913783edfbe6f`.
One actual combined portable run passed **201 cases**: the preceding 183
case rows remain literal, plus two positive and sixteen rejection cases
for the new exact profile admission. The 19,739-byte report has SHA256
`fe7931fefa0168f54cc9f94fb38043daa780ca24de4e4df258b0438a8eefe148`.
The focused cases use synthetic retained files and call the actual helper.
They do not run the product, JPEG decoder, shortcut, Windows or registry.

## Composition with the fixed F5 preparation

The separate [fixed F5 protocol](P7_FIXED_SHELL_REFRESH.md) extends the two
existing preparation implementations after its retained ARM64 diagnostic
established full Open repeatability. It adds one fixed input to each of the
70 preparation Opens described above, with complete PRE/POST evidence and
mandatory independent replay. All 35 contexts receive the same preparation;
the eighteen ordinary scenario bodies and 272 primary comparisons retain
their separate scope. The 45 process starts and 60/600/630-second bounds do
not change. The combined source still requires a new full qualification on
both architectures; the earlier 183- and 201-case results above remain
accurate records of their particular source layers.
