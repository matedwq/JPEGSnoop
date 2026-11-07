// Exercise the actual production Reader, including cache state and seeks.
#include "../source/JpegCarver.cpp"
#include <cassert>
#include <random>

int main(int argc, char** argv)
{
	assert(argc == 2);
	const std::string path = std::string(argv[1]) + "/reader_ff.bin";
	std::mt19937 random(8859);
	std::uint64_t comparisons = 0;
	for (unsigned pattern = 0; pattern < 6; ++pattern) {
		std::vector<unsigned char> bytes(3 * 65536 + 19, 0x35);
		for (std::size_t i = 0; i < bytes.size(); ++i) {
			if (pattern == 1) bytes[i] = 0xFF;
			if (pattern == 2) bytes[i] = static_cast<unsigned char>(random());
			if (pattern == 3 && i % 65536 >= 65532) bytes[i] = 0xFF;
			if (pattern == 4 && i % 65536 < 4) bytes[i] = 0xFF;
			if (pattern == 5 && i % 257 == 0) bytes[i] = 0xFF;
		}
		bytes.back() = 0xFF;
		FILE* output = std::fopen(path.c_str(), "wb");
		assert(output && std::fwrite(bytes.data(), 1, bytes.size(), output) == bytes.size());
		assert(std::fclose(output) == 0);
		for (std::uint64_t size : {0ULL, 1ULL, 2ULL, 65535ULL, 65536ULL,
			65537ULL, static_cast<unsigned long long>(bytes.size())}) {
			modernjpeg::File file(std::fopen(path.c_str(), "rb"), &std::fclose);
			assert(file);
			modernjpeg::Reader reader(file.get(), size);
			std::uint64_t expected = 0;
			for (unsigned operation = 0; operation < 25000; ++operation) {
				const unsigned kind = operation % 5;
				if (kind == 0) {
					// Reads before/after seeks expose stale-cache and logical-EOF errors.
					const std::uint64_t target = random() % (size + 2);
					const bool valid = target <= size;
					assert(reader.Seek(target) == valid);
					if (valid) expected = target;
				} else if (kind == 1) {
					const int value = expected < size ? bytes[expected++] : -1;
					assert(reader.Read() == value);
				} else if (kind == 2) {
					const int hi = expected < size ? bytes[expected++] : -1;
					const int lo = expected < size ? bytes[expected++] : -1;
					assert(reader.Read16() == (hi < 0 || lo < 0 ? -1 : (hi << 8) | lo));
				} else {
					while (expected < size && bytes[expected] != 0xFF) ++expected;
					const bool found = expected < size;
					if (found) ++expected;
					assert(reader.SkipToFF() == found);
				}
				assert(reader.Pos() == expected);
				++comparisons;
			}
		}
	}
	// Physical EOF before the declared size must stop at the same position as
	// a scalar Read loop, without examining uninitialized cache bytes.
	FILE* output = std::fopen(path.c_str(), "wb");
	assert(output && std::fputc(0x35, output) == 0x35);
	assert(std::fclose(output) == 0);
	{
		modernjpeg::File file(std::fopen(path.c_str(), "rb"), &std::fclose);
		assert(file);
		modernjpeg::Reader reader(file.get(), 65537);
		assert(!reader.SkipToFF() && reader.Pos() == 1);
		assert(reader.Read() == -1 && reader.Pos() == 1);
	}
	assert(std::remove(path.c_str()) == 0);
	std::printf("PASS: %llu Reader operations; cache, logical/physical EOF, FF density and seeks\n",
		static_cast<unsigned long long>(comparisons));
}
