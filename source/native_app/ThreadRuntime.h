// Native owner lifetime for the preserved Windows decoder caches.
// GPL-2.0-or-later.
#pragma once

namespace jpegsnoop::app {
// Call before entering any preserved recovery/decoder implementation on this
// thread. The reference outlives every subsequently constructed codec cache,
// including on an existing STA thread and during normal CRT process shutdown.
// Failure leaves each original codec's existing availability policy in force.
void RetainThreadCodecApartment() noexcept;
}
