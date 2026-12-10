# 1.8.6.7 R3 — Deep Extraction Regression Audit

Release gate, not a production feature. Compare native MFC Batch harnesses built from the exact previous release source (AMD64 1ff444e; ARM64 49943ad) and the candidate. R2 performance runs continue independently.

- Known-object corpus: complete JPEG, PNG, APNG, BMP, TIFF, GIF, WebP and structural RAW/HEIF fixtures; selected complete video streams; duplicates, nested directories, offset zero, sector and scanner boundary crossings, exact EOF and unknown extensions.
- Differential damage corpus: existing 263 JPEG cases plus truncated and mutated other media.
- Negative corpus: empty, zero-filled, deterministic random and invalid signature bait.
- Reference: one worker. Candidate: one, two and four workers, with repair enabled in the damaged-repair case.
- Compare source, engine, byte-span candidates, size, SHA-256, multiplicity, exact video manifest offsets and reconstructed parts. Compare repaired path, length and hash separately.
- FAIL: any differential original or repair output, new known-object miss, or changed input. REVIEW: shared known-object misses or output on the negative corpus. An unknown added output is not automatically a valid recovery or a false positive.
- Scope: controlled generated/checked-in fixtures. Does not replace private field corpus validation, independent decoding of every format, fragmented reconstruction or coverage of every camera model. Known duplicate image offsets may be ambiguous; count and matching byte ranges are tracked.

Keep the audit workflow and fixtures outside the clean production main tree.
