"""Source-level checks for conservative adaptive-index and lazy legacy work."""
from pathlib import Path

source = (Path(__file__).resolve().parents[1] / 'source/JPEGsnoopDoc.cpp').read_text(
    encoding='utf-8')
assert 'bool ShouldBuildSignatureIndex(const BatchPool& pool' in source
assert '8ULL * 1024 * 1024' in source
assert 'if (selectedFamilies < 2) return false;' in source
assert 'return inputBytes >= minimumBytes;' in source
assert 'const bool attemptIndex = ShouldBuildSignatureIndex(pool,' in source
assert 'const modernscan::Index* signatureHints = indexed ? &signatureIndex : NULL' in source
assert '++pool.unifiedBypasses' in source
assert '++pool.unifiedFallbacks' in source

worker = source.split('UINT AFX_CDECL RunBatchChild(', 1)[1].split(
    'struct BatchChildThreads', 1)[0]
assert 'std::unique_ptr<CJPEGsnoopCore> legacyDecoder;' in worker
assert 'if (pool.extractJpg || pool.job.repairExisting)' in worker
assert 'legacyDecoder.reset(new CJPEGsnoopCore())' in worker
assert 'if (pool.extractJpg && status.m_size <= 0xFFFFFFFFULL)' not in worker
assert 'if (status.m_size <= 0xFFFFFFFFULL) runLegacy(0, 0);' in worker
assert 'modernjpeg::legacylarge::ForEachCandidateOffset(' in worker
assert 'modernjpeg::legacylarge::BoundedSpanBytes(' in worker
assert 'runLegacy(offset, bytes);' in worker
assert 'legacyDecoder->DoBatchFileProcess(' in worker
assert 'BuildBatchDirectoryPath(' in worker
assert 'DecoderThreadScope decoderScope;' not in worker

for field in ('indexMs', 'modernMs', 'legacyMs', 'pngMs', 'webpMs',
              'tiffMs', 'rawMs', 'heifMs', 'extraMs', 'integrityMs', 'repairMs'):
    assert 'std::to_string(perf.' + field + ')' in source, field
    assert 'std::to_string(pool.' + field + ')' in source, field
for field in ('pngMs', 'webpMs', 'tiffMs', 'rawMs', 'heifMs', 'extraMs'):
    assert 'ScopedMilliseconds timer(measure.perf.' + field + ')' in worker
assert '"skipped_repair,file_wall_ms,index_mode,index_ms,modern_ms,"' in source
assert 'Adaptive signature engine: indexed %u, direct-scan bypass %u' in source
print('Phase 2: adaptive indexing, lazy JPEG decoder, per-family profiling passed')
