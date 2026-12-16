# Fixed prospective caret environment diagnostic

Status when this plan was frozen: **UNPUBLISHED DRAFT; no Windows/product execution and no runtime result for this proposal.** This document fixes the work before observation. The scope is `SOURCE_AND_MEASUREMENT_SCOPE_DIAGNOSTIC_ONLY`, with `release_ready=false`. Nothing in this experiment changes a historical verdict, admits a Stable release, or qualifies the complete 18-mode ordinary UI cohort.

## Evidence and question

Fourth full run [49881042943](https://github.com/matedwq/JPEGSnoop/actions/runs/49881042943) uses source `6a1120d8450ddd5f404ed5cfab4a6072c38a32d2`, tree `b58c5b20957e89604f33ff17404831a78bc77ccf`. Its ordinary ARM64 original/MFC active-drop Stop observation failed the existing external capture assertion: the actual caret interval changed from `4294967295` to `530` between the two readings around a complete desktop capture. The retained reader [49897133393](https://github.com/matedwq/JPEGSnoop/actions/runs/49897133393) established the failure at sequence 22 during the after-drop observation. The native role completed its actual Stop route. These facts do not identify the writer or establish a product regression.

The existing ordinary controller already requests INFINITE before launching each original/native pair and before each capture. Repeating a capture, hiding a caret, changing a pixel, weakening the before/after interval assertion, or claiming that the original failed role passed would not answer the question.

The proposed change is an explicitly owned test environment: preserve the exact existing `HKCU\\Control Panel\\Desktop\\CaretBlinkTime` value, then for the persistent treatment write the UTF-16LE `REG_SZ "-1\\0"` bytes and request runtime INFINITE. The registry representation is an **empirical proposal**. No primary Microsoft storage contract for this particular value/representation has been established, and the experiment does not attribute the historical reset to RichEdit or any other module.

Microsoft documents the shared user preference and INFINITE behavior in [SetCaretBlinkTime](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setcaretblinktime) and [GetCaretBlinkTime](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getcaretblinktime). The raw-string admission follows the different read/write contracts of [RegQueryValueExW](https://learn.microsoft.com/en-us/windows/win32/api/winreg/nf-winreg-regqueryvalueexw) and [RegSetValueExW](https://learn.microsoft.com/en-us/windows/win32/api/winreg/nf-winreg-regsetvalueexw); no terminator is silently appended to a host snapshot.

## Fixed schedule and retained products

Each architecture executes exactly this prospective schedule, unless a required admission, unknown failure or cleanup proof blocks further work:

| Phase | Environment | Actual ordinary product order |
|---|---|---|
| R | Runtime-only INFINITE; no explicit prelaunch registry write | Original once, native once |
| P | Exact persistent target plus runtime INFINITE | Original once, native once |

There are two phases and four planned product launches per architecture, eight planned launches across the two architectures. There are no retry, adaptive repetition, extra warm-up product, expanded UI mode, or post-result schedule extension. Each phase invokes the unchanged `P44NativeProductGui.observe_pair(..., 96, "active-drop-stop")` through the existing `P7OrdinaryProductUi.py --observe-pair` entry point and the actual retained desktop runner.

The desktop phase deadline remains 600 seconds. The enclosing wait/forced-cleanup bounds are the existing 630/15 seconds from the reviewed Shell owner. The native workflow job has a 45-minute infrastructure bound for downloads, both prescribed phases, verification and upload; it does not lengthen a product phase.

Both complete original source artifacts are pinned before any product launch:

| Architecture | Artifact / producer job | ZIP bytes | ZIP SHA-256 |
|---|---|---:|---|
| x64 | `17040944910` / `153728999333` | 871290097 | `69d6c7402982bedf96b07781793611d1875f586744186022f2051ca18e32ad06` |
| ARM64 | `17044387178` / `153728999199` | 946570987 | `35eca0378961b5bd1e33cd545d4bd8f8e4f8f4a805754ec73abbc82adf1ada0a` |

The producer is run `49881042943`, attempt 1, source/tree above. Its failed job status is retained. The exact selected native products are:

| Architecture / selected mode | Bytes | EXE SHA-256 |
|---|---:|---|
| x64 / LTCG | 2448896 | `1a4f514618cdb0a250e09e08cd40ad285163999f38bac72d9c764d35c4cd6137` |
| ARM64 / fresh PGO | 2358784 | `13bfda3f6f5707a3a10f5e5980c9162a4fc3766f5898ff400b2cb11cc783134f` |

The original/MFC executable is read from the pinned artifact's `build.json` and checked against its actual bytes, native PE machine and complete 1.8.6.9 version resource. Its provenance is the frozen `a3b71686340c479512bf4e1a47ba5fc873fcc6d7` source plus the two already-declared version-only changes. Every member of the preserved source tar is checked against the frozen source manifest and Git blob; the header/resource substitutions are reversed exactly for that proof. The native product, desktop runner and file-drop source are also checked against their actual retained build identities, including final readback after observation. No executable is rebuilt.

The whole original ZIP is downloaded once per architecture and verified by API identity, exact byte count and SHA-256. Its full central directory is checked for bounded safe unique member names, formats and sizes. Only the nine required build/selection/EXE/source-provenance members are extracted, with exact selected CRC and SHA checks. **This is not an all-member CRC claim.** The large original ZIP is not uploaded a second time. Independent Linux replay rehashes all selected inputs and all new retained evidence; it reports the old whole-ZIP check as the native transfer receipt rather than claiming to have reread an omitted ZIP.

## One-value ownership and restoration

`P7CaretEnvironment.py` is a separate explicit owner. It does not modify or enlarge `P7ShellEnvironment.py`'s ComDlg32 ownership. The focused experiment does not claim to restore the whole Shell registry/cache.

The existing native-view key must already exist and must not be a registry symbolic link. No key is created or deleted, and there is no broadcast. Only the single named value may be written/deleted. The snapshot preserves presence, registry type and exact raw bytes, with a 256-byte cap, plus the actual nonzero runtime interval. An absent value is supported and restored by deleting only that value. Unsupported types or unterminated/odd-length string representations are rejected before mutation; the saved baseline is not normalized.

For both R and P, the new outer owner retains raw snapshots immediately before and after its own single prelaunch runtime setter. The unchanged inner `observe_pair` performs its existing prelaunch setter and eventual restore as well. The outer receipt does not pretend to instrument a registry read inside that inner setter or inside a product.

Before each phase the owner records the actual treatment. After the phase it requires the original held desktop-runner handle to be joined, with matching PID/creation FILETIME before and after, the actual exit status, and the existing parser's zero-descendant and restored-desktop proof. Only then may restoration begin. A missing/throwing/invalid proof blocks all cleanup getters/setters and records the failed cleanup.

Restoration attempts runtime once and then exact raw value restoration independently. A failed runtime setter does not prevent the independent raw-value attempt. Both failures are retained; neither a later matching readback nor a successful second operation turns a failed cleanup into PASS. The final raw value and runtime must equal the baseline exactly. R's original host baseline is required again before P is admitted. The controller is the owner across both fixed phases; each phase restores its snapshot only after its own real drain.

The existing per-role product-profile and default-directory cleanup remain required. The diagnostic uses only the process-identity and desktop-cleanup capabilities of the existing Shell helper, not its full six-mode/startup cohort or ComDlg32 mutations.

## Strict observation and narrow R failure classification

Every fully OBSERVED role uses the unchanged complete `verify_scenes`, `shell.verify_captures` and `verify_batch_drop` routines. These preserve whole desktop RGB surfaces, static triplicates and PNG equality, every retained output name and payload, actual Batch progress/Stop accounting, source/database preservation, physical CF_HDROP evidence and post-join document behavior.

For a successful P phase, both roles must have normal exit 0, complete OBSERVED reports, successful desktop cleanup without forced owned termination, and all prior checks. The inherited cross-role static control-state and whole-RGB comparisons are also strict for this one mode. Dynamic progressing RGB frames and Stop completion counts/subsets are not required to be equal across roles, as in the existing gate. A scoped positive observation is never described as full UI qualification.

P additionally requires every initial pane-cycle `caret_before` and `caret_after`, every per-capture `caret_before`, and the existing inner final `caret_end` before its restoration setter, to be INFINITE. The initial pane-cycle has no setter. These extra diagnostic readbacks prevent a last-moment per-capture setter from hiding a surviving reset. Existing per-capture setter success/readback, scene owner, focus and before/after caret assertions are unchanged.

R does not have to reproduce the historical event. Its fully OBSERVED roles remain strict. The only partial result that may continue to P is the existing named `actual capture caret interval changed` assertion, bound by its literal tuple to the actual retained final raw surface, preparation, before/after scenes and owned process. No record is removed or modified to make the ordinary verifier pass. A static capture may leave its current incomplete triple; every byte and scene is retained, and only the final surface may have the failed caret interval. Completed preceding static triplicates remain exact.

The actual failure stage is retained; neither sequence 22 nor the historical progress counts are required. An after-drop classification additionally requires the already-joined actual physical drop, its output evidence, the actual pre/post progress bounds and saved after-drop log. Other exception types, secondary failure/cleanup errors, incomplete process drain, or a failed existing pixel/output condition block the experiment. The partial R role remains failed and unqualified.

If R's persistent value after its runtime setter already equals the P target, the result is `INCONCLUSIVE_NO_DISTINCT_REGISTRY_TREATMENT`. If the named race does not occur in R, it remains `INCONCLUSIVE_BASELINE_RACE_NOT_REPRODUCED`, even if P is fully observed. If a distinct R treatment exhibits the named guard and P completes every strict observation, the result is only `PROSPECTIVE_FIXTURE_OBSERVED_NOT_QUALIFIED`. No cause, storage contract, full gate or Stable acceptance follows automatically.

## Source, artifact and prospective validation scope

The new branch is `P7_Caret_Environment_Check`, with a single direct child of source `6a1120d8`. The exact six-file delta is:

- `tests/P7CaretEnvironment.py`: explicit one-value owner and portable receipt verifier.
- `tests/P7CaretEnvironmentCheck.py`: fixed retained-product orchestration and independent replay.
- `tests/P7CaretEnvironmentGuards.py`: 27 synthetic controls of the actual owner/verifier with only the Win32 constructor mocked.
- `.github/workflows/caret-environment-check.yml`: one branch-bound workflow, read-only permissions and native x64/ARM64 plus Linux replay.
- This prospective ledger.
- `tests/P44ProductBatchDrop.py`: the exact already-reviewed anchor-per-SHA replay correction, Git blob `e5b97e3ce2ce2d7cb2b65a1c149e5cf27fa35ca1`, SHA-256 `65e1cd1a47be913361381ae4e4b7bed2148ee38a0908def0dcfca0e67814e85a`.

The anchor correction was observed separately in [49897561285](https://github.com/matedwq/JPEGSnoop/actions/runs/49897561285): the real old Windows hardlink-limit failure, all corrected 2560 output names/bytes, two new physical copies and unchanged propagation of unrelated EEXIST were retained. It changes only replay materialization; it does not alter the product, capture, source fixture, output acceptance or Batch work.

The workflow first parses the exact Python source bytes with `ast.parse` and runs the 27 explicit synthetic owner guards. These are prospective checks until actually executed. They make no Windows, GUI, registry, runner, compiler or product calls. Native jobs depend on their success. The ordinary products and existing capture/helper code otherwise retain all producer source bytes; the controller binds the full 871-file producer inventory and the exact six-file diagnostic delta.

All R/P observations, partial failures, logs, original member identities, raw state and restoration journals are retained and sealed. The large working fixture trees are excluded from artifact upload only after their exact input manifests and immutable payload are retained; all original output filenames and payload blobs are preserved. A separate Linux job per architecture independently checks the same source/run/attempt, selected PE/provenance bytes, actual receipts, complete static surfaces, live evidence and output validation. No failed producer, partial R role or inconclusive outcome is promoted by replay.

There has been no test or product execution for this proposal at drafting time. The old fourth full run and its ordinary failures remain unchanged. Any eventual final integration and fifth full qualification require separate review and fresh evidence on the selected actual products.
