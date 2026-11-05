// Portable regression test for the 1.8.6.4.2 legacy entropy-pass shortcut.
// Compile: g++ -std=c++17 -O2 -Wall -Wextra -pedantic
//          -Isource tests/JpegLegacyScanFastSmoke.cpp -o /tmp/legacy_scan_test
#include "LegacyScanFast.h"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <random>
#include <vector>

struct TestBuffer {
    const std::vector<unsigned char>& bytes;
    std::size_t windowStart = 0;
    std::size_t windowSize = 0;
    std::size_t windowLimit = 19;
    std::size_t reverseAllowance = 3;
    bool ok = true;

    void load(std::size_t pos) {
        ok = false;
        windowStart = 0;
        windowSize = 0;
        const std::size_t adjusted = pos >= reverseAllowance ? pos - reverseAllowance : 0;
        if (adjusted >= bytes.size()) return;
        windowStart = adjusted;
        windowSize = std::min(windowLimit, bytes.size() - adjusted);
        ok = windowSize != 0;
    }

    unsigned char byteAt(std::size_t pos) {
        if (!(pos >= windowStart && pos - windowStart < windowSize)) {
            load(pos);
        }
        if (pos >= windowStart && pos - windowStart < windowSize) {
            return bytes[pos];
        }
        ok = false;
        return 0;
    }

    std::size_t skipNonFF(std::size_t pos) {
        if (!ok || pos >= bytes.size()) return 0;
        if (pos < windowStart || pos - windowStart >= windowSize) return 0;
        const std::size_t rel = pos - windowStart;
        return modernjpeg::SkipNonFF(bytes.data() + windowStart + rel,
                                     windowSize - rel);
    }
};

struct ScanResult {
    std::size_t position;
    bool markerFound;
    bool bufferOk;
};

static ScanResult scan(const std::vector<unsigned char>& bytes, std::size_t start,
                       bool fast, std::size_t windowLimit, std::size_t reverseAllowance)
{
    TestBuffer buffer{bytes};
    buffer.windowLimit = windowLimit;
    buffer.reverseAllowance = reverseAllowance;
    // The real SOS header leaves a valid buffer window before scanning.
    if (start < bytes.size()) (void)buffer.byteAt(start);

    std::size_t pos = start;
    bool done = false;
    for (std::size_t steps = 0; !done && steps <= bytes.size() + 2; ++steps) {
        if (fast) pos += buffer.skipNonFF(pos);
        unsigned byte = buffer.byteAt(pos++);
        if (byte == 0xFF) {
            byte = buffer.byteAt(pos++);
            if (byte != 0x00 && (byte < 0xD0 || byte > 0xD7)) {
                done = true;
                pos -= 2;
            }
        }
        if (!buffer.ok) break;
    }
    return {pos, done, buffer.ok};
}

static bool equivalent(const std::vector<unsigned char>& bytes, std::size_t start,
                       std::size_t windowLimit, std::size_t reverseAllowance)
{
    const ScanResult oldPath = scan(bytes, start, false, windowLimit, reverseAllowance);
    const ScanResult fastPath = scan(bytes, start, true, windowLimit, reverseAllowance);
    if (oldPath.position == fastPath.position &&
        oldPath.markerFound == fastPath.markerFound &&
        oldPath.bufferOk == fastPath.bufferOk) {
        return true;
    }
    std::cerr << "Mismatch len=" << bytes.size() << " start=" << start
              << " window=" << windowLimit << " reverse=" << reverseAllowance
              << " old=" << oldPath.position << "/" << oldPath.markerFound
              << "/" << oldPath.bufferOk
              << " fast=" << fastPath.position << "/" << fastPath.markerFound
              << "/" << fastPath.bufferOk << '\n';
    return false;
}

int main() {
    std::mt19937_64 rng(0x18642026U);
    std::size_t checked = 0;

    // Exhaustive small entropy streams with all JPEG-relevant byte classes:
    // ordinary data, FF, 00 stuffing, D0/D7 restart, D8/D9 marker.
    const unsigned char alphabet[] = {0x00, 0x42, 0xFF, 0xD0, 0xD7, 0xD8, 0xD9};
    for (std::size_t len = 0; len <= 5; ++len) {
        std::size_t combinations = 1;
        for (std::size_t k = 0; k < len; ++k) combinations *= 7;
        for (std::size_t n = 0; n < combinations; ++n) {
            std::vector<unsigned char> bytes(len);
            std::size_t digits = n;
            for (auto& byte : bytes) {
                byte = alphabet[digits % 7];
                digits /= 7;
            }
            for (std::size_t start = 0; start <= len; ++start) {
                for (std::size_t window : {1U, 2U, 3U, 19U}) {
                    if (!equivalent(bytes, start, window, 1)) return 1;
                    ++checked;
                }
            }
        }
    }

    for (unsigned n = 0; n < 60000; ++n) {
        const std::size_t len = rng() % 2048;
        std::vector<unsigned char> bytes(len);
        for (auto& byte : bytes) {
            const unsigned v = static_cast<unsigned>(rng() % 32);
            byte = v == 0 ? 0xFF : (v == 1 ? 0x00 :
                   (v == 2 ? 0xD0 : (v == 3 ? 0xD7 :
                   (v == 4 ? 0xD9 : static_cast<unsigned char>(rng() % 256)))));
        }
        const std::size_t start = rng() % (len + 1);
        const std::size_t window = 1 + rng() % 257;
        const std::size_t reverse = rng() % 17;
        if (!equivalent(bytes, start, window, reverse)) return 1;
        ++checked;
    }

    std::cout << "Legacy scan fast-path matches original in " << checked
              << " cases (marker offset, EOF status and final position).\n";

#ifdef LEGACY_SCAN_BENCHMARK
    // Synthetic first-pass benchmark, NOT a full JPEGsnoop/MFC benchmark.
    std::vector<unsigned char> entropy(16 * 1024 * 1024, 0x42);
    for (std::size_t i = 256; i + 1 < entropy.size() - 2; i += 257) {
        entropy[i] = 0xFF;
        entropy[i + 1] = 0x00;
    }
    entropy[entropy.size() - 2] = 0xFF;
    entropy[entropy.size() - 1] = 0xD9;
    for (bool fast : {false, true}) {
        const auto begin = std::chrono::steady_clock::now();
        for (unsigned repeat = 0; repeat < 3; ++repeat) {
            const ScanResult result = scan(entropy, 0, fast, 131072, 16384);
            if (!result.markerFound || result.position != entropy.size() - 2) return 1;
        }
        const auto end = std::chrono::steady_clock::now();
        std::cout << (fast ? "cached memchr" : "per-byte Buf") << ": "
                  << std::chrono::duration<double, std::milli>(end - begin).count()
                  << " ms (3 x 16 MiB, simulated cache)\n";
    }
#endif
    return 0;
}
