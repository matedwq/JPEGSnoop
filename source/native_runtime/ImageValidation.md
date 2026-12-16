# Product use of the qualified P5 validators

`app::ImageValidation` is called by the actual native Batch when its existing
automatic-repair option requests pixel verification. It replaces a pixel check
only after a qualified decoder returns `FULL_DECODE`. Every other native result
invokes the original format verifier exactly once and returns its original status.
Even an identified malformed native structure retains that fallback: a new
validator cannot silently narrow the product's established recovery acceptance.

Extraction without automatic repair performs no new pixel decoding. JPEG forensic
analysis, both JPEG recovery routes, DNG/camera RAW, HEIF/AVIF, JPEG 2000 and JXL keep
their existing dispatch. Every repair writer, repair revalidation and conservative
recovered-copy decision remains unchanged. No source file is writable through this
service, and no optional historical CSV report is enabled.

## Native coverage and fallback

| Batch family | Native check | Successful native coverage |
| --- | --- | --- |
| PNG/APNG | P5.1 `validate` | All declared visual frames and any separate poster |
| WebP | P5.1 `validate` | All declared frames and displayed canvases |
| BMP/GIF | P5.1 `validate` | The admitted BMP raster or every GIF frame/canvas |
| TIFF | P5.2 `validate_all` | Every indexed NextIFD/SubIFD image, with no remaining private image payload |
| PSD/PSB | P5.3 `decode_merged` | Qualified complete merged-only RGB/gray documents |

PSD/PSB layers, extra channels, opaque/thumbnail resources, color data, and trailing
bytes retain their partial result and original fallback. A successful fallback
does not change native evidence to complete. PSD identity is an explicit family;
the unchanged P5.1 format enum has no PSD value and is not extended by inference.
Pixel digests consistently use the P5.1 little-endian dimensions plus BGRA contract.

## Admission and memory scope

Admission is shared process-wide, including simultaneous Batch owners. At most
one native decode is active. Other workers immediately call their original
verifier; there is no new queue, worker, or hidden waiting interval during Stop.
The admission lease begins before opening/reading the optional native input and
ends after decoded objects and observer calls are finished.

The product narrows input to 8 MiB, returned raster to 8 MiB, retained animation
rasters to 8 MiB, aggregate raster/canvas work to 16 MiB, and frames/directories to
64. TIFF graph indexing also limits entries and edges. PSD sample/row/resource
limits are explicit. Oversize, unavailable and busy inputs keep the original
route; these are not product export-size restrictions.

TIFF admission additionally examines the already indexed IFD storage dimensions
before pixel decoding. Aggregate padded strip/tile work is limited to 16 MiB,
including all sample planes. Fax expanded-pixel work is bounded separately. A
tiny visible canvas with a giant compressed tile therefore cannot bypass the
product work limit. This is a conservative resource proof; unrecognized storage
profiles retain the original verifier, and it never declares a file malformed.

These limits are not a claim that process memory is 8 MiB. The unchanged qualified
codecs retain their internal scratch limits, and temporary decode storage can
exceed the returned raster. Single process-wide admission
prevents that additional native scratch from being multiplied by 128 workers.
The original fallback's own memory behavior remains part of the product budget.
The gate measures actual Windows peak counters for both original and native
products, including the 128-worker workload; this does not substitute for a
universal adversarial peak-memory proof.

## Evidence and precise behavior changes

`NativeApplicationValidationTest.cpp` uses the unchanged P5 fixture builders and
independent expected raster bytes. It checks the real file service, every typed
fallback category, source immutability, and the process-wide permit by holding one
real native result while 127 workers belonging to a second service use fallback.

`NativeApplicationValidation.py` runs the actual Batch and frozen original at
identical input/output paths. It requires exact exported paths/counts/source
offsets/bytes, exact public per-input report bytes, and equal public semantic
summary counters. A synchronous optional observer copies evidence from actual
production calls for each recovered file. This proves product dispatch; linking
a codec archive by itself is not evidence of adoption. Complete and partial PSD
and TIFF documents, input admission fallback, 128-worker execution, and extraction
without repair have separate observations.

The committed `NativeApplicationValidationDeltas.json` records intentional backend
wording/internal validation changes before comparison. A native PNG diagnostic
must not claim WIC execution. A complete merged-only PSD can now decode where an
absent Windows codec previously provided only structure. The existing optional
PNG/extra CSV pointers remain null, so these latent fields introduce no public
log change. Test-only evidence is not a product UI/report feature.

The ordinary-return regression explicitly constructs the public Document owner,
then actual preserved extra-image/PNG factories before the Batch's JPEG cache.
It therefore retains the formerly failing static/TLS destruction order even when
new complete native routes bypass those fallback factories during the Batch.
Success, cancellation and I/O failure must all return normally under STA, MTA,
and initially uninitialized caller apartments.

Component or portable evidence alone does not qualify the complete product.
Windows x64/ARM64 parity, bounded concurrency, balanced performance, final GUI
integration, fresh final-executable optimization, and packaging retain their
separate required verdicts. Historical P5 sources, tests and provenance are not
changed by this integration.

`NativeApplicationValidationTiming.py` adds an actual mixed-format Batch control
for PNG, WebP, TIFF graphs, BMP, GIF, PSD and PSB, including two partial documents
that require original fallback. The fixed corpus has 24 inputs and nine exact
streams per input. One- and four-worker repair-on modes use eight balanced blocks,
four complete ordinary-return processes per observation, unchanged 5% controls,
exact output/log checks on every invocation, and a 768 MiB measured process budget.
All raw status files and reports survive. This timing is independent of the eight
historical JPEG modes; a faster JPEG result cannot qualify a slower new codec path.

The padded-TIFF regression independently assembles a 16x16 visible image with a
4 MiB packed tile (native complete pixels) and with a 64 MiB packed tile (native
limit result before decode and actual original fallback). Both real products are
measured under a separate 512 MiB process ceiling. The real 128-worker admission
test retains its 2 GiB stress ceiling; no one-family measurement is advertised as
a universal full-process bound.
