// Adopted from the DWARF reference; hand-maintained.
// Original file: NintendoSDK/Include/nn/os/detail/os_MemoryFenceApi-os.horizon.h

#pragma once

namespace nn {
namespace os {
namespace detail {

// Inference: the body is not in the DWARF. The barrier is the SDK's own inline assembly: only then
// does the compiler keep the next address calculation behind it, as DisplayList::
// SubmitRenderableDetails shows. This is an agreed exception to the rule against inline assembly.
inline void FenceMemoryAnyAny() {  // line 86
#if defined(__aarch64__)
    __asm__ volatile("dmb ish" : : : "memory");
#else
    __sync_synchronize();
#endif
}

}  // namespace detail
}  // namespace os
}  // namespace nn
