# Fourth final-candidate result and subsequent correction evidence

Updated 2026-12-17 (Asia/Yekaterinburg).
Full run [49881042943](https://github.com/matedwq/JPEGSnoop/actions/runs/49881042943),
attempt 1, completed **FAILURE** at 20:04:23 UTC on 2026-12-16
(01:04:23 on 2026-12-17 in Asia/Yekaterinburg).
Source `6a1120d8450ddd5f404ed5cfab4a6072c38a32d2`, tree
`b58c5b20957e89604f33ff17404831a78bc77ccf`, parent
`b262158942cc151bc7e8a87a53e591ad3aed1811`; 871 tracked files.

This ledger preserves the original result. Later focused tests qualify only
their stated corrections. No unchanged rerun, masked comparison, dropped sample,
threshold waiver or selected old product substitutes for final qualification.
Main and Latest Stable remain 1.8.6.8 at
`941dc68b7c2b74b283e867c8e57e04f6bca5258a`.
The owner package and automatic UI replay were skipped.

## Completed gate results

| Gate | Fourth-run result |
| --- | --- |
| Clean source | PREPARED_NOT_QUALIFIED, 222 files |
| R5 portable, AMD64 and ARM64 | FAIL at PSD derivation-source assertion; P51 and P52 pass |
| R5 cross | BLOCKED/FAIL, preserving the component failure |
| Ownership portable | PASS |
| Ownership native producers | Successful unqualified collection on both architectures |
| Behavior, CLI, both recovery routes, active Stop | PASS on both architectures |
| JPEG timing | All eight primary and four prescribed confirmations PASS on each architecture |
| Mixed primary w1 | PASS on both architectures |
| Mixed primary w4 | REVIEW_CONTROL_BIAS on both architectures |
| Mandatory fixed-48 mixed confirmation | FAIL on both architectures |
| Ownership cross/qualification | BLOCKED |
| Fresh P6 and independent profile replay | PASS on both architectures |
| Actual ordinary three-way functional matrix | All 49 cases PASS on each Windows architecture |
| Linux functional replay | FAIL at regenerated input manifest equality |
| Ordinary selected-product UI | FAIL on both architectures; exact final UI verdict not completed |
| Owner package | SKIPPED; no DPI-ready candidate produced |

## Clean source and exact selected products

The clean archive contains 220 tracked payload files and two generated
packaging records. The DEFLATE original snapshot and local patch are included.

- Inner source ZIP: 1,497,613 bytes, SHA256
  `ab2ff4db4035c17b518d146ec080830b641fb7d393166445831aaba40bd8ea19`.
- Source manifest: 167,785 bytes, SHA256
  `516e7488dae37531ef62194265802c94a3ce4bc53437da9aa70adefa09fabf30`.
- Artifact 17039026402: 3,019,059 bytes, SHA256
  `a114fce59616c6272209141e5046a6743ff544123d8f8a0567f27ed05b2b239d`.

CI producer and completed log evidence were reviewed. The local executor was
offline, so no local download/CRC audit of this fourth clean ZIP is claimed.

| Architecture | Selected ordinary EXE | Bytes | SHA256 |
| --- | --- | ---: | --- |
| AMD64 | LTCG reference; PGO performance adoption criterion not met | 2448896 | 1a4f514618cdb0a250e09e08cd40ad285163999f38bac72d9c764d35c4cd6137 |
| ARM64 | FRESH_PGO; performance and size adoption criteria met | 2358784 | 13bfda3f6f5707a3a10f5e5980c9162a4fc3766f5898ff400b2cb11cc783134f |

Both fresh profile jobs and their independent Linux replays passed. ARM64's
earlier startup-observer failure did not recur in this fresh complete profile.
That observation does not reclassify the third run. PGO selection remains a
candidate decision, not a Stable release qualification.

## PSD source-binding correction

All three R5 lanes passed P51 and P52, then the PSD driver compared its
unchanged decoder-only adaptation with the newly modified general DEFLATE
source. The original portable failure is exactly:

```text
P53NativePsd.py, sources(), line 82:
assert adapted.decode('utf-8') == adapted_inflater(raw.decode('utf-8'))
AssertionError
```

The PSD production decoder, provenance manifest and adaptation patch had not
changed. Its correct derivation source is the admitted original DEFLATE
snapshot, whose exact hash, Git blob and patch relation are already verified
by current-codec admission. Historical mode continues to use its historical
source path. No PSD sample, parser limit, provenance check or oracle changes.

The focused correction is
[17e6a9d2fe9ffccd613db37e9640a8c5acd35e73](https://github.com/matedwq/JPEGSnoop/commit/17e6a9d2fe9ffccd613db37e9640a8c5acd35e73).
Its Linux UBSan run
[49885316023](https://github.com/matedwq/JPEGSnoop/actions/runs/49885316023)
passed the existing PSD suite and its replay. Only
`tests/P53NativePsd.py`, blob
`3fa6e311c0838fb4b82208624f01730958fa4790`, is needed in the next complete
candidate; the separate focused workflow is diagnostic support.

The read-only original-evidence inspector
[49887642675](https://github.com/matedwq/JPEGSnoop/actions/runs/49887642675)
verified the original portable ZIP, all 424 members' CRC/SHA, 871 source blobs
and the report's 678 tested-source identities. Its bound qualification remains
BLOCKED, with only codecs/current-codec checks false. This supplies original
failure evidence; it executes no product, compiler or component replay.

## Functional input reproducibility correction

Both Windows jobs completed all 49 cases using actual published 1.8.6.6,
actual published 1.8.6.8 and the exact newly selected ordinary candidate.
Linux replay then failed at:

```python
assert state['inputs'] == manifest(expected['source'])
```

Read-only fixture inspection
[49889478048](https://github.com/matedwq/JPEGSnoop/actions/runs/49889478048)
found exactly one differing filename, repeated in the three video cases:
`image.png`. All first 46 input manifests and all 49 fixture/truth field
sets matched. Windows encoded it as 269 bytes, SHA256
`20b14c01edcc64d94486e968ffaaf11efb4f20725b6ac1b70e6089de24da4877`;
Linux encoded it as 272 bytes, SHA256
`807fdad966cec5da3f207a5330addb812f010c967815f7156a537cb876b34e2b`.

The bounded PNG inspection
[49890758636](https://github.com/matedwq/JPEGSnoop/actions/runs/49890758636)
verified both complete raw payloads, every PNG chunk CRC, exact 96x96 RGB8
IHDR, and the following literal equalities:

| Decoded evidence | Bytes | Equal SHA256 on both platforms |
| --- | ---: | --- |
| Filtered scanlines | 27744 | 1c90c76e59f72af6d32ac7b2ef2d42e287c7a8d8f6a710fe121a130f9b4c489b |
| RGB pixels, every pixel ffba28 | 27648 | 0fc02b96ce86c00f0407ec67eb2f0bc5dc530ecd63c6b6561650d6c65a21dfd2 |

The representation differs only in compressed IDAT bytes and their dependent
chunk length/CRC. A particular library or host cause is not asserted.

Current P7 input construction now writes the exact retained 269-byte Windows
negative-image fixture after the unchanged historical video generator.
It keeps all 27 video inputs, all 49 scenarios, all truth/options and the
strict input/field/output comparisons. Removing that one writer and one call
literally restores the old P7 driver.

Focused run
[49892736101](https://github.com/matedwq/JPEGSnoop/actions/runs/49892736101)
at `591f41cbb2c584cd8d97d1dcbd1fe3dc5b8c3219` passed all **98 input**
and **98 field** comparisons against both complete retained Windows reports.
All 49 original x64/ARM64 input manifests also matched one another. It verified
4,649 ZIP members, 2,459 content-addressed blobs, 871 historical source files
and 873 focused-check source files. It generated fixtures once and executed
no product or qualification replay.

The resulting status is PASS_FIXTURE_REPRODUCTION_ONLY, release_ready=false.
Adopt only `tests/P7ThreeWayProduct.py`, blob
`6d4f3ac9e227f0f38302a3d03cc0228c32539494`, 37,278 bytes, SHA256
`a110f1b9091d8664aed0c2444dcf26a094a5d004c6d3b38d462f098546d46430`.
The original failed full replay is unchanged.

## Ownership timing and the fixed-48 result

All primary JPEG slowdown and repeat-control gates passed, including every
previously prescribed longer JPEG confirmation. Mixed w1 also passed:
candidate/reference medians were 0.9763715833641606 on AMD64 and
0.946199396532658 on ARM64.

The primary mixed w4 measurements retained REVIEW_CONTROL_BIAS. The mandatory
fixed-48 confirmation then produced:

| Architecture | Median B/A | Block median B/A | Reference / candidate repeat spread | Reference observation median |
| --- | ---: | ---: | --- | ---: |
| AMD64 | 0.9492800018471906 | 0.9601075092632377 | 1.0244957133882313 / 1.0658575576713685 | 7.444925350000091 s |
| ARM64 | 0.8946887097229163 | 0.9032465022761953 | 1.034606511138322 / 1.0189825663797878 | 5.97458590000025 s |

Both reference medians are below the required 8 seconds. AMD64 additionally
fails its candidate repeat-spread limit of 1.05. The original rejection is
preserved. Independent completed-log arithmetic replay covers every one of
the 36 printed observations per architecture; it does not claim an independent
local replay of all 1,728 raw process records.

Cross-architecture behavior/output checks pass, but the mixed decision and
ownership bundle are BLOCKED. The primary four-process observations, long
48-process observations and old exit codes are all retained.

The old 48 count was correctly calculated from historical reference-only
24-file/four-process timings. Those timings preceded the later replacement
of unconditional sleep with process-handle waiting inside the measured
invocation. No 24/96 input-count mistake was found, and the collector change
does not by itself explain the full duration shortfall or AMD64 bias.

A separately reviewed prospective FIXED96_V2 design uses 96 complete processes
per observation on both architectures, while retaining eight scored blocks,
both 1.05 limits, the 8-second eligibility floor and all per-process checks.
This is a new measurement design with explicit review, not a retrospective
extension of the failed fixed-48 cohort. Its implementation/guard/runtime
evidence must be recorded separately before a new full qualification.
The exact implementation `0b5b841266b19e9cb9116d4b1bc6accaf5096e61`
changes only four runner lines and updates the synthetic guard shape, preserving
all 31 previous checks and adding two distinct stale-48 negatives. The original
proposal is preserved in [P7_MIXED_LONG_V2_PROPOSAL.md](P7_MIXED_LONG_V2_PROPOSAL.md);
the explicit decision is [P7_MIXED_LONG_V2_ADOPTION.md](P7_MIXED_LONG_V2_ADOPTION.md).

The isolated controller `4c18227d61692d97030e6531fdb8aa69b60de531`
ran [49896787763](https://github.com/matedwq/JPEGSnoop/actions/runs/49896787763),
attempt 1, job 153772212001. It checked out the exact implementation, retaining
controller and tested HEAD/tree separately. All **33 unique portable guards
passed**, exit 0, empty stderr, unchanged before/after file identities.
The 1,247-byte report has SHA256
`b640682137280666ea97245657e19e2d9b6a9d82a3e1d26b6e3addbdbb089446`.
Artifact 17046181623 is 2,918 bytes, SHA256
`9b45c69db029b0d79be804b54db913507ef8e2abdacc15156a5963059a9481e4`.
No product execution or timing measurement occurred in this check.
This is PASS_SCOPED_PORTABLE_GUARDS, release_qualification=false; the next
complete candidate must supply the first actual FIXED96_V2 measurements.

## Ordinary selected-product UI

The AMD64 job completed observation phases, then its verifier failed while
materializing the complete retained output-name inventory. The exact
`os.link(original, target)` operation raised WinError 1142 for
`00000255_stop0511.bin.legacy.export.000002.jpg`. A single 1,471,187-byte
STOP_JPEG blob supplies 2,048 expected JPEG names in the completed 512-input
case. Windows' documented per-file hard-link limit is therefore a real
constraint on this replay representation.

This failure occurred in test evidence reconstruction, not in a product
export call. Every expected filename and hash must remain checked. Full
copying would materialize about 3 GB; a bounded new-anchor fallback can keep
deduplication while respecting the filesystem limit.
The minimal correction in `tests/P44ProductBatchDrop.py` retains an anchor
per payload hash. Only `errno.EMLINK` or Win32 error 1142 creates one fresh copy
of the verified canonical blob; later aliases link to that new anchor.
Other filesystem errors still propagate. All original filename, size, hash
and complete output validation remains in place.

The Windows-only focused run
[49897561285](https://github.com/matedwq/JPEGSnoop/actions/runs/49897561285)
at `8f96883b5bf5856dd520e3e76e363b1b0fd97b8a` passed with actual NTFS operations.
Its historical function reproduced error 1142. The corrected function verified
all 512 logs and 2,048 JPEG exports; passive observations found exactly two
fresh copies (2,942,374 additional bytes), with physical groups
`[1, 1023, 1024]`. An unrelated real filename collision propagated
WinError 183 / errno 17 without a copy. Temporary trees were removed and
canonical blobs returned to one link. No filesystem API or validator was
replaced.

This is a constructed replay fixture, not new product-generated output.
The status is PASS_WINDOWS_REPLAY_MATERIALIZATION_ONLY, release_ready=false;
product, GUI and native compiler executions were zero.
Artifact 17047095000 contains eight metadata files, 75,576 bytes, SHA256
`11706a6267fd2825aaac9514a35e7d5b7904d6b625d0c50fc1d10abc754ed0dd`.
Adopt only driver blob `e5b97e3ce2ce2d7cb2b65a1c149e5cf27fa35ca1`,
23,487 bytes, SHA256
`65e1cd1a47be913361381ae4e4b7bed2148ee38a0908def0dcfca0e67814e85a`.

The ARM64 job failed in the active-drop-stop observation phase with return
code 1. The outer log does not identify its inner predicate.
The read-only inspector
[49897133393](https://github.com/matedwq/JPEGSnoop/actions/runs/49897133393)
bound the exact 946,570,987-byte original ZIP by SHA256, its complete 4,202-entry
central directory, and 34 selected metadata files totalling 8,109,205 bytes by
CRC/SHA. Its 6,784,411,101-byte total expanded size is metadata only;
unselected member CRCs and image payloads were not checked. All 871 source
files were verified before and after. The 680,940-byte metadata-only artifact
17045916360 has SHA256
`5b6c30a4a2d3fe3cd45b148be77f385f934ceeef8ab8b3d82248c26ab7289dd8`.

The original 5,149-byte phase log, SHA256
`32e34e0540e1527abb4b6d12ff28200d63827c38ebcdfd2117bf6f42aed30dbd`,
shows an exact failure in the **original MFC** role: capture sequence 22,
after the direct file drop, observed caret interval `0xffffffff` before
capture and `530` afterwards. PID, HWND, thread, rectangle and foreground
ownership remained the same; Batch progress advanced from 146 to 149 of 512.
The writer which changed that system setting is not identified by this
evidence. The raw capture and before/after scenes were saved before rejection.

The native role completed its own observation with OBSERVED, exit 0,
203 inputs completed, joined=true, and Stop elapsed 103.058 ms after requesting
Stop at 184 inputs. This is not an A/B visual or semantic equivalence PASS.
The separately fixed R/P experiment at source 370942366f332fa22b550fac84cb7da5bf0dd734,
[run 49906407170](https://github.com/matedwq/JPEGSnoop/actions/runs/49906407170),
passed its 27 synthetic owner guards but failed both Windows jobs and both
Linux replays. Its P fixture mistakenly controlled CaretBlinkTime rather
than the CursorBlinkRate name documented by Microsoft. On x64, the original R
and native P roles each retained an actual after-drop capture 22 change from
INFINITE to 530. ARM64 stopped in R: both roles completed, but the initial
Open dialog differed by 14,027 full RGB pixels. P was not launched on ARM64.

The immutable read-only [inspection 49910090693](https://github.com/matedwq/JPEGSnoop/actions/runs/49910090693)
verified both whole ZIPs, all 428 member CRC/SHA values and exact seals.
It confirmed restoration of the old absent CaretBlinkTime value, runtime 530
and Default desktop after all three executed phases. Its complete PNGs show
a thumbnail/filename-row layout difference on ARM64; the causal component is
not established. These diagnostics remain failed and do not supply final UI
qualification.

The [caret and Shell ledger](P7_CARET_ENVIRONMENT_EVIDENCE.md) fixes the
prospective correction: own the documented CursorBlinkRate name, extend the
existing fixed Shell preparation to both Batch-drop modes, and bind one
explicit caret owner across the complete eight-phase ordinary cohort.
The fresh fifth candidate must execute this protocol and all existing strict
gates on its own selected EXEs.

Both exact UI jobs remain FAIL. The full-RGB comparison and automatic UI
replay were not completed, so no new complete visual PASS is claimed.
Earlier Shell rendering failures and their retained evidence remain historical
failures; no pixel tolerance, mask or favorable sample replaces them.

## Bound artifacts and release boundary

Original same-run artifacts remain attached to run 49881042943. Subsequent
focused artifacts are separately named and cannot supply missing same-run
full-candidate gates. The local executor remains unavailable; hosted readers
explicitly report whether they verified complete members or only selected
metadata. No unavailable local execution is claimed.

A fifth candidate must compose the accepted corrections, prepare a fresh clean
source package, build/profile both ordinary EXEs, execute all mandatory gates
and independently replay their exact evidence. Only after that may the
existing aggregate produce AUTOMATED_GATES_PASSED_PENDING_OWNER_DPI,
release_ready=false.

The owner has already agreed to test actual Windows 125%, 150% and 200%.
No additional machine-availability confirmation is needed. Three actual DPI
readbacks and explicit visual verdicts remain required before Stable.
The unavailable 1,137- and 14,587-image private corpora are not reported as
tested. Main, tag and Latest Stable remain at 1.8.6.8 until all required gates
and publication conditions are met.
