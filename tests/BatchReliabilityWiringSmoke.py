"""Offline source checks for the reliability phase (full MFC runs are Windows-only)."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]
batch = (root / "source/BatchDlg.cpp").read_text(encoding="utf-8")
core = (root / "source/JPEGsnoopCore.cpp").read_text(encoding="utf-8")
doc = (root / "source/JPEGsnoopDoc.cpp").read_text(encoding="utf-8")
safe = (root / "source/SafeExport.h").read_text(encoding="utf-8")

assert "GetFinalPathNameByHandleW" in batch
assert "GetFullPathNameW" in batch
assert "IsSameOrSubdirectory(source, exportRoot)" in batch
assert "IsSameOrSubdirectory(exportRoot, source)" in batch
assert "FILE_ATTRIBUTE_REPARSE_POINT" in core
assert "nInd >= 0 ? strFnameOnly.Mid(nInd)" in core
assert "RunBatchChild(&pool)" in doc and "FinishBatchManifest(pool, stopped" in doc
assert 'batch_manifest.csv' in doc and '"__TOTAL__"' not in doc  # Quotes escaped in CSV literal.
assert '"\\"__TOTAL__\\","' in doc
for col in ("source_file", "error_detail", "modern_jpeg", "legacy_jpeg",
            "skipped_modern", "skipped_legacy", "skipped_repair"):
    assert col in doc, col
assert "RecordBatchPerformance(pool, perf)" in doc
assert "++pool.manifestRowsWritten % 128" in doc
assert "MoveFileExW" in safe and "MOVEFILE_REPLACE_EXISTING" not in safe
assert "std::fflush(output.get())" in safe and "std::fclose(handle)" in safe
for filename in ("JpegCarver.cpp", "PngRecovery.cpp", "WebpRecovery.cpp",
                 "TiffDngRecovery.cpp", "CameraRawRecovery.cpp",
                 "HeifAvifRecovery.cpp", "ExtraImageRecovery.cpp"):
    contents = (root / "source" / filename).read_text(encoding="utf-8")
    assert '#include "SafeExport.h"' in contents, filename
    assert "safeexport::CopyRange(" in contents, filename

print("Batch reliability wiring: path overlap, reparse skip, manifest, atomic exports passed")
