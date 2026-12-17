# Fifth final-candidate result and bounded evidence inspections

Updated 2026-12-17 (Asia/Yekaterinburg).

Full run [49914406714](https://github.com/matedwq/JPEGSnoop/actions/runs/49914406714),
attempt 1, completed **FAILURE**. It ran from 21:54:27 to 22:53:49 UTC on
2026-12-16 (02:54:27 to 03:53:49 on 2026-12-17 in Asia/Yekaterinburg).
Its 21 jobs ended with **13 success, five failure and three skipped**.
The source is `0f83ffd4680fe9a2d3a77abad282a4c228295698`, tree
`24ecbe4562467533f2b4671c4c00a2a0949f6533`, direct parent
`6a1120d8450ddd5f404ed5cfab4a6072c38a32d2`.
There are 877 tracked files; the composition changed 18 support/documentation
paths (six additions and twelve modifications), with no product-source changes.

This ledger preserves the completed result. Subsequent read-only inspections
explain retained evidence; neither inspection reruns a product or changes FAIL
to PASS. Main remains `941dc68b7c2b74b283e867c8e57e04f6bca5258a` and Latest
Stable remains **v1.8.6.8**. There is no 1.8.6.9 Stable tag or emitted,
automatically qualified owner DPI package. The owner-check script and
instructions already exist as source files.

## Complete gate results

| Gate | Fifth-run result |
| --- | --- |
| Portable prerequisite guards | PASS: 27 caret-owner, 25 ordinary cohort adapter and 35 Shell preparation guards; 87 actual portable cases |
| Clean source | PREPARED_NOT_QUALIFIED: 222 files, exact clean-source identities retained |
| R5 portable, AMD64, ARM64 and cross-architecture | PASS: actual P51/P52/P53, runtime, signature/DICOM, bounds, collection and independent same-source cross replay |
| Ownership portable | PASS_NATIVE_APPLICATION_LANE |
| Windows behavior and CLI | PASS on both architectures |
| Both recovery routes and active Stop/replay | PASS on both architectures, including Stop at one and 128 workers |
| JPEG slowdown comparisons | All 24 existing checks pass across both architectures; two repeat controls fail |
| Mixed primary w1/w4 | All four cases pass, including repeat controls |
| Mandatory fixed-96 mixed confirmation | SKIPPED: zero actual fixed-96 measurements |
| Ownership native jobs | FAIL on both architectures, preserving their JPEG control failures |
| Ownership cross-architecture | BLOCKED/FAIL; mandatory mixed artifact is missing and semantic cross reports were not produced |
| Fresh product profiles and exact selection replay | PASS on both architectures; both select LTCG/reference |
| Ordinary functional matrices | PASS: all 49 cases on each architecture |
| Ordinary functional cross replay | PASS: exact selected EXEs, all 49 cases, current deterministic inputs and independent expected results |
| Ordinary UI | FAIL on both architectures at strict second-Open preparation RGB equality |
| Automatic UI replay | SKIPPED |
| Owner candidate package | SKIPPED |

The prior PSD source assertion, negative-PNG cross replay and retained-output
hard-link reconstruction failures are no longer the failing points. Their
focused evidence remains in [the fourth-run ledger](P7_FOURTH_FINAL_RUN.md).
The fifth run actually executes the corrected full R5 and functional paths.
The current caret interval is retained as INFINITE throughout the inspected
ordinary UI records, but that fact does not qualify the incomplete UI gate.

## Exact selected products and clean source

The fresh profile experiments pass their own collection and selection checks.
PGO meets the size criterion but misses its performance criterion on both
architectures, so both select the newly built LTCG/reference product. These
selections differ from the fourth run's ARM64 choice.

| Architecture | Selected EXE bytes | SHA256 |
| --- | ---: | --- |
| AMD64 | 2,448,896 | a26c42cae6258791c604065c7f9dcf2db0e26f609ae14a7c278edb33e487eaaf |
| ARM64 | 2,534,912 | 0693363ae098b44f40fdac02e50d3e5c99ae3b46625e93249f757fb96953c170 |

Independent selection replay jobs `153847960337` and `153847960418`
bind those products to the fifth candidate source. They are the exact products
used by the ordinary functional/UI jobs. The separate application-ownership
timing harness EXEs are not these selected ordinary products.

The clean inner ZIP has 222 files, 1,497,613 bytes and SHA256
`ab2ff4db4035c17b518d146ec080830b641fb7d393166445831aaba40bd8ea19`.
The manifest has 168,023 bytes and SHA256
`7618ea1a0916773feb94c3d4e875c853f0c70a5cc955792d1b0ba58e01ceb3d5`.
Its unchanged inner ZIP identity is consistent with this support-only
composition. It remains unqualified for release.

## JPEG repeat-control failures

The existing design uses eight primary cases and four mandatory longer
confirmations per architecture. Its 5% slowdown and 5% repeat-control
requirements remain strict. Passing slowdown alone does not rescue invalid
repeat controls.

| Failed case | Measured median reference / candidate | Candidate/reference | Reference repeat spread | Candidate repeat spread |
| --- | --- | ---: | ---: | ---: |
| AMD64 primary repair0-w4-96-input, one process per observation | 0.5359227000 / 0.5315380000 s | 0.9918184096 | 1.0178054900 | **1.0660796348** |
| ARM64 longer repair0-w4-24-input, four processes per observation | 0.5145403500 / 0.4707669500 s | 0.9149271772 | **1.0544190754** | 1.0215402712 |

AMD64 passes the other seven primary cases and all four longer confirmations.
The failing primary case is outside the old four-case confirmation set.
ARM64 passes all eight primary cases and three of its four longer
confirmations. Its primary result does not override the mandatory longer
confirmation failure. Both native producer jobs therefore end FAIL.

Mixed primary w1 and w4 pass on both architectures, but the dependent
fixed-96 confirmation job `153864593893` is skipped. The earlier 33 portable
fixed-96 guards do not constitute actual timing. Ownership cross job
`153864592621` retains the failures and produces no semantic cross reports
because the required confirmation artifact does not exist.

### Read-only reconstruction

The bounded inspector at `e048b46c0262f05274574bf9ba701514781b1d39`
runs as [49925838904](https://github.com/matedwq/JPEGSnoop/actions/runs/49925838904),
job `153876307333`, and ends **SUCCESS_INSPECTION_ONLY**.
It verifies both retained ZIP identities, CRC/SHA for all 18,443 members,
the 877-file source baseline, actual timed binary identities, and all
1,728 recorded calls. It independently replays the old eight primary and
four longer-confirmation calculations on both architectures.
Three detailed packets contain 216 calls / 108 observations; they were
independently reconstructed from their complete log chunks.

| Retained inspector output | Identity |
| --- | --- |
| Completed log | 416,026 bytes; SHA256 f49523aafc4d5eac460a4463564d4d9f625bf850793e6d8743929382d3a43d13 |
| Artifact | 17057317668; 1,056,374 bytes; SHA256 af4115302236cff76ce5d999d7223e3528af1f5ffd7a1d3400b832c7871aaf91 |
| AMD64 failing primary packet | 80,476 bytes; SHA256 f8d7bfec2b738a73c934dc02ea7727754ce2bdf068f4e593d52e7f355687510a |
| ARM64 failing longer packet | 180,298 bytes; SHA256 364a71bbb5216ed518b12634a013a45163704de74205d34382e67ece425103e8 |
| ARM64 corresponding primary packet | 71,970 bytes; SHA256 9e7b8d535f5dbfbf187c59b0aa011e87fe14141d2a167c9aed587c229d3f14f1 |

The same control failures are present inside the measured process wall
intervals: AMD64 candidate spread is 1.0671629495, and ARM64 longer-reference
spread is 1.0577132834. The same five of eight AMD64 repeated pairs and four
of eight ARM64 pairs exceed 1.05. Both ABBA and BAAB subgroups also contain
failed controls. A change of timing boundary or removal of one sample is
therefore unsupported.

Median wrapper overhead per call is approximately 4.14/4.08 ms for AMD64
reference/candidate and 8.60/8.65 ms for the ARM64 longer case. In the latter,
one slow observation contains four similarly slow calls:
0.1468762, 0.1484500, 0.1466828 and 0.1440111 seconds. The paired observation
contains 0.1297443, 0.1256156, 0.1320902 and 0.1320864 seconds. This is compatible
with a correlated slow period; increasing a fixed aggregation length does
not guarantee independent noise reduction.

The passing ARM64 primary case was collected roughly twelve minutes before
its longer confirmation. The retained evidence does not establish that
aggregation caused the difference. Work between timing observations includes
validation, input hashing, cleanup and log output; elapsed log-row gaps are
not additional measured processing time.

### CPU data: exact scope

The retained calls do include rounded product log fields such as Batch wall
time, thread CPU and worker/legacy stage timings. The inspector packets' broad
`unrecorded_fields` item `"CPU time"` must not be interpreted as absence of
all CPU data.
At this source, worker CPU sums per-file `GetThreadTimes` user/kernel deltas;
failed API samples are omitted. Stage fields use inclusive elapsed intervals,
can overlap across workers, and are printed to 0.01 seconds. They are neither
whole-process CPU measurements nor mutually exclusive CPU-stage totals.

Separate whole-process `GetProcessTimes` samples, absolute per-call start/end
timestamps, page-fault counts and a memory timeline are absent. The evidence
does not identify CPU scheduling, I/O or another system mechanism as the
cause. No such diagnosis is used to change a verdict.

### Prospective V3 proposal

A source-reviewed V3 proposal extends mandatory confirmations to five fixed
cases and uses a case-specific count of **4, 16, 4, 16, 4** calls per
observation. The two 24-input multiworker cases receive 16 calls, including
the previously passing w16 case. The design uses reference-only nominal
durations; it does not select counts from candidate performance or retry a
failed observation.

The proposed per-architecture total is 1,872 calls: 288 primary and 1,584
confirmation calls, comprising 208 warm-up and 1,664 scored calls. The
eight primary cases, primary slowdown veto, eight scored balanced blocks,
both 1.05 thresholds, all samples and exact source/input binding remain.
Nominal aggregate duration is a planning estimate, not an actual duration
floor or a guarantee that correlated drift will disappear.

The earlier uniform five-by-four draft is **DRAFT_NOT_ADOPTED_NOT_RUN**.
At this ledger checkpoint V3 is also **PREPARED_NOT_ADOPTED_NOT_RUN**.
Source review is not an actual preflight or Windows result. See
[the prospective V3 design](P7_JPEG_CONFIRMATION_V3.md) when it is composed
with the reviewed sources.

## Ordinary UI failures

| Architecture | Failing preparation state | Exact full-RGB difference |
| --- | --- | --- |
| AMD64 | edit-open / open-2-initial | 32 pixels; bounding box [202,141,248,287]; maximum channel difference 1 |
| ARM64 | batch-drop-complete / open-2-initial | 16 pixels; bounding box [207,508,498,539]; mnemonic underlines |

The full 1024-by-768 RGB images remain the compared objects. The AMD64
difference is confined to the breadcrumb folder icon and small JPG icons.
Control text, geometry and other retained properties are equal. A correction
to native icon color is not justified by this location alone: the earlier
fresh-editing evidence includes matching original/original variation and a
historical reversal of the original/native color direction.

The ARM64 difference is the underline in `File &name:` and `&Open`.
Nine pixels are original black versus native [253,253,253], and seven are
original black versus native [240,240,240]. The focused edit is a separate
control. The full 50-child control structures, dialog rectangle and 96 DPI
are equal. Each role's three captures is internally identical. This is not
the prior moving-caret pattern or the earlier 42-pixel thumbnail-layout shift.

The fifth artifacts do not record `WM_QUERYUISTATE` or
`SPI_GETKEYBOARDCUES`. A difference in input history is an investigation
hypothesis, not an established native message-handling defect. No UI-state
setter, pixel mask, tolerance or RGB substitution is accepted as a fix.

### Bounded UI artifact inspection

Inspector `0a155b9418006a375152ce1baa561486ff89619e` runs as
[49928180087](https://github.com/matedwq/JPEGSnoop/actions/runs/49928180087),
job `153884411563`, and ends **SUCCESS_INSPECTION_ONLY**.
It verifies whole artifact size/SHA and the safe unique central ZIP
inventory, then streams CRC/SHA for selected members. It does **not** claim
CRC verification of every member in these large UI artifacts.

| Architecture | ZIP entries | Selected members streamed | Selected expanded bytes |
| --- | ---: | ---: | ---: |
| AMD64 | 4,391 | 204 | 191,940,746 |
| ARM64 | 4,117 | 204 | 192,763,779 |

The selected set includes all 36 ordinary reports and twelve preparation
reports per architecture, all eight phase environment/log/desktop records,
owner evidence, four actual PE streams per architecture, six complete RGB
records and two original PNGs. Products are identity-checked, not executed.
The four PNGs were reconstructed with exact length/SHA checks and visually
inspected without editing.

The completed inspector log is 464,109 bytes with SHA256
`c35d256329a1ccd0f51a54a08a3eefd14551b4ff31f8dbc8dd7fee5d95c4104d`.
Its retained artifact is `17059468027`, 24,461,247 bytes, SHA256
`248c99a2b9c3a2a130499c3678e18fb7d530f666a1f93e8c895d64075ad8df97`.
An immutable copy of the complete log is blob
`c8dc8116f1b3c19dc96db118d4947ca3b2098518`.

### Caret ownership: observations and limits

All 36 ordinary reports and twelve preparation reports retain their expected
624 states per architecture. Forty initial getter records and all 2,514
AMD64 / 2,515 ARM64 capture-preparation and scene records show INFINITE
before and after, successful setters and preserved focus.
All eight phase boundaries also remain INFINITE.

The current owner starts from actual `CursorBlinkRate` REG_SZ `"530"`
and runtime 530, sets REG_SZ `"-1"` and runtime INFINITE, and restores the
exact original value/type and runtime 530 with no reported restoration error.
The Shell owner reports restoration and all eight drained phases.

These are descriptive retained observations. In the actual ordinary verifier,
the per-role scene/surface loop precedes the strict Shell preparation
comparison; the stack trace reaches that comparison and fails there.
The subsequent full caret-cohort verifier and main original/native UI
comparisons are **not reached**. This ledger does not retrospectively label
them PASS.

### Completed bounded diagnostic

The existing source-boundary observer at
`32021cc01021dd36e43094c40dea609dffa3d86c` has already corrected toolbar
coordinates and metadata readiness, with 63 portable guards. Its
[run 49860392646](https://github.com/matedwq/JPEGSnoop/actions/runs/49860392646)
failed all four roles at the second-Open stable-triple check, before source
RPC, due to fifteen changing caret-like pixels. It did not apply the current
persistent caret owner before launch.

The continuation at `b9cd2d337f6834ee56255e5386bdd645b9597b70`
completed [run 49935928065](https://github.com/matedwq/JPEGSnoop/actions/runs/49935928065),
attempt 1, with both its Windows producer and independent Linux replay
successful. It retains the same fixed x64 A1/B1/B2/A2 cohort, two Opens per
process, fixed deadlines, five states with three full RGB and BGRX samples,
one source RPC and the same toolbar-relative readbacks. The current caret
owner and retained-runner drain allowed all four source observations to
complete. All 96 actual portable guards passed. This is a completed
diagnostic, not an ordinary-product UI qualification.

The retained result is `OBSERVED_VARIATION_CAUSE_UNRESOLVED`,
`release_ready=false`: four launches, eight Open/Cancel cycles, 20 states,
60 RGB and 60 BGRX samples, four source RPCs and 1,040 GetPixel points.
The [read-only inspector 49939287388](https://github.com/matedwq/JPEGSnoop/actions/runs/49939287388)
at `c0776ad5beca231e618c639aa0e4370a5ad9ea32` verifies both complete
ZIP identities, their central inventories and the CRC/SHA of the 72 selected
native metadata/log files and one Linux replay JSON. It does not decompress
unselected images or products. Complete selected originals remain retained.
Native and Linux replay JSON values are equal; their file byte identities
differ. The stdout projection explicitly omits nine lists longer than 256
changed pixels, while retaining their counts, section hashes and original
member identities. Small changed-pixel lists remain complete.

All five full-RGB states and control contracts are identical between
B1/B2, B1/A2 and B2/A2. All API-derived owned color/mask and black/white
render bytes also match in these three pairs. A1 differs from each later
role, including A2 made from the same original executable. Its three Open
states differ by 179,171 pixels and have different geometry/control
contracts; its folder icon differs by 18 RGB pixels, maximum channel
difference one, in each of the owned-color, black-render and white-render
representations. Thus this cohort reproduces a variation between two
launches of the original program. It does **not** reproduce the fifth run's
same-layout 32-pixel case, and no exact identity with that earlier tuple set
is asserted.

A subsequent bounded pure-JavaScript decode reads the two existing full
AMD64 PNGs from the fifth-run reader log. All PNG chunk CRCs and zlib Adler
checks pass, and the decoded complete RGB records reproduce their prior
SHA256 identities exactly: original
`80d6e95cca206f38742343747d5ccb1e42ace5e5a00d0a819a871f7ec9038a91`
and native
`0453f196d81eebb65d5b7f17ce68aa8322f627606a9db71af0caf8886ab3b255`.
This recovers all 32 actual coordinate/color tuples without a new product
run or image transformation. The folder subset contains 18 pixels.
Its local coordinates, using the already declared toolbar-relative
origin [202, 140], and all 18 RGB difference vectors match the current
A1/A2 owned-color and both rendered representations. Absolute RGB pairs
are **not** equal: versus the white render, both sides of 17 tuples have
an offset [1, 1, 1], and one has [0, 1, 1]. No color adjustment is applied
to any comparison. The remaining 14 pixels concern two JPEG file icons
outside this source observer's association.

The immutable calculation receipts are `dfb8e2ed9136f12650fad163da77fc66bb5f9909`
(full PNG decode and all 32 tuples) and
`07163714969e06182d562e564e50a16fb5a84319` (coordinate/delta bridge).
The decoder is `9064c057172ae0bac633a866e9a82134e26ba639`.
This establishes a partial observed pattern correspondence; it does not
identify the borrowed cache bytes, provide a controlled correction, or
qualify the earlier full UI comparison.

Every role has zero GetPixel/BitBlt mismatches at its 260 sampled toolbar
points, and source observation changes zero full-frame RGB pixels or
control contracts. All four FPU endpoint pairs are equal: control word
524319, MXCSR 8096. All 144 successful WM_QUERYUISTATE reads give frame 0
and dialog/filename-label/Open-button 3; all 48 successful
SPI_GETKEYBOARDCUES calls return preference false. These metadata endpoints
do not establish a cause. The caret owner restores its original raw
CursorBlinkRate and runtime interval with verified process/desktop cleanup.

The image-list association concerns only the breadcrumb folder icon.
ImageList_GetIcon/GetIconInfo provide an API-derived owned copy; the
borrowed cache bitmap's pixel data is not read. The observations do not
establish the source of the two JPG icons or the underlying cache
transformation. This x64 input history does not reproduce the separate
ARM64 underline route. Its own complete eight-phase route with passive
state observations remains the scoped next diagnostic if that cause is
still unresolved. The fifth-run ordinary failures remain FAIL.

## Retained principal producer artifacts

| Artifact | ID | ZIP bytes | SHA256 |
| --- | ---: | ---: | --- |
| Ownership AMD64 | 17053638649 | 70,909,520 | 8099243f831c1588376c376d5a1ad3069b7d4b468369dccdb51b9172079935fc |
| Ownership ARM64 | 17054244425 | 70,869,534 | ea49d6d1e8b4d84fa27ebb217526ae672e51f6e538591d2a0889b5e4891d08f7 |
| Ordinary UI AMD64 | 17055508554 | 949,036,844 | 75bc2e045c120f2568fa65c5bb2acd3d263044cea33693254783aa82868672c3 |
| Ordinary UI ARM64 | 17058283315 | 665,599,684 | 28342aa736428cfeccc7cfd18b7a84808a63b0de0f0f05937ac5ec5e5c8f2b3e |

## Release boundary

A new final run must qualify its own exact source, fresh selected ordinary
EXEs, both architectures, R5, ownership/timing, complete functional corpus,
strict ordinary UI and independent replay. Old runs cannot fill a missing
current gate. No mask, relaxed threshold, discarded observation or unchanged
rerun-until-green is permitted.

Only a completed automatic qualification may emit
`AUTOMATED_GATES_PASSED_PENDING_OWNER_DPI` with `release_ready=false`.
The owner has already volunteered to test actual Windows 125%, 150% and
200% scaling. Three actual DPI readbacks and the corresponding visual
verdicts are still required before Stable. The unavailable owner corpora of
1,137 and 14,587 images have no new claimed result.

## Further bounded diagnostics

The full fifth candidate remains FAIL. The following observations were
completed later and do not replace its missing gates.

The ARM64 eight-phase passive-cue route
[49945692155](https://github.com/matedwq/JPEGSnoop/actions/runs/49945692155)
completed 38 portable controls and native/Linux diagnostic replay. All ten
evidence packets were byte-identical between the two systems. The unchanged
ordinary comparator reproduced the same 16-pixel underline failure, with
equal controls. Direct queries recorded frame state 0 in both products,
original dialog/label/Open-button state 0 and native state 3 before/after
both Opens; all 16 system cue preference reads returned false. The preceding
physical keyboard/mouse histories differ. No activation caption fallback
occurred among all 86 retained activation calls. The exact initializer
cause remains unproved; a shared real-mouse preparation is prospective.

The borrowed-DIB observation
[49945961907](https://github.com/matedwq/JPEGSnoop/actions/runs/49945961907)
retains its Windows/Linux FAIL after 131 controls and four completed roles.
The completed read-only analysis
[49949491815](https://github.com/matedwq/JPEGSnoop/actions/runs/49949491815)
at `9673a93e8a3cbc70b85955583be7b0133a80aad7` verifies all four unchanged
pure role validators, all six pairs and complete artifact/source bindings.
It confirms the exact producer deadline addition was correct:
851.0317475 + 180 = 1031.0317475000002, while the original inverse
subtraction produced 180.0000000000001. Actual finish 915.6039886
was within the original bound. Both old failed verdicts are preserved.

The eight borrowed 1,024-byte DIB snapshots are available. A1 and the later
original A2 differ at 18 pixels by at most one; B1=B2=A2 in every source
representation and all five full desktop/control states. Before/after
source snapshots are byte-identical within each role. The source variant
therefore exists before owned-icon extraction. An exact round-trip alpha
arithmetic correspondence fits all 256 pixels; it does not identify the
writer or establish that a particular API mutates a shared global cache.

The complete fifth-run folder image is now associated, extending the older
18-delta bridge above: at the already fixed origin [202,140], all 256 pixels
at both endpoints equal `C + 255 - Q` from the corresponding borrowed
image. Both whole 768-byte RGB regions and every channel match. Root proof
`81bd6080c76b0573ca2fdf8ff472c6927df300e6` retains the exact calculation.
No pixel or color offset was adjusted. The other 14 JPEG-icon pixels remain
unassociated; the full 32-pixel failure is not waived.

The completed original-only A0 prefix
[49954421184](https://github.com/matedwq/JPEGSnoop/actions/runs/49954421184)
at `f3b1dc25ba66c20c6031bff7efbb97284c879de4` passes 168 actual portable
controls and both diagnostic jobs. A0/A1 already differ before B or any
source RPC: two Open states have 178,977 differing pixels and different
controls, while surrounding frames match. All four main roles match exactly
in all five full RGB/control states and every source/owned/render representation.
All 72 RGB and 72 BGRX samples and all ten common-state pairs are retained.

The complete A0 PNG independently reproduces its P7 raw SHA256 and all 256
folder pixels of the fifth original image, at the predeclared origin. The
proof is `18ac1b6de3b781b15ab9170b24771097fef7a4ca`. Thus original-only
process history is sufficient for the observed transition; the cache writer
and remaining JPEG-icon source attribution are not established. The inherited
main-cohort status remains INCONCLUSIVE_NO_VARIATION_NO_RETRY because all four
main roles are equal. The separate A0 matrix is not discarded.

Four per-desktop original preparations and a shared real-mouse input fixture
are now being integrated prospectively; existing primary observations and
strict equality checks remain. No sixth full candidate or qualified owner
package has been emitted at this checkpoint. See [the current status](STATUS_1.8.6.9.md) for the exact
prospective scope and the still-pending owner DPI gate.


The first shared-mouse attempt, [49957072000](https://github.com/matedwq/JPEGSnoop/actions/runs/49957072000),
failed before any product launched because the portable rejection test
treated an empty `str(AssertionError)` as absence of an exception.
That FAIL is retained. The correction is the single predicate
`error is not None`, with all status, traceback and cleanup checks intact.
The corrected child `80a3052a3fe78f26feffbcf6e61107f1fdbcccaf`,
[49958015791](https://github.com/matedwq/JPEGSnoop/actions/runs/49958015791),
passes all 103 actual portable controls, then fails after the first
startup-shell desktop at the unchanged original A/A full-RGB comparison:
shell-control-a versus shell-control-b/control-load-initial. All twelve startup
observations completed and the runner exited normally; seven later phases
never started. The twelve new mouse preparations and both target cue files
are absent, so this run cannot establish mouse efficacy. Native and Linux
remain FAILURE. The nine failure packets are byte-identical, but the Linux
early-failure branch does not complete the target/PE/ordinary validations.
The native owner records verified restoration; its complete artifact
17072958852 (30,016,219 bytes, SHA256
00a4ab24006531cf4a6ffb1c1b5adf23469e936b69679561658f93e1143b0916)
is the input for bounded read-only A/A inspection. No unchanged rerun is admitted.


The read-only startup inspector [49961414236](https://github.com/matedwq/JPEGSnoop/actions/runs/49961414236)
at c7daf70d10e37913b3d759fb4030cd475f5e465c has now completed. It validates
all 615 original archive members, the full producer seal, 80 state triples
and 192 readiness samples (432 complete raw records). The first original
A/A differs at 14,009 pixels: two file items move vertically within an
unchanged Shell view; all 50 controls are literally equal. Root independently
reconstructs both whole raw hashes and the exact complete changed-pixel JSONL.
All 36 mandatory inherited control contracts match; 19 full-RGB comparisons
differ, including a separate navigation-pane difference and native B/B
18-pixel folder-icon differences. Control-b A/B matches all ten states.
The original failures remain. Source review identifies a startup initial-state
gap: no per-role COMMON restoration precedes these four hot roles, because
the canonical baseline is accepted only after verify_startup. A prospective
startup fixture has completed source review; its fresh full-run evidence is
pending at this source-freeze checkpoint.
Completed audit: 776787d4505a8463603e9cff1a38b6fe44e675a0.
Root whole-PNG proof: fa34601c378052a7a36bedd21060ef0d972a333b.

The prospective complete fixture now also includes an immutable startup seed
and four hot preparations, with all original startup comparisons preserved.
The startup correction adds no application start; the complete plan remains
42 starts, 20 dedicated caption clicks and 16 within-process Open comparisons.
The Shell preflight has 125 planned controls, including 39 new startup cases.
These source changes do not alter any historical failed result.
