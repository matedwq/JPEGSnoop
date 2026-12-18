// Original JPEGsnoop command-line semantics on native owners. GPL-2.0-or-later.
#pragma once
#include "Document.h"
#include <functional>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace jpegsnoop::app {
enum class CommandLineShellAction { newDocument, openFile, nothing };
struct CommandLineParseResult {
    CommandLineShellAction shellAction = CommandLineShellAction::newDocument;
    std::wstring guiOpenPath;
    std::vector<std::wstring> diagnostics;
};
// Arguments exclude argv[0]. Preserve the original case-sensitive flags,
// slash/dash prefixes, pending argument rules and bare-path GUI behavior.
CommandLineParseResult ParseCommandLine(std::span<const std::wstring_view> arguments,
                                       Configuration& configuration);
// Apply immediately after EULA acceptance and RegistryLoad, before parsing.
// This is the existing offline startup policy in JPEGsnoop.cpp.
void NormalizeStartupConfiguration(Configuration& configuration) noexcept;
std::wstring CommandLineHelp();

// The original command-line journal uses CRT text output after the historical
// ANSI round trip. GUI RichEdit Save As is a separate frontend operation.
bool SaveLegacyReport(core::AnalysisLog& log, const std::wstring& destination,
                      const std::wstring& inputPath = {});
struct CommandLineResult {
    bool okay = true;
    unsigned processed = 0, errors = 0;
};
CommandLineResult RunCommandLine(Configuration& configuration,
    const forensic::SignatureDatabase& signatures, forensic::DecodeHost host = {},
    const std::function<void(std::wstring_view)>& message = {});
} // namespace jpegsnoop::app
