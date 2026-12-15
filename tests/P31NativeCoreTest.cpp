// Native reader, publication and admission contracts. GPL-2.0-or-later.
#include "../source/native_core/Recovery.h"

#include <array>
#include <chrono>
#include <condition_variable>
#include <filesystem>
#include <iostream>
#include <limits>
#include <mutex>
#include <stdexcept>
#include <thread>
#include <vector>

namespace {
namespace core = jpegsnoop::core;
namespace fs = std::filesystem;

void Require(bool value, const char* message) {
    if (!value) throw std::runtime_error(message);
}
void Pass(const char* name) { std::cout << "PASS " << name << '\n'; }
std::wstring WidePath(const fs::path& path) {
#ifdef _WIN32
    return path.wstring();
#else
    const auto bytes = path.string();
    return {bytes.begin(), bytes.end()};
#endif
}
fs::path Path(const std::wstring& path) {
#ifdef _WIN32
    return fs::path(path);
#else
    return fs::path(std::string(path.begin(), path.end()));
#endif
}

struct Gate {
    std::mutex mutex;
    std::condition_variable changed;
    unsigned entered = 0;
    bool released = false;
    std::stop_source stop;
};
void Hold(void* pointer, const core::LogEvent& event) noexcept {
    if (event.stage != core::Stage::input || event.kind != core::EventKind::started) return;
    auto& gate = *static_cast<Gate*>(pointer);
    std::unique_lock lock(gate.mutex);
    ++gate.entered;
    gate.changed.notify_all();
    gate.changed.wait(lock, [&] { return gate.released; });
}
struct Join final {
    Gate& gate;
    std::vector<std::thread>& threads;
    ~Join() noexcept {
        gate.stop.request_stop();
        {
            std::lock_guard lock(gate.mutex);
            gate.released = true;
        }
        gate.changed.notify_all();
        for (auto& thread : threads) if (thread.joinable()) thread.join();
    }
};

void Budget(unsigned limit, const core::InputFile& input, const fs::path& root) {
    core::WorkerBudget budget(limit);
    core::RecoveryOptions options;
    options.formats = core::Select(core::Format::png);
    options.minimumBytes = 0;
    const core::ExportPlan plan{WidePath(root / ("budget_" + std::to_string(limit))), L"probe"};
    std::vector<core::Completion> results(limit, core::Completion::invalid_request);
    std::atomic<bool> threadFailure{false};
    Gate gate;
    std::vector<std::thread> threads;
    {
        Join cleanup{gate, threads};
        threads.reserve(limit);
        for (unsigned i = 0; i < limit; ++i) {
            threads.emplace_back([&, i] {
                try {
                    results[i] = core::RunFile(input, options, plan, budget,
                        gate.stop.get_token(), {&gate, Hold, nullptr}).completion;
                } catch (...) { threadFailure.store(true); }
            });
        }
        std::unique_lock lock(gate.mutex);
        const bool ready = gate.changed.wait_for(lock, std::chrono::seconds(20),
            [&] { return gate.entered == limit || threadFailure.load(); });
        lock.unlock();
        Require(ready && !threadFailure.load(), "worker admission rendezvous");
        Require(budget.Active() == limit && budget.Peak() == limit, "worker budget peak");
        const auto extra = core::RunFile(input, options, plan, budget);
        Require(extra.completion == core::Completion::worker_busy, "worker ceiling admission");
        Require(!fs::exists(Path(plan.directory)), "admission/cancel has no output effects");
    }
    Require(!threadFailure.load() && budget.Active() == 0 && budget.Peak() == limit,
            "worker slot release");
    for (const auto result : results) Require(result == core::Completion::cancelled, "worker cancellation");
    Require(!fs::exists(Path(plan.directory)), "cancelled workers leave no output");
    std::cout << "PASS worker_budget_" << limit << '\n';
}

int Run(const std::wstring& inputPath, const std::wstring& sparsePath,
        const std::wstring& outputPath) {
    const fs::path output = Path(outputPath);
    fs::create_directories(output);
    core::IoError error = core::IoError::none;
    core::ReadOnlyInput input;
    Require(input.Open({inputPath, {}}, error), "open input");
    Require(input.Size() == fs::file_size(Path(inputPath)), "independent input size");
    const auto length = input.Size();
    std::array<std::byte, 4> first{};
    Require(input.Read({0, first.size()}, first, error), "bounded prefix read");
    Require(input.Read({length, 0}, {}, error), "zero read at EOF");
    Require(!input.Read({length, 1}, first, error) && error == core::IoError::invalid_range,
            "reject out-of-range read");
    Require(!input.Read({0, 3}, first, error), "reject mismatched destination length");
    Require(!core::ByteRange{std::numeric_limits<std::uint64_t>::max(), 2}.Fits(length),
            "overflow range does not wrap");
    Pass("bounded_read_and_overflow");

    Require(!input.Open({inputPath, length + 1}, error) && error == core::IoError::size_changed,
            "stale catalogue length");
    Require(input.IsOpen() && input.Size() == length && input.Read({0, first.size()}, first, error),
            "failed reopen preserves prior handle");
    std::wstring badPath(inputPath);
    badPath.push_back(L'\0');
    badPath += L"ignored";
    Require(!input.Open({badPath, {}}, error) && error == core::IoError::invalid_path,
            "reject NUL path");
    Pass("stale_size_and_path_contract");

    core::ReadOnlyInput moved(std::move(input));
    Require(!input.IsOpen() && moved.Size() == length, "move input handle");
    input = std::move(moved);
    Require(input.IsOpen() && !moved.IsOpen(), "move assign input handle");
    Pass("input_handle_ownership");

    constexpr std::uint64_t offset = (1ULL << 32) + 13;
    constexpr std::array<std::byte, 16> marker{
        std::byte{'P'}, std::byte{'3'}, std::byte{'1'}, std::byte{'-'},
        std::byte{'6'}, std::byte{'4'}, std::byte{'B'}, std::byte{'I'},
        std::byte{'T'}, std::byte{'-'}, std::byte{'R'}, std::byte{'A'},
        std::byte{'N'}, std::byte{'G'}, std::byte{'E'}, std::byte{'!'}};
    core::ReadOnlyInput sparse;
    Require(sparse.Open({sparsePath, offset + marker.size()}, error), "open >4GiB sparse input");
    std::array<std::byte, marker.size()> actual{};
    Require(sparse.Read({offset, marker.size()}, actual, error) && actual == marker,
            "64-bit source position");
    Pass("sparse_64bit_read");

    const std::wstring wanted = WidePath(output / "span.export.bin");
    std::wstring written, again;
    Require(sparse.Export({offset, marker.size()}, wanted, written, error), "safe range copy");
    Require(sparse.Export({offset, marker.size()}, wanted, again, error) && again != written,
            "no overwrite on repeated range copy");
    for (const auto& copy : {written, again}) {
        core::ReadOnlyInput saved;
        Require(saved.Open({copy, marker.size()}, error) &&
                saved.Read({0, marker.size()}, actual, error) && actual == marker,
                "exact committed export bytes");
    }
    Require(!sparse.Export({offset, 0}, wanted, again, error) && again.empty(), "no zero-length publication");
    Require(!sparse.Export({std::numeric_limits<std::uint64_t>::max(), 4}, wanted, again, error),
            "no overflowing publication");
    Require(!sparse.Export({offset, marker.size()}, WidePath(output / "absent" / "image.bin"), again, error) &&
                error == core::IoError::export_failed, "publication failure surfaced");
    Require(sparse.Read({offset, marker.size()}, actual, error) && actual == marker,
            "source unchanged after range exports");
    Pass("safe_export_commit_collision_failure");

    core::RecoveryOptions options;
    const core::InputFile request{inputPath, length};
    const core::ExportPlan plan{WidePath(output / "invalid"), L"test"};
    for (const unsigned value : {0u, 129u}) {
        core::WorkerBudget invalid(value);
        Require(core::RunFile(request, options, plan, invalid).completion == core::Completion::invalid_request,
                "invalid worker budget");
    }
    Require(!fs::exists(Path(plan.directory)), "invalid admission has no output");
    Pass("worker_budget_validation");
    for (const unsigned limit : {1u, 2u, 4u, 128u}) Budget(limit, request, output);
    Pass("native_core_contracts");
    return 0;
}
} // namespace

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
#else
int main(int argc, char** argv) {
#endif
    if (argc != 4) return 2;
    try {
#ifdef _WIN32
        return Run(argv[1], argv[2], argv[3]);
#else
        const auto wide = [](const char* text) {
            const std::string value(text);
            return std::wstring(value.begin(), value.end());
        };
        return Run(wide(argv[1]), wide(argv[2]), wide(argv[3]));
#endif
    } catch (const std::exception& error) {
        std::cerr << "FAIL " << error.what() << '\n';
        return 1;
    }
}
