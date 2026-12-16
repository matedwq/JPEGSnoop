// Shared observation only. The original parser/core and the native owner
// execute separately; no expectations or production parsing are defined here.
#include <cstdio>
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>
#include <stdexcept>
#include <functional>

#ifdef NATIVE_APP_COMMAND_LINE
#include "../source/native_app/CommandLine.h"
#include "../source/native_app/FileDiagnostics.h"
static std::vector<std::wstring> observedCommandMessages;
static std::vector<std::wstring> observedParserMessages;
using ObservedConfiguration = jpegsnoop::app::Configuration;
static std::wstring_view CommandText(const std::wstring& value) { return value; }
#else
using ObservedConfiguration = CSnoopConfig;
static std::wstring_view CommandText(const CString& value) {
    return {value.GetString(), static_cast<std::size_t>(value.GetLength())};
}
#endif

static void CommandNumber(FILE* file, std::uint32_t value) {
    if (std::fwrite(&value, sizeof(value), 1, file) != 1) throw std::runtime_error("command observation write");
}
static void CommandText(FILE* file, std::wstring_view value) {
    CommandNumber(file, static_cast<std::uint32_t>(value.size()));
    if (std::fwrite(value.data(), sizeof(wchar_t), value.size(), file) != value.size())
        throw std::runtime_error("command text write");
}
#include "NativeApplicationWindowObserver.inl"
static int ObserveFileErrors(const wchar_t* destination) {
    FILE* file = nullptr;
    if (_wfopen_s(&file, destination, L"wbx") || !file) return 215;
    try {
        CommandNumber(file, 0x31455246);
        // Exhaustive 16-bit Win32 error mapping, followed by every file-error
        // resource on named, unnamed and long paths. No MFC internals patched.
        CommandNumber(file, 65536);
        for (unsigned error = 0; error < 65536; ++error) {
#ifdef NATIVE_APP_COMMAND_LINE
            CommandNumber(file, jpegsnoop::app::FileExceptionCause(error));
#else
            CommandNumber(file, CFileException::OsErrorToException(error));
#endif
        }
        const std::wstring paths[]{L"C:\\fixture\\caf\u00e9.jpg", L"", std::wstring(530, L'x')};
        for (const auto& path : paths) {
            for (unsigned cause = 0; cause < 15; ++cause) {
#ifdef NATIVE_APP_COMMAND_LINE
                CommandText(file, jpegsnoop::app::FileExceptionMessage(cause, path));
#else
                CFileException error(static_cast<int>(cause), 0, path.c_str());
                wchar_t message[512]{};
                error.GetErrorMessage(message, 512);
                CommandText(file, std::wstring_view(message));
#endif
            }
        }
    } catch (...) { std::fclose(file); throw; }
    return std::fclose(file) ? 216 : 0;
}
static void CommandState(FILE* file, const ObservedConfiguration& c, unsigned shellAction,
                         std::wstring_view shellPath) {
    CommandNumber(file, 0x31434c4e);
    CommandNumber(file, shellAction); CommandText(file, shellPath);
#define NATIVE_CLI_BOOL(name) CommandNumber(file, c.name ? 1u : 0u)
    NATIVE_CLI_BOOL(bGuiMode); NATIVE_CLI_BOOL(bInteractive); NATIVE_CLI_BOOL(bCmdLineHelp);
    NATIVE_CLI_BOOL(bCmdLineOpenEn); NATIVE_CLI_BOOL(bCmdLineOutputEn); NATIVE_CLI_BOOL(bCmdLineBatchEn);
    NATIVE_CLI_BOOL(bCmdLineBatchRec); NATIVE_CLI_BOOL(bCmdLineExtractEn); NATIVE_CLI_BOOL(bCmdLineExtractDhtAvi);
    NATIVE_CLI_BOOL(bCmdLineDoneMsg); NATIVE_CLI_BOOL(bDecodeScanImg); NATIVE_CLI_BOOL(bDecodeMaker);
    NATIVE_CLI_BOOL(bOutputScanDump); NATIVE_CLI_BOOL(bHistoEn); NATIVE_CLI_BOOL(bDumpHistoY);
    NATIVE_CLI_BOOL(bOutputDHTexpand); NATIVE_CLI_BOOL(bExifHideUnknown);
#undef NATIVE_CLI_BOOL
    CommandNumber(file, static_cast<std::uint32_t>(c.eCmdLineOffset));
    CommandNumber(file, c.nCmdLineOffsetPos);
    CommandText(file, CommandText(c.strCmdLineOpenFname));
    CommandText(file, CommandText(c.strCmdLineOutputFname));
    CommandText(file, CommandText(c.strCmdLineBatchDirName));
    CommandNumber(file, static_cast<std::uint32_t>(observedParserMessages.size()));
    for (const auto& value : observedParserMessages) CommandText(file, value);
    CommandNumber(file, static_cast<std::uint32_t>(observedCommandMessages.size()));
    for (const auto& value : observedCommandMessages) CommandText(file, value);
}
static int RunCommandObservation(int argc, wchar_t** argv
#ifndef NATIVE_APP_COMMAND_LINE
    , const std::function<void()>& executeOriginal
#endif
) {
    if (argc < 3) return 210;
    if (std::wstring_view(argv[1]) == L"--window-search") {
        if (argc != 6) return 220;
        return ObserveWindowSearch(argv[2],argv[3],static_cast<unsigned>(_wcstoui64(argv[4],nullptr,10)),_wtoi(argv[5])!=0);
    }
    if (std::wstring_view(argv[1]) == L"--file-errors") return ObserveFileErrors(argv[2]);
    const bool execute = std::wstring_view(argv[1]) == L"--execute";
    if (!execute && std::wstring_view(argv[1]) != L"--parse") return 211;
    observedCommandMessages.clear(); observedParserMessages.clear();
#ifdef NATIVE_APP_COMMAND_LINE
    ObservedConfiguration configuration;
    std::vector<std::wstring_view> arguments;
    for (int i = 3; i < argc; ++i) arguments.emplace_back(argv[i]);
    const auto parsed = jpegsnoop::app::ParseCommandLine(arguments, configuration);
    observedParserMessages = parsed.diagnostics;
    const auto shell = static_cast<unsigned>(parsed.shellAction);
    const std::wstring path = parsed.guiOpenPath;
    if (execute) {
        jpegsnoop::forensic::SignatureDatabase signatures;
        jpegsnoop::app::RunCommandLine(configuration, signatures, {}, [](std::wstring_view value) {
            observedCommandMessages.emplace_back(value);
        });
    }
#else
    auto& configuration = *theApp.m_pAppConfig;
    configuration.bGuiMode = configuration.bInteractive = true;
    CMyCommandParser parsed(&configuration);
    for (int i = 3; i < argc; ++i) {
        const bool flag = argv[i][0] == L'-' || argv[i][0] == L'/';
        parsed.ParseParam(argv[i] + (flag ? 1 : 0), flag, i + 1 == argc);
    }
    const unsigned shell = parsed.m_nShellCommand == CCommandLineInfo::FileNew ? 0u :
        parsed.m_nShellCommand == CCommandLineInfo::FileOpen ? 1u :
        parsed.m_nShellCommand == CCommandLineInfo::FileNothing ? 2u : 99u;
    const std::wstring path(CommandText(parsed.m_strFileName));
    if (execute) executeOriginal();
#endif
    FILE* file = nullptr;
    if (_wfopen_s(&file, argv[2], L"wbx") || !file) return 212;
    try { CommandState(file, configuration, shell, path); }
    catch (...) { std::fclose(file); throw; }
    return std::fclose(file) ? 213 : 0;
}
