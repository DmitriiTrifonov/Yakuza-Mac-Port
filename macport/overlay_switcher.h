#pragma once

#include <cstdint>

class PS2Runtime;
struct R5900Context;

namespace yakuza_overlay_switcher {

// Register the initial ogre4_02 overlay and install the FlushCache hook that
// switches the [0x62b300, 0x780000) function table slots when the game loads
// another MWo3 overlay (header magic "MWo3" at 0x62b300, id 2..12 at 0x62b304).
void install(PS2Runtime &runtime);

void flushCache(uint8_t *rdram, R5900Context *ctx, PS2Runtime *runtime);

} // namespace yakuza_overlay_switcher
