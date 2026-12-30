# N1.2 · JPEG display and private repair copies

The Win32 document owner requests a supplementary RGB raster when the
forensic scan decoder has no display. A successful forensic preview keeps
its existing zoom, planes, MCU mapping, overlays, histogram and export
behavior. The separate display uses the same open file and requires a
complete standalone JPEG. It reverses rows in place for the bottom-up
Win32 DIB. The UI allows zoom and disables forensic commands that require
absent coefficient or position maps. The display owns no such maps.

Do not read a second image on an offset, bounded view, active overlay,
disabled image option or noninteractive request. No raster survives a
failed reload or new document. The supplemental decode shares the
process-wide nonblocking native permit with image validation.

Both automatic and standalone JPEG repair now verify the closed private
copy with the native decoder before publication. The existing structural
checks are mandatory. Compare dimensions, scan count, byte extent and
all decoded pixels. Windows still requires its original scanline check.
If native decoding proves damage, keep the structurally improved copy
under the existing unverified name. An unavailable native profile,
a busy permit or a resource limit retains Windows verification without
a native success claim. Primary integrity inspection still uses WIC.
Neither recovery engine is replaced. A standalone portable caller without
the native callback still gets the original structure-only result.

The tests in [N12Product.py](../tests/N12Product.py) run the actual
document and repair owners. They inspect 11 documents including six
display rasters, compare every row and every colored report line, test
short reads and exceptions, and verify seven private repairs and repeat
publications byte for byte. The independent DHT source is the 420-byte
historical table fixed in P7. Both Windows lanes compare the historical
repair corpus with the frozen MFC Batch in three modes, retain all
individual reports and outputs and observe the native and WIC checks for
four automatic and three standalone copies. Linux independently rebuilds
the expected contents and compares both Windows lanes.

Run after the N1.2 fixture producers with
`python tests/N12Product.py run --lane portable --build _build --out _evidence/product`.
The executable target is N12ProductTest. Runtime tests observe the document
owner. Screen rendering and final EXE qualification remain separate gates.
