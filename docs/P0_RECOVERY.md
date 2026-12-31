# JPEGsnoop 1.8.7 P0 recovery

Batch writes repaired copies under EXTRACTED/!repair/<format> in both automatic
and standalone mode. For example, JPEG/01_verified and PNG/02_partial/50-100pct.
The original extractions and both JPEG engines keep their names and bytes.
APNG has a separate directory. Reports record the final path.

| Directory | Meaning |
| --- | --- |
| 01_verified | The full candidate passed the format's verification checks. |
| 02_partial/50-100pct | At least half the JPEG rows or PNG pass pixels were read. Full verification failed. |
| 02_partial/under-50pct | Less than half the raster was read. Full verification failed. |
| 02_partial/unknown | Independent evidence of a damaged copy without a measured prefix, including the stored-block reconstruction test. |
| 03_structure_only | Only a container or metadata correction was verified. |
| 04_unverified | A retained candidate without sufficient pixel evidence, including .unverified.jpg. |

Coverage describes the readable part of the raster, not visual quality. Even
100 percent coverage may have an invalid checksum, extra samples or trailing
damage. Review copies keep the original compressed payload including damage.
A normal viewer may reject them. The app never invents replacement rows.
The JPEG total is the sum of verified, partial and retained unverified files.
An unverified file with a published path is never also counted as discarded.

The static PNG review runs on closed candidates after structural and full
verification. It is limited to 16 MiB of input and 16 megapixels (16×1024²).
Complete rows, valid filters and palette indices, and at least two different
visible pixel values are required. Transparent RGB alone is ignored. This
review cannot supply a full decode result, replace APNG frame checks, or skip
the previous stored-block controls. The original decoded raster and proof
limits, size filters and no-replace publication remain enforced.

PNG preparation writes one exclusive temporary file, applies bounded edits,
flushes and checks the close before independent revalidation. Publication
keeps the no-replace write-through rename. The log records preparation,
verification and publication times separately.

An [isolated Windows probe](https://github.com/matedwq/JPEGSnoop/actions/runs/52927329202)
found cross-directory moves of 256 closed files taking about 1.8 seconds
on both machines versus about 0.1 seconds for same-directory moves. After
verification the JPEG and PNG writers can give the closed file a private
hard link in the selected group and retire the old private name. This avoids
cross-directory rename contention. Neither temporary name has an image
extension. If linking is unavailable, the original path remains available
for the same no-replace publication. The Windows checks compare file IDs,
link counts, the missing-directory fallback and collision handling.

For repeated repairs each worker remembers the directory of its last saved
PNG and APNG separately, only for the duration of that batch. It can create
its next exclusive temporary there. No previous bytes or verification results
are reused. If that directory cannot be used, creation proceeds in the format
directory as before. A new verification always selects the final group,
including when the group changes between images.

The Batch summary also reports Integrity and Repair seconds per format, time
spent waiting for decoder reservations and the number and byte count of full
rereads with a larger verification profile. These are worker totals. They
overlap wall time. Initial reads and independent candidate checks do not
count as larger-profile retries.

The P0 tests use synthetic inputs. Run tests/P0Recovery.py with the native
build directory and portable, x64 or ARM64. The Windows lanes exercise the
production Batch CLI twice in the same directory and a third time with
one worker for PNG. The historical JPEG tests
first enforce the new verified directory and then replay unchanged filenames,
bytes and pixel checks through the frozen oracle. The owner's local comparison
records the actual path and uses the previous folder spelling as a comparison
key only for repair files. No private data belongs in the test fixtures.

The paired Windows check builds the native Batch executables from 4fee5bb
and the tested commit with the same Release settings. Each invocation verifies
512 originals, including 256 damaged PNGs, and every expected output byte.
The candidate also has to retain all 256 review copies. After a warmup the
eight alternating ABBA/BAAB blocks use 48 fresh invocations per position.
[The 24-invocation check](https://github.com/matedwq/JPEGSnoop/actions/runs/52928063015)
remains a failed ARM64 Repair control (9% spread). The longer run uses
the same eight blocks and includes every invocation on both machines.
Existing 5% time and same-binary spread checks apply to the elapsed process
and both worker-stage totals. This workload cannot certify a private corpus.
