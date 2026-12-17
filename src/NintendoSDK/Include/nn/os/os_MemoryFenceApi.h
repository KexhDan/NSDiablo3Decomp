// Adopted from the DWARF reference; hand-maintained.
// Original file: NintendoSDK/Include/nn/os/os_MemoryFenceApi.h

#pragma once

#include "detail/os_MemoryFenceApi-os.horizon.h"

namespace nn {
namespace os {

inline void FenceMemoryAnyAny() {  // line 159
    detail::FenceMemoryAnyAny();
}

}  // namespace os
}  // namespace nn
