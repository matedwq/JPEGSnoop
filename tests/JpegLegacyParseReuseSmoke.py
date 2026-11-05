"""Conservative source-level wiring for Batch-only legacy optimizations."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]
core = (root / 'source/JPEGsnoopCore.cpp').read_text(encoding='utf-8')
window = (root / 'source/WindowBuf.cpp').read_text(encoding='utf-8')
decoder = (root / 'source/JfifDecode.cpp').read_bytes().decode('cp1252')
header = (root / 'source/LegacyScanFast.h').read_text(encoding='utf-8')

batch = core[core.index('void CJPEGsnoopCore::DoExtractEmbeddedJPEG('):]
all_mode = batch[batch.index('// Extract All mode'):batch.index('} // bExtractAllEn')]
assert 'if (!AnalyzeOpen())' in all_mode
assert 'm_pWBuf->BufLoadWindow(0);' in all_mode
assert '++m_legacyStages.parseCalls;' in all_mode
assert 'AnalyzeFileDo();' in all_mode
assert 'ExportJpegPrepare(' in all_mode
assert 'BufSearch(nStartPos,0xFFD8FF,3,true,nSearchPos)' in all_mode
assert 'AnalyzeOpen();' not in all_mode[all_mode.index('while (!bDoneBatch)'):]
assert all_mode.count('AnalyzeClose();') == 3  # Initial, opening-failure cleanup, final.
assert 'm_nOverlayNum != 0' in window[window.index('bool CwindowBuf::BufReadCachedBE16'):]
assert 'if (m_pBufFile && m_bBufOK' in window
assert 'ReadCachedBE16' in header
assert '!m_bBufFakeDHT && !m_pAppConfig->bInteractive' in decoder
assert 'm_pWBuf->BufReadCachedBE16(' in decoder
assert 'if (cachedMarkerPair)' in decoder
assert 'nCode = Buf(m_nPos++);' in decoder
assert 'return (static_cast<unsigned>(Buf(nOffset)) << 8) | Buf(nOffset + 1);' in decoder
assert decoder.count('ReadBE16(m_nPos)') >= 25
print('Legacy Batch handle reuse and conservative cached parsing: PASS')
