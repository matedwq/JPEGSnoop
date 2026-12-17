# Ordinary desktop captures with a dynamic batch report

## Evidence and correction

This is a prospective correction to the final external-desktop test oracle.
It does not change product behavior or turn the sixth failed run into a pass.
The previous source was `0ea8d4f1aacf4ede9d0d76a0b44e71b88156ffda`.
Its [sixth full run](https://github.com/matedwq/JPEGSnoop/actions/runs/49965373458)
remains FAIL. The [selected-evidence reader](https://github.com/matedwq/JPEGSnoop/actions/runs/49978710008)
retained all nine failing pairs, eighteen complete PNGs, 54 full raw samples,
and eight full scenario reports without running a product or qualification.

Four of those differences are actual batch log text visible behind otherwise
equal static dialog control states. Timing fields differ after normal
completion. The Stop scenarios completed 35 and 39 inputs respectively,
each checked against its actual completed outputs. The active-drop completion
retains different coalesced progress events after both products finish all
512 inputs. These are not deterministic cross-process pixel contents.

The original P44 observer captured the target dialog's whole window. P7's
ordinary EXE adapter captures the whole desktop, including its owner window.
Applying the old static-dialog RGB rule to the new composite accidentally
made real timing and scheduling outputs an exact-pixel requirement. The
existing batch protocol already validates those dynamic outputs separately.

## Explicit surface coverage

All 18 modes and all **272 whole-desktop state pairs** remain mandatory.
All three raw samples, PNGs, control states and owned desktop scenes remain
retained for every state. Within each role, each complete three-sample RGB
sequence must still be byte-identical. Nothing is cropped, masked, rewritten,
rounded, hidden or selected according to its observed outcome.

Cross-process equality is now declared precisely:

| Surface class | Pairs | Required comparison |
| --- | ---: | --- |
| Deterministic whole desktops | 268 | Exact complete RGB plus complete control-state parity |
| Static dialogs above completed dynamic batch reports | 4 | Stable whole-desktop triples, exact foreground controls, exact static owner controls, literal report binding and existing complete batch/output validation |

The four fixed dynamic composites are:

| Mode | State | Foreground caption |
| --- | --- | --- |
| batch-complete | batch-completion-notice | JPEGsnoop |
| batch-complete | batch-reopened-after-finish | Batch Processing |
| batch-stop | batch-reopened-after-finish | Batch Processing |
| batch-drop-complete | batch-drop-completion-notice | JPEGsnoop |

**Cross-process foreground pixel parity is not claimed for these four
composites.** Their foreground control contracts still compare exactly;
their complete images and the actual RGB equality/difference result remain
in the evidence. This is an explicit coverage change, not a statement that
all old visual predicates are unchanged. An undeclared state cannot receive
the dynamic policy. The historical P44 per-window observer keeps its exact
RGB callback and receives no such reclassification.

## Fresh observation and independent replay

For each declared capture, the external adapter reads the entire actual
owner-frame state before the original three-sample capture and again after
it. These are read-only observations; the adapter does not change log text,
focus, visibility, geometry, selection or application data. The actual owner
must be visible, disabled by its modal target, and owned by the same held
product process. The target retains its exact expected caption and class.

The before/after owner states must be equal, and the sequence must contain
exactly the existing three complete captures. Each sample is bound to the
same recorded PID, target HWND, visible owner HWND, class and full rectangle
in its before/after desktop scene. All scene and raw-capture integrity checks
remain required. The existing inherited capture still verifies its full
foreground states and complete stable triple.

Replay reads the literal `batch/final.utf8` or `batch-drop/final.utf8`, checks
its actual retained hash, and requires the background RichEdit text to equal
those bytes exactly. The background status must equal the actual batch's
final status and its title must equal the scenario's expected document title.
The existing completion, live progress, Stop timing, input immutability,
export bytes, output inventory and active-drop validators still execute.

When comparing owner control metadata, only the actual report text and its
resulting first visible line are dynamic fields. Their values remain fully
retained and bound to the actual output. Every other owner control property
must compare exactly under the existing framework-class mapping. This
metadata rule performs no operation on image pixels.

Old artifacts lack the fresh owner snapshots and new support-source binding,
so replay rejects them. The source schema advances to ordinary UI v2. The
comparison report states `EXACT_STATIC_DESKTOP_RGB_AND_DYNAMIC_BATCH_COMPOSITES`.
Final UI receipts use `PASS_ORDINARY_STATIC_RGB_AND_DYNAMIC_BATCH_REPLAY` and
carry the exact 268/4/272 counts plus the absence of a foreground-pixel claim
for the four composites. The owner package preserves that explicit scope.

## Portable validation

One isolated invocation of `P7BatchCompositePreflight.py` completed
**20 controls** with exit code zero. It uses synthetic text, 2-by-2 raw images
and fake process/window observations. It checks literal log binding, stable
triples, wrong source samples, missing/foreign windows and PIDs, static
control differences, missing coverage, undeclared reclassification, and the
actual capture wrapper's failure retention. No Windows API, real desktop or
product executes. The complete existing Batch output validators are not
claimed as exercised by these focused portable controls.

This preparation remains separate from Windows execution and a new complete
same-source qualification. Automatic qualification, the owner's 125/150/200%
checks and Stable publication remain pending.
