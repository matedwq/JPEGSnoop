# Fixed F5 during the existing Shell preparation

## Status and evidence boundary

This is a prospective source proposal on top of the staged seventh candidate.
It has not run as part of a full candidate qualification. After independent
source review, the new portable preflight ran once and passed all 52 cases;
the unchanged Shell preflight ran once and passed all 201 cases. These are
portable synthetic results, with no Windows or product execution. No old run
is reclassified.

The preceding fixed ARM diagnostic, [run 49986469132](https://github.com/matedwq/JPEGSnoop/actions/runs/49986469132),
used source `3b5992e88b3b11f1fc9cfdb5130d2bc2be83d403`. It retained a PASS for
complete capture metadata and strict Open-1/Open-2 complete controls and full
RGB. Each of its two prescribed F5 calls inserted both events, with no input
error or cleanup key-up. Its overall result remains FAIL under the old
read-only MRU predicate. This is evidence for testing the declared input
precondition in a fresh complete candidate; it is not a retrospective product
PASS or a proof of an internal Shell cache mechanism.

The reused runtime comes from the reviewed diagnostic controller
`tests/P7ArmShellFixedRefresh.py`, 108,792 bytes, SHA256
`54a22c45ae9ded66258798acb7418cb4485b537e51485d199a6b610bec39205f`.
The new module receives the existing held process and ordinary external probe.
It owns no application launch, join, Cancel, registry restoration or desktop.

## Fixed scope

The only input injection points are the local probes in
`P7ShellEnvironment._run_original_prefix` and `prepare_process`. Every existing
Open follows the same fixed order:

1. Existing Open command and owned modal/filename-focus admission.
2. PRE readiness using the existing loop, retaining every observation until
   its first completed stable triple.
3. One F5 down/up insertion, retaining the actual API result.
4. Separate POST readiness using the same existing loop.
5. The original three-sample full-desktop capture.
6. The original Cancel and dialog-close/HWND-destruction checks.

There is no retry, alternative sample choice, view switch, new sleep, window
resize, focus setter, pixel mask or tolerance. The actual 18 scenario bodies
remain unchanged. PRE and POST can differ; all prior observations remain
evidence. The existing post-preparation within-process and cross-role full
controls/RGB comparisons retain their strict predicates.

| Preparation scope | Contexts | Existing Opens | Normal F5 calls | Normal keyboard events |
| --- | ---: | ---: | ---: | ---: |
| Ordinary-original phase prefixes | 7 | 14 | 14 | 28 |
| Later original/native role preparations | 24 | 48 | 48 | 96 |
| Startup hot role preparations | 4 | 8 | 8 | 16 |
| Total | **35** | **70** | **70** | **140** |

The fixed application-start count remains 45. The existing 35 caption clicks
and their 70 mouse events remain separate from these keyboard events.

Each preparation still has exactly four strict states and twelve strict raw
samples. It now retains four readiness traces, with at least three observations
per trace. Across these preparations the minimum is 420 readiness observations
plus 420 strict samples: 840 whole raw frames, versus the prior minimum 630.
These preparation surfaces are separate from the unchanged primary UI
inventory of 272 whole-desktop pairs, 268 exact cross-role RGB pairs and four
declared dynamic composite pairs. The four dynamic pairs make no cross-role
foreground-pixel parity claim. No primary state is removed or relabelled by
this layer.

## Bounds, ownership and failed input

The preparation deadline remains the exact finite-float sum
`started_monotonic + 60`. Each existing readiness loop retains its 15-second
bound, but PRE, F5, POST, original captures and Cancel all share the original
60-second context bound. There is no extra allowance for four traces reaching
their individual limits. Phase/outer bounds remain 600/630 seconds and the
ordinary UI job retains its existing 100-minute cap.

The backend repeatedly binds the same held Popen object, PID and creation
identity. It requires the existing owned, visible modal, disabled frame owner,
foreground modal, filename Edit focus, unchanged filename text/selection,
geometry, cursor, 96 DPI and infinite caret interval. The five modifier keys
and F5 must be released before input and after the stable POST/capture.

The immediate pre-dispatch deadline check occurs after INPUT packing and
ownership checks, with no persistence operation between that check and the
typed SendInput call. The actual call tick and inserted-event count are
retained. Successful insertion means delivery to the system input stream; it
does not assert that the dialog internally refreshed.

A result of one inserted event remains FAIL. After a new owned-foreground
check, one cleanup-only F5 key-up may be attempted even after the preparation
deadline, so the failed key-down is not intentionally left held. This cannot
send another key-down or become a retry. Zero inserted events cause no repeat.
Input, retention or cleanup errors remain explicit. Existing outer cleanup
owners handle the process and environment exactly as before.

## Retained format and independent admission

The mandatory subreceipt schema is
`jpeg-snoop-p7-fixed-Shell-F5-preparation-v1`, with policy
`one-fixed-F5-between-first-stable-PRE-and-POST-on-each-of-two-Opens-v1`.
Each preparation report contains exactly two ordered path/bytes/SHA links to
`fixed-refresh/open-1.json` and `fixed-refresh/open-2.json`.

The sidecars retain the context, operation status, all errors, actual API
calls, input/key/context readbacks, source-call times, trace identities and
original capture bindings. They do not hash the complete containing report,
which would create a report/sidecar hash cycle. Existing outer role/prefix
links and source/seal inventories still bind the complete containing report.

The report's readiness map has the exact four keys:

```
open-1-initial-before-fixed-F5
open-1-initial
open-2-initial-before-fixed-F5
open-2-initial
```

All complete readiness rows stay in that map. Projected terminal references
stay in the sidecars, avoiding conflicting duplicate capture dictionaries in
the recursive ordinary scene visitor. The generic scene verifier therefore
retains its full record/scenes/caret inventory checks without a body change.

The shared additional verifier is mandatory in producer completion and in all
three existing replay routes: startup hot preparations, original prefixes and
later role preparations. It checks:

- Exact context, role/phase/EXE/held process and two operation identities.
- All four terminal folders through the same existing `assert_input_folder`
  predicate, including PRE folders that are not strict POST states.
- Entire trace identities and the first completed stable triple, with no
  observations silently dropped or appended after it.
- Existing sequence/PID/HWND/caret preparation rows, terminal full-scene
  equality, and all three original POST raw/control/scene values equal to the
  terminal POST readiness values.
- The modal owner against the existing caption frame identity and both
  original frame capture targets.
- Exact sequence chronology and input/action timestamps within the original
  deadline. Final replay also requires both completed action receipts to
  precede the preparation's recorded finish.
- Reversible PRE PNG encodings of the last raw in the already equal terminal
  PRE triple. Each PNG is bound to its source raw and decoded full RGB; no new
  capture or alternate sample is introduced.

Successful producer completion records verification facts. Independent replay
recomputes them from the literal sidecars and original raw evidence. Missing,
foreign, extra, reordered or failed evidence cannot be admitted as a completed
fixed preparation.

## Source closure and portable controls

`P7ShellFixedRefresh.py` is part of the ordinary build SUPPORT archive and hash
admission. The complete candidate source inventory also binds the new helper,
preflight, protocol and workflow bytes. The existing Shell preflight file and
all 201 case bodies remain byte-for-byte unchanged.

The separate new preflight contains 52 cases: five accepts and 47
expected rejections. It exercises actual extracted operations, actual
FixedPreparation and retained-data replay with synthetic OS backends. It also
executes the actual final INPUT-packing/deadline method using a fake user32
call. No application, compiler, Win32, network or complete UI qualification is
executed by these controls.

The cases cover delivery/partial cleanup/persistence failures, exact route
contexts, immutable held identity, trace overwrite and chronology, caret/full
scene/full RGB bindings, foreign PRE folders, foreign frame identities and
receipts completing after the report finish. Forged sidecar metadata is
re-hashed in the relevant cases so rejection tests semantic admission rather
than merely a stale SHA.

The new preflight is a prerequisite in `prepare_clean`, after the existing
201-case Shell checks; its report and complete log join the existing always
uploaded portable evidence. No existing Windows job, matrix, timeout, release
pin or approval flag changes in this layer. Source review and the authorized
portable executions completed; both architectures still require a fresh
complete candidate qualification.

## Actual portable execution evidence

Both commands ran exactly once in the isolated integration copy after source
approval. Complete stdout/stderr, execution intent, report identities and all
889 source-file identities before and after each command were retained. Both
commands exited zero; both stderr streams were empty and all source files
were unchanged during execution. The only subsequent change is this new
protocol's record of those results and clarification of the primary pair
counts.

| Portable result | Actual count | Report bytes | Report SHA256 |
| --- | ---: | ---: | --- |
| Fixed-refresh functions and retained-data admission | 52: 5 accepts, 47 expected rejections | 10,235 | `276d43776fb2a0693339e2cfd6e53033d81ff1e2302d354720b1caf43c67d836` |
| Unchanged complete Shell protocol controls | 201 | 19,739 | `fe7931fefa0168f54cc9f94fb38043daa780ca24de4e4df258b0438a8eefe148` |

The complete 201-case report is byte-for-byte equal to the retained previous
report from the failed-open profile-admission layer; this preserves every old
case row, not merely the count. The 52-case report explicitly records zero
product, compiler, Win32, network and complete UI qualification executions.

Tested executable source identities:

- `P7ShellFixedRefresh.py`: SHA256
  `94d4160e5f9f0ed5718fffd194746728d8d13932e9dc9bd9ab9c322eb8c0a490`.
- `P7ShellFixedRefreshPreflight.py`: SHA256
  `15006210c82cb390561aff08c417dea9e7f18317d5bf4e6c46b4e09c6bac3c55`.
- `P7ShellEnvironment.py`: SHA256
  `3848472acf01cb3a288591f3c6030c04db2fae730e93958629c7435e512e11bb`.
- Unchanged `P7ShellEnvironmentPreflight.py`: SHA256
  `82772ae9945ef045850280d4fd1e8e918e2d2a8c683b2e5c76d913783edfbe6f`.
