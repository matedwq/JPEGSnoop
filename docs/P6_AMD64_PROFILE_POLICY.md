# AMD64 training increment policy for the next complete candidate

This is a prospective build-policy correction, not a passed P6 experiment or
permission to reuse a diagnostic profile. The previous final run and the
runtime diagnostic retain their original failed results.

## Observed boundary

The fixed [runtime/atomicity diagnostic 49856046416](https://github.com/matedwq/JPEGSnoop/actions/runs/49856046416)
compiled the unchanged product source `94077311ba485d235407f681093cbe6f2c3679c4`
once and linked EXACT and NOEXACT instrumented variants from the same objects.
Each linked EXE was then observed once with the explicitly identified desktop
and onecore profiler DLL. COUNTER32, PATH, TRACKEH, the 129 active inputs,
one worker and the 60-second observation bound were fixed.

| Fixed role | Retained observation | Reports / exports | Observed completion from launch |
| --- | --- | --- | --- |
| EXACT, desktop DLL | Fixed budget reached | 21 / 84, incomplete | None within 60 seconds |
| EXACT, onecore DLL | Fixed budget reached | 21 / 84, incomplete | None within 60 seconds |
| NOEXACT, desktop DLL | Ordinary completion and exit code 0 | 129 / 512 | 6.6277615 seconds |
| NOEXACT, onecore DLL | Ordinary completion and exit code 0 | 129 / 512 | 6.5549867 seconds |

These are bounded diagnostic observations, not a product speedup estimate or
proof of a specific processor, operating-system or compiler defect. The
one-worker comparison does not establish exact counter totals with 128 workers.

The diagnostic as a whole remains `DIAGNOSTIC_ERROR`: its strict replay rejects
the zero final exit FILETIME retained for EXACT/onecore. The controller had
marked that field valid after `Popen.wait()` while watchdog and cleanup could
both request termination. The exact interleaving was not retained; no specific
race is claimed as proved. Subsequent desktop cleanup reports no remaining
descendants. This later observation does not repair the invalid early exit
readback, and the failed assertion is not removed or waived.

Artifact `17026669404` is 735,654,044 bytes with SHA-256
`12afa49b5e01d677651f0c42f2253484ab673f3a24a40923824b8d7d3663ecd5`.
The separate [read-only transfer 49860538709](https://github.com/matedwq/JPEGSnoop/actions/runs/49860538709)
verifies that full identity and every ZIP CRC before splitting the same bytes.
No product was rerun by that transfer.

## Proposed production build policy

For a verified AMD64 compiler target, only the INSTRUMENT link changes from
`/GENPROFILE:EXACT,COUNTER32,PGD=...` to
`/GENPROFILE:NOEXACT,COUNTER32,PGD=...`.
The verified ARM64 target retains EXACT. Ambiguous or unsupported target
classification is rejected. The OFF and USE links, compiled objects, runtime
selection helper, application sources, resources and ordinary GUI route keep
their existing behavior.

[Microsoft documents](https://learn.microsoft.com/en-us/cpp/build/reference/genprofile-fastgenprofile-generate-profiling-instrumented-build?view=msvc-170)
EXACT as interlocked probe increments and NOEXACT as unprotected increments;
NOEXACT is the default increment policy. With concurrent workers, increments
can be lost. The collected counts are therefore optimization hints, not an
exact accounting of application work. PATH and TRACKEH retain the GENPROFILE
defaults. This change does not use FASTGENPROFILE or disable either feature.

The P6 report records the architecture-specific increment policy and whether
the probe increments are thread-safe. Both the build controller and independent
replay check the full profiling switches in the declared Ninja/RSP commands and
the actual product linker commands. The increment policy, COUNTER32 and exact
PGD path must match; bare switches, trailing options and contradictory modes
fail. A missing actual linker command also fails.

## Required new qualification

A new complete P6 experiment must compile the exact composed candidate and
collect fresh profiles through all four ordinary GUI training modes: JPEG at
one worker, JPEG at 128 workers, JPEG repair at four workers and mixed repair at
four workers. Diagnostic PGC/PGD files are never copied, merged or adopted.

The 900-second training limit, profile merge/use evidence and reported counter
headroom checks remain mandatory. The profile cannot qualify from training
completion alone. Disjoint holdout inputs, exact outputs and reports, unchanged
resources and ordinary imports, static CRT, identical compile/link inputs,
balanced timing and repeat controls, memory limits and all size budgets remain
required. No timing sample is discarded, repeated until favorable or substituted.

The unchanged selection rule may select the fresh PGO EXE only if it passes
the existing speed and size criteria with a measured benefit. Otherwise the
fresh LTCG EXE remains the possible selection after a completed experiment.
Training failure still prevents either selection. Both actual selected EXEs
must subsequently pass the complete functional/UI and same-source final gates.

Current state: draft policy prepared locally; fresh Windows P6 not yet run.
Portable validation passes 13 positive cases and 26 expected rejections,
including altered actual-link-only evidence. The initial preflight had 23
negative cases; a focused follow-up added adjacent partial quotes and two
hyphen-prefixed contradictory switches after source review. No Windows or
product run was used for either check. The retained ARM64 commands for all
three modes also pass the parser's format check; this does not reclassify any
historical qualification. Existing fixture and timing negative controls pass,
and the eight fixture/observation/invocation/comparison/timing-verdict functions
are unchanged by AST comparison.
