# P6: fixed runtime and increment-policy diagnostic

Status: **IMPLEMENTATION DRAFT / WINDOWS NOT RUN / DIAGNOSTIC_ONLY / UNRESOLVED**.
`release_ready=false` and `profile_adoption=false` for every outcome. This is a
support-only experiment, not a change to production source, release acceptance,
PGO adoption, or an existing failed run. Publication and execution require the
root's review of this separate six-file draft.

## Why this experiment is separate

The second complete final attempt, run 49807169918, failed in the first x64 P6
ordinary training route after 900 seconds. Later retained-executable observation
and the width/PATH matrix did not establish the old full-P6 loaded runtime.
Ordinary P6 calls `install_profiler`, which copies the first x64 candidate of an
unsorted VCToolsInstallDir traversal plus PATH and later removes the copy. Its
old evidence did not retain the chosen DLL path/hash or loaded-module identity.

Matrix run 49842764840 failed before product execution at a sampler warning
promoted by unchanged `/WX`. The identifier-only correction produced run
49845907404. That run retained actual observations of all four width/PATH cells
but remained FAILED: counter32-path slot 0 returned module-snapshot Win32 24,
then 59 complete slots were retained. The other cells retained 60 complete
slots each. No role completed Batch; all last observed titles were 0/129.

Independent replay checked 717 full code-region reads and 1,418 contexts, actual
runtime identities and cleanup. The four cells used the same onecore PGORT,
51,200 bytes, version 14.52.37029.0, SHA-256
`cadf6d5518a6353ec3cdb538daaba2325c11e53e632e9ebf2a930d8efd52c9d3`.
All sampled regions matched the sealed code. There were zero instruction-start
hits and 159 post-PC matches. Five derived post-PC addresses would cross a
64-byte boundary for an eight-byte access; execution of those preceding
instructions was not proved. No split-lock cause is claimed.

The retained ordinary desktop PGORT was a different file: 48,952 bytes,
SHA-256 `6086970f8634a2327fe56a07c5e3fc0a0c9c607c5b9da661a127d90288f9fc35`.
Those historical DLL identities describe that runner only. This new experiment
records the actual two installed files and verifies what each process loads.
All earlier failed verdicts and raw evidence remain unchanged.

## Fixed cells and unchanged product bytes

Private product source is exactly commit
`94077311ba485d235407f681093cbe6f2c3679c4`, tree
`eddefe7c833a24730cadf940bc1eb373d1c6f21b`.
The support base is `bc6a4f966e66da68e69562c986a71256b483bdb4`.
The old eleven diagnostic support files, ordinary P6 and desktop runner are
identity-pinned and unchanged.

| Fixed execution order | Linked binary | Requested GENPROFILE | DLL kind |
|---|---|---|---|
| exact-desktop | exact | EXACT,COUNTER32,PATH,TRACKEH | desktop |
| exact-onecore | exact, identical bytes | EXACT,COUNTER32,PATH,TRACKEH | onecore |
| noexact-desktop | noexact | NOEXACT,COUNTER32,PATH,TRACKEH | desktop |
| noexact-onecore | noexact, identical bytes | NOEXACT,COUNTER32,PATH,TRACKEH | onecore |

There is one common compilation and exactly two relinks. The unchanged product
CMake contributes no profiling option; an external wrapper contributes one
declared GENPROFILE option and one unique PGD path per link. The compiler
commands and all real object/library/resource inputs must remain byte-identical
before and after both links. Literal Ninja and actual linker commands, response
files, maps, dependencies, PGDs, disassembly and linked-file manifests are kept.
Normalization allows only the declared GENPROFILE policy/PGD differences and
the two already specified CMake transcript formatting details; other paths,
flags or arguments fail. The four role copies must literally equal their two
linked origins, including EXE, map and every static region.

All linked outputs, four role descriptors, generated header, sampler EXE,
runtime identities and input/source bindings are sealed before any product
process. No reconfigure or relink occurs after that seal.

## Explicit runtime selection

Only these two paths beneath the actual VCToolsInstallDir are permitted:

- `bin/Hostx64/x64/pgort140.dll`
- `bin/Hostx64/x64/onecore/pgort140.dll`

There is no recursive search, PATH lookup, sorted-first choice or fallback.
Both x64 PEs, resolved paths, sizes, SHA-256 hashes and numeric versions are
recorded before launch. The selected DLL is copied into each role's executable
directory. Its actual loaded path/hash/version must match that cell's explicit
choice. Original installed files and retained copies are rechecked after the
experiment. Missing files, wrong identities or a different loaded path remain
diagnostic errors. If the two installed files happen to have identical bytes,
the report explicitly retains that fact; it does not invent a runtime contrast.

The controller also records actual compiler/linker/dumpbin file identities,
toolchain version, OS and CPU metadata. The artifact-download token is removed
before any desktop observer, product or sampler process starts.

## Decoded candidates, not invented counter semantics

Three fixed map/.pdata-owned regions remain: VideoRecovery, CameraRawRecovery
and HeifAvifRecovery `CarveFile`, each at most 32,768 bytes. Capstone 5.0.7 must
decode the complete static region. It describes direct memory `INC` and memory
`ADD` of immediate 1, retaining actual lock-prefix presence, operand width,
base/index/scale/displacement, instruction bytes and local incoming branches.
Supported operand widths are four/eight bytes and addresses use decoded x64
register or RIP-relative forms. Unsupported candidate address/width forms fail
before launch. Other instructions remain in the complete disassembly and are
not silently assigned fabricated increment operands.

Both locked and unlocked operations are labelled
`decoded_memory_increment_candidate`, with `counter_semantics_proved=false`.
An ordinary source increment can also match that description. Absence of LOCK
does not identify a PGO counter. The generated header carries sealed width and
lock metadata; the sampler does not infer either from the requested flag.

`known_instruction_start` and `known_post_instruction_pc` remain separate.
Post-PC never proves the preceding instruction executed. Any derived address
uses only saved registers and individually verified instruction bytes; it is
not a read of counter contents. The sampler reads only the three sealed code
regions, at most 15 instruction bytes for a matching PC, and the existing
eight-byte image-owned PogoRuntimeVector slot. It never follows that slot's
value or reads heap/counter/stack data. Live mismatch is retained explicitly,
not rewritten as the requested instruction width or atomicity.

## Two bounded module-snapshot attempts

Each original 1 Hz slot permits at most two CreateToolhelp32Snapshot calls for
the owned process's module list. A second call is permitted only when the first
returned INVALID_HANDLE_VALUE with exact ERROR_BAD_LENGTH (24). Each actual
call records its result/error/handle, begin/end ticks, flags and creation-handle
ownership. Both records remain even when the second succeeds.

Before each call, the sampler rechecks the original process identity,
process/stop state, current slot deadline and global 60-second deadline. There
is no sleep, extra time slot, catch-up observation or deadline extension.
Expired gates produce an explicit skipped/partial record. A second failure is
a slot error. Other errors and Module32First/Next failures do not trigger a
retry. Module rows and the loaded-runtime row identify the successful attempt
that supplied them. Replay checks that complete chain, including failure and
skip ordering. An outer pre-Modules gate can legitimately produce a partial
slot before any attempt exists; a late successful snapshot can similarly end
the slot before enumeration begins.

The thread suspension region, aligned CONTEXT, seventeen register values,
creation-handle/PID checks, guaranteed ResumeThread and fixed code-read limits
remain unchanged. If resume cannot be proved, the target must terminate and
join before the sampler can be stopped. Cleanup never claims success from a
parent-only termination.

## Observation and replay boundaries

Each cell runs once on the exact retained 130 physical / 129 active JPEG inputs,
worker count 1, formats `*`, recursive traversal, repair off. The product budget
remains at most 60 seconds measured from before launch; it includes startup and
Batch setup. The desktop/outer/sampler/process bounds are unchanged. No corpus
is re-encoded. The ordinary GUI lifecycle is AST-checked against the previously
observed controller, allowing only the fixed role/seal/runtime job adapters.

All observations, module attempts, instruction bytes, contexts, lifecycle
attempts, complete/partial reports, exports and profile-data bytes are retained.
Replay requires exact source-before/source-after, the private source archive,
input identities, both actual links, four literal copies, generated header and
sampler chain, actual loaded DLL identity, role/output manifests, owned-process
creation/exit proof, zero descendants, desktop restoration and application
profile restoration. Errors stay in the result. A binding replay can verify a
failed experiment; it cannot promote its observed verdict.

There are no repeated performance samples or confidence bounds here. A single
fixed observation per cell cannot qualify throughput. NOEXACT may lose
concurrent profiling updates even with one Batch worker; its profiles are never
adopted. There is no USEPROFILE, merge, new product selection, release packaging
or weakening of ordinary P6/functional/holdout tests. Every result remains
DIAGNOSTIC_ONLY / UNRESOLVED, release_ready=false, profile_adoption=false.

## Primary documentation

- Microsoft defines EXACT as interlocked probe increments and NOEXACT as
  unprotected increments; NOEXACT is the documented default. Counter width and
  PATH are independent options:
  <https://learn.microsoft.com/en-us/cpp/build/reference/genprofile-fastgenprofile-generate-profiling-instrumented-build?view=msvc-170>
- Microsoft documents ERROR_BAD_LENGTH for module snapshots and recommends
  retrying. This experiment deliberately bounds that advice to two attempts
  within one unchanged slot; it does not assert why the prior call failed:
  <https://learn.microsoft.com/en-us/windows/win32/api/tlhelp32/nf-tlhelp32-createtoolhelp32snapshot>

The implementation is currently an unexecuted draft. Focused portable guards
may test schemas and rejected inputs; they are not Windows or product evidence.
