# ARM64 Batch start observation diagnostic

Seventh candidate run 49989871078, artifact 17087933198 (25,680,589 bytes,
SHA256 da2ce2b62434984da0339e36d104f1a4abb01a49961c0e3ccbcc2005763ad2cf).
Local read-only ZIP CRC audit passed all 2,326 members. The failing controller
is P7ProductBatch.py, line 220: after finding a visible nonempty RichEdit view
it enumerates children again inside full_analysis_text, which observed zero
views. The exact cause of transient visibility/identity is not yet measured.

The failed case requested two workers, started one, and had one input (JP2,
3,379 bytes); automatic repair was disabled. Its final failure log contains
Batch processing complete and extracted 2, checked 0. Product stderr is empty.
All three retained partial export paths, byte counts and SHA256 values
(including jpeg2000_occurrences.tsv) equal the eight successful role/worker
observations in this same artifact; the original and J2K are exact source spans
at offsets 0 and 85. The observer killed the still-running product on its
exception, so normal exit/completion acknowledgement is not established.
The original FAIL and all blocked comparisons remain unchanged.

The proposed correction only changes the external test observer: one child
enumeration per bounded start poll, explicit pending states for absent/empty
view, and separate strict completion read. Multiple views, invalid lengths,
message failures, time/memory limits, actual completion dialog, normal exit,
output/report identities, full 49-case matrix and replay remain mandatory.
No decoder, worker, UI production code, product build or final gate changes.
Retained candidate/controller identities are checked before execution. A
successful diagnostic is not final qualification: it uses retained seventh
EXE on a changed controller commit, and release_ready remains false.
