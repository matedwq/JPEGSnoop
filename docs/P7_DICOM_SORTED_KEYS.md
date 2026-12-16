# P7 DICOM sorted-key correction

Updated 2026-12-16. The exact three-file variant is adopted into the next
composed candidate after scoped Windows verification. This is not a Stable
qualification. The complete candidate must run its own R5, ownership, fresh
profile, ordinary UI and functional gates. Owner DPI checks remain pending.

## Problem and change

The second full candidate run retained an AMD64 DICOM timing failure at a
candidate/reference ratio of 1.0511039879. The prior lookup loaded an index
and then a large tag row at every step of its binary search. The correction
searches an immutable array of 3,730 packed 32-bit keys, then returns the
original physical row index through the existing order array.

The input bounds, lower-bound search, missing-key behavior and original tag
rows are unchanged. In particular, a failed lookup does not overwrite the
caller's output index. The rows are not reordered. UID names, tag text and
wire output remain exact. The array adds 14,920 read-only bytes and has
literal static initialization, with no allocation or startup generation.

Only these production files change:

- `source/native_forensic/DicomDecoder.cpp`
- `source/native_forensic/DicomDecoder.h`
- `source/native_forensic/DicomTags.cpp`

Their exact before/after hashes, the source patch identity and the evidence
bindings are retained in [P7_DICOM_SORTED_KEYS_EVIDENCE.json](P7_DICOM_SORTED_KEYS_EVIDENCE.json).

## Frozen Windows experiment

[Run 49838403742](https://github.com/matedwq/JPEGSnoop/actions/runs/49838403742),
attempt 1, controller commit `8f250f9718958f3a2fc768bb44c489e5632ed1ba`,
completed successfully on native AMD64 and ARM64. Its Linux replay also
passed. The private A tree is the exact 860-file product source at
`94077311ba485d235407f681093cbe6f2c3679c4`; private B changes only the
three files above.

Both roles use the same actual Release MSVC compiler policy, static CRT,
`/GL` and `/LTCG`. Both declared and executed compiler commands are checked.
The original `NativeR5TablesCli.cpp` is unchanged. A separate query executable
uses the same actual forensic archive, with its bytes checked before and
after both links. No profile, architecture option or timed-caller shortcut
is introduced.

All 3,730 tag rows and 38 UID rows match the frozen wire oracle. All 7,988
queries match the independently derived answers: 3,730 hits and 4,258 misses,
including 20 out-of-range inputs. Both Windows binaries contain the one
expected 14,920-byte packed-key payload in read-only `.rdata`.

## Measurements

The balanced measurement sums the unchanged internal lookup timer across
200 complete processes per observation. One fixed warm-up BAAB block and
eight fixed measured ABBA/BAAB blocks produce 7,200 processes per architecture:
800 warm-up and 6,400 scored. Every process performs 373,000 lookups. All
observations, output checksums, process bounds and raw records are retained.

| Measurement | AMD64 | ARM64 |
| --- | ---: | ---: |
| Original parity gate, new/frozen-original median | 0.4493838684 | 0.5291427269 |
| Balanced new/immediate-reference median | 0.4515381314 | 0.5234715360 |
| Balanced median block ratio | 0.4524768537 | 0.5235611776 |
| Reference repeat spread | 1.0021316968 | 1.0016952278 |
| Candidate repeat spread | 1.0036226842 | 1.0012082194 |
| Original and balanced gates | PASS | PASS |
| Timed test EXE before | 1,072,128 bytes | 1,073,664 bytes |
| Timed test EXE after | 1,086,464 bytes | 1,088,512 bytes |
| Timed test EXE growth | 14,336 bytes | 14,848 bytes |

The balanced result is approximately 2.21 times faster on AMD64 and 1.91
times faster on ARM64 for this lookup workload. It is not an application-wide
speed claim. The unchanged 5% slowdown and repeat-spread limits pass, and
both growing binaries satisfy the predeclared positive-benefit criterion.
The final GUI EXE's size is measured separately in its complete qualification.

The full fixed protocol also includes six untimed and 17 original-parity
calls: 7,223 processes per architecture, of which 7,214 are timed, performing
2,690,822,000 timed lookups. Independent parsing verifies every call, order,
exit code, stderr record, checksum and timing bound. The exact controller
replay is byte-identical to the CI replay. No sample was removed or repeated.

## Retained evidence and decision

| Artifact | ID | Size | SHA-256 |
| --- | ---: | ---: | --- |
| AMD64 | 17020205495 | 99,705,880 bytes | `cacedf8a597646b799ddace54d2a57be600db8bed3e972b665003f8ea926c92d` |
| ARM64 | 17019731211 | 99,146,523 bytes | `4f53fb24b20a998e2cfddb74c261ad318d2d8ae8d587153eebbcf6d74abf3686` |
| Linux replay | 17020665479 | 83,599 bytes | `bdfab36ff7ec7b0614ecf76abcc28673981d753ddb6bcf8ee0fadd9a5af2c687` |

API run/head/attempt identities, every ZIP member CRC and every sealed file
identity were verified. The independent 33,907-byte audit has SHA-256
`f2c359426ddc4cac6cee94048d1953112b370705713b3bbda51a16cf2183b3e9`.
The exact 422,189-byte controller replay has SHA-256
`3983a0a2859badff74e8e2ebd2ee6cfd7915946e85f6a493977c0de7fb2f26d0`.

The original experiment records keep `production_adoption=false` and
`release_ready=false`. The separate decision recorded here adopts their
exact B production bytes for the next composed candidate. It does not change
those records or authorize release before the remaining gates pass.

Historical results remain unchanged: the local GCC experiment is
`INCONCLUSIVE_LOCAL_CONTROL_SPREAD`; run 49831797618 failed before product
execution because its controller did not recognize CMake's encoded `/Fo`
path. The reviewed controller correction preserves the entire actual
compiler policy. Full run 49807169918 remains FAIL. None of these historical
results is relabelled by the successful scoped Windows experiment.
