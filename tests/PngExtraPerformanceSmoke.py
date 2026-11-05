"""1.8.6.5.6a: IO and WIC fast paths retain forensic verification rules."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]
png = (root / "source/PngRecovery.cpp").read_text(encoding="utf-8-sig")
extra = (root / "source/ExtraImageRecovery.cpp").read_text(encoding="utf-8-sig")

# Sequential CRC fetch must still read every byte and compare the on-disk CRC.
assert 'return !stored || std::fread(stored, 1, 4, file) == 4;' in png
assert 'crc != U32(stored)' in png
assert 'count != 0 && !ReadAt(file, pos, h, sizeof(h))' in png
assert 'if (crcChecks)' in png  # Disabled repair still retains structure-only parsing.
assert 'r.corrections.push_back' in png
assert 'r.animationDataCrcErrors' in png
assert 'std::min(h,' in png

# Scan only signature-leading bytes, preserving full candidate parsing.
for marker in ("'G'", "'B'", "'8'", "byte == 0", "byte == 0xff"):
    assert marker in extra, marker
assert 'NextSignatureLead(buffer.data(), next, valid)' in extra
assert 'next = i + 1;' in extra
assert 'if (candidate.empty()) continue;' in extra
assert '++stats.rejected;' in extra
assert 'std::memcmp(p, "GIF8", 4)' in extra
assert 'std::memcmp(p + 4, "JXL ", 4)' in extra

# WIC state is worker-local. Every file still creates its own decoder/frame.
assert 'static thread_local ExtraWicThreadState state;' in extra
assert 'IWICImagingFactory* factory = context.Factory();' in extra
assert 'factory->CreateDecoderFromFilename(path.c_str()' in extra
assert 'factory->CreateFormatConverter(&converter)' in extra
assert 'context.pixels.resize' in extra
assert 'converter->CopyPixels' in extra
assert 'if (decoder) decoder->Release();' in extra
assert 'if (frame) frame->Release();' in extra
print("PNG/Extra: safe CRC IO, SIMD candidate leads, worker-local WIC checks")
