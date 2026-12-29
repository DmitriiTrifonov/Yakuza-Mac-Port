#!/usr/bin/env python3
"""Generate clean C++ sources for Yakuza (USA, SLUS-213.48) and its MWo3 overlays.

Uses the natively built thirdparty/PS2Recomp/build/ps2xRecomp/ps2_recomp binary.
Generates into build/usa/gen/<module>/ and emits unity batches so AppleClang
compiles quickly with -O1.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECOMP = ROOT / "build" / "urban-recomp" / "ps2_recomp"
MWO3_ELF = ROOT / "tools" / "mwo3_elf.py"
OUT = ROOT / "build" / "usa"
GEN = OUT / "gen"

LOAD_ADDRS = {
    "main.bin": "0x167c80",
    "MAIN.BIN": "0x167c80",
}

def filter_csv(src: Path, dst: Path, drop_entries: bool = True) -> int:
    lines = src.read_text().splitlines()
    if not lines:
        return 0
    header, body = lines[0], lines[1:]
    kept = []
    for line in body:
        if not line.strip():
            continue
        if drop_entries and line.startswith("entry_"):
            continue
        kept.append(line)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("\n".join([header] + kept) + "\n")
    return len(kept)

def make_elf(overlay_bin: Path, out_elf: Path) -> None:
    env = os.environ.copy()
    env["MWO3_LOAD"] = "main.bin=0x167c80,MAIN.BIN=0x167c80"
    env["MWO3_TEXT_ALL"] = "main.bin,ogre4_02.bin,ogre4_03.bin,ogre4_04.bin,ogre4_05.bin,ogre4_06.bin,ogre4_07.bin,ogre4_08.bin,ogre4_09.bin,ogre4_10.bin,ogre4_11.bin,ogre4_12.bin"
    out_elf.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, str(MWO3_ELF), str(overlay_bin), str(out_elf)], env=env, check=True)

def run_recomp(mod_name: str, elf_path: Path, csv_path: Path, patches_toml: Path | None = None,
               extra_toml: str = "", drop_entries: bool = False) -> Path:
    mod_out = GEN / mod_name
    if mod_out.exists():
        shutil.rmtree(mod_out)
    mod_out.mkdir(parents=True, exist_ok=True)

    use_csv = csv_path
    if drop_entries:
        use_csv = OUT / f"{mod_name}.filtered.csv"
        count = filter_csv(csv_path, use_csv, drop_entries=True)
        print(f"[{mod_name}] filtered CSV: {count} functions (dropped entry_*)")

    toml_lines = [
        "[general]",
        f'input = "{elf_path}"',
        f'output = "{mod_out}"',
        f'ghidra_output = "{use_csv}"',
        "single_file_output = false",
        "patch_syscalls = false",
        "patch_cop0 = true",
        "patch_cache = true",
    ]
    if extra_toml:
        toml_lines.append(extra_toml)
    else:
        toml_lines.append("stubs = []")
        toml_lines.append("skip = []")

    if patches_toml and patches_toml.exists():
        toml_lines.append("")
        toml_lines.append(patches_toml.read_text())

    toml_path = OUT / f"{mod_name}.toml"
    toml_path.write_text("\n".join(toml_lines) + "\n")

    print(f"[{mod_name}] running ps2_recomp ...")
    res = subprocess.run([str(RECOMP), str(toml_path)], capture_output=True, text=True)
    if res.returncode != 0:
        print(res.stdout[-2000:])
        print(res.stderr[-2000:])
        sys.exit(f"[{mod_name}] ps2_recomp failed with code {res.returncode}")
    # Print compact summary from report
    for line in res.stdout.splitlines():
        if any(k in line for k in ("Functions discovered:", "Functions processed:", "Generated functions:", "Recompilation completed")):
            print(f"  {line}")
    return mod_out

def extract_base_and_stubs(yakuza_toml: Path) -> str:
    txt = yakuza_toml.read_text()
    # Keep stubs, entry_points, skip, mmio, jump_tables sections from config/yakuza.toml
    m = re.search(r"(stubs\s*=.*)", txt, re.S)
    return m.group(1) if m else "stubs = []\nskip = []"

def build_overlay_registration(mod_name: str, mod_dir: Path, header_sig_offset: int = 0) -> None:
    """Convert generated register_functions.cpp into a non-conflicting registration helper."""
    reg_file = mod_dir / "register_functions.cpp"
    txt = reg_file.read_text()
    m_base = re.search(r"g_ps2RecompiledFunctionTableBase\s*=\s*(0x[0-9a-fA-F]+u?);", txt)
    m_end = re.search(r"g_ps2RecompiledFunctionTableEnd\s*=\s*(0x[0-9a-fA-F]+u?);", txt)
    base = m_base.group(1) if m_base else "0x0u"
    end = m_end.group(1) if m_end else "0x0u"

    # Extract unique (addr, fn_name) pairs from comments `// 0x...`
    pairs = []
    seen = set()
    for line in txt.splitlines():
        m = re.search(r"g_ps2RecompiledFunctionTable\[\d+\]\s*=\s*([A-Za-z0-9_]+);\s*//\s*(0x[0-9a-fA-F]+)", line)
        if m:
            fn, addr = m.group(1), m.group(2)
            if addr not in seen:
                seen.add(addr)
                pairs.append((addr, fn))

    # Build a clean register_<mod>.cpp
    out_lines = [
        '#include "ps2_runtime.h"',
        f'#include "ps2_recompiled_functions.h"',
        '#include "ps2_stubs.h"',
        '#include "ps2_recompiled_stubs.h"',
        '#include "ps2_syscalls.h"',
        '#include <cstdint>',
        "",
        f"namespace yakuza_mod_{mod_name} {{",
        f"extern const uint32_t kBase = {base};",
        f"extern const uint32_t kEnd = {end};",
        "struct Entry { uint32_t addr; PS2Runtime::RecompiledFunction fn; };",
        f"static const Entry kEntries[] = {{",
    ]
    for addr, fn in pairs:
        out_lines.append(f"    {{{addr}u, {fn}}},")
    out_lines += [
        "};",
        "void registerAll(PS2Runtime &runtime) {",
        "    for (const auto &e : kEntries) {",
        "        runtime.registerFunction(e.addr, e.fn);",
        "    }",
        "}",
        "} // namespace",
        "",
    ]
    (mod_dir / f"register_{mod_name}.cpp").write_text("\n".join(out_lines))
    # Rename original register_functions.cpp out of the way so it isn't compiled
    reg_file.rename(mod_dir / "register_functions.cpp.orig")
    print(f"[{mod_name}] wrote register_{mod_name}.cpp ({len(pairs)} unique addresses)")

def main() -> None:
    if not RECOMP.exists():
        sys.exit(f"Missing recompiler: {RECOMP}")
    OUT.mkdir(parents=True, exist_ok=True)
    GEN.mkdir(parents=True, exist_ok=True)

    # 1. Boot ELF: SLUS_213.48
    extra = extract_base_and_stubs(ROOT / "config" / "yakuza.toml")
    main_dir = run_recomp(
        "main",
        ROOT / "disc" / "SLUS_213.48",
        ROOT / "config" / "yakuza.csv",
        extra_toml=extra,
        drop_entries=False,
    )
    build_overlay_registration("main", main_dir)

    # 2. MAIN.BIN (ovl_main)
    ovl_main_elf = OUT / "ovl_main.elf"
    make_elf(ROOT / "extracted" / "b0" / "overlay" / "main.bin", ovl_main_elf)
    ovl_main_dir = run_recomp(
        "ovl_main",
        ovl_main_elf,
        ROOT / "config" / "yakuza.ovl_main.csv",
        patches_toml=ROOT / "config" / "ovl_main.patches.toml",
        drop_entries=False,
    )
    build_overlay_registration("ovl_main", ovl_main_dir)

    # 3. Optional ogre4_02..12 overlays
    if "--all" in sys.argv:
        for i in range(2, 13):
            name = f"ogre4_{i:02d}"
            ovl_bin = ROOT / "extracted" / "b0" / "overlay" / f"{name}.bin"
            csv = ROOT / "config" / f"yakuza.ovl_{name}.csv"
            if ovl_bin.exists() and csv.exists():
                elf = OUT / f"ovl_{name}.elf"
                make_elf(ovl_bin, elf)
                d = run_recomp(f"ovl_{name}", elf, csv, drop_entries=True)
                build_overlay_registration(f"ovl_{name}", d)

    print("Done.")

if __name__ == "__main__":
    main()
