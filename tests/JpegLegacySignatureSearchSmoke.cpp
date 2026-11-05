// Portable regression for the exact FF D8 FF search in WindowBuf::BufSearch.
// Compile: g++ -std=c++17 -O2 -Isource
//     tests/JpegLegacySignatureSearchSmoke.cpp -o /tmp/legacy_sig_test
#include "LegacyScanFast.h"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <random>
#include <vector>

struct TestBuffer {
    const std::vector<unsigned char>& bytes;
    std::size_t start = 0;
    std::size_t count = 0;
    std::size_t limit = 19;
    std::size_t reverse = 3;
    bool ok = false;

    void load(std::size_t offset) {
        ok = false;
        start = count = 0;
        const std::size_t adjusted = offset >= reverse ? offset - reverse : 0;
        if (adjusted >= bytes.size()) return;
        start = adjusted;
        count = std::min(limit, bytes.size() - adjusted);
        ok = count != 0;
    }
    unsigned byteAt(std::size_t offset) {
        if (offset < start || offset - start >= count) load(offset);
        if (offset >= start && offset - start < count) return bytes[offset];
        ok = false;
        return 0;
    }
    std::size_t skipNonFF(std::size_t offset) const {
        if (!ok || offset >= bytes.size() || offset < start ||
            offset - start >= count) return 0;
        const std::size_t relative = offset - start;
        return modernjpeg::SkipNonFF(bytes.data() + offset, count - relative);
    }
};

struct Result {
    bool found;
    std::size_t position;
    bool bufferOk;
    std::size_t skipped;
};

static Result search(const std::vector<unsigned char>& bytes, std::size_t initial,
                     bool fast, std::size_t cacheLimit, std::size_t reverse,
                     bool cachedSoi = false)
{
    TestBuffer cache{bytes};
    cache.limit = cacheLimit;
    cache.reverse = reverse;
    cache.load(0);  // AnalyzeOpen() preloads the first file window.
    std::size_t pos = initial;
    std::size_t totalSkipped = 0;
    bool found = false;
    bool done = false;
    for (std::size_t loops = 0; !done && loops < bytes.size() + 2; ++loops) {
        if (fast && bytes.size() > 3 && pos < bytes.size() - 3) {
            const std::size_t first = pos + 1;
            const std::size_t last = bytes.size() - 2;
            if (first < last) {
                const std::size_t skipped = std::min(cache.skipNonFF(first), last - first);
                pos += skipped;
                totalSkipped += skipped;
            }
        }

        ++pos;
        if (pos + 2 >= bytes.size()) done = true;
        bool available = false;
        bool matches = false;
        if (fast && cachedSoi && cache.ok) {
            matches = modernjpeg::MatchCachedJpegSoi(
                cache.bytes.data() + cache.start, cache.start, cache.count,
                pos, available);
        }
        const unsigned value = available ? (matches ? 0xFFD8FF : 0) :
            (cache.byteAt(pos) << 16) +
            (cache.byteAt(pos + 1) << 8) + cache.byteAt(pos + 2);
        if (value == 0xFFD8FF) {
            found = true;
            done = true;
        }
    }
    return {found, pos, cache.ok, totalSkipped};
}

static bool equivalent(const std::vector<unsigned char>& bytes, std::size_t start,
                       std::size_t window, std::size_t reverse,
                       std::uint64_t& totalSkipped)
{
    const Result original = search(bytes, start, false, window, reverse);
    const Result accelerated = search(bytes, start, true, window, reverse);
    const Result cached = search(bytes, start, true, window, reverse, true);
    totalSkipped += accelerated.skipped;
    if (original.found == accelerated.found &&
        original.position == accelerated.position &&
        original.bufferOk == accelerated.bufferOk &&
        original.found == cached.found &&
        original.position == cached.position &&
        original.bufferOk == cached.bufferOk &&
        accelerated.skipped == cached.skipped) return true;
    std::cerr << "Mismatch len=" << bytes.size() << " start=" << start
              << " win=" << window << " rev=" << reverse
              << " original=" << original.found << "/" << original.position
              << "/" << original.bufferOk << " fast=" << accelerated.found
              << "/" << accelerated.position << "/" << accelerated.bufferOk
              << " cached=" << cached.found << "/" << cached.position
              << "/" << cached.bufferOk << '\n';
    return false;
}

int main()
{
    std::uint64_t checked = 0;
    std::uint64_t skipped = 0;
    const unsigned char alphabet[] = {0x00, 0x42, 0xFF, 0xD8, 0xD9, 0xD0, 0x7F};
    for (std::size_t len = 0; len <= 5; ++len) {
        std::size_t combinations = 1;
        for (std::size_t i = 0; i < len; ++i) combinations *= 7;
        for (std::size_t value = 0; value < combinations; ++value) {
            std::vector<unsigned char> bytes(len);
            std::size_t digits = value;
            for (auto& byte : bytes) { byte = alphabet[digits % 7]; digits /= 7; }
            for (std::size_t first = 0; first <= len; ++first) {
                for (const unsigned window : {1U, 2U, 3U, 17U}) {
                    if (!equivalent(bytes, first, window, 1, skipped)) return 1;
                    ++checked;
                }
            }
        }
    }

    std::mt19937_64 random(0x186432026ULL);
    for (std::size_t i = 0; i < 100000; ++i) {
        const std::size_t length = random() % 2048;
        std::vector<unsigned char> bytes(length);
        for (auto& byte : bytes) {
            byte = random() % 13 == 0 ? 0xFF : static_cast<unsigned char>(random());
        }
        if (length >= 3 && random() % 2 == 0) {
            const std::size_t at = random() % (length - 2);
            bytes[at] = 0xFF; bytes[at + 1] = 0xD8; bytes[at + 2] = 0xFF;
        }
        const std::size_t first = random() % (length + 1);
        const std::size_t window = 1 + random() % 257;
        const std::size_t reverse = random() % 17;
        if (!equivalent(bytes, first, window, reverse, skipped)) return 1;
        ++checked;
    }
    std::cout << "Signature scan equality: " << checked
              << " cases, offsets/EOF states identical, " << skipped
              << " non-FF bytes bypassed.\n";

#ifdef LEGACY_SIGNATURE_BENCHMARK
    std::vector<unsigned char> bytes(16 * 1024 * 1024, 0x42);
    for (std::size_t i = 29; i < bytes.size(); i += 211) bytes[i] = 0xFF;
    bytes[bytes.size() - 3] = 0xFF;
    bytes[bytes.size() - 2] = 0xD8;
    bytes[bytes.size() - 1] = 0xFF;
    for (unsigned mode = 0; mode < 3; ++mode) {
        const auto begin = std::chrono::steady_clock::now();
        for (unsigned trial = 0; trial < 3; ++trial) {
            const Result result = search(bytes, 0, mode != 0, 131072,
                                         16384, mode == 2);
            // The legacy loop's final starting position is EOF-2; a signature
            // beginning at EOF-3 is reachable (and must still be found).
            if (!result.found || result.position != bytes.size() - 3) return 2;
        }
        const auto end = std::chrono::steady_clock::now();
        std::cout << (mode == 2 ? "cached 3-byte probe" :
                      (mode == 1 ? "cached memchr" : "original per-position search"))
                  << ": " << std::chrono::duration<double, std::milli>(end - begin).count()
                  << " ms (3 x 16 MiB simulated cache)\n";
    }
#endif
    return 0;
}
