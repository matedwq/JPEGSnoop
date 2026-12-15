// JPEGsnoop native configuration dependency/round-trip contracts. GPL-2.0-or-later.
#include "../source/native_app/Configuration.h"
#include <cstdint>
#include <cstdio>
#include <iomanip>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <variant>
#include <vector>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

using jpegsnoop::app::Configuration;
using jpegsnoop::app::ConfigurationServices;
#define CHECK(x) do { if (!(x)) throw std::runtime_error(#x); } while(false)

using Value = std::variant<std::uint32_t, std::wstring>;
struct Store {
    std::map<std::wstring, Value> values;
    unsigned writes = 0, directories = 0, dates = 0;
    bool writable = true;
    Store() {
        values[L"General\\UserDbPath"] = std::wstring(L"C:\\isolated\\db");
        values[L"General\\UpdateLastChk"] = std::wstring(L"20000102");
    }
    ConfigurationServices services() {
        return {
            [this](std::wstring_view key, std::uint32_t& result) {
                const auto i = values.find(std::wstring(key));
                if (i == values.end() || !std::holds_alternative<std::uint32_t>(i->second)) return false;
                result = std::get<std::uint32_t>(i->second); return true;
            },
            [this](std::wstring_view key, std::wstring& result) {
                const auto i = values.find(std::wstring(key));
                if (i == values.end() || !std::holds_alternative<std::wstring>(i->second)) return false;
                result = std::get<std::wstring>(i->second); return true;
            },
            [this](std::wstring_view key, std::uint32_t value) {
                ++writes; if (!writable) return false;
                values[std::wstring(key)] = value; return true;
            },
            [this](std::wstring_view key, std::wstring_view value) {
                ++writes; if (!writable) return false;
                values[std::wstring(key)] = std::wstring(value); return true;
            },
            [this] { ++directories; return std::wstring(L"D:\\explicit\\db"); },
            [this] { ++dates; return std::wstring(L"20000304"); }
        };
    }
};

std::string units(std::wstring_view value) {
    std::ostringstream output;
    output << std::hex << std::setfill('0');
    auto emit = [&](std::uint32_t unit) { output << std::setw(2) << (unit & 255) << std::setw(2) << (unit >> 8); };
    for (wchar_t ch : value) {
        const auto code = static_cast<std::uint32_t>(ch);
        if (code <= 0xffff) emit(code);
        else { CHECK(code <= 0x10ffff); emit(0xd800 + ((code - 0x10000) >> 10)); emit(0xdc00 + ((code - 0x10000) & 1023)); }
    }
    return output.str();
}

std::string state(const Configuration& c) {
    std::ostringstream output;
#define FIELD_Str(k,v) output << #v << " s " << units(c.v) << '\n';
#define FIELD_Bool(k,v) output << #v << " n " << (c.v ? 1 : 0) << '\n';
#define FIELD_Uint(k,v) output << #v << " n " << c.v << '\n';
#include "P21RegistrySchema.inl"
#undef FIELD_Str
#undef FIELD_Bool
#undef FIELD_Uint
    return output.str();
}

void observe(Store& storage, const char* label) {
    Configuration c(storage.services());
    c.RegistryLoad();
    const auto loaded = state(c);
    c.Dirty(false); c.RegistryStore(); CHECK(storage.writes == 0);
    c.Dirty(); c.RegistryStore(); CHECK(!c.bDirty && storage.writes == 36);
    const auto saved = storage.values;
    Configuration restarted(storage.services()); restarted.RegistryLoad();
    CHECK(state(restarted) == loaded && storage.values == saved);
    std::cout << "CASE " << label << '\n' << loaded;
    for (const auto& [key, value] : saved) {
        std::cout << units(key) << ' ';
        if (std::holds_alternative<std::uint32_t>(value)) std::cout << "n " << std::get<std::uint32_t>(value);
        else std::cout << "s " << units(std::get<std::wstring>(value));
        std::cout << '\n';
    }
}

int main() {
    try {
#ifdef _WIN32
        CHECK(_setmode(_fileno(stdout), _O_BINARY) != -1);
#endif
        unsigned cases = 0;
        Store initial; observe(initial, "defaults"); ++cases;
        CHECK(initial.directories == 0 && initial.dates == 0);
        std::vector<std::pair<std::wstring, bool>> schema;
#define FIELD_Str(k,v) schema.emplace_back(k, true);
#define FIELD_Bool(k,v) schema.emplace_back(k, false);
#define FIELD_Uint(k,v) schema.emplace_back(k, false);
#include "P21RegistrySchema.inl"
#undef FIELD_Str
#undef FIELD_Bool
#undef FIELD_Uint
        CHECK(schema.size() == 36);
        for (const auto& [key, string] : schema) {
            for (std::uint32_t value : {0u, 1u, 999u, 1048577u, 0xffffffffu}) {
                Store s; s.values[key] = value;
                const auto label = units(key) + "-number-" + std::to_string(value);
                observe(s, label.c_str()); ++cases;
            }
            for (const auto* value : {L"", L"???", L"C:\\Пример\\中文\\\U0001f4f7"}) {
                Store s; s.values[key] = std::wstring(value);
                const auto label = units(key) + "-string-" + units(value);
                observe(s, label.c_str()); ++cases;
            }
            (void)string;
        }
        for (unsigned unit = 0; unit <= 4; ++unit) {
            Store s; s.values[L"General\\BatchJpegExportLimitMb"] = 731u;
            s.values[L"General\\BatchMaxExportUnit"] = unit;
            Configuration c(s.services()); c.RegistryLoad();
            CHECK(c.nBatchMaxExportValue == 731 && c.nBatchMaxExportUnit == 2);
            observe(s, "missing-maximum-keeps-legacy-MiB-pair"); ++cases;
        }
        {
            Store s; s.values.clear();
            Configuration c(s.services()); c.RegistryLoad();
            CHECK(c.strDbDir == L"D:\\explicit\\db" && c.strUpdateLastChk == L"20000304");
            CHECK(s.directories == 1 && s.dates == 1 && c.bDirty);
            c.RegistryStore(); c.RegistryLoad(); CHECK(s.directories == 1 && s.dates == 1);
            c.nBatchWorkers = 17; c.bCoachDecodeIdct = false; c.Dirty(false);
            const auto before = state(c); c.UseDefaults(); CHECK(state(c) == before && !c.bDirty);
            c.CoachReset(); CHECK(c.bCoachDecodeIdct && c.bCoachReprocessAuto && c.bDirty);
            std::cout << "PASS explicit_environment_and_noop_defaults\n";
        }
        {
            Store s; s.writable = false; const auto before = s.values;
            Configuration c(s.services()); c.RegistryLoad(); c.RegistryStore();
            CHECK(!c.bDirty && s.writes == 36 && s.values == before);
            std::cout << "PASS preserved_release_write_failure_contract\n";
        }
        {
            Configuration c;
            bool rejected = false;
            try { c.RegistryLoad(); } catch (const std::logic_error&) { rejected = true; }
            CHECK(rejected);
            std::cout << "PASS explicit_required_environment\n";
        }
        std::cout << "PASS portable_configuration " << cases << '\n';
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
