#pragma once
#if defined(_M_ARM64EC)
#error Build native ARM64 or AMD64. ARM64EC has a different ABI.
#elif defined(_M_ARM64) || defined(__aarch64__)
#define CPV_ARM64 1
#elif defined(_M_X64) || defined(__x86_64__) || defined(__amd64__)
#define CPV_AMD64 1
#else
#error Unsupported Classic Photo Viewer processor
#endif

static_assert(sizeof(void*)==8,"Classic Photo Viewer requires 64-bit pointers");
namespace cpv {
#if defined(CPV_ARM64)
inline constexpr char build_architecture[]="arm64";
inline constexpr wchar_t architecture_label[]=L"ARM64";
inline constexpr unsigned pe_machine=0xaa64;
#else
inline constexpr char build_architecture[]="x64";
inline constexpr wchar_t architecture_label[]=L"x64";
inline constexpr unsigned pe_machine=0x8664;
#endif
}
