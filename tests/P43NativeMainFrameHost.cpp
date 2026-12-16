// Isolated frame host. The actual application supplies the same callback
// contract at integration; empty-document command states are not an app gate.
#include "../source/native_ui/MainFrame.h"
#include "../source/resource.h"
#include "P43FrameObserver.h"
#include <cstdio>
#include <ole2.h>
#include <vector>

namespace {
LRESULT CALLBACK EmptyPreview(HWND window, UINT message, WPARAM first, LPARAM second)
{
    if (message == WM_LBUTTONDOWN) SetFocus(window);
    return DefWindowProcW(window, message, first, second);
}
}

int wmain(int argc, wchar_t** argv)
{
    if (argc != 2) return 2;
    if (FAILED(OleInitialize(nullptr))) return 5;
    const HMODULE resources = LoadLibraryExW(argv[1], nullptr, LOAD_LIBRARY_AS_DATAFILE | LOAD_LIBRARY_AS_IMAGE_RESOURCE);
    if (!resources) { OleUninitialize(); return 3; }
    int result = 0;
    {
        jpegsnoop::ui::MainFrame frame;
        jpegsnoop::ui::MainFrameOptions options;
        options.resources = resources;
        jpegsnoop::ui::MainFrameHost host;
        host.createImage = [](HWND parent, HINSTANCE instance, int id, RECT bounds) {
            WNDCLASSW type{};
            type.lpfnWndProc = EmptyPreview; type.hInstance = instance;
            type.hCursor = LoadCursorW(nullptr, IDC_ARROW);
            type.hbrBackground = reinterpret_cast<HBRUSH>(COLOR_WINDOW + 1);
            type.lpszClassName = L"P43.Empty.Native.Preview";
            if (!RegisterClassW(&type)) return static_cast<HWND>(nullptr);
            return CreateWindowExW(0, type.lpszClassName, nullptr, WS_CHILD | WS_VISIBLE,
                bounds.left, bounds.top, bounds.right - bounds.left, bounds.bottom - bounds.top,
                parent, reinterpret_cast<HMENU>(static_cast<INT_PTR>(id)), instance, nullptr);
        };
        host.commandState = [&frame](UINT id) -> jpegsnoop::ui::FrameCommandState {
            // Empty-document facts from the actual application, not a native
            // decoder stub. This cohort tests only frame/rich-edit ownership.
            if (id == 0xe104) return {}; // IsAnalyzed is false in this empty-document cohort.
            switch (id) {
            case 0xe100: case 0xe101: case 0xe140:
            case ID_FILE_BATCHPROCESS: case ID_FILE_OFFSET:
            case ID_TOOLS_SEARCHEXECUTABLEFORDQT: case ID_TOOLS_MANAGELOCALDB:
            case ID_OPTIONS_DHTEXPAND: case ID_OPTIONS_MAKERNOTES:
            case ID_OPTIONS_RELAXEDPARSING: case ID_OPTIONS_CONFIGURATION:
                return {true};
            case ID_OPTIONS_HIDEUKNOWNEXIFTAGS: case ID_OPTIONS_SIGNATURESEARCH:
            case ID_SCANSEGMENT_DECODEIMAGE: case ID_SCANSEGMENT_NOIDCT:
                return {true, true};
            case ID_SCANSEGMENT_FULLIDCT: case ID_SCANSEGMENT_HISTOGRAM:
            case ID_SCANSEGMENT_DUMP: case ID_SCANSEGMENT_DETAILEDDECODE:
                return {true};
            case ID_PREVIEW_RGB: case ID_IMAGEZOOM_100:
                return {false, true};
            default: return {};
            }
        };
        host.command = [](UINT) {};
        host.failure = [](DWORD error) { std::fprintf(stderr, "P43 native frame failure: %lu\n", error); };
        if (!frame.Create(std::move(options), std::move(host))) result = 4;
        else {
            p43::Attach(frame.Window(), [&frame](unsigned action) {
                if (action == 1 || action == 2) {
                    std::vector<std::wstring> text;
                    std::vector<jpegsnoop::ui::LogFragment> lines;
                    for (const auto& [value, color] : p43::logFixture) lines.push_back({value, color});
                    if (action == 2) {
                        text.reserve(60);
                        for (unsigned index = 0; index < 60; ++index)
                            text.push_back(std::wstring(L"Scroll row ") + std::to_wstring(index) + L"\r\n");
                        for (const auto& line : text) lines.push_back({line, RGB(1, 1, 1)});
                    }
                    if (!frame.AppendLog(lines, true)) throw std::runtime_error("native append");
                } else if (action == 3 || action == 4) frame.SetBatchRunning(action == 3);
            }, [&frame](HWND view) {
                if (view == frame.LogWindow()) frame.ActivateLog();
                else if (view == frame.ImageWindow()) frame.ActivateImage();
                else throw std::runtime_error("P43 native view ownership");
            });
            frame.Show();
            result = frame.Run();
        }
    }
    FreeLibrary(resources);
    OleUninitialize();
    return result;
}
