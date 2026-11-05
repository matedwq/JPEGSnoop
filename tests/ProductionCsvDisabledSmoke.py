"""Production 1.8.6.5: all optional CSV writes disabled, original TXT kept."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]
source = (root / "source/JPEGsnoopDoc.cpp").read_text(encoding="utf-8-sig")
resource = (root / "source/JPEGsnoop.rc").read_text(encoding="cp1252")
version = (root / "source/snoop.h").read_text(encoding="utf-8-sig")


def without_disabled_preprocessor_regions(text):
    active = []
    disabled_depth = 0
    for line in text.splitlines(keepends=True):
        directive = line.lstrip()
        if disabled_depth:
            if directive.startswith("#if ") or directive.startswith("#ifdef ") or directive.startswith("#ifndef "):
                disabled_depth += 1
            elif directive.startswith("#endif"):
                disabled_depth -= 1
            continue
        if directive.startswith("#if 0"):
            disabled_depth = 1
            continue
        active.append(line)
    assert disabled_depth == 0, "Unclosed production CSV guard"
    return "".join(active)


active = without_disabled_preprocessor_regions(source)
assert "_wfopen_s(&pool.unifiedReport" not in active
assert "_wfopen_s(&pool.performanceReport" not in active
assert "_wfopen_s(&pool.integrityReport" not in active
assert "_wfopen_s(&pool.recoveryReport" not in active
assert "_wfopen_s(&pool.pngReport" not in active
assert "_wfopen_s(&pool.webpReport" not in active
assert "_wfopen_s(&pool.tiffReport" not in active
assert "_wfopen_s(&pool.rawReport" not in active
assert "_wfopen_s(&pool.heifReport" not in active
assert "_wfopen_s(&pool.extraReport" not in active
assert "_wfopen_s(&pool.manifestReport" not in active
assert "BatchSummary.txt" not in active
assert "_wfopen_s(&pool.manifestReport" in source  # Diagnostic implementation retained under #if 0.
assert "if (!pool.manifestReport) return;" in active  # No writes without a report handle.
assert 'CString modernLog = pool.job.logDirectory + relative + _T("_report.txt")' in active
assert "BuildBatchDirectoryPath(modernLog)" in active
assert "modernjpeg::RecoverFile((LPCTSTR)file, (LPCTSTR)prefix" in active
assert "modernscan::ScanFile((LPCTSTR)file" in active
assert "legacyDecoder->DoBatchFileProcess(0, false, pool.extractJpg" in active
assert "RecordUnifiedSignature(pool, file" in active  # Fast no-op if no CSV was opened.
assert "if (!pool.unifiedReport) return;" in active
assert '"Adaptive signature engine: indexed %u, direct-scan bypass %u, full-scan error fallback %u"' in active
assert 'VALUE "FileVersion", "' in resource
assert '#define VERSION_STR _T("' in version
assert "_wfopen_s(&pool.unifiedReport" in source  # Old diagnostic format still archived under #if 0.
print("1.8.6.5.9: no CSV/BatchSummary output, original per-input JPG TXT and extraction preserved")
