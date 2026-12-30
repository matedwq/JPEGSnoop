# N3.3 · AVIF still pictures in 1.8.6.9.6

The isolated viewer probe decodes all declared positive files before the
application test runs. The decoder closure has 206 pinned files from the same
Classic Photo Viewer UI revision as N3.2. The complete upstream license and
per-file SHA-256 and Git identities are retained in source/native_media.

The document path uses strict AV1 item and display admission. It checks
geometry, component depth, grid work, alpha dependencies and the AVIF output
rectangle against the previously established bounded item graph. Both
straight opacity and color are assembled before primary transforms. Unknown
essential properties, incomplete payloads and nonconforming crop requests
cannot become full results. Timed tracks and unsupported derived images
remain outside this still-picture claim. Existing recovery, reports and Batch
verification continue to use the historical paths pending full qualification.

## Reproduction

Run N33Avif.py on the N33AvifProbe and N31IsoTest targets, followed by
N31Iso.py. Linux replay uses N33AvifReference.py after the two cross checks.
Test data uses deterministic synthetic planes with libaom through FFmpeg
7.1.5. The independent decoder is dav1d. The display oracle checks the
signalled range, centered chroma policy, H.273 conversion, grid boundaries,
mask scaling, aperture, rotation and reflection without tolerance.

* 13 elementary streams span AV1 Main, High and Professional, 8/10/12-bit
  monochrome, 4:2:0, 4:2:2 and 4:4:4.
* The 127 AVIF cases contain 86 full decodes. Each candidate is compared
  with the isolated implementation and with 984,960 independent component
  samples and 527,216 BGRA pixels. The negative set includes 24 centered
  crops without the visible uncropped secondary required for that exception.
* Eight N3.1 AVIF graph cases now require exact reconstruction of another
  172,800 samples and 105,584 pixels. All 103 prior HEVC results keep their
  exact digest and independent pixel replay.
* Each eligible original is checked at offset 47, both before nonprinting
  padding and before a damaged trailing box. The public output name and
  every byte must match. No codec library is installed by the application.
