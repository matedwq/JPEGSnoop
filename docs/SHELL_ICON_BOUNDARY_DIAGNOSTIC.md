# Fixed original-only Shell prefix observation

Status: **SOURCE DRAFT / NOT RUN / DIAGNOSTIC_ONLY**.

This revision adds one declared original-only preparation process, A0, before
the unchanged A1/B1/B2/A2 observation. It tests a process-history factor.
It does not qualify a product, waive a full-pixel mismatch, adopt a cache
initialization policy, or identify a cache writer. Every result keeps
release_ready=false and never_release_product=true.

The fifth full candidate at
0f83ffd4680fe9a2d3a77abad282a4c228295698 remains FAIL. The previous DIB
producer at d26d6bb8d16bb2ec6d5cb09a343c682278b90324 also remains FAIL,
including its native and Linux verdicts. A later read-only analysis of those
retained observations did not promote that failed run.

## Exact source scope

The direct parent is d26d6bb8d16bb2ec6d5cb09a343c682278b90324, tree
2989ef606e20c3127072d8d6d4844a6c51f42e49. Exactly five existing support
files change:

- tests/ShellIconBoundaryDiagnostic.py
- tests/ShellIconBoundaryPreflight.py
- tests/shell_icon_boundary/plan.json
- .github/workflows/shell-icon-boundary-diagnostic.yml
- docs/SHELL_ICON_BOUNDARY_DIAGNOSTIC.md

There are still 883 tracked files. All 877 fifth-candidate baseline files
remain literal, with the same complete plan inventory. The observer header
is unchanged: Git blob ed7a27192768e36b9b2850f5c194682d0149ac33, 47,572
bytes, SHA256 66d542dbbb615ca27861ad6f59f1d92a425c3feaef4b17d627452e57c7159157.

The two instrumented A/B EXEs are built once by the existing commands.
A0, A1 and A2 use the same actual A executable. B1 and B2 use the same actual
B executable. The source, compiler/build evidence, PE/version checks,
same-thread attachment patch and actual EXE byte bindings remain mandatory.
No production C++, ordinary UI helper, Shell/caret owner, codec policy,
release workflow, image mask or threshold changes.

This is an x64 experiment. Its result cannot establish the cause of the
separately observed ARM keyboard-cue state difference.

## Existing evidence and its limits

The earlier b9cd continuation, run 49935928065, completed as
OBSERVED_VARIATION_CAUSE_UNRESOLVED. A1 differed from the later three
processes, including same-original A2; B1, B2 and A2 matched each other.
The direct-DIB producer, run 49945961907, retained the same pattern before
its replay failed on the deadline subtraction assertion.

The read-only retained analyzer, commit
9673a93e8a3cbc70b85955583be7b0133a80aad7, run 49949491815, checked the
original archives, source/build bindings, raw captures, cleanup and the
unchanged pure role validators. Its result was scoped retained observation
analysis, not a successful rerun of the producer.

All eight borrowed color snapshots were available. Each was a complete
16 by 16 four-byte image. Within each role, the before and after bytes
matched. Borrowed A1 differed from borrowed B1/B2/A2 at 18 pixels, maximum
one RGB channel unit; the latter three were equal. The four complete
owned-color, mask, black-render and white-render payloads for each role
matched the corresponding earlier b9cd size/SHA identities.

For a borrowed component C and its fourth byte Q, the following arithmetic
matches every actual component in the retained small arrays:

- owned = Q==0 ? 0 : floor(255*C/Q)
- black = floor(owned*Q/255)
- white = black + 255-Q
- floor((floor(255*C/Q)*Q+127)/255) translates A1 to the later borrowed
  representation, with the zero-Q convention above.

That last map is not idempotent: applying it to the later representation
would change another 16 pixels/30 RGB channels, whereas the actual later
roles and their within-RPC endpoints are stable. These numerical facts
do not prove that each GetIcon call mutates a shared cache.

The fifth full-run folder icon at the independently fixed screen origin
[202,140] equals C+255-Q for all 256 pixels on both endpoints. The full
768-byte RGB identities are:

| Fifth endpoint | RGB SHA256 |
| --- | --- |
| Original | 831dde2e88400a833e5ac500f165bdd9f88f29d9cebb0b86cc434e82705440e3 |
| Native | 6058c477203d14601253c8f7502a038ab10b9f70b3e1de61e0dc9da981fd5580 |

The independently decoded whole PNGs were bound to the complete original
P7 raw-record hashes before that region comparison. This locates the
18 folder-pixel difference in the two observed source representations.
The remaining 14 JPEG-icon pixels have not been attributed by this proof.

Durable evidence:

- Supplemental all-256 arithmetic/bridge proof:
  f9b1e06c482fbc0cea3e3d34bdf968c4bcdcdb11, 62,460 bytes,
  SHA256 830062e4b26f94c4388ae29c1f5f88b42f9da41504d7a2c6a8cba6b05f18dc7f.
- Independent full-256 fifth-folder proof:
  81bd6080c76b0573ca2fdf8ff472c6927df300e6, 2,773 bytes,
  SHA256 71be31ec660b16c4ad1831967759557d4a4c6e44707e9f9ae4b2a14b6f84d537.
- Retained analyzer completed log:
  6d74bc9a0e4450c02cd54e66f30a42905070559f, 535,719 bytes,
  SHA256 24b41cdc1c29d322648797006ac3b3630f4c7e5a7fe584ba632d3e48ef0a8aab.

## One controlled preparation factor

The fixed order is A0, then the unchanged primary order A1/B1/B2/A2.
A0 is the instrumented original A with its source RPC dormant. It is not
described as an unmodified production executable.

The existing Attach routine installs a subclass and writes attachment.json.
Its source-observer body is entered only by the existing diagnostic request
message. A0 never sends that request. It performs exactly these ordinary
actions:

1. Start the same A executable in the same fixture input directory, after
   the existing literal ComDlg32 restoration and accepted-profile seed.
2. Perform the existing activation, frame placement and ordinary pane cycle.
3. Retain the strict frame-before triple.
4. Open and cancel the actual Open Image / Video file dialog twice, with
   the existing bounded metadata readiness, passive queries and strict
   complete-desktop captures.
5. Retain the strict frame-after triple and require the unchanged frame.
6. Close normally and prove exit0 on the held process handle with the
   original PID/creation identity.

A0 has four states only: frame-before, open-1-initial, open-2-initial,
frame-after. There is no invented post-RPC state. Its source directory must
contain exactly the bound attachment.json. No source.json, owned icon,
borrowed bitmap, render payload or GetPixel readback file is allowed.
The controller's declared source RPC/GetPixel/borrowed-read counts are zero.

A0 uses the same input/data/profile contracts as the primary roles. Its
complete observations are retained under preparation/A0. Unknown launch,
failed capture, wrong folder, nonzero/forced exit, missing evidence or an
unproved join stops the phase before A1. No replacement A0 or extra Open
is authorized. Wrong-folder A0 is retained as a failed preparation; it is
not a reason to navigate or to skip into the primary cohort.

After the proved A0 join, the same profile reseed occurs and each primary
role still restores the original literal ComDlg32 baseline. Bags/BagMRU
remain read-only diagnostics. No extra Shell initialization API, registry
view rewrite, natural-input action, cache flush or redraw is added.

## Fixed counts and bounds

| Observation | Primary A1/B1/B2/A2 | Separate A0 | Total |
| --- | ---: | ---: | ---: |
| Process starts | 4 | 1 | 5 |
| Ordinary Open/Cancel cycles | 8 | 2 | 10 |
| States | 20 | 4 | 24 |
| Full RGB samples | 60 | 12 | 72 |
| Full BGRX samples | 60 | 12 | 72 |
| Source RPC calls | 4 | 0 | 4 |
| GetPixel points | 1040 | 0 | 1040 |
| External passive packets | 40 | 8 | 48 |
| RPC passive packets | 8 | 0 | 8 |
| WM_QUERYUISTATE reads | 144 | 20 | 164 |
| SPI_GETKEYBOARDCUES reads | 48 | 8 | 56 |

The single 180-second phase deadline starts before A0. It is not reset at
A1. The outer runner wait remains 210 seconds; the workflow's existing
45/15-minute job bounds are unchanged. There is one current CursorBlinkRate
owner around the whole cohort, one apply operation and two actual boundary
reads. Restoration still requires the held runner identity/dead proof and
actual zero-descendant desktop cleanup.

The old primary role_observation, verify_role, verify_source,
verify_captures, generic caret/scene functions and eleven-packet output
function remain literal. A0 has separate validators that preserve the
same generic before/after getter loop, full scene binding, 96-DPI geometry,
literal RGB/BGRX relationship and three-equal-sample requirements.

There are no new waits beyond the fixed A0 actions' existing waits. No
capture uses the source observer, a mask, a crop, a tolerance, a new pixel
format conversion, or an outcome-dependent selection.

## Prospective exact deadline verification

The old producer stored:

    started = time.monotonic()
    deadline = started + 180

Its original replay required deadline-started == 180. The actual retained
values were started=851.0317475 and deadline=1031.0317475000002.
Their difference is 180.0000000000001, although deadline == started+180
is exactly true. The actual recorded finish was 915.6039886.

Only the new revision uses the producer-exact relation. The actual pure
validator requires exact Python float types, finite values, started <
deadline, deadline == started + 180 and started <= finished <= deadline.
There is no epsilon, rounded comparison or longer deadline. The original
subtraction value, float.hex encodings and old predicate are retained as
descriptive fields. The old native/Linux FAIL is not rewritten.

Both the live completed phase and independent replay call this validator.
A validation error is retained with the original failure rather than
replacing it with a successful status.

## Complete comparison matrix and interpretation

All ten pairs among A0/A1/B1/B2/A2 are compared across all four common
states, using complete RGB and the existing control contract. This gives
40 common-scene comparisons. All six original primary pair records remain
unchanged, including their six open-2-after-diagnostic comparisons. There
are 46 distinct pair/state comparisons; the legacy records deliberately
also preserve their common-state results for continuity.

Every A0 comparison is retained. No result causes A0 or A1 to be discarded.
A0 has no source pixels, so no A0 DIB representation is synthesized.

The complete equality matrix is the result. No new causal or qualification
outcome enum is introduced. The following are limits on interpretation:

- A0/A1 differences before any B process demonstrate an original-only
  history difference in this fixed cohort.
- If A1 already has the later representation before its first source RPC
  and before any B process, neither our earlier source RPC nor execution
  of B is necessary for that particular transition.
- If A0 and A1 match and a difference first appears later, A0 was not
  sufficient. A1's RPC, subsequent process history, product role and
  other unmeasured state remain possible coeffects.
- Equal observations across all five processes mean that no transition
  was observed in this attempt; they do not prove that A0 fixed a cache.
- Different control and pixel patterns remain a mixed observation with
  every complete comparison available.

Folder view history, elapsed time and other process-history effects are
not independently randomized. A0 cannot establish a deterministic
cross-process image-list initialization policy or identify an alpha
serialization writer. The primary diagnostic status is retained separately;
no variation still yields INCONCLUSIVE_NO_VARIATION_NO_RETRY.

## Documented API boundaries

[SHGetFileInfo](https://learn.microsoft.com/en-us/windows/win32/api/shellapi/nf-shellapi-shgetfileinfow)
documents system image lists as per-process and read-only. Its contract
does not promise to initialize another process's toolbar image list.

[ImageList_GetIcon](https://learn.microsoft.com/en-us/windows/win32/api/commctrl/nf-commctrl-imagelist_geticon)
creates an owned icon.
[GetIconInfo](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-geticoninfo)
creates caller-managed bitmaps. Neither promises byte identity with the
borrowed image-list bitmap.

[DrawIconEx](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-drawiconex)
and [BLENDFUNCTION](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/ns-wingdi-blendfunction)
document the applicable source-over and premultiplied-alpha rules.
They do not specify the observed integer conversion as a Shell cache
serialization operation.

[FileIconInit](https://learn.microsoft.com/en-us/windows/win32/shell/fileiconinit)
documents an own-process cache initialization route with optional disk
restoration. It is not called by this experiment.
[ImageList_WriteEx](https://learn.microsoft.com/en-us/windows/win32/api/commctrl/nf-commctrl-imagelist_writeex)
and [ImageList_ReadEx](https://learn.microsoft.com/en-us/windows/win32/api/commctrl/nf-commctrl-imagelist_readex)
document stream formats, not a cross-process warmup guarantee.

The inherited DIB observer still permits only bounded color-DIB reads from
GetCurrentProcess, with exact format/stride/rcImage/byte limits, one recorded
UI-thread GdiFlush before each of the two fixed snapshots, explicit partial
read errors and no fallback. It never selects, modifies or destroys a
borrowed bitmap. Endpoint consistency does not prove atomicity or a cache
writer. A0 never enters this observer chain.

## Evidence and completed-log readout

The unchanged eleven DIB packets are emitted first. Twelve separately
bounded original-prefix packets then contain:

- One summary with the exact original phase JSON bytes and identity,
  exact-deadline result, separate counts and comparison counts.
- One A0 projection with raw-report identity, action/identity/cleanup/caret
  and passive evidence, all four state/sample identities, and the original
  whole Open2 PNG as base64 with exact size/SHA.
- All ten complete common-pair comparison records, subject only to the
  existing explicitly labelled large changed-tuple projection.

The full reports, control trees, raw RGB/BGRX, original PNGs and comparison
lists remain in the sealed artifact. Projection metadata names the omitted
full control-tree location and retains its digest. The changed-tuple rule
prints a fixed prefix of at most 64 and explicit complete counts/digests;
there is no hidden omission or favorable pixel selection.

Each added packet is capped at 128 KiB, all added packets at 1 MiB.
The inherited eleven packets retain their separate 1 MiB cap. The original
A0 Open2 PNG and raw phase record each have a 64 KiB stdout cap. A cap or
serialization failure remains an explicit failure after raw evidence is
saved. Native and Linux emit evidence before asserting exact replay
equality, so disagreement does not conceal the available data.

## Source validation status

All 131 inherited synthetic guard bodies remain literal, including the
observer-header pin and the old eleven-packet contract. Thirty-seven added
cases call the actual pure deadline, A0 admission and prefix-completion
validators and the actual bounded emitter: six accepted cases and 31
rejection cases. The planned total is 168. These are metadata controls, not invented Windows observations.

The added cases cover the retained binary64 deadline example, adjacent
wrong deadlines, non-finite/bool/string/integer values, no representable
progress, finish bounds, wrong original role, extra source
artifacts, nonzero RPC/read counters, wrong Open count/order, changed data,
unjoined/forced/reused process identity, wrong order and late prefix.

The final added case exercises the actual A0 packet emitter with large
before/after control trees, all twelve sample identities, eight passive
packets and a near-cap original PNG. It requires the fixed twelve packets,
explicit projection locations and unchanged per-packet and total caps.

At source freeze no Python guard execution, compiler invocation, Win32
read or product process has been performed for this revision. Runtime is
limited to a subsequently reviewed single push. Failure, unavailability
or no observed variation never authorizes an automatic repeat.
