// Common benchmark driver: compile against candidate or frozen b8 headers.
#include "JpegCarver.h"
#include <cstdio>
#include <cstdlib>

int main(int argc, char** argv)
{
	if (argc != 5) return 2;
	const auto wide = [](const char* text) {
		const std::string value(text);
		return std::wstring(value.begin(), value.end());
	};
	modernjpeg::Statistics stats;
	if (!modernjpeg::RecoverFile(wide(argv[1]), wide(argv[2]), wide(argv[3]), stats,
		nullptr, nullptr, std::strtoull(argv[4], nullptr, 10), 2048)) return 1;
	std::printf("parse_ms=%.6f copy_ms=%.6f total_ms=%.6f outputs=%llu skipped=%llu\n",
		stats.parseMs, stats.copyMs, stats.totalMs,
		static_cast<unsigned long long>(stats.recovered + stats.incomplete),
		static_cast<unsigned long long>(stats.skippedSize));
	return 0;
}
