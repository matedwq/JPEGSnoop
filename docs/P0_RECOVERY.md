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

The P0 tests use synthetic inputs. Run tests/P0Recovery.py with the native
build directory and portable, x64 or ARM64. The Windows lanes exercise the
production Batch CLI twice in the same directory. The historical JPEG tests
first enforce the new verified directory and then replay unchanged filenames,
bytes and pixel checks through the frozen oracle. The owner's local comparison
records the actual path and uses the previous folder spelling as a comparison
key only for repair files. No private data belongs in the test fixtures.
