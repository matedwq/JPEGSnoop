"""Source wiring checks for Batch stop and common image export size limit."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]


def code(path, encoding="utf-8-sig"):
    return (root / path).read_text(encoding=encoding)


doc = code("source/JPEGsnoopDoc.cpp")
frame = code("source/MainFrm.cpp")
frame_header = code("source/MainFrm.h")
notify = code("source/BatchNotifications.h")
resources = code("source/JPEGsnoop.rc", "cp1252")
ids = code("source/resource.h")
dlg = code("source/BatchDlg.cpp")
config = code("source/SnoopConfig.cpp", "cp1252")
modern = code("source/JpegCarver.cpp")
legacy = code("source/JPEGsnoopCore.cpp")
legacy_header = code("source/JPEGsnoopCore.h")

assert 'VALUE "FileVersion", "1.8.6.5.2"' in resources
assert '#define VERSION_STR _T("1.8.6.5.2")' in code("source/snoop.h")
assert 'MENUITEM "Stop Batch Process",           ID_FILE_STOPBATCHPROCESS' in resources
assert 'ID_FILE_STOPBATCHPROCESS        32887' in ids
assert 'IDC_EDIT_EXPORT_LIMIT_MB        1141' in ids
assert '"Max export (MiB, 0=unlimited):"' in resources
assert 'ON_COMMAND(ID_FILE_STOPBATCHPROCESS' in frame
assert 'ON_UPDATE_COMMAND_UI(ID_FILE_STOPBATCHPROCESS' in frame
assert 'nID != ID_APP_ABOUT && nID != ID_FILE_STOPBATCHPROCESS' in frame
assert 'm_batchStopRequested.exchange(true)' in frame
assert 'm_batchStopRequested.store(false)' in frame
assert 'std::atomic<bool> m_batchStopRequested' in frame_header
assert 'BatchStopFlag() const' in frame_header
assert 'bool stopped;' in notify
assert 'notice->stopped = stopped' in doc
assert 'ReportBatchFinished(bool success, const CString& error, bool stopped)' in doc
assert doc.count('pool.job.stopRequested && pool.job.stopRequested->load()') >= 2
assert 'children.Join();' in doc
assert 'completedSummaryFiles = pool.finished.load()' in doc

assert 'm_nExportLimitMb(200)' in dlg
assert 'DDX_Text(pDX, IDC_EDIT_EXPORT_LIMIT_MB, m_nExportLimitMb)' in dlg
assert 'DDV_MinMaxUInt(pDX, m_nExportLimitMb, 0, 1048576)' in dlg
assert 'GetDlgItem(IDC_EDIT_EXPORT_LIMIT_MB)->EnableWindow(!m_bRepairExisting)' in dlg
assert 'nBatchExportLimitMb = 200;' in config
assert 'RegistryLoadUint(_T("General\\\\BatchJpegExportLimitMb"), 200' in config
assert 'RegistryStoreUint(_T("General\\\\BatchExportLimitMb")' in config
assert 'm_pAppConfig->nBatchExportLimitMb = myBatchDlg.m_nExportLimitMb' in doc
assert 'static_cast<std::uint64_t>(pool.job.maxExportMb) * 1024ULL * 1024ULL' in doc
assert 'modernOutputs, signatureHints,' in doc or '&modernOutputs, signatureHints,' in doc
assert '&legacyOutputs, exportLimitBytes' in doc

assert 'image.end - offset > maxJpegBytes' in modern
assert 'SKIPPED_JPG_SIZE_LIMIT' in modern
assert modern.index('SKIPPED_JPG_SIZE_LIMIT') < modern.index('CopyRange(probe.get(), dest')
assert 'const bool exceedsExportLimit = maxJpegBytes' in legacy
assert legacy.index('const bool exceedsExportLimit = maxJpegBytes') < legacy.index('bRet = m_pJfifDec->ExportJpegDo(strInputFname,strOutputFnameTemp')
assert 'm_legacyOversizeSkipped' in legacy_header
assert 'otherSizeSkipped' in doc
assert 'repairedSizeSkipped' in doc
for module in ('PngRecovery', 'WebpRecovery', 'TiffDngRecovery',
               'CameraRawRecovery', 'HeifAvifRecovery', 'ExtraImageRecovery'):
    contents = code('source/' + module + '.cpp')
    assert 'maxExportBytes && info.bytes > maxExportBytes' in contents
    assert 'SKIPPED_SIZE_LIMIT' in contents
    assert 'SkippedBySizeLimit=' in contents
    assert 'maxExportBytes' in code('source/' + module + '.h')
assert 'Repaired JPEG would exceed the batch export limit' in code('source/JpegRepair.cpp')
assert 'CString modernLog = pool.job.logDirectory + relative + _T("_report.txt")' in doc
assert '#endif // Experimental unified_signature_report.csv disabled in 1.8.6.5.' in doc
print("Batch Stop: menu/UI/atomic workers; 200 MiB cap across image engines and repairs; TXT/CSV policy preserved")
