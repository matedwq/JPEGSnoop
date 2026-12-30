// Synchronous Win32 modal contract. GPL-2.0-or-later.
#include "../source/native_ui/MoreDialogs.h"
#include "../source/resource.h"
#include <cstdio>
#include <stdexcept>

namespace {
enum class Step { cancel, unchanged, one, empty };
HWND owner = nullptr, modal = nullptr;
Step step = Step::cancel;
unsigned calls = 0;
bool active = false, committed = false, enabledEarly = false, sent = false;

LRESULT CALLBACK observe(HWND window, UINT message, WPARAM value, LPARAM other) {
    if (message == WM_ENABLE && value && active && step != Step::cancel && !committed)
        enabledEarly = true;
    return DefWindowProcW(window, message, value, other);
}
BOOL CALLBACK find(HWND window, LPARAM) {
    if (GetWindow(window, GW_OWNER) == owner && GetDlgItem(window, IDC_LIST) &&
        GetDlgItem(window, IDC_REMOVE) && IsWindowVisible(window)) {
        modal = window;
        return FALSE;
    }
    return TRUE;
}
void click(WORD id) {
    SendMessageW(modal, WM_COMMAND, MAKEWPARAM(id, BN_CLICKED), reinterpret_cast<LPARAM>(GetDlgItem(modal, id)));
}
void CALLBACK drive(HWND, UINT, UINT_PTR, DWORD) {
    if (sent) return;
    EnumThreadWindows(GetCurrentThreadId(), find, 0);
    if (!modal) return;
    sent = true;
    if (step == Step::one) {
        SendDlgItemMessageW(modal, IDC_LIST, LB_SETCURSEL, 0, 0);
        click(IDC_REMOVE);
    } else if (step == Step::empty || step == Step::cancel) {
        click(IDC_REMOVEALL);
    }
    click(step == Step::cancel ? IDCANCEL : IDOK);
}
void check(bool ok) {
    if (!ok) throw std::runtime_error("unexpected database dialog state");
}
void run(Step action) {
    step = action;
    calls = 0;
    modal = nullptr;
    committed = enabledEarly = sent = false;
    jpeg_ui::DatabaseManageModel model;
    model.rows = {{L"A", L"B", L"C"}, {L"D", L"E", L"F"}};
    model.on_accept = [&] {
        ++calls;
        check(IsWindow(modal) && IsWindowVisible(modal) && !IsWindowEnabled(owner));
        const auto& rows = model.remaining_indices;
        if (action == Step::unchanged) check(rows.size() == 2 && rows[0] == 0 && rows[1] == 1);
        else if (action == Step::one) check(rows.size() == 1 && rows.front() == 1);
        else check(action == Step::empty && rows.empty());
        committed = true;
    };
    const auto timer = SetTimer(nullptr, 0, 25, drive);
    check(timer != 0);
    active = true;
    const auto result = jpeg_ui::show_database_manage({GetModuleHandleW(nullptr), owner}, model);
    active = false;
    check(KillTimer(nullptr, timer) && sent && IsWindowEnabled(owner) && !IsWindow(modal));
    if (action == Step::cancel) check(result.cancelled() && !committed && calls == 0);
    else check(result.accepted() && committed && calls == 1 && !enabledEarly);
}
}

int main() {
    try {
        WNDCLASSW wc{};
        wc.hInstance = GetModuleHandleW(nullptr);
        wc.lpszClassName = L"DatabaseDialogOrderTest";
        wc.lpfnWndProc = observe;
        check(RegisterClassW(&wc) != 0);
        owner = CreateWindowW(wc.lpszClassName, L"Modal owner", WS_OVERLAPPEDWINDOW,
                              0, 0, 500, 400, nullptr, nullptr, wc.hInstance, nullptr);
        check(owner != nullptr);
        ShowWindow(owner, SW_SHOW);
        for (const auto action : {Step::cancel, Step::unchanged, Step::one, Step::empty}) run(action);
        check(DestroyWindow(owner) && UnregisterClassW(wc.lpszClassName, wc.hInstance));
        std::puts("PASS database Cancel and 3 immediate commits before re-enabling owner");
    } catch (...) {
        return 1;
    }
}
