// Standalone native-library routing probe. GPL-2.0-or-later.
#include "../source/native_core/Recovery.h"
#include "../source/JpegCarver.h"
#include "../source/PngRecovery.h"
#include "../source/TiffDngRecovery.h"
#include "../source/UnifiedSignatureScanner.h"

#include <array>
#include <filesystem>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
namespace core = jpegsnoop::core;
namespace fs = std::filesystem;

fs::path Path(const std::wstring& text) {
#ifdef _WIN32
    return fs::path(text);
#else
    return fs::path(std::string(text.begin(), text.end()));
#endif
}
std::wstring WidePath(const fs::path& path) {
#ifdef _WIN32
    return path.wstring();
#else
    const std::string value = path.string();
    return {value.begin(), value.end()};
#endif
}

void Json(const std::string& value) {
    constexpr char hex[] = "0123456789abcdef";
    std::cout << '"';
    for (const unsigned char byte : value) {
        if (byte == '"' || byte == '\\') std::cout << '\\' << static_cast<char>(byte);
        else if (byte < 32) std::cout << "\\u00" << hex[byte >> 4] << hex[byte & 15];
        else std::cout << static_cast<char>(byte);
    }
    std::cout << '"';
}
void Json(const std::wstring& value) {
#ifdef _WIN32
    constexpr char hex[] = "0123456789abcdef";
    std::cout << '"';
    for (const wchar_t unit : value) {
        const unsigned c = static_cast<unsigned>(unit);
        if (c == '"' || c == '\\') std::cout << '\\' << static_cast<char>(c);
        else if (c >= 32 && c < 127) std::cout << static_cast<char>(c);
        else std::cout << "\\u" << hex[(c >> 12) & 15] << hex[(c >> 8) & 15]
                       << hex[(c >> 4) & 15] << hex[c & 15];
    }
    std::cout << '"';
#else
    Json(std::string(value.begin(), value.end()));
#endif
}

std::uint64_t Number(const std::wstring& text) {
    if (text.empty()) throw std::invalid_argument("empty number");
    std::uint64_t value = 0;
    for (const wchar_t digit : text) {
        if (digit < L'0' || digit > L'9') throw std::invalid_argument("invalid number");
        const unsigned n = static_cast<unsigned>(digit - L'0');
        if (value > (std::numeric_limits<std::uint64_t>::max() - n) / 10)
            throw std::invalid_argument("overflowing number");
        value = value * 10 + n;
    }
    return value;
}

struct SeenEvent { core::EventKind kind; core::Stage stage; std::uint64_t exports; };
struct Observation {
    std::array<SeenEvent, 32> events{};
    std::size_t count = 0;
    std::uint64_t exported = 0;
    bool overflow = false;
    std::optional<core::Stage> cancelAfter;
    std::stop_source* stop = nullptr;
};
void Log(void* context, const core::LogEvent& event) noexcept {
    auto& seen = *static_cast<Observation*>(context);
    if (seen.count == seen.events.size()) seen.overflow = true;
    else seen.events[seen.count++] = {event.kind, event.stage, event.exports};
    if (event.kind == core::EventKind::completed && seen.cancelAfter == event.stage)
        seen.stop->request_stop();
}
void Exported(void* context, const core::ExportRecord&) noexcept {
    ++static_cast<Observation*>(context)->exported;
}

// Direct production calls are a routing oracle only. Python independently
// supplies the known original object bytes/ranges; these calls are not a
// second implementation of PNG/JPEG/TIFF or a pixel-decoding proof.
core::RecoveryResult Direct(const core::InputFile& input,
                            const core::RecoveryOptions& options,
                            const core::ExportPlan& plan) {
    core::RecoveryResult result;
    const fs::path root = fs::absolute(Path(plan.directory));
    fs::create_directories(root / "reports");
    result.inputBytes = fs::file_size(Path(input.path));
    const auto wants = [&](core::Format format) { return (options.formats & core::Select(format)) != 0; };
    const auto prefix = [&](const char* folder) {
        fs::create_directories(root / folder);
        return WidePath(root / folder / Path(plan.stem));
    };
    const auto report = [&](const wchar_t* family) {
        return WidePath(root / "reports" / Path(plan.stem + L"." + family + L".txt"));
    };
    modernscan::Index index;
    modernscan::Statistics scan;
    const modernscan::Index* selected = nullptr;
    if (options.sharedSignatureIndex && modernscan::ScanFile(input.path, index, scan)) selected = &index;
    bool okay = true;
    if (wants(core::Format::jpeg)) {
        modernjpeg::Statistics stats;
        std::vector<std::wstring> files;
        okay = modernjpeg::RecoverFile(input.path, prefix("JPG"), report(L"jpeg"), stats,
            &files, selected, options.maximumBytes, options.minimumBytes) && okay;
        for (const auto& file : files) {
            core::ExportRecord item;
            item.format = core::Format::jpeg;
            item.path = file;
            item.bytes = fs::file_size(Path(file));
            result.exports.push_back(std::move(item));
        }
    }
    if (wants(core::Format::png) || wants(core::Format::apng)) {
        modernpng::Statistics stats;
        std::vector<modernpng::Recovered> files;
        okay = modernpng::CarveFile(input.path, prefix("PNG"), report(L"png"),
            wants(core::Format::png), wants(core::Format::apng), options.deepCheck,
            stats, &files, selected, options.maximumBytes, options.minimumBytes) && okay;
        for (const auto& file : files) {
            core::ExportRecord item;
            item.format = file.inspection.animated ? core::Format::apng : core::Format::png;
            item.path = file.path;
            item.bytes = file.inspection.bytes;
            item.structure = file.inspection.complete ? core::Structure::complete : core::Structure::partial;
            result.exports.push_back(std::move(item));
        }
    }
    if (wants(core::Format::tiff) || wants(core::Format::dng)) {
        moderntiff::Statistics stats;
        std::vector<moderntiff::Recovered> files;
        const std::wstring tiff = prefix("TIFF"), dng = prefix("DNG");
        okay = moderntiff::CarveFile(input.path, tiff, dng, report(L"tiff"),
            wants(core::Format::tiff), wants(core::Format::dng), options.deepCheck,
            stats, &files, selected, options.maximumBytes, options.minimumBytes) && okay;
        for (const auto& file : files) {
            core::ExportRecord item;
            item.format = file.inspection.dng ? core::Format::dng : core::Format::tiff;
            item.path = file.path;
            item.bytes = file.inspection.bytes;
            item.sourceRange = core::ByteRange{file.inspection.sourceOffset, file.inspection.bytes};
            item.structure = file.inspection.complete ? core::Structure::complete : core::Structure::partial;
            result.exports.push_back(std::move(item));
        }
    }
    result.completion = okay ? core::Completion::completed : core::Completion::recovery_error;
    return result;
}

int Run(const std::vector<std::wstring>& args) {
    if (args.size() != 10 && args.size() != 11) {
        std::cerr << "MODE INPUT DIRECTORY STEM FORMAT_BITS MIN MAX INDEX CANCEL_AFTER [EXPECTED_BYTES]\n";
        return 2;
    }
    core::InputFile input{args[2], {}};
    if (args.size() == 11) input.expectedBytes = Number(args[10]);
    core::ExportPlan destination{args[3], args[4]};
    core::RecoveryOptions options;
    const auto formats = Number(args[5]);
    if (formats > std::numeric_limits<std::uint32_t>::max()) return 2;
    options.formats = static_cast<std::uint32_t>(formats);
    options.minimumBytes = Number(args[6]);
    options.maximumBytes = Number(args[7]);
    if (args[8] != L"0" && args[8] != L"1") return 2;
    options.sharedSignatureIndex = args[8] == L"1";
    core::WorkerBudget workers;
    std::stop_source stop;
    Observation seen;
    seen.stop = &stop;
    if (args[9] == L"before") stop.request_stop();
    else if (args[9] != L"none") {
        for (const auto stage : {core::Stage::signatures, core::Stage::jpeg,
                                 core::Stage::png, core::Stage::tiff}) {
            const std::string name(core::Name(stage));
            if (args[9] == std::wstring(name.begin(), name.end())) seen.cancelAfter = stage;
        }
        if (!seen.cancelAfter) return 2;
    }
    core::RecoveryResult result;
    if (args[1] == L"run") result = core::RunFile(input, options, destination, workers,
        stop.get_token(), core::Observer{&seen, Log, Exported});
    else if (args[1] == L"direct" && args[9] == L"none") result = Direct(input, options, destination);
    else return 2;

    std::cout << "{\"completion\":";
    Json(core::Name(result.completion));
    std::cout << ",\"input_bytes\":" << result.inputBytes
              << ",\"input_error\":" << static_cast<unsigned>(result.inputError)
              << ",\"peak_workers\":" << workers.Peak()
              << ",\"active_workers\":" << workers.Active()
              << ",\"export_notices\":" << seen.exported
              << ",\"observer_overflow\":" << (seen.overflow ? "true" : "false")
              << ",\"diagnostic\":";
    Json(result.diagnostic);
    std::cout << ",\"exports\":[";
    bool first = true;
    for (const auto& file : result.exports) {
        if (!first) std::cout << ',';
        first = false;
        std::cout << "{\"format\":"; Json(core::Name(file.format));
        std::cout << ",\"path\":"; Json(file.path);
        std::cout << ",\"bytes\":" << file.bytes
                  << ",\"structure\":" << static_cast<unsigned>(file.structure)
                  << ",\"source_offset\":";
        if (file.sourceRange) std::cout << file.sourceRange->offset; else std::cout << "null";
        std::cout << '}';
    }
    std::cout << "],\"stages\":[";
    first = true;
    for (const auto& stage : result.stages) {
        if (!first) std::cout << ',';
        first = false;
        std::cout << "{\"stage\":"; Json(core::Name(stage.stage));
        std::cout << ",\"succeeded\":" << (stage.succeeded ? "true" : "false")
                  << ",\"candidates\":" << stage.candidates
                  << ",\"complete\":" << stage.complete
                  << ",\"partial\":" << stage.partial
                  << ",\"skipped_size\":" << stage.skippedSize << ",\"report\":";
        Json(stage.reportPath);
        std::cout << '}';
    }
    std::cout << "],\"events\":[";
    for (std::size_t i = 0; i < seen.count; ++i) {
        if (i) std::cout << ',';
        std::cout << "{\"stage\":"; Json(core::Name(seen.events[i].stage));
        std::cout << ",\"kind\":" << static_cast<unsigned>(seen.events[i].kind)
                  << ",\"exports\":" << seen.events[i].exports << '}';
    }
    std::cout << "]}\n";
    return 0; // Python asserts the exact typed outcome, including failures.
}
} // namespace

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
#else
int main(int argc, char** argv) {
#endif
    try {
        std::vector<std::wstring> args;
        for (int i = 0; i < argc; ++i) {
#ifdef _WIN32
            args.emplace_back(argv[i]);
#else
            const std::string value(argv[i]);
            args.emplace_back(value.begin(), value.end());
#endif
        }
        return Run(args);
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 90;
    }
}
