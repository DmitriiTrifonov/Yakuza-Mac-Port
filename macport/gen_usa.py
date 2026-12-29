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
import tomllib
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
        # The explicit stubs array is authoritative: force_recompile entries are
        # stripped from it by address, and must not be re-stubbed by name.
        "auto_stub_by_name = false",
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

def load_force_recompile_addrs(overrides_toml: Path) -> set[int]:
    """Return guest addresses listed under [general].force_recompile."""
    with overrides_toml.open("rb") as f:
        data = tomllib.load(f)
    entries = data.get("general", {}).get("force_recompile", [])
    addrs: set[int] = set()
    for entry in entries:
        if not isinstance(entry, str) or "@" not in entry:
            continue
        _, addr_text = entry.rsplit("@", 1)
        addrs.add(int(addr_text, 0))
    return addrs


def strip_force_recompile_from_stubs(section: str, force_addrs: set[int]) -> tuple[str, list[str]]:
    """Drop force_recompile addresses from the first top-level `stubs = [...]` array.

    Matching is strictly by hex address, not by handler name: config/yakuza.toml lists
    `sceMpegFlush@0x0012EC48` while overrides.toml forces `_sceMpegFlush@0x0012EC48`.
    """
    out_lines: list[str] = []
    removed: list[str] = []
    seen_stubs = False
    in_stubs = False
    for line in section.splitlines():
        if not seen_stubs:
            if re.match(r"^stubs\s*=\s*\[", line):
                seen_stubs = True
                in_stubs = True
                out_lines.append(line)
            continue
        if in_stubs:
            if re.match(r"^\s*\]\s*$", line):
                in_stubs = False
                out_lines.append(line)
                continue
            m = re.search(r'"([^"]+)"', line)
            if m and "@" in m.group(1):
                entry = m.group(1)
                _, addr_text = entry.rsplit("@", 1)
                if int(addr_text, 0) in force_addrs:
                    removed.append(entry)
                    continue
        out_lines.append(line)
    return "\n".join(out_lines), removed


def extract_base_and_stubs(yakuza_toml: Path, force_addrs: set[int] | None = None) -> str:
    txt = yakuza_toml.read_text()
    # Keep stubs, entry_points, skip, mmio, jump_tables sections from config/yakuza.toml
    m = re.search(r"(stubs\s*=.*)", txt, re.S)
    section = m.group(1) if m else "stubs = []\nskip = []"
    if force_addrs:
        section, removed = strip_force_recompile_from_stubs(section, force_addrs)
        print(f"[main] removed {len(removed)} force_recompile entries from stubs by address:")
        for entry in removed:
            print(f"  - {entry}")
    return section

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


def build_resume_registration(mod_name: str, mod_dir: Path, out_path: Path) -> None:
    """Generate <mod>_resumes.cpp for mid-function resume PCs omitted from register_<mod>.cpp.

    Generated functions dispatch on ctx->pc via switch cases for internal entry points.
    The recompiler's own table registers most of those, but some (e.g. switch targets in
    functions split by Ghidra) are only discoverable from the generated switch. Register
    every missing case target against its owning function so syscall/thread resume works.
    """
    reg_file = mod_dir / f"register_{mod_name}.cpp"
    reg_txt = reg_file.read_text()
    registered = {
        int(m, 16)
        for m in re.findall(r"\{0x([0-9a-fA-F]+)u,\s*[A-Za-z0-9_:]+\}", reg_txt)
    }

    resumes: dict[int, str] = {}
    for cpp in sorted(mod_dir.glob("*.cpp")):
        if cpp.name.startswith("register_"):
            continue
        txt = cpp.read_text(errors="ignore")
        m_fn = re.search(r"^void ([A-Za-z0-9_]+)\(uint8_t\* rdram", txt, re.M)
        if not m_fn:
            continue
        fn = m_fn.group(1)
        for m in re.finditer(r"case (0x[0-9a-fA-F]+)u: goto label_[0-9a-fA-F]+;", txt):
            addr = int(m.group(1), 16)
            if addr not in registered and addr not in resumes:
                resumes[addr] = fn

    ordered = sorted(resumes.items())
    decl_order: list[str] = []
    seen_fns: set[str] = set()
    for _, fn in ordered:
        if fn not in seen_fns:
            seen_fns.add(fn)
            decl_order.append(fn)

    ns = f"yakuza_mod_{mod_name}_resumes"
    out_lines = [
        '#include "ps2_runtime.h"',
        '#include <cstdint>',
        "",
    ]
    for fn in decl_order:
        out_lines.append(
            f"void {fn}(uint8_t* rdram, R5900Context* ctx, PS2Runtime* runtime);"
        )
    out_lines += [
        "",
        f"namespace {ns} {{",
        "struct Entry { uint32_t addr; PS2Runtime::RecompiledFunction fn; };",
        "static const Entry kEntries[] = {",
    ]
    for addr, fn in ordered:
        out_lines.append(f"    {{0x{addr:x}u, {fn}}},")
    out_lines += [
        "};",
        "void registerAll(PS2Runtime &runtime) {",
        "    for (const auto &e : kEntries) runtime.registerFunction(e.addr, e.fn);",
        "}",
        "}",
        "",
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(out_lines))
    print(f"[{mod_name}] wrote {out_path.name} ({len(ordered)} resume entries, {len(decl_order)} functions)")

def main() -> None:
    if not RECOMP.exists():
        sys.exit(f"Missing recompiler: {RECOMP}")
    OUT.mkdir(parents=True, exist_ok=True)
    GEN.mkdir(parents=True, exist_ok=True)

    force_addrs = load_force_recompile_addrs(ROOT / "config" / "overrides.toml")

    # 1. Boot ELF: SLUS_213.48
    extra = extract_base_and_stubs(ROOT / "config" / "yakuza.toml", force_addrs)
    main_dir = run_recomp(
        "main",
        ROOT / "disc" / "SLUS_213.48",
        ROOT / "config" / "yakuza.csv",
        extra_toml=extra,
        drop_entries=False,
    )
    build_overlay_registration("main", main_dir)
    build_resume_registration("main", main_dir, OUT / "main_resumes.cpp")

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
    build_resume_registration("ovl_main", ovl_main_dir, OUT / "ovl_main_resumes.cpp")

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
