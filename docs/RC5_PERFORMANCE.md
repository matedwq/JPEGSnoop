# JPEGsnoop 1.8.7 RC5 qualification

RC4 matched the owner's 1.8.6.9 exports and repair bytes. The 428,718-file
run took 721.04 s against 564.74 s for 1.8.6.9. Keep the 5% limit. This
candidate requires a fresh collection run on identical hardware, storage,
worker count and size limits, with empty destination directories.

## JPEG Integrity

Both engines still export their own bytes. Every JPEG still gets its own
marker walk. Scan number, geometry and the pixel budget must agree with
the evidence from a complete native decode. The native validation adapter
now uses a bounded search to skip runs of entropy data with no FF. All
stuffed bytes, fill, restart markers, segment bounds and EOI are checked
as before. The pixel decoder and digests are unchanged.

Only successful ordinary JPEG checks may supply evidence for a second
export of the same source. The four entries per source expire with that
source. Small JPEGs and rasters share 8 MiB as in RC4. JPEGs over 2 MiB
can together occupy up to 64 MiB of otherwise free decoder storage.
Every retained allocation is charged by capacity inside the original
768 MiB ceiling. Any reservation can evict entries. A whole-pool request
drops all of them. Larger files and evicted entries use ordinary decoding.

When the full raster exceeds 1 MiB or the input exceeds 2 MiB, a matching
prefix, length and frame limit can select an input-only FIFO reservation.
The reservation covers the new compressed buffer and 8 MiB overhead.
No pixels are decoded under that reservation. A hit requires a complete
fresh read, the existing sequential-header consistency checks and exact
comparison of every byte. The comparison releases the pool mutex every
64 KiB and checks slot ownership on each block. A miss releases the
buffer and permit before a normal full reservation and fresh read.
Short reads and I/O errors fail validation. Repair candidates, requests
for pixel data and reconstructed MJPEG tables remain independent.

## Evidence

The RC3 recovery suite adds Baseline and Progressive pairs, sizes one
byte either side of 2 MiB and above 8 MiB, changed metadata with identical
pixels, a last-byte mutation, memory pressure and forced eviction. The
Windows Batch case compares the two complete exports and retained WebP,
GIF and BMP bytes with automatic repair using one and four workers.

Read the existing decoder waits and the new JPEG integrity reuse line
together. Above 2 MiB counts hits on large compressed files. Exact bytes
sums all matched inputs. Comparison misses count retries after preliminary
admission. Full decoder calls count ordinary JPEG pixel decoder invocations
with a per-source memo. Other routes and repair attempts are separate.
Worker time can overlap across jobs and includes queueing. Compare wall
time independently and compare the complete export and !repair inventories.
Keep the frozen qualification fixtures and both architecture gates.
