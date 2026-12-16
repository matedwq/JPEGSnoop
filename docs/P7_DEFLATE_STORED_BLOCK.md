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

Preparation verifies full fetched source bytes against the exact parent Git
blob identities, preserves the original snapshot, checks the single production
hunk, and records immutable draft identities. The workspace is offline: no
compiler, codec tests, Windows processes, or performance measurements have run
for this candidate.

Existing DEFLATE stored/fixed/dynamic/adaptive, empty, boundary, truncation,
LEN/NLEN, and checksum vectors remain byte-identical. Before qualification the actual
candidate must pass the existing portable codec/component suite, full
Result/Coverage/diagnostic comparisons, and fresh Windows ownership/output and
performance qualification on x64 and ARM64, followed by final same-source gates.
No threshold, workload, build flag, retry policy, or previous verdict changes.
