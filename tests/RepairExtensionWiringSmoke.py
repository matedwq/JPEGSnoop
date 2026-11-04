"""New RAW and HEIF repairs run through one existing Batch checkbox."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]
doc = (root / "source/JPEGsnoopDoc.cpp").read_text(encoding="utf-8-sig")
raw = (root / "source/CameraRawRecovery.cpp").read_text(encoding="utf-8-sig")
heif = (root / "source/HeifAvifRecovery.cpp").read_text(encoding="utf-8-sig")

assert "if (pool.job.autoRepair)" in doc
assert "image.inspection.invalidNextIfd || image.inspection.invalidRafLength" in doc
assert "image.inspection.brokenLastBoxSize" in doc
assert '"TRIM_RAF_LENGTH_TO_SURVIVING_DATA"' in raw
assert '"ZERO_DANGLING_NEXT_IFD"' in raw
assert '"BOUND_ZERO_MDAT_TO_ILOC_EXTENT"' in heif
assert ".raf_length.export.raf" in raw
assert "wbx" in raw and "wbx" in heif
assert ".raw.txt" not in doc.split("// Camera RAW formats share one signature pass", 1)[1].split("// HEIC/HEIF/AVIF share", 1)[0]
assert ".heif.txt" not in doc.split("// HEIC/HEIF/AVIF share", 1)[1].split("// Independent extra formats", 1)[0]
assert "_report.txt" in doc  # Only modern JPEG leaves its per-input report.
print("Repair extension: RAF/IFD/HEIF branches wired to shared Automatic Repair, no extra logs")
