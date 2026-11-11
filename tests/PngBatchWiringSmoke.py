"""Source-level PNG/APNG Batch wiring checks without the Windows MFC SDK."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]
source = (root / "source" / "JPEGsnoopDoc.cpp").read_text(encoding="utf-8")
formats = (root / "source" / "FormatSelectDlg.cpp").read_text(encoding="utf-8")
project = (root / "JPEGsnoop.vcxproj").read_text(encoding="utf-8-sig")
png = (root / "source" / "PngRecovery.cpp").read_text(encoding="utf-8")
resources = (root / "source" / "JPEGsnoop.rc").read_text(encoding="cp1252")

assert '_T("PNG")' in formats and '_T("APNG")' in formats
assert 'formats.Find(_T(",PNG,")) >= 0' in source
assert 'formats.Find(_T(",APNG,")) >= 0' in source
assert 'if (pool.extractPng || pool.extractApng)' in source
assert 'modernpng::CarveFile(' in source
assert 'JPEG / Image Automatic Repair' in resources
assert 'pool.job.autoRepair, pngStats, &pngOutputs' in source
assert 'InspectAndRepairPng(pool, file, entry, measure.perf)' in source
assert 'modernpng::AttemptRepair(' in source
assert 'PNG_RECOVERED' in source
assert 'png_integrity_report.csv' in source
assert 'const CString pngLog' not in source
assert 'JPG_RECOVERED' in source
assert 'source\\PngRecovery.cpp' in project
assert 'source\\PngRecovery.h' in project
assert '<PrecompiledHeader>NotUsing</PrecompiledHeader>' in project
assert 'safeexport::CopyRange(' in png
assert 'info.animated && !selectApng' in png
assert '!info.animated && !selectPng' in png
assert 'ChunkCrc(file, pos, length, crc, stored)' in png
assert 'VerifyDefaultImage(candidatePath' in png

current = source.index('if (pool.extractPng || pool.extractApng) {')
legacy = source.index('legacyDecoder->DoBatchFileProcess(0, false, pool.extractJpg')
assert legacy < current, "PNG additions must not reorder the JPEG engines"

print("PNG/APNG Batch wiring smoke passed: independent module, one repair flag")
