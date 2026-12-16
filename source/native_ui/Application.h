// Native application owner. GPL-2.0-or-later.
#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <memory>
#include <span>
#include <string_view>

namespace jpegsnoop::ui {
class Application final {
public:
    explicit Application(HINSTANCE instance);
    ~Application();
    Application(const Application&) = delete;
    Application& operator=(const Application&) = delete;
    int Run(int show, std::span<const std::wstring_view> arguments);
private:
    struct State;
    std::unique_ptr<State> state_;
};
} // namespace jpegsnoop::ui
