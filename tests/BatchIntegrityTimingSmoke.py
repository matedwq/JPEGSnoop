"""Source regression: one manifest, per-family integrity times, PNG WIC reuse."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]
doc = (root / "source/JPEGsnoopDoc.cpp").read_text(encoding="utf-8-sig")
png = (root / "source/PngRecovery.cpp").read_text(encoding="utf-8-sig")

families = ("jpeg", "png", "webp", "tiff", "raw", "heif", "extra")
for family in families:
    field = family + "IntegrityMs"
    assert f"double {field}" in doc, field
    assert f"pool.{field} += perf.{field}" in doc, field
    assert f"ScopedBatchIntegrity timer(perf.integrityMs, perf.{field})" in doc, field
    assert f"std::to_string(perf.{field})" in doc, field
    assert f"std::to_string(pool.{field})" in doc, field
    assert f'"{family}_integrity_ms' in doc or f',{family}_integrity_ms' in doc

assert "struct PngWicThreadState" in png
assert "static thread_local PngWicThreadState state" in png
assert "context.Factory()" in png
assert "context.pixels.resize(" in png
assert "context.pixels.data()" in png
assert "if (factory) factory->Release();" in png
assert "if (SUCCEEDED(initialized)) ::CoUninitialize();" in png
assert "if (decoder) decoder->Release();" in png
assert "if (frame) frame->Release();" in png
assert "if (converter) converter->Release();" in png
assert "modernpng::VerifyDefaultImage" in (root / "tests/PngRecoveryCli.cpp").read_text()
print("Batch integrity profiling: 7 families, original aggregate retained, per-thread PNG WIC reuse")
