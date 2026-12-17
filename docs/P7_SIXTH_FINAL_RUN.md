# Sixth complete 1.8.6.9 candidate run

## Result and source

[Run 49965373458](https://github.com/matedwq/JPEGSnoop/actions/runs/49965373458),
attempt 1, used source `0ea8d4f1aacf4ede9d0d76a0b44e71b88156ffda`, tree
`6fea73e6283cb9074a65166f165d3b9d4ae674a7`, on `P7_Final_Candidate`.
Its 22 jobs completed with **18 success, two failure and two skipped**.
Both ordinary UI jobs failed. Independent UI replay and `owner_candidate`
were skipped. This is **not a qualified product or a Stable release**.

The published Main remains `941dc68b7c2b74b283e867c8e57e04f6bca5258a`,
version 1.8.6.8. No 1.8.6.9 tag, release or qualified owner kit was produced.
The previous failed runs retain their original verdicts.

## Completed automatic groups

| Group | Actual sixth-run result |
| --- | --- |
| Clean source and portable fixture admission | PASS: 222 clean files; 125 Shell controls, 27 caret-owner controls, 25 caret-cohort controls and 16 JPEG V3 controls |
| R5 native modules | PASS: portable, AMD64, ARM64 and independent cross-architecture replay; P51/P52/P53, full runtime and codec guards |
| Fresh profiles and profile replay | PASS on both architectures; the selection policy retained x64 LTCG and selected fresh ARM64 PGO |
| Ordinary functional matrix | PASS: 49 ordered cases for each of three executable roles per architecture, followed by independent cross replay |
| Native ownership, recovery and timing | PASS on both architectures, including fixed mixed confirmation and independent cross-architecture collection |
| Ordinary UI | FAIL on both architectures, with the distinct observations below |
| Independent UI replay / owner kit | SKIPPED because the UI prerequisite failed |

The clean source ZIP is 1,497,613 bytes, SHA256
`ab2ff4db4035c17b518d146ec080830b641fb7d393166445831aaba40bd8ea19`.
Its identity is unchanged from the earlier clean source input; its new
preparation receipt binds this run. Source preparation is not runtime admission.

### Exact selected ordinary products

| Architecture | Selected profile | Bytes | SHA256 |
| --- | --- | ---: | --- |
| x64 | LTCG/reference | 2,448,896 | `1acb4edaffa7fa2c5610bff39dcb1a1d065cbb322b1b4b040cc1ce5d123b94b7` |
| ARM64 | Fresh PGO/optimized | 2,358,272 | `465c3edc949b27efdd330ec17fb749ae69bd1a0a38afabf4af63757cb2bea92b` |

The x64 profile experiment completed, but did not meet the PGO performance
adoption criterion. Its size criterion passed. ARM64 met both adoption
criteria. The exact selected products were used by the ordinary functional
and UI jobs. Their hashes are not permission to substitute these products
for freshly qualified products after a future source change.

### Ownership and timing

The final collector returned `PASS_NATIVE_APPLICATION_QUALIFICATION` with
the exact source above and an empty error list. Cross replay passed 26 corpus
and output checks, three active-Stop checks and 61 codec checks.

Each architecture retained 15 timing summaries and 540 outer observations:
468 JPEG observations and 72 primary mixed observations. The V3 fixed
confirmation schedule used 4/16/4/16/4 complete process calls for its five
prescribed cases. Each architecture retained 1,872 complete JPEG calls,
including 208 prescribed warmup calls and 1,664 scored calls.

All x64 JPEG series passed. ARM64 primary `repair0-w4-96-input` retained
`REVIEW_CONTROL_BIAS`, with reference spread 1.0517687737832522. Its
predeclared longer confirmation passed, producing `PASS_LONGER_CONFIRMATION`.
The primary slowdown check passed. No observation was removed or relabeled.

Both primary mixed w4 series retained `REVIEW_CONTROL_BIAS`. Both mandatory
fixed-96 confirmations passed the unchanged duration, slowdown and control
criteria:

| Architecture | Reference median, s | Candidate median, s | Candidate/reference | Median block ratio | Reference / candidate repeat spread |
| --- | ---: | ---: | ---: | ---: | --- |
| x64 | 25.556984 | 23.392033 | 0.915289 | 0.915643 | 1.003493 / 1.014403 |
| ARM64 | 11.586899 | 10.757126 | 0.928387 | 0.933316 | 1.010860 / 1.012668 |

All 36 full-precision outer rows per confirmation, including the prescribed
four warmup and 32 scored observations, remain retained. Both reference
medians exceed the fixed eight-second eligibility threshold. The 1.05
slowdown, block-ratio and repeat-spread limits are unchanged.

## ARM64 UI failure

Job `154018170727` failed during the first hot **original**
`shell-control-a` process. The four cold/preparation roles had completed
normally. The immutable seed, before-launch and start packets were equal.

Both fixed preparatory Opens individually stabilized: each retained three
identical readiness observations and three identical capture observations.
All 50 Win32 child-control records matched between the two Opens. Their
full RGB images did not match. `verify_open_repeatability` failed before
the qualified viewport capture and before writing `post-preparation.json`.
The other three hot roles were blocked by the startup failure latch.

Independent full-image decoding located **14,009 differing RGB pixels**,
40,875 differing channels, in exclusive bounding box [238, 217, 429, 342].
The two JPEG thumbnails and their labels are 42 pixels higher in the second
Open. Every pixel outside that rectangle is equal. This localization is
descriptive: the comparator still covers the entire 1024-by-768 desktop.
No crop, pixel mask or color tolerance is used.

The first and second complete raw identities are respectively:

- `2dca02d82f77421c53acddd89613d174e31d302e234eb59c4e39c462eea8be39`
- `9c650e0b46eec6cb88a565c57d2103c3d889d500740727d8e26572af929a38a8`

Each raw file is 2,359,316 bytes. The actual PNG bytes also match previously
retained diagnostic PNGs exactly. That byte identity supports inspecting
the retained images; it does not turn an older capture into a new observation.

After the primary RGB exception, cleanup joined the held process with exit
code 1 and recorded a second failure. Exactly one recorded registry value
changed:

```text
HKCU\Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\BagMRU
relative key: ""
value: MRUListEx, REG_BINARY
before: 0000000001000000ffffffff
after:  0100000000000000ffffffff
```

All other recorded Bags and BagMRU values were equal. The root values are
serialized under the first key entry; this is not a child key named `0`.
The current fixture restores ComDlg32 only, so `after-app` and `restored`
retain the same MRU delta. Its writer and exact mutation time are unknown.
This failed-route endpoint does not establish the normal-exit MRU contract
and is not evidence that the MRU change caused the pixel movement.

## x64 UI failure

Job `154018171033` reached the final comparator. All eighteen scenarios and
272 complete image pairs were examined. Full control contracts matched;
the comparison retained nine `complete-RGB` difference records:

| Mode | State | Changed pixels | Maximum channel delta | Full-image observation |
| --- | --- | ---: | ---: | --- |
| batch-complete | batch-preexisting-document-initial | 32 | 1 | Shell breadcrumb and file icons |
| batch-complete | batch-preexisting-document-filename | 32 | 1 | Same Shell icon pixels |
| batch-complete | batch-completion-notice | 81 | 255 | Two timing glyphs in the background batch report |
| batch-complete | batch-reopened-after-finish | 42 | 255 | One timing glyph in the background batch report |
| batch-stop | batch-reopened-after-finish | 245 | 255 | Completed-input counters, path suffix and timings in the background report |
| file-drop | editing-loaded-a-filename-initial | 16 | 253 | File-name and Open mnemonic underlines |
| file-drop | editing-loaded-a-filename-filename | 16 | 253 | Same mnemonic underline pixels |
| file-drop | drop-a-dirty-replace-configured | 47 | 253 | Seven mnemonic underlines in Replace |
| batch-drop-complete | batch-drop-completion-notice | 1,212 | 255 | Coalesced progress counters and timings in the background report |

The remaining 263 complete pairs were equal. Nine records means nine
different state comparisons, not nine changed pixels. The follow-up reader
retained all eighteen original PNG files, all 54 full raw capture files and
the eight complete scenario reports. Independent local decoding confirmed
every PNG against its three complete raw captures, then compared every
1024-by-768 pixel. All nine complete control-state dictionaries were also
literally equal. Whole images were inspected without editing their pixels.

The batch-complete notice shows thread CPU `0.00` versus `0.02` seconds and
legacy time `0.01` versus `0.00` seconds behind the identical modal. The
Stop scenario completed 35 versus 39 inputs, both consistent with its
independently validated actual output subsets. The active-drop completion
shows different naturally coalesced progress events and timings after both
products completed all 512 inputs. These four states expose an invalid
deterministic-background assumption in the external-desktop adapter: the
older per-window capture did not include the main report behind its target
dialog, and the batch protocol already treats actual scheduling and timings
as dynamic observations. This finding does not retroactively pass the failed
full-desktop comparison or justify changing product output to satisfy it.

The other five differences require prospective Shell/input fixture work.
The initial file-drop dialogs have hidden mnemonic underlines in the original
and visible underlines in the native observation; later states after physical
drag input compare equally. This is consistent with input-history dependence,
but the retained control report does not directly measure the UI-cue flags.
The 32 one-level icon pixels occur in
the document-batch phase, which was outside the existing six-mode fixed
preparation scope. Their small magnitude is not a permitted color tolerance.

The exact `comparison.json` is 8,301 bytes, SHA256
`d2063c24331a0d2c7e36dc1216b2e67e033f8cc8acaaf50aa3db64d226a0dddc`.
Cold preparatory differences remain separately recorded in that file and
are not counted among these nine primary differences.

## Retained evidence and read-only inspection

Completed logs were saved as immutable Git blobs and read back literally
before parsing. Separate readers inspected the failed artifacts without
starting a product, replaying a gate or changing the final source.

| Evidence | Identity |
| --- | --- |
| ARM64 UI artifact | 17075869777; 29,789,080 bytes; SHA256 `f9f998a97eb90999f9c671b9965870542a321009c2f0e0331839ec802fdfb565` |
| x64 UI artifact | 17079667088; 562,514,092 bytes; SHA256 `cab83a034f91fb71f1bcfa278e324d64e403cc58e52ffc8c39f9dee8da274c90` |
| ARM64 reader | [49974071534](https://github.com/matedwq/JPEGSnoop/actions/runs/49974071534); 395 members, 704,375,498 expanded bytes, full CRC/hash inventory |
| x64 reader | [49974997160](https://github.com/matedwq/JPEGSnoop/actions/runs/49974997160); 4,335 members, 6,984,751,897 expanded bytes, full CRC/hash inventory |
| x64 selected-image reader | [49978710008](https://github.com/matedwq/JPEGSnoop/actions/runs/49978710008); source `7b84d37c812c62ff1b39f30524537a3388ebe213`; all eighteen PNG/raw triples and eight full reports; zero product executions |
| x64 selected evidence artifact | 17082460332; 4,217,186 bytes; SHA256 `fc60ff7aac98cf342f9159cd5b017b950569fd459d31c33c1bd414804fa9c914` |
| x64 selected reader completed log | Git blob `f1da646256d727e275de11c834ed58e59a6e1438`; 48,812 bytes; SHA256 `4764c1dc312500011900a1072e81f9e28e33c8f5b8f6e977811fb9bd6327651c` |
| Ownership final audit | Git blob `fba5f40186e409433e2c3df4e7ac6d3500412a95`; SHA256 `aeca0a44223b052f8aa14b9d8792d0588e15b3eae5b0032277b1c41431857874` |
| Profile/functional audit | Git blob `cf1a27f07b60f6a172e9c9b3f1d19f51f476f466`; SHA256 `f1f7e7b8dc13287d08b37de4c632c8b912585b0dd411c36c6960a8d2fe257808` |
| ARM64 full-image difference proof | Git blob `468e954a499e957afdf2b7ccd3152c41c3df8857`; SHA256 `d9fcb71ce2349edff7aaf79eca7b653f7c7bd9b4e5225d7b97e5f668b6f31e52` |

## Fixed ARM64 modal-height diagnostic

[Run 49981616778](https://github.com/matedwq/JPEGSnoop/actions/runs/49981616778),
attempt 1, used diagnostic controller commit
`5d377f32ef0d0904cf87d11f321181812afad410`, tree
`5a1ef749c0428f22a22e2ec7d6de57b26d2325a9`. All 880 sixth-run source
files remained literal; the branch added only the diagnostic, its workflow
and its protocol. The four exact retained ARM64 PEs were diagnostic inputs.
No product was built or qualified by this experiment.

The 28 portable guards passed locally and on the hosted portable job. The
Windows ARM64 job returned **FAIL_DIAGNOSTIC_ONLY**. It ran ten unchanged
startup/prefix product launches and one additional original-application
target. All eleven actual held processes joined normally, including target
exit code zero. The target performed exactly two height-plus-one-and-back
roundtrips, one before each existing Open readiness/capture sequence.

The two final Open control dictionaries remain literally equal, and each
full capture triple is stable. Their complete raw identities remain exactly
`2dca02d82f77421c53acddd89613d174e31d302e234eb59c4e39c462eea8be39`
and `9c650e0b46eec6cb88a565c57d2103c3d889d500740727d8e26572af929a38a8`.
Thus the same 14,009-pixel, 42-pixel thumbnail/label displacement survived
this fixed resize experiment. This factor did not establish repeatability.

All four extra PRE/POST single captures are retained. Some include the
dialog's appearance animation and changing child-control state; their raw
pixel differences are not attributed solely to resizing. The existing
stable full-surface triples provide the separate final comparison above.

The raw post-preparation registry packet was saved before both independent
comparators. The old MRU-read-only predicate also failed at post-preparation,
after-app and restored boundaries. That historical predicate remains a
diagnostic result; the separately reviewed prospective MRU-output policy
was not applied to these retained observations.

The owned desktop drained to zero remaining processes. Common-dialog state,
application profile, cursor and the host's 530 ms caret interval were
restored. The operation still records failure. Its completed Windows log
was saved and read back before parsing: Git blob
`c54053485e14d002e828f4843287b25a39e239f8`, 49,092 bytes, SHA256
`3def6d98cbd05b2e0f6b837639056b8e5629e7d191f489bb0736209f670cc7de`.
The complete artifact is `17083710561`, 46,690,228 bytes, SHA256
`a4b6bb3e85f7de896324e5429b0161b5680331aa69dab99573807a6ed83dd17d`.
Its 413 ZIP members passed full CRC/hash verification. The sealed diagnostic
inventory contains 411 files and 700,105,749 bytes; the ZIP additionally
contains the seal itself and its retained native execution log.

## Fixed ARM64 F5 diagnostic

[Run 49986469132](https://github.com/matedwq/JPEGSnoop/actions/runs/49986469132),
attempt 1, used controller commit
`3b5992e88b3b11f1fc9cfdb5130d2bc2be83d403`, tree
`83916407cc4c4c0c1b385aa657de4fe1dd203da1`, directly based on the same sixth
source. Again, all 880 existing files remained literal and the only three
additions were diagnostic support. The 47 pure portable controls passed
locally and in the hosted prerequisite. Retained PEs were diagnostic inputs;
this run did not build or qualify a product.

The target received one F5 down/up after the first completed stable PRE
triple for each of its two existing Opens. Both actual SendInput calls
inserted exactly two events. Neither operation needed a cleanup key-up;
both retained empty operation-error lists. Every PRE and POST trace contains
three complete observations, with separate scene/caret/owned-window evidence.
The original strict POST captures remain three whole desktops each.

The two final complete raw images are exactly equal: 2,359,316 bytes, SHA256
`c9274cd36ddf95137f2e5d79650c45d28c61297f6703e7883397875331c52a18`.
Complete control dictionaries also match. The unchanged producer
`ordinary.verify_scenes` separately passes for the complete preparation
report. These are intra-process repeatability results, not cross-process
qualification or a claim about an unobserved internal Shell refresh event.

The first retained PRE image equals the earlier unrefreshed first-Open raw
`2dca02d82f77421c53acddd89613d174e31d302e234eb59c4e39c462eea8be39`.
Its complete PRE-to-POST comparison changes 14,025 pixels. The second
PRE-to-POST comparison changes zero pixels. All prior observations are
retained; no mask, crop, color tolerance or replacement image is used.
Independent comparison against the earlier unrefreshed second Open finds
exactly sixteen remaining pixel changes: the filename and Open-button
mnemonic underlines. Thus the new 14,025-pixel observation includes the
earlier 14,009-pixel layout displacement and those sixteen cue pixels. Both
new final Opens contain the same complete image, including the underlines.

The raw post-preparation registry packet was saved before all three
independent predicates. The old MRU-read-only predicate still fails at
post-preparation, after-app and restored boundaries. Consequently the
overall result remains **FAIL_DIAGNOSTIC_ONLY**. The separate prospective
MRU-output contract was not applied to change this historical result.

The completed native log was stored as immutable Git blob
`2472d391580331af3220a717c53dde65383e9ddc` and read back exactly before
parsing: 73,041 bytes, SHA256
`7ee2c96004a571d94e78ecdc07d209b6e67df90027f003b1b499aa5da028a35c`.
The hosted portable log is Git blob
`04f1728a85892a6b6d089edd6edf9a3868bd7d43`, 40,174 bytes, SHA256
`4f62ab337dc015738bb7926f0dc05d04ab3ac05228c0093b749b54f329a12c1f`.
The complete native artifact is `17086035100`, 46,588,059 bytes, SHA256
`b30e542822857e937e85d5670542fe1a8c0df727f0b5419733d79fd925e03252`.
All 412 ZIP members passed full CRC/SHA verification, covering 704,461,921
expanded bytes. Its seal binds 410 files and 704,358,837 bytes; the other
two ZIP members are the seal and the complete retained execution log.

Independent reading verified all 24 retained whole-desktop samples, their
complete scene/caret bindings, all four first-stable readiness traces,
and the six strict Open samples. The target preparation took 18.129 seconds
within its original 60-second bound. All eleven held product processes
joined normally: the two deliberate first-run declines returned 2, and the
other nine returned 0. Target stdout/stderr were empty. The owned desktop
drained without terminating descendants; application profile, COMMON,
cursor and the host's 530 ms caret interval were restored. The only retained
VIEWS change was the same existing root MRUListEx permutation, with no new
or removed keys/values and no other BagMRU or Bags changes.

The independent raw-data audit is Git blob
`75296976b707e7bc82f89c9a0cb51f9aaa082915`, 20,483 bytes, SHA256
`f930bacbb04503a665a44e9ddb46ab97847919cb0c30dd890739d2a075d69b24`.
Its verification PASS establishes the integrity of those retained facts;
the original diagnostic and prior full-run outcomes remain FAIL.

## Remaining release boundary

The next candidate requires concrete corrections and a new complete
same-source qualification. Old failed runs, diagnostic products and
individual successful groups do not supply that result.

After automatic qualification, the owner will test the exact candidate at
125%, 150% and 200% Windows scale. The three actual checker records and
separate visual confirmation remain pending. The available runners exercise
96 DPI. Main, the Stable tag and the release must remain unchanged until
both automatic and owner requirements are satisfied.
