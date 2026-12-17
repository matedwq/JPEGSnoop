# Prospective startup MRU output contract

**Isolated source layer: portable validation completed before a fresh full
Windows qualification.**

This document records the isolated MRU-output layer and its portable result.
The combined candidate also includes the separately described
[uniform preparation scope](P7_UNIFORM_SHELL_PREPARATION.md) and
[fixed F5 input](P7_FIXED_SHELL_REFRESH.md). Their changes do not promote any
old diagnostic result into a pass under this new MRU-output contract.

Base source: 0ea8d4f1aacf4ede9d0d76a0b44e71b88156ffda.
Base tree: 6fea73e6283cb9074a65166f165d3b9d4ae674a7.
The prospective source changes are tests/P7ShellEnvironment.py,
tests/P7ShellEnvironmentPreflight.py, and this protocol.

This explicitly replaces one startup invariant. The old rule required all
folder-view values to equal the cold seed throughout each hot process.
The new rule retains identical complete declared inputs, but treats one
existing history value as a checked output. It does not claim that all
registry predicates are unchanged.

## Retained failure

Sixth full run 49965373458 remains failed. ARM ordinary UI job 154018170727
stopped during the first original hot startup role. Its primary failure was
the strict full-RGB comparison of the two fixed preparatory Opens. Cleanup
separately found one raw registry change:

| Value | Cold seed / before / start | After application / restored COMMON |
|---|---|---|
| Root BagMRU/MRUListEx, REG_BINARY | 0000000001000000ffffffff | 0100000000000000ffffffff |

All other recorded registry fields, including Bags settings, were equal.
The held cleanup exit code was 1 after the observation failure; this was not
a normal completed observation. That endpoint therefore does not establish
a normal-exit output oracle. The old source saved the post-preparation
registry packet only after the RGB assertion, so that packet is absent.

Literal evidence bundle: Git blob 8b6b55ca5d32d2c3a8d29af3504d94d750fc142c,
bound to source 0ea8d4f, run 49965373458 and artifact 17075869777.
The writer and mutation time are unproved. The MRU change does not establish
the cause of the thumbnail layout difference. The separate fixed layout
roundtrip diagnostic keeps the old read-only MRU policy.

## Exact ownership

The only newly writable location is the already existing binary value:

    HKCU\Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\BagMRU
        MRUListEx  (REG_BINARY)

Ownership begins at the immutable, durably linked cold seed after the four
existing cold/preparation roles have normal held-handle joins. It ends by
restoring that same value. It does not begin at the host's pre-cold state
and does not undo product cold history.

No key is created, deleted or recreated. Presence, exact name and binary
type must already match. No value deletion or type change is allowed.
Bags and all other BagMRU keys/values remain read only. COMMON keeps its
existing independent reconciliation contract.

The declared representation is a nonempty list of unique little-endian
32-bit IDs followed by exactly one terminal 0xffffffff. Its IDs must match
the existing numeric root entries and their existing child keys. Outputs
must retain presence, spelling, type, length, exact IDs and sentinel; only
their order may differ.

This is an explicit fixture admission rule, not a claim of a documented
Microsoft Shell storage contract. Set membership only rejects added,
missing or duplicate IDs. Raw bytes are never sorted for equality.

## Fixed route and state checks

The existing order remains original/control-a, native/control-a,
original/control-b, native/control-b. Cold history, application starts,
actions, two fixed Open/Cancel preparations per hot process, and UI states
remain. No Opens, retries, adaptive warmups, sample exclusions, masks,
tolerances, or deadline extensions are added.

The 60-second preparation, 600-second desktop phase and 630-second outer
wait remain. Registry operations use the existing bounded snapshot/restore
limits without extending those surrounding deadlines.

| Checkpoint | COMMON | Other VIEWS fields | Owned raw MRU |
|---|---|---|---|
| Before a hot role | Existing recorded-input contract | Exact cold seed | Exact cold seed |
| Start, before creation | Exact cold seed | Exact cold seed | Exact cold seed |
| After two preparatory Opens | Retained dynamic output | Exact cold seed | Admitted permutation output |
| After application death | Retained dynamic output | Exact cold seed | Admitted permutation output |
| After local cleanup | Exact cold seed | Exact cold seed | Exact cold seed |

The complete post-preparation packet is now saved before the unchanged
strict repeated-Open comparator. A failed comparison still fails the role.
Every subsequent process receives the immutable cold seed. An observed
output never replaces it. Failure remains sticky; cleanup cannot authorize
another role after a failed observation.

## Two mandatory full-output matrices

At each of two checkpoints, compare complete VIEWS trees for all four
hot roles: post-preparation against post-preparation, and after-app against
after-app. Each matrix contains all six unordered pairs: original A/A,
native B/B and four A/B pairs. All twelve comparisons include the literal
MRU bytes, type, spelling and presence, plus every other VIEWS field.
COMMON remains dynamic under its existing recorded-output/restore contract.

The two different checkpoints need not equal each other, since they follow
different fixed action prefixes. All roles must agree at each checkpoint.
A valid permutation that differs between roles fails. Any other VIEWS
change fails even if all roles made it. Missing, reordered, failed or
incomplete observations cannot satisfy the matrix.

The first original output is one member of this predeclared differential
oracle. It is not a learned input, an outcome-selected run or a promotion
of an old failed artifact. Canonical state is accepted only after these
matrices and every prior full-RGB/control A/A, B/B, A/B, preparation,
source, process and cleanup gate passes.

## Restore and failure behavior

Registry.restore_startup_mru is a dedicated single-value operation. The
general COMMON restore method is unchanged. It validates target and
current trees, requires fresh reads to equal the supplied current tree,
and saves the exact before/target/expected-after/operation journal before
zero or one setter. The operation log has exactly zero or one event.
The complete expected-after BagMRU tree differs only at the owned value.

An absent key/value, changed type, malformed value or unexpected ID set
fails before a setter. A successful setter with incorrect readback fails.
A failed setter is not promoted even if later bytes happen to match.

StartupRole.__exit__ first proves death through the original held process
handle. It retains the after-app packet, then independently attempts
COMMON and MRU restoration. A COMMON failure or evidence-write failure
cannot skip the MRU attempt after proved death. MRU failure cannot skip
COMMON. Primary observation and cleanup errors are separate. Live or
unproved processes permit no MRU write.

The parent fallback requires the actual runner's held-handle death,
actual desktop cleanup with zero owned children, and the immutable
seed/admission/four cold receipt bindings. Missing, incomplete or changed
seed evidence cannot provide a target. Normal closure is a journalled
no-op. Parent-observed drift remains FAIL even if safely restored.
Recovery never upgrades the phase outcome.

The existing outer host cleanup still restores COMMON. There is no claim
to restore host pre-cold MRU, undo cold product history, or reset Shell
caches. The six later Role mode bodies remain literal.

## Independent replay and limits

Replay binds each actual restore journal to its after-app input and
cold-seed target, checks operations/events/readbacks, and binds all stage
packets to their role receipt. Both matrices are reconstructed from full
packets. Successful parent closure must be the verified no-drift no-op.

The shared-input claim concerns the complete declared registry
representation, files, profile and action route. Key write times,
security metadata, live Shell memory, external writers and internal caches
are not reset or proved equal. Fresh matching reads are not atomic CAS.
Complete UI/control/pixel checks therefore remain mandatory.

Microsoft documents [RegSetValueExW](https://learn.microsoft.com/en-us/windows/win32/api/winreg/nf-winreg-regsetvalueexw)
as setting one value's type and data. This supports the bounded raw write,
not a claim that Shell caches reload it. No flush or broadcast is added;
registry writes are visible without
[RegFlushKey](https://learn.microsoft.com/en-us/windows/win32/api/winreg/nf-winreg-regflushkey).

## Portable validation completed

One existing portable preflight invocation returned
PASS_PORTABLE_PROTOCOL_ONLY: **163 cases = 125 retained + 38 new**.
The new cases comprise 4 positive and 34 expected rejection cases.
The retained startup synthetic fixtures gained an admitted MRU value and
journal marker; their checks were not removed.

New controls call actual validators, matrices, journals, contexts and
fallback functions. Only the Win32 storage/process boundary is synthetic.
They cover raw permutation disagreements, foreign fields, missing roles,
journal forgeries, setter/readback errors, independent cleanup, retention
failure, missing drain, damaged seed/receipt pins and recovery that stays
FAIL. No product, compiler, GUI, real registry or Windows API ran.

Report: _mru_preflight/preflight.json, 15,494 bytes,
SHA256 7d1fe710ce6700b872015d7f3bcf14a27f38a6cece9ed20008997fe3d4799103.
This isolated portable result does not establish Windows efficacy or full
ordinary UI qualification. The combined candidate requires its own fresh
full run; that later evidence supplies its verdict.
