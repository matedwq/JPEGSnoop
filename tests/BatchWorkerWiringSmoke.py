"""Source-level regression check for the Batch Processing thread-count wiring.

This test runs on non-Windows hosts where the MFC UI cannot be compiled.
The actual Windows thread pool still needs an on-device runtime test.
"""

from pathlib import Path


source = (Path(__file__).resolve().parents[1] / "source" / "JPEGsnoopDoc.cpp").read_text(
    encoding="utf-8"
)

start = source.index("void CJPEGsnoopDoc::DoBatchProcess(")
end = source.index("void CJPEGsnoopDoc::ReportBatchFileFinished(", start)
batch_setup = source[start:end]

assert "job->workers = myBatchDlg.m_nWorkers;" in batch_setup, (
    "The selected batch worker count must be copied to the background job"
)
assert batch_setup.index("job->workers = myBatchDlg.m_nWorkers;") < batch_setup.index(
    "AfxBeginThread(RunBatchWorker"
), "The worker count must be initialized before the background job starts"
assert "min(job->workers, 128u)" in source, "The worker pool must enforce its upper bound"
batch_dialog = (Path(__file__).resolve().parents[1] / "source" / "BatchDlg.cpp").read_text(
    encoding="utf-8"
)
settings = (Path(__file__).resolve().parents[1] / "source" / "SnoopConfig.cpp").read_text(
    encoding="cp1252"
)
assert "m_nWorkers(1)" in batch_dialog, "The new worker default must stay at one"
assert "DDV_MinMaxUInt(pDX, m_nWorkers, 1, 128)" in batch_dialog, (
    "Batch Processing must accept all worker counts from 1 through 128"
)
assert "nBatchWorkers > 128" in settings, (
    "Settings load must preserve valid saved worker counts up to 128"
)
assert "GetLogicalProcessorInformationEx(RelationGroup" in source, (
    "x64 Windows should discover true active CPU group masks"
)
assert "SetThreadGroupAffinity(child->m_hThread" in source, (
    "x64 Windows child threads should be assignable to multiple CPU groups"
)
stdafx = (Path(__file__).resolve().parents[1] / "source" / "stdafx.h").read_text(
    encoding="cp1252"
)
assert "#define WINVER 0x0601" in stdafx
assert "#define _WIN32_WINNT 0x0601" in stdafx
assert "#define _WIN32_IE 0x0600" in stdafx, (
    "x64 MFC v143 requires Common Controls 6 macros as well as Windows 7+"
)
assert "CREATE_SUSPENDED" in source and "children.threads[i]->ResumeThread()" in source, (
    "MFC worker affinity must be set before the child starts processing files"
)
assert "Batch workers: requested %u, started %u" in source, (
    "The batch UI must report the requested and created worker counts"
)
assert "job->autoRepair = myBatchDlg.m_bAutoRepair != FALSE;" in batch_setup, (
    "JPEG Automatic Repair checkbox must be forwarded to the worker"
)
assert "CheckRecoveredJpeg(pool, source, exported)" in source, (
    "Automatic Repair must deep-inspect newly recovered JPEGs"
)
assert "REPORTS\\\\integrity_report.csv" in source, (
    "The historical integrity CSV format stays documented but disabled"
)
assert "REPORTS\\\\performance_report.csv" in source, (
    "The historical performance CSV remains in a disabled source block"
)
assert "BatchPerformanceScope measure(pool, index, file);" in source, (
    "Performance Diagnostics must measure each input, including skipped files"
)
assert "GetThreadTimes(" in source and "Batch summary: wall" in source, (
    "Performance summary must distinguish thread CPU from real wall time"
)
assert "&legacyOutputs" in source and "&modernOutputs" in source, (
    "Both output lists must remain accessible for independent counting"
)
assert "legacy_idct_avx2" in source and "legacyDecoder->UsesLegacyAvx2Idct()" in source, (
    "The existing SIMD diagnostics and selection must remain available"
)

root = Path(__file__).resolve().parents[1] / "source"
core = (root / "JPEGsnoopCore.cpp").read_text(encoding="utf-8")
legacy = (root / "JfifDecode.cpp").read_text(encoding="cp1252")
carver = (root / "JpegCarver.cpp").read_text(encoding="utf-8")
image_decoder = (root / "ImgDecode.cpp").read_text(encoding="cp1252")
avx_idct = (root / "JpegIdctAvx2.cpp").read_text(encoding="utf-8")
project = (root.parent / "JPEGsnoop.vcxproj").read_text(encoding="utf-8")
assert "VerifyLegacyIdctAvx2" in image_decoder and "modernjpeg::HasAvx2()" in image_decoder, (
    "Legacy IDCT must run a bitwise check behind runtime CPU feature detection"
)
assert "LegacyIdctFloatAvx2" in image_decoder and "m_afIdctLookupByCoef[nVU][nYX]" in image_decoder, (
    "Legacy decoder should transpose lookup and use SIMD lanes for output pixels"
)
assert "std::memcmp(expected, actual" in avx_idct and "return false" in avx_idct, (
    "SIMD self-test must fail closed on any pixel mismatch"
)
assert "source\\JpegIdctAvx2.cpp" in project and "/arch:AVX2" in project, (
    "The AVX2 IDCT must be included as a separately compiled translation unit"
)
assert "%08u_%s.carver.export" in source, "Modern JPEGs need an engine-specific name"
assert "%08u_%s.legacy.export.jpg" in core, "Legacy JPEGs need a distinct name"
transaction = legacy.split('class LegacyJpegExport {', 1)[1].split('// Copy half-open ranges', 1)[0]
assert 'safeexport::detail::OpenNew(name, error)' in transaction
assert 'safeexport::detail::Delete(temporary_)' in transaction
assert transaction.index('std::fflush(file_.get())') < transaction.index(
    'std::fclose(file_.release())') < transaction.index('safeexport::detail::Publish('), (
    'Legacy outputs must flush and close before atomic publication; failures clean only temporary bytes'
)
assert 'BufReadExportSpanChecked' in legacy and 'output.Finish(strFileOut)' in legacy
assert "safeexport::CopyRange(" in carver, (
    "The 64-bit JPEG carver must atomically publish complete, unique outputs"
)
assert "L\"wbx\"" in source and "L\"wbx\"" in carver, (
    "Recovery reports must also use exclusive file creation"
)

print("Batch worker configuration wiring smoke passed")
