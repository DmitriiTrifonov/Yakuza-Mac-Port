#include "ps2_runtime.h"
#include "ps2_runtime_macros.h"
#include "ps2_stubs.h"
#include "runtime/gs/gs_pcsx2_backend.h"
#include "runtime/gs/gs_threaded_backend.h"

#include <cstring>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>

namespace yakuza_mod_main { void registerAll(PS2Runtime &runtime); }
namespace yakuza_mod_ovl_main { void registerAll(PS2Runtime &runtime); }
namespace yakuza_mod_ovl_main_gaps { void registerAll(PS2Runtime &runtime); }
namespace yakuza_mod_main_resumes { void registerAll(PS2Runtime &runtime); }
namespace yakuza_mod_ovl_main_resumes { void registerAll(PS2Runtime &runtime); }
namespace yakuza_ovl_02 { void registerAll(PS2Runtime &runtime); }
namespace yakuza_mod_ovl_ogre4_02_gaps { void registerAll(PS2Runtime &runtime); }

#ifdef YAKUZA_HAS_OGRE4_OVERLAYS
namespace yakuza_mod_ovl_ogre4_02 { void registerAll(PS2Runtime &runtime); }
namespace yakuza_mod_ovl_ogre4_03 { void registerAll(PS2Runtime &runtime); }
namespace yakuza_mod_ovl_ogre4_04 { void registerAll(PS2Runtime &runtime); }
namespace yakuza_mod_ovl_ogre4_05 { void registerAll(PS2Runtime &runtime); }
namespace yakuza_mod_ovl_ogre4_06 { void registerAll(PS2Runtime &runtime); }
namespace yakuza_mod_ovl_ogre4_07 { void registerAll(PS2Runtime &runtime); }
namespace yakuza_mod_ovl_ogre4_08 { void registerAll(PS2Runtime &runtime); }
namespace yakuza_mod_ovl_ogre4_09 { void registerAll(PS2Runtime &runtime); }
namespace yakuza_mod_ovl_ogre4_10 { void registerAll(PS2Runtime &runtime); }
namespace yakuza_mod_ovl_ogre4_11 { void registerAll(PS2Runtime &runtime); }
namespace yakuza_mod_ovl_ogre4_12 { void registerAll(PS2Runtime &runtime); }
#endif

namespace {

std::string readEnvValue(const std::filesystem::path &envFile, const std::string &key) {
    std::ifstream in(envFile);
    if (!in) return {};
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        auto eq = line.find('=');
        if (eq == std::string::npos) continue;
        if (line.substr(0, eq) != key) continue;
        std::string val = line.substr(eq + 1);
        if (val.size() >= 2 && val.front() == '"' && val.back() == '"') {
            val = val.substr(1, val.size() - 2);
        }
        return val;
    }
    return {};
}

void setEnvDefault(const char *name, const char *value) {
    if (!std::getenv(name)) {
        setenv(name, value, 0);
    }
}

void yakuza_noop_ok(uint8_t *, R5900Context *ctx, PS2Runtime *) {
    ctx->r[2] = _mm_set_epi32(0, 0, 0, 0);
    ctx->pc = getRegU32(ctx, 31);
}

void yakuza_return_enodev(uint8_t *, R5900Context *ctx, PS2Runtime *) {
    ctx->r[2] = _mm_set_epi32(0, 0, 0, -19); // -ENODEV (no PS2 HDD)
    ctx->pc = getRegU32(ctx, 31);
}

void yakuza_sceDmaRecvN(uint8_t *, R5900Context *ctx, PS2Runtime *runtime) {
    // Mirrors SDK sceDmaRecvN@0x104b48: CheckAddress(a1), optional MADR update (keeping the
    // 0xffffffff sentinel), QWC write, then CHCR with MOD=0, DIR=0, STR=1 while preserving
    // the other CHCR bits. Works for fromSPR (0x1000d000) and fromIPU (0x1000b000): writing
    // fromIPU's CHCR is what makes PS2Memory advance the IPU output DMA.
    const uint32_t chan = getRegU32(ctx, 4);
    uint32_t dst = getRegU32(ctx, 5);
    const uint32_t qwc = getRegU32(ctx, 6) & 0xFFFFu;
    if ((dst >> 28) == 0x7u) {
        // CheckAddress maps 0x7xxxxxxx to the scratchpad DMA address 0x8xxxxxxx.
        dst = (dst & 0x0FFFFFFFu) | 0x80000000u;
    }
    if (runtime) {
        auto &mem = runtime->memory();
        const uint32_t madr = mem.readIORegister(chan + 0x10u);
        if (madr != 0xFFFFFFFFu) {
            mem.writeIORegister(chan + 0x10u, dst); // MADR
        }
        uint32_t chcr = mem.readIORegister(chan + 0x00u);
        mem.writeIORegister(chan + 0x20u, qwc); // QWC
        chcr &= ~0xCu;  // MOD = normal
        chcr &= ~0x2u;  // DIR = device -> memory
        chcr |= 0x100u; // STR
        mem.writeIORegister(chan + 0x00u, chcr); // CHCR
    }
    ctx->r[2] = _mm_set_epi32(0, 0, 0, 0);
    ctx->pc = getRegU32(ctx, 31);
}

// Gap in yakuza.ovl_main.csv (16 bytes at 0x18bb90):
//   lw $v0, 0x248($a0); addiu $v0, $v0, 1; jr $ra; sw $v0, 0x248($a0)
void yakuza_0018bb90(uint8_t *rdram, R5900Context *ctx, PS2Runtime *) {
    uint32_t addr = (getRegU32(ctx, 4) + 0x248u) & 0x1FFFFFCu;
    uint32_t v = 0u;
    std::memcpy(&v, rdram + addr, sizeof(v));
    v += 1u;
    std::memcpy(rdram + addr, &v, sizeof(v));
    SET_GPR_S32(ctx, 2, static_cast<int32_t>(v));
    ctx->pc = getRegU32(ctx, 31);
}

} // namespace

int main(int argc, char **argv) {
    std::filesystem::path root = std::filesystem::current_path();
    std::filesystem::path elfPath = root / "disc" / "SLUS_213.48";
    std::filesystem::path isoPath;

    if (argc >= 2) {
        isoPath = argv[1];
    } else {
        auto localEnv = root / "config" / "local.env";
        isoPath = readEnvValue(localEnv, "ISO_USA");
    }
    if (argc >= 3) {
        elfPath = argv[2];
    }

    if (!std::filesystem::exists(elfPath)) {
        std::cerr << "[yakuza-mac] ELF not found: " << elfPath << "\n";
        return 1;
    }

    // Default to PCSX2 GS Vulkan/MoltenVK backend next to the executable.
    setEnvDefault("PS2X_GS_RENDERER", "pcsx2");
    setEnvDefault("PS2X_MTVU", "1");
    setEnvDefault("PS2X_VU_DENORMALS", "1");
    setEnvDefault("PS2X_PCSX2_GAME_FIXES", "yakuza");
    setEnvDefault("PS2X_PCSX2_BLENDING", "4");
    setEnvDefault("PS2X_PCSX2_ALIGN_SPRITE", "1");
    setEnvDefault("PS2X_PCSX2_NATIVE_SCALING", "2");

    std::cout << "[yakuza-mac] ELF: " << elfPath << "\n";
    if (!isoPath.empty()) {
        std::cout << "[yakuza-mac] ISO: " << isoPath << "\n";
        PS2Runtime::IoPaths paths = PS2Runtime::getIoPaths();
        paths.elfPath = elfPath;
        paths.elfDirectory = elfPath.parent_path();
        paths.cdRoot = elfPath.parent_path();
        paths.cdImage = isoPath;
        PS2Runtime::setIoPaths(paths);
    } else {
        PS2Runtime::configureIoPathsFromElf(elfPath.string());
    }

    PS2Runtime runtime;

    // Register recompiled boot ELF + MAIN.BIN overlay (0x167c80) + its gap functions + resume entries.
    yakuza_mod_main::registerAll(runtime);
    yakuza_mod_ovl_main::registerAll(runtime);
    yakuza_mod_ovl_main_gaps::registerAll(runtime);
    yakuza_mod_main_resumes::registerAll(runtime);
    yakuza_mod_ovl_main_resumes::registerAll(runtime);
    yakuza_ovl_02::registerAll(runtime);
    yakuza_mod_ovl_ogre4_02_gaps::registerAll(runtime);

    // Yakuza calls sceCdLayerSearchFile (0x115910) with (sceCdlFILE*, path, layer).
    // Route it to the runtime's sceCdSearchFile HLE stub so it doesn't spin in guest CDVD RPC.
    runtime.replaceFunction(0x00115910u, ps2_stubs::sceCdSearchFile);
    runtime.replaceFunction(0x00109ea8u, yakuza_noop_ok);       // _sceFsSemInit
    runtime.replaceFunction(0x0010cdd0u, yakuza_return_enodev); // sceDevctl (hdd0: check)
    runtime.replaceFunction(0x0010c8f0u, yakuza_return_enodev); // sceMount  (hdd0: check)
    runtime.replaceFunction(0x00104b48u, yakuza_sceDmaRecvN);   // sceDmaRecvN (fromSPR)

    // Log missing targets instead of silently aborting during initial bring-up.
    runtime.setMissingFunctionPolicy(PS2Runtime::MissingFunctionPolicy::ContinueToTarget);

    if (!runtime.initialize("Yakuza (macOS ARM64)")) {
        std::cerr << "[yakuza-mac] runtime.initialize() failed\n";
        return 1;
    }
    if (!runtime.loadELF(elfPath.string())) {
        std::cerr << "[yakuza-mac] runtime.loadELF() failed: " << elfPath << "\n";
        return 1;
    }

    std::cout << "[yakuza-mac] Starting execution...\n";
    runtime.run();
    return 0;
}
