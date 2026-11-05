// JPEGsnoop Modern 1.8.6.3 - low-overhead monotonic stage timings.
// Copyright (C) 2026 JPEGsnoop Modern contributors. GPL-2.0-or-later.
#pragma once

#include <chrono>
#include <cstdint>

namespace modernjpeg {

using PerfClock = std::chrono::steady_clock;

inline double ElapsedMilliseconds(PerfClock::time_point begin)
{
	return std::chrono::duration<double, std::milli>(PerfClock::now() - begin).count();
}

// Complete, optional timing of a single scope. All fields in public
// statistics structs default to zero, including on non-Windows platforms.
struct ScopedMilliseconds {
	double& destination;
	PerfClock::time_point begin;
	explicit ScopedMilliseconds(double& value) : destination(value), begin(PerfClock::now()) {}
	~ScopedMilliseconds() { destination += ElapsedMilliseconds(begin); }
	ScopedMilliseconds(const ScopedMilliseconds&) = delete;
	ScopedMilliseconds& operator=(const ScopedMilliseconds&) = delete;
};

// One independent legacy core per batch worker. Timings are inclusive
// monotonic wall times within that worker and do not affect decoder output.
struct LegacyStageTimings {
	double initialMs = 0;
	double searchMs = 0;
	double parseMs = 0;
	double exportMs = 0;
	double logMs = 0;
	std::uint64_t searchCalls = 0;
	std::uint64_t parseCalls = 0;
	std::uint64_t signatureSkipBytes = 0;
};

} // namespace modernjpeg
