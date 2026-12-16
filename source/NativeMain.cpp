// Native executable entry point. GPL-2.0-or-later.
#include "native_ui/Application.h"
#include <shellapi.h>
#include <vector>

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE, PWSTR, int show)
{
    int count = 0;
    wchar_t** arguments = CommandLineToArgvW(GetCommandLineW(), &count);
    if (!arguments) return static_cast<int>(GetLastError());
    int result = 1;
    try {
        std::vector<std::wstring_view> values;
        for (int index = 1; index < count; ++index) values.emplace_back(arguments[index]);
        jpegsnoop::ui::Application application(instance);
        result = application.Run(show, values);
    } catch (const std::bad_alloc&) {
        MessageBoxW(nullptr, L"Not enough memory to complete this operation.", L"JPEGsnoop", MB_OK | MB_ICONEXCLAMATION);
    } catch (...) {
        MessageBoxW(nullptr, L"JPEGsnoop could not complete the operation.", L"JPEGsnoop", MB_OK | MB_ICONEXCLAMATION);
    }
    LocalFree(arguments);
    return result;
}
