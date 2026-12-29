#!/usr/bin/env python3
"""Generate C++ sources for all 11 Yakuza OGRE4 overlays (ogre4_02..12.bin)
plus a runtime switcher keyed on the MWo3 header id at 0x62b304."""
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

def make_elf(overlay_bin: Path, out_elf: Path) -> None:
    env = os.environ.copy()
    env["MWO3_LOAD"] = "main.bin=0x167c80,MAIN.BIN=0x167c80"
    env["MWO3_TEXT_ALL"] = ",".join(["main.bin"] + [f"ogre4_{i:02d}.bin" for i in range(2, 13)])
    out_elf.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, str(MWO3_ELF), str(overlay_bin), str(out_elf)], env=env, check=True)

def wrap_cpp_in_namespace(path: Path, ns: str) -> None:
    """Put a generated recompiler .cpp into `namespace ns` after its include/#endif prefix.

    All overlays load at 0x62b300, so generic names (entry_*, caseD_*) collide across
    them. Wrapping each overlay's translation units in its own namespace isolates them.
    """
    text = path.read_text()
    if f"namespace {ns} {{" in text[:4096]:
        return
    lines = text.splitlines(keepends=True)
    insert_at = 0
    while insert_at < len(lines):
        stripped = lines[insert_at].strip()
        if stripped == "" or stripped.startswith("#"):
            insert_at += 1
            continue
        break
    if insert_at == 0:
        raise RuntimeError(f"{path}: expected an include/#endif prefix")
    wrapped = (
        "".join(lines[:insert_at])
        + f"namespace {ns} {{\n"
        + "".join(lines[insert_at:])
        + f"\n}} // namespace {ns}\n"
    )
    path.write_text(wrapped)

def wrap_header_in_namespace(header: Path, ns: str) -> None:
    """Wrap declarations in ps2_recompiled_functions.h in the same namespace as the .cpp files."""
    text = header.read_text()
    if f"namespace {ns} {{" in text:
        return
    fwds = list(re.finditer(r"(?m)^(?:class|struct)\s+(?:PS2Runtime|R5900Context)\s*;\s*$", text))
    if not fwds:
        raise RuntimeError(f"{header}: no forward declarations found")
    last_fwd = fwds[-1]
    end = last_fwd.end()
    # Keep both forward declarations in the global namespace.
    while end < len(text) and text[end] in "\r\n":
        end += 1
    open_line = f"namespace {ns} {{\n"
    text = text[:end] + open_line + text[end:]
    last_endif = text.rfind("#endif")
    if last_endif < 0:
        raise RuntimeError(f"{header}: no final #endif found")
    text = text[:last_endif] + f"}} // namespace {ns}\n\n" + text[last_endif:]
    header.write_text(text)

def wrap_module_in_namespace(mod_dir: Path, ns: str) -> None:
    for cpp in sorted(mod_dir.glob("*.cpp")):
        if cpp.name.startswith("register_"):
            continue
        wrap_cpp_in_namespace(cpp, ns)
    header = mod_dir / "ps2_recompiled_functions.h"
    if header.exists():
        wrap_header_in_namespace(header, ns)

def build_registration(mod_name: str, mod_dir: Path, ovl_id: int) -> None:
    reg_file = mod_dir / "register_functions.cpp"
    txt = reg_file.read_text()

    pairs = []
    seen = set()
    for line in txt.splitlines():
        m = re.search(r"g_ps2RecompiledFunctionTable\[\d+\]\s*=\s*([A-Za-z0-9_]+);\s*//\s*(0x[0-9a-fA-F]+)", line)
        if m:
            fn, addr = m.group(1), int(m.group(2), 16)
            if addr not in seen:
                seen.add(addr)
                pairs.append((addr, fn))

    # Also pick up any `case 0x...u: goto label_` resume entries omitted from register_functions.cpp
    extra = 0
    for p in sorted(mod_dir.glob("*.cpp")):
        if p.name.startswith("register_"):
            continue
        ptxt = p.read_text()
        m_fn = re.search(r"void ([A-Za-z0-9_]+)\(uint8_t\* rdram", ptxt)
        if not m_fn:
            continue
        fn = m_fn.group(1)
        for m in re.findall(r"case (0x[0-9a-fA-F]+)u: goto label_", ptxt):
            addr = int(m, 16)
            if addr not in seen:
                seen.add(addr)
                pairs.append((addr, fn))
                extra += 1

    # All ogre4_02..12 share load address 0x62b300: definitions live in
    # `namespace yakuza_ovl_XX_code`, while the registration helper keeps its own
    # `yakuza_ovl_XX` namespace.
    reg_ns = f"yakuza_ovl_{ovl_id:02d}"
    code_ns = f"yakuza_ovl_{ovl_id:02d}_code"
    out_lines = [
        '#include "ps2_runtime.h"',
        '#include "ps2_recompiled_functions.h"',
        '#include "ps2_stubs.h"',
        '#include "ps2_recompiled_stubs.h"',
        '#include "ps2_syscalls.h"',
        '#include <cstdint>',
        "",
        f"namespace {reg_ns} {{",
        "struct Entry { uint32_t addr; PS2Runtime::RecompiledFunction fn; };",
        "static const Entry kEntries[] = {",
    ]
    for addr, fn in pairs:
        out_lines.append(f"    {{0x{addr:x}u, ::{code_ns}::{fn}}},")
    out_lines += [
        "};",
        "void registerAll(PS2Runtime &runtime) {",
        "    for (const auto &e : kEntries) runtime.registerFunction(e.addr, e.fn);",
        "}",
        "} // namespace",
        "",
    ]
    (mod_dir / f"register_{mod_name}.cpp").write_text("\n".join(out_lines))
    reg_file.rename(mod_dir / "register_functions.cpp.orig")
    print(f"[{mod_name}] id={ovl_id} unique={len(pairs)} (+{extra} resumes)")

def main() -> None:
    if len(sys.argv) > 1:
        ids = [int(x) for x in sys.argv[1:]]
    else:
        ids = list(range(2, 13))

    for ovl_id in ids:
        mod_name = f"ogre4_{ovl_id:02d}"
        ovl_bin = ROOT / "extracted" / "b0" / "overlay" / f"{mod_name}.bin"
        csv = ROOT / "config" / f"yakuza.ovl_{mod_name}.csv"
        if not ovl_bin.exists() or not csv.exists():
            print(f"[{mod_name}] missing bin or csv, skipping")
            continue
        elf = OUT / f"ovl_{mod_name}.elf"
        make_elf(ovl_bin, elf)

        mod_out = GEN / f"ovl_{mod_name}"
        if mod_out.exists():
            shutil.rmtree(mod_out)
        mod_out.mkdir(parents=True, exist_ok=True)

        toml = OUT / f"ovl_{mod_name}.toml"
        toml.write_text(
            "[general]\n"
            f'input = "{elf}"\n'
            f'output = "{mod_out}"\n'
            f'ghidra_output = "{csv}"\n'
            "single_file_output = false\n"
            "patch_syscalls = false\n"
            "patch_cop0 = true\n"
            "patch_cache = true\n"
            "auto_stub_by_name = false\n"
            "stubs = []\n"
            "skip = []\n"
        )
        res = subprocess.run([str(RECOMP), str(toml)], capture_output=True, text=True)
        if res.returncode != 0:
            print(res.stdout[-1500:])
            print(res.stderr[-1500:])
            sys.exit(f"[{mod_name}] ps2_recomp failed")
        wrap_module_in_namespace(mod_out, f"yakuza_ovl_{ovl_id:02d}_code")
        build_registration(f"ovl_{mod_name}", mod_out, ovl_id)

if __name__ == "__main__":
    main()
