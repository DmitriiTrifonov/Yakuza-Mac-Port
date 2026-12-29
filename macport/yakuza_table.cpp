#include "ps2_runtime.h"

// Single flat dispatch table covering:
//   - SLUS_213.48 loader  (0x00100000 .. ~0x0013a334)
//   - MAIN.BIN (ovl_main) (0x00167c80 .. ~0x0058fe00)
//   - OGRE4 overlays      (0x0062b300 .. ~0x00780000)
extern const uint32_t g_ps2RecompiledFunctionTableBase = 0x00100000u;
extern const uint32_t g_ps2RecompiledFunctionTableEnd = 0x00800000u;
extern const uint32_t g_ps2RecompiledFunctionTableSlotCount =
    (g_ps2RecompiledFunctionTableEnd - g_ps2RecompiledFunctionTableBase) >> 2;
PS2Runtime::RecompiledFunction g_ps2RecompiledFunctionTable[g_ps2RecompiledFunctionTableSlotCount] = {};
