#pragma once
// Classic Photo Viewer UI — native x64 (AMD64 / x86-64) build only.
#if !defined(_M_X64) && !defined(__x86_64__) && !defined(__amd64__)
#error Classic Photo Viewer UI requires an x64 (AMD64 / x86-64) compiler target.
#endif
static_assert(sizeof(void*) == 8, "Classic Photo Viewer UI requires 64-bit pointers");
namespace cpv { inline constexpr char build_architecture[] = "x64"; }
