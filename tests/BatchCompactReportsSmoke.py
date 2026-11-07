"""Source-level high-volume report policy, based on offline-codec 1.8.6.4.6.7."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]
doc = (root / 'source/JPEGsnoopDoc.cpp').read_text(encoding='utf-8-sig')
legacy = (root / 'source/JPEGsnoopCore.cpp').read_text(encoding='utf-8-sig')
carver = (root / 'source/JpegCarver.cpp').read_text(encoding='utf-8-sig')
menu = (root / 'source/JPEGsnoop.rc').read_text(encoding='cp1252')

assert 'CString modernLog = pool.job.logDirectory + relative + _T("_report.txt")' in doc
assert 'modernjpeg::RecoverFile((LPCTSTR)file, (LPCTSTR)prefix' in doc
assert 'RecoveryReport report(reportFile, stats)' in carver
assert 'file_(OpenUniqueFile(path, stats.reportPath))' in carver
assert 'stats_.reportError' in carver  # Report failure is surfaced independently.
# Actual report-failure survival (with primary and bounded outputs) is checked
# by JpegRecoveryRegressionSmoke; an additional export failure may return false.
assert 'report.Finish();' in carver
assert 'legacyDecoder->DoBatchFileProcess(0, false, pool.extractJpg' in doc
assert 'log.Disable();' in doc
assert 'if (bWriteLog) {' in legacy and 'DoLogSave(strFnameLog)' in legacy
assert 'SKIPPED_OWN_REPORT' not in doc
assert 'IsOwnBatchReport' not in doc  # TXT/report-looking user files are scanned too.
assert 'stats.reportError' in doc and 'RecordBatchIssue' in doc
assert 'ReserveLegacyLogPath' not in doc
assert 'WriteLargeInputReport' not in doc
for name in ('.png.txt', '.webp.txt', '.tiff.txt', '.raw.txt',
             '.heif.txt', '.extra.txt', '.modern.txt'):
    assert f'+ _T("{name}")' not in doc, name

for name, symbol in (
    ('PngRecovery.cpp', 'modernpng'),
    ('WebpRecovery.cpp', 'modernwebp'),
    ('TiffDngRecovery.cpp', 'moderntiff'),
    ('CameraRawRecovery.cpp', 'modernraw'),
    ('HeifAvifRecovery.cpp', 'modernheif'),
    ('ExtraImageRecovery.cpp', 'modernextra'),
):
    source = (root / 'source' / name).read_text(encoding='utf-8-sig')
    assert f'{symbol}::CarveFile' in doc
    assert 'reportFile.empty() ? File(nullptr, &std::fclose)' in source, name
    # A carver can combine report finalization with its traversal I/O result.
    # The runtime RAW fault regression checks the resulting failure status.
    assert '!report || std::fflush(report.get()) == 0' in source, name
    assert source.count('if (report) std::fprintf(report.get()') >= 3, name

# Exclude the historical and newly disabled CSV regions while preserving
# active HEIC and extra-format selectors between them.
start_heif = doc.index('#if 0\n\t\tif (job->autoRepair && !pool.heifFormats.empty())')
end_heif = doc.index('#endif // HEIF integrity CSV disabled.', start_heif)
start_csv = doc.index('#if 0\n\t\tif (job->autoRepair && !pool.extraFormats.empty())')
end_csv = doc.index('#endif // Historical per-format REPORTS CSV files remain disabled.', start_csv)
start_unified = doc.index('#if 0\n\t\tif (!job->repairExisting) {', end_csv)
end_unified = doc.index('#endif // Experimental unified_signature_report.csv disabled in 1.8.6.5.', start_unified)
start_manifest = doc.index('#if 0 // Production: all CSV diagnostic reports disabled;', end_unified)
end_manifest = doc.index('#endif // Production Batch does not emit batch_manifest.csv.', start_manifest)
active = (doc[:start_heif] + doc[end_heif:start_csv] +
          doc[end_csv:start_unified] + doc[end_unified:start_manifest] +
          doc[end_manifest:])
assert active.count('_wfopen_s(&pool.') == 0
assert '_wfopen_s(&pool.manifestReport' not in active
assert '_wfopen_s(&pool.manifestReport' in doc[start_manifest:end_manifest]
assert 'batch_manifest.csv' in doc[start_manifest:end_manifest]
assert '_wfopen_s(&pool.unifiedReport' not in active
assert '_wfopen_s(&pool.unifiedReport' in doc[start_unified:end_unified]
assert 'RecordRepair(pool, file, result)' in active
assert 'InspectAndRepair(pool, file, exported, measure.perf)' in active
assert 'InspectAndRepairPng(pool, file, entry, measure.perf)' in active
assert 'InspectAndRepairHeifAvif(pool, file' in active
assert 'InspectAndRepairExtraImage(pool, file' in active
assert 'HeifBuiltinDecoder.h' in (root / 'source/HeifAvifRecovery.cpp').read_text()
assert 'VALUE "FileVersion", "' in menu
print('Production Batch: original per-input JPG TXT preserved, no CSV or manifest output')
