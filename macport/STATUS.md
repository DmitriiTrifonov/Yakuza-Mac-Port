# Yakuza macOS ARM64 Port — Checkpoint Status

Branch: `macos-port`  
Host tested: Apple Silicon (arm64, Apple M5 Pro)

## ISO Note (USA / JP / RU)
Local ISO paths are stored in the untracked file `config/local.env` (excluded via `.git/info/exclude`). No ISO copies are stored in this repository.

- **USA (`SLUS_213.48`, VER 1.00):** matches `disc/` byte-for-byte. Used for current bring-up because `config/` already contains USA function maps and overlays.
- **JP (`SLPM_661.68`, VER 1.02) & RU translation:** verified byte-identical executables and code overlays (`SLPM_661.68`, `MAIN.BIN`, `OGRE4.CVM`, `OGREDIR4.BIN`, `IOPRP300.IMG`, `IRX.DAT`, `SYSTEM.CNF`). Only `OGRE.CVM`, `OGRE2.CVM`, `OGRE3.CVM` and their `OGREDIR*.BIN` indices differ. One JP recomp profile will run both JP and RU.

## What Builds and Runs
- Native ARM64 `ps2_recomp` (`build/urban-recomp/ps2_recomp`, matching `urban-reign-macos` runtime).
- Native ARM64 `libpcsx2gs.dylib` (PCSX2 GS + Vulkan over MoltenVK/Metal + `NSView`/`CAMetalLayer` + ARM64 `vixl`).
- Native ARM64 `build/usa-mac/bin/Yakuza` with unity builds linking:
  - `SLUS_213.48` (`5,043` functions, `10,771` unique addresses)
  - `MAIN.BIN` (`ovl_main`, `65,048` functions, `356,836` unique addresses)
  - `ovl_main_gaps` (`3,070` tiny functions missed by Ghidra, split on `jr $ra` and `j`)
  - `main_resumes` + `ovl_main_resumes` (`2,466` omitted `case 0x...u: goto label_` resume entries)
  - `ogre4_02` (`100,935` addresses) + `ogre4_02_gaps` (`419` functions, `1,154` addresses)

## Verified Runtime Progress
- Window opens on Apple M5 Pro via MoltenVK/Vulkan (`libpcsx2gs.dylib`), Core Audio initializes, SDL3 detects controllers (Switch Pro Controller tested).
- Disc ISO mounts; all four archives (`OGRE.CVM`..`OGRE4.CVM`) and `OGREDIR*.BIN` are located and read.
- All 9 IRX modules load and initialize (`SDRDRV`, `CRI ADX`, `PAD`, `MEMCARD`).
- `missing=0` targets during boot; game runs a live 60 FPS loop (`~220k` calls/s, polling pad every frame `sid=0x80001300`).
- Real GIF traffic reaches `PCSX2 GS` (`1.5 MB` logged in 60 fields).

## Workarounds Applied in `macport/main.cpp`
- `0x00115910` (`sceCdLayerSearchFile`) → routed to `ps2_stubs::sceCdSearchFile`.
- `0x00109ea8` (`_sceFsSemInit`) → noop (`return 0`).
- `0x0010cdd0` (`sceDevctl`), `0x0010c8f0` (`sceMount`) → `-ENODEV` (no PS2 HDD).
- `0x00104b48` (`sceDmaRecvN`) → delegates `fromSPR` to `PS2Memory::writeIORegister(MADR/QWC/CHCR)`.

## Known Issue (Blocker for First Visible Frame)
- **Black screen** on both `pcsx2` and `nativo` GS renderers.
- In `thirdparty/urban-reign-macos/thirdparty/pcsx2/pcsx2/GS/GSState.cpp` (`GSState::Transfer<3>`), a `uint32_t` underflow occurs on `size` (e.g. `4294774854`), which previously caused `SIGBUS` in `GIFPath::SetTag`. A temporary guard (`if (size > 0x1000000u) { path.nloop = 0; break; }`) stops the crash, but drops GIF commands.

## Next Steps
1. Find the exact GIF packet / parser path causing `size` underflow in `GSState::Transfer<3>` (check `GIF_FLG_REGLIST` / `GIF_FLG_PACKED` / `RawGif` source in `gs_frontend.cpp`).
2. Port `force_recompile` entries from `config/overrides.toml` (`sceSdRemote*`, `sceMpeg*`, `sceIpu*`).
3. Add the remaining 10 overlays (`ogre4_03..12.bin`) with unique symbol prefixes and switching by the `MWo3` header `id` at `0x62b304`.
4. Build the `SLPM_661.68` (JP/RU) profile once USA renders cleanly.

## Build & Run (Local)
External untracked repos used:
- `thirdparty/urban-reign-macos` (`srikanthamsa/urban-reign-macos`)
- `thirdparty/PS2Recomp` (`ran-j/PS2Recomp`, used only for cached `_deps/` when building `urban-recomp`)

```sh
# 1. Generate C++ (USA)
python3 macport/gen_usa.py
python3 macport/gen_ovl_gaps.py ovl_main
python3 macport/gen_ogre4.py 2
python3 macport/gen_ovl_gaps.py ovl_ogre4_02

# 2. Configure & build
cmake -S macport -B build/usa-mac -G Ninja
cmake --build build/usa-mac --target Yakuza -j 8

# 3. Run
PS2X_GS_RENDERER=pcsx2 ./build/usa-mac/bin/Yakuza "<path-to-usa-iso>" disc/SLUS_213.48
```
