#include "overlay_switcher.h"
#include "ps2_runtime.h"
#include "ps2_runtime_macros.h"

#include <algorithm>
#include <cstdio>
#include <cstring>

#define YAKUZA_DECLARE_OVERLAY(ID)                                                   \
    namespace yakuza_ovl_##ID                                                       \
    {                                                                                \
    void registerAll(PS2Runtime &runtime);                                           \
    }                                                                                \
    namespace yakuza_mod_ovl_ogre4_##ID##_gaps                                      \
    {                                                                                \
    void registerAll(PS2Runtime &runtime);                                           \
    }

YAKUZA_DECLARE_OVERLAY(02)
YAKUZA_DECLARE_OVERLAY(03)
YAKUZA_DECLARE_OVERLAY(04)
YAKUZA_DECLARE_OVERLAY(05)
YAKUZA_DECLARE_OVERLAY(06)
YAKUZA_DECLARE_OVERLAY(07)
YAKUZA_DECLARE_OVERLAY(08)
YAKUZA_DECLARE_OVERLAY(09)
YAKUZA_DECLARE_OVERLAY(10)
YAKUZA_DECLARE_OVERLAY(11)
YAKUZA_DECLARE_OVERLAY(12)

#undef YAKUZA_DECLARE_OVERLAY

namespace
{
    constexpr uint32_t kOverlayBase = 0x0062b300u;
    constexpr uint32_t kOverlayEnd = 0x00780000u;
    constexpr uint32_t kMWo3Magic = 0x336f574du; // "MWo3"
    constexpr uint32_t kFlushCacheAddress = 0x00105420u;

    using RegisterFn = void (*)(PS2Runtime &);

    struct OverlayEntry
    {
        uint32_t id;
        RegisterFn registerCode;
        RegisterFn registerGaps;
    };

    constexpr OverlayEntry kOverlays[] = {
        {2u, &yakuza_ovl_02::registerAll, &yakuza_mod_ovl_ogre4_02_gaps::registerAll},
        {3u, &yakuza_ovl_03::registerAll, &yakuza_mod_ovl_ogre4_03_gaps::registerAll},
        {4u, &yakuza_ovl_04::registerAll, &yakuza_mod_ovl_ogre4_04_gaps::registerAll},
        {5u, &yakuza_ovl_05::registerAll, &yakuza_mod_ovl_ogre4_05_gaps::registerAll},
        {6u, &yakuza_ovl_06::registerAll, &yakuza_mod_ovl_ogre4_06_gaps::registerAll},
        {7u, &yakuza_ovl_07::registerAll, &yakuza_mod_ovl_ogre4_07_gaps::registerAll},
        {8u, &yakuza_ovl_08::registerAll, &yakuza_mod_ovl_ogre4_08_gaps::registerAll},
        {9u, &yakuza_ovl_09::registerAll, &yakuza_mod_ovl_ogre4_09_gaps::registerAll},
        {10u, &yakuza_ovl_10::registerAll, &yakuza_mod_ovl_ogre4_10_gaps::registerAll},
        {11u, &yakuza_ovl_11::registerAll, &yakuza_mod_ovl_ogre4_11_gaps::registerAll},
        {12u, &yakuza_ovl_12::registerAll, &yakuza_mod_ovl_ogre4_12_gaps::registerAll},
    };

    uint32_t g_activeOverlay = 0u;

    void clearOverlaySlots()
    {
        if (kOverlayBase < g_ps2RecompiledFunctionTableBase ||
            kOverlayEnd > g_ps2RecompiledFunctionTableEnd)
        {
            return;
        }
        const uint32_t startSlot = (kOverlayBase - g_ps2RecompiledFunctionTableBase) >> 2;
        const uint32_t slotCount = (kOverlayEnd - kOverlayBase) >> 2;
        std::fill_n(g_ps2RecompiledFunctionTable + startSlot, slotCount,
                    static_cast<PS2Runtime::RecompiledFunction>(nullptr));
    }

    bool registerOverlay(PS2Runtime &runtime, uint32_t id)
    {
        const auto it = std::find_if(std::begin(kOverlays), std::end(kOverlays),
                                     [id](const OverlayEntry &entry) { return entry.id == id; });
        if (it == std::end(kOverlays))
        {
            return false;
        }
        clearOverlaySlots();
        it->registerCode(runtime);
        it->registerGaps(runtime);
        g_activeOverlay = id;
        return true;
    }
} // namespace

namespace yakuza_overlay_switcher
{
    void install(PS2Runtime &runtime)
    {
        // Preserve the historical startup table for the first gameplay overlay;
        // the game calls FlushCache after loading any MWo3 module, and the hook
        // switches the table if that module is a different id.
        registerOverlay(runtime, 2u);
        runtime.replaceFunction(kFlushCacheAddress, &flushCache);
    }

    void flushCache(uint8_t *rdram, R5900Context *ctx, PS2Runtime *runtime)
    {
        if (rdram && runtime)
        {
            uint32_t magic = 0u;
            uint32_t id = 0u;
            std::memcpy(&magic, rdram + kOverlayBase, sizeof(magic));
            std::memcpy(&id, rdram + kOverlayBase + 4u, sizeof(id));
            if (magic == kMWo3Magic && id >= 2u && id <= 12u && id != g_activeOverlay)
            {
                if (registerOverlay(*runtime, id))
                {
                    std::fprintf(stderr, "[yakuza-overlay] switched to MWo3 id=%u\n", id);
                }
            }
        }
        // Same return value as the HLE FlushCache syscall stub.
        SET_GPR_S32(ctx, 2, 0);
        ctx->pc = getRegU32(ctx, 31);
    }
} // namespace yakuza_overlay_switcher
