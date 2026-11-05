"""Keep the worker-scoped WIC/libheif optimizations wired to production."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
wic = (ROOT / "source/HeifAvifRecovery.cpp").read_text(encoding="utf-8")
builtin = (ROOT / "source/HeifBuiltinDecoder.cpp").read_text(encoding="utf-8")
cli = (ROOT / "tests/HeifAvifRecoveryCli.cpp").read_text(encoding="utf-8")

assert "static thread_local HeifWicThreadState state" in wic
assert "IWICImagingFactory* Factory()" in wic
assert "context.pixels.resize" in wic
assert "factory->CreateDecoderFromFilename" in wic
assert "converter->CopyPixels" in wic

assert "static thread_local WorkerLibraryInit state" in builtin
assert "LibraryThreadState().Acquire(api)" in builtin
assert "api->deinit()" in builtin
assert "api.alloc()" in builtin
assert "api.decode(handle" in builtin

assert "JPEGSNOOP_TEST_VERIFY_EXPORTED_HEIF" in cli
print("HEIF/AVIF per-worker codec setup wiring: PASS")
