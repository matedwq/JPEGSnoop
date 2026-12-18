// Native owner lifetime for the preserved Windows decoder caches.
// GPL-2.0-or-later.
#include "ThreadRuntime.h"
#ifdef _WIN32
#include <objbase.h>
#endif

namespace jpegsnoop::app {
#ifdef _WIN32
namespace {
class CodecApartmentLifetime {
    HRESULT initialized_;
public:
    CodecApartmentLifetime() noexcept
        : initialized_(CoInitializeEx(nullptr, COINIT_MULTITHREADED)) {
        if (initialized_ == RPC_E_CHANGED_MODE)
            initialized_ = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
    }
    ~CodecApartmentLifetime() {
        if (SUCCEEDED(initialized_)) CoUninitialize();
    }
};
}
#endif

void RetainThreadCodecApartment() noexcept {
#ifdef _WIN32
    // Some preserved caches borrow an existing STA without taking their own
    // compatible reference. Construct this owner first: C++ destroys the
    // thread-local codec factories before releasing our apartment reference.
    // A call-scoped reference would end too early, before the caches die.
    static thread_local CodecApartmentLifetime lifetime;
    (void)lifetime;
#endif
}
}
