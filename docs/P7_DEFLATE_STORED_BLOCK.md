# Prospective stored-DEFLATE byte-copy candidate

This is an unqualified source candidate based on
`b262158942cc151bc7e8a87a53e591ad3aed1811`. Independent source review and
read-only inspection of the actual retained PNG are complete. Fresh component
and product qualification are still required. No performance benefit is claimed.
The published release remains 1.8.6.8.

## Preserved failed evidence and remaining uncertainty

Full run [49866208742](https://github.com/matedwq/JPEGSnoop/actions/runs/49866208742)
retains its x64 ownership failure. The mixed one-worker measurement reports
`REVIEW_SLOWDOWN`: median B/A 1.0660383837924414 and block median
1.04784406469639, with both repeat controls passing. Its other unresolved controls
and blocked qualification are not changed by this proposal. Earlier FAIL/REVIEW
records, including the rejected hash-accumulator experiment, remain unchanged.

The previously verified mixed PNG is 23,188 bytes with SHA256
`4e6547170eb0fd3e65082cafed1e0ec5d6855653bb2bba5346a8a04b1b20189e`.
Its encoded size alone was not treated as proof of stored DEFLATE blocks.
[Read-only inspection 49878362391](https://github.com/matedwq/JPEGSnoop/actions/runs/49878362391)
now verifies the actual retained payload from ownership artifact `17032928303`:
70,905,604 ZIP bytes, SHA256
`d2aae5928b518c2b9bc19ac48ff80276d315a9038d0fc68ed342f06d687306f4`,
all 9,223 member CRCs/hashes, 867 source bindings and exact reconstruction of all
24 mixed inputs from the nine retained validation wrappers. The PNG begins at
offset 18 in every input. Its only DEFLATE block has `BFINAL=1`, `BTYPE=0`,
`LEN=23120`, `NLEN=42415`; padding is zero and no trailing bytes remain. The
23,120 stored bytes equal independent stdlib decompression, SHA256
`936e4fd29456603147556d21afb9191f70e2ba2a25f2d67c5403388ecde188a6`.
PNG CRCs and Adler-32 `4e63f47c` pass. This proves the actual input uses the
changed path; it does not measure the path's cost or explain the entire slowdown.
The earlier per-profile diagnostic predates the accepted CRC changes.

The first read-only inspection `49875769341` remains FAIL because its script
expected a 17-byte prefix instead of the actual 18 bytes. The corrected child
`3944178ec8076f1dc5bbb7d502355a839bb05e93` changes that expectation, prints the
actual stream and updates the controller-parent guard. The parser, fixtures,
source/artifact pins and bounds are unchanged. Neither inspection launches a
product/compiler/project test or changes a qualification verdict.

## Exact production change

Only `source/native_codecs/upstream/deflate.cpp` changes in production. The
`BTYPE=0` branch already aligns the input position and reads LEN/NLEN. It now
checks the complete declared payload against the remaining bounded input view,
appends those contiguous bytes, and advances the bit position by exactly eight
times the declared length.

The LEN/NLEN check, output bound, reservation, final byte/size checks, Adler-32,
and both PNG CRC layers remain. Truncated input still fails through the existing
`bad()` exception and never returns partial pixels. The local output vector is
distinct from the input view and already has the required reserved capacity.
The general bit reader, fixed/dynamic Huffman branches, encoder, allocation and
input limits, validation results, digests, diagnostics, and fallback policy are
unchanged. This proposal does not use the rejected local hash accumulator.

The shared decoder is used by PNG, APNG through PNG, and both TIFF decode
implementations. The separate PSD prefix decoder is unchanged. Qualification
must cover those shared callers, not only the motivating PNG.

| Object | Bytes | SHA256 |
|---|---:|---|
| Original DEFLATE source | 11899 | `576aa05751e8bdfa678018a46f82e6e04442dec04c71c505334d1139b9907760` |
| Candidate DEFLATE source | 12104 | `a7bb21e11cff5ce6e4dabf63f039bb744d70607570f58c2a44e890eaacda6188` |
| Exact local patch | 972 | `d46d387dd8d2654e8d372cb65effed2cfc536d3bfadca5f7c45e2b54a9d0bc38` |
| Candidate provenance manifest | 49884 | `cd056b0a62dfaad19ff6804f7975277cb0c17b65aa1d59c887e55bad1f284405` |

## Provenance and admission

The original source snapshot is literal upstream content. The new patch records
only the stored-block change. Only the DEFLATE row of the current provenance
manifest changes: its local hash, local patch path, and original snapshot path.
The upstream repository, commit, original blob hash, original source hash, all
other rows, and earlier patches remain exact.

Current ownership and component admission require the exact new hashes; an
unknown revision or another modified source remains an error. The historical
106-file component baseline and all old public pins remain unchanged. The
current route identifies six declared baseline revisions and 100 unchanged
baseline entries, with four explicit provenance support files. It does not
reuse a historical PASS for changed production bytes.

The P51 driver must recognize exactly two current local upstream patches
(PNG and DEFLATE), in addition to the two historical portability adaptations.
Its original vectors, compile flags, execution, and result checks remain.
The default historical route remains strict. P8 adds only the DEFLATE original
snapshot and patch to its explicit notices list so that the clean source package
contains the provenance referenced by its manifest.

## Verification state

### Initial preparation, before the fourth complete run

Initial source preparation verified all fetched bytes against the exact parent
Git blob identities, preserved the original snapshot, checked the single
production hunk and recorded immutable draft identities. At that checkpoint
the workspace was offline and this candidate had not yet been compiled,
executed or measured. That is a historical preparation statement.

Existing DEFLATE stored/fixed/dynamic/adaptive, empty, boundary, truncation,
LEN/NLEN and checksum vectors were retained byte-for-byte. The production patch
did not change thresholds, workloads, build flags, retry policy or old verdicts.

### Fourth complete run and focused PSD correction

Full run [49881042943](https://github.com/matedwq/JPEGSnoop/actions/runs/49881042943)
at `6a1120d8450ddd5f404ed5cfab4a6072c38a32d2` executed the compiler,
component and Windows product workflows. Its final result remains FAILURE;
ownership qualification is BLOCKED.

The original portable codec artifact was independently inspected in
[49887642675](https://github.com/matedwq/JPEGSnoop/actions/runs/49887642675):
all 424 ZIP members' CRC/SHA, 871 source identities and 678 tested-source
identities were verified. P51/P52 passed, then P53 stopped at its unchanged
derivation-source assertion before its own compile. The exact 921-byte P53
failure log has SHA256
`bd74de20a7305ca4b51527c23cd65f6f30ef5a59746f35ad4b4f1a2e233143ea`.

The PSD decoder is unchanged and still derives from the original DEFLATE
snapshot. Its driver had incorrectly derived the expected PSD prefix from
the newly changed general decoder. The correction selects the already
admitted original snapshot in current-codec mode and preserves the strict
historical path in historical mode. No PSD production bytes, vectors, limits
or provenance checks are weakened.

The corrected existing PSD suite and self-replay passed the focused Linux
UBSan run [49885316023](https://github.com/matedwq/JPEGSnoop/actions/runs/49885316023)
at `17e6a9d2fe9ffccd613db37e9640a8c5acd35e73`. This qualifies that correction
only; it does not fill missing same-source final gates.

The fourth run passed its primary mixed one-worker timings, but both mandatory
fixed-48 confirmations were below the required reference duration, and AMD64
also failed candidate repeat control. Those failures are preserved. Comparing
different hosted machines does not establish a causal performance benefit from
this DEFLATE change or explain the AMD64 variance.

The separately reviewed FIXED96_V2 measurement design and its 33 passing
portable guards are recorded in [P7_MIXED_LONG_V2_ADOPTION.md](P7_MIXED_LONG_V2_ADOPTION.md)
and [P7_FOURTH_FINAL_RUN.md](P7_FOURTH_FINAL_RUN.md). Its first actual runtime
results must come from the next complete candidate. It is not a retroactive
extension or acceptance of fixed-48 results.

### Remaining qualification

The composed candidate must pass the existing portable/Windows component
suite, complete Result/Coverage/diagnostic comparisons, exact ownership/output
and current performance qualification on AMD64 and ARM64, followed by all
final same-source gates. The workspace remains offline; hosted execution and
retained evidence are distinguished from unavailable local execution.
Main and Latest Stable remain 1.8.6.8. No full qualification or performance
improvement is claimed by this ledger.
