#!/usr/bin/env python3
"""Find non-zero code gaps omitted from a Yakuza overlay CSV (split on jr $ra and j)
and recompile them into build/usa/gen/<out_name>/."""
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECOMP = ROOT / "build" / "urban-recomp" / "ps2_recomp"
OUT = ROOT / "build" / "usa"

def build_targets() -> dict[str, tuple[Path, Path, Path, int, int]]:
    targets = {
        "ovl_main": (ROOT / "disc" / "MAIN.BIN", ROOT / "config" / "yakuza.ovl_main.csv", OUT / "ovl_main.elf", 0x167C80, 0x480000),
    }
    for i in range(2, 13):
        mod = f"ovl_ogre4_{i:02d}"
        bin_path = ROOT / "extracted" / "b0" / "overlay" / f"ogre4_{i:02d}.bin"
        if not bin_path.exists():
            continue
        _magic, _id, load, text_size, _data, _bss = struct.unpack_from("<6I", bin_path.read_bytes(), 0)
        targets[mod] = (
            bin_path,
            ROOT / "config" / f"yakuza.{mod}.csv",
            OUT / f"{mod}.elf",
            load,
            load + text_size,
        )
    return targets


def wrap_cpp_in_namespace(path: Path, ns: str) -> None:
    """Put generated gap C++ into the overlay's unique code namespace."""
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
    path.write_text(
        "".join(lines[:insert_at])
        + f"namespace {ns} {{\n"
        + "".join(lines[insert_at:])
        + f"\n}} // namespace {ns}\n"
    )


def wrap_header_in_namespace(header: Path, ns: str) -> None:
    text = header.read_text()
    if f"namespace {ns} {{" in text:
        return
    fwds = list(re.finditer(r"(?m)^(?:class|struct)\s+(?:PS2Runtime|R5900Context)\s*;\s*$", text))
    if not fwds:
        raise RuntimeError(f"{header}: no forward declarations found")
    end = fwds[-1].end()
    while end < len(text) and text[end] in "\r\n":
        end += 1
    text = text[:end] + f"namespace {ns} {{\n" + text[end:]
    last_endif = text.rfind("#endif")
    if last_endif < 0:
        raise RuntimeError(f"{header}: no final #endif found")
    header.write_text(text[:last_endif] + f"}} // namespace {ns}\n\n" + text[last_endif:])


def wrap_module_in_namespace(mod_dir: Path, ns: str) -> None:
    for cpp in sorted(mod_dir.glob("*.cpp")):
        if cpp.name.startswith("register_"):
            continue
        wrap_cpp_in_namespace(cpp, ns)
    header = mod_dir / "ps2_recompiled_functions.h"
    if header.exists():
        wrap_header_in_namespace(header, ns)


def main() -> None:
    target = sys.argv[1] if len(sys.argv) > 1 else "ovl_main"
    targets = build_targets()
    if target not in targets:
        sys.exit(f"Unknown target {target!r}; available: {', '.join(sorted(targets))}")
    bin_path, csv_in, elf, base, code_end = targets[target]
    gaps_name = f"{target}_gaps"
    gaps_csv = OUT / f"{gaps_name}.csv"
    gaps_dir = OUT / "gen" / gaps_name

    blob = bin_path.read_bytes()
    lines = csv_in.read_text().splitlines()[1:]
    ranges = []
    for l in lines:
        if not l.strip():
            continue
        _, s, e, _ = l.split(",")
        ranges.append((int(s, 16), int(e, 16)))
    ranges.sort()

    merged = []
    for s, e in ranges:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))

    gap_rows = []
    for i in range(len(merged) - 1):
        g_start = merged[i][1]
        g_end = merged[i + 1][0]
        if g_end <= g_start or g_end - g_start > 0x2000 or g_start >= code_end:
            continue
        cur = (g_start + 3) & ~3
        while cur < g_end and cur - base + 4 <= len(blob):
            if struct.unpack_from("<I", blob, cur - base)[0] != 0:
                break
            cur += 4
        if cur >= g_end:
            continue
        end = g_end & ~3
        while end > cur and end - base >= 4:
            if struct.unpack_from("<I", blob, end - 4 - base)[0] != 0:
                break
            end -= 4
        pos = cur
        while pos < end:
            while pos < end and struct.unpack_from("<I", blob, pos - base)[0] == 0:
                pos += 4
            if pos >= end:
                break
            fn_start = pos
            fn_end = end
            scan = pos
            while scan < end:
                w = struct.unpack_from("<I", blob, scan - base)[0]
                if w == 0x03E00008 or (w >> 26) == 0x02:
                    fn_end = min(end, scan + 8)
                    break
                scan += 4
            gap_rows.append(f"gap_{fn_start:06x},0x{fn_start:08X},0x{fn_end:08X},{fn_end - fn_start}")
            pos = fn_end

    print(f"[{gaps_name}] Found {len(gap_rows)} non-zero code gaps")
    gaps_csv.write_text("\n".join(["Name,Start,End,Size"] + gap_rows) + "\n")

    if gaps_dir.exists():
        shutil.rmtree(gaps_dir)
    gaps_dir.mkdir(parents=True, exist_ok=True)

    toml = OUT / f"{gaps_name}.toml"
    toml.write_text(
        "[general]\n"
        f'input = "{elf}"\n'
        f'output = "{gaps_dir}"\n'
        f'ghidra_output = "{gaps_csv}"\n'
        "single_file_output = false\n"
        "patch_syscalls = false\n"
        "patch_cop0 = true\n"
        "patch_cache = true\n"
        "stubs = []\n"
        "skip = []\n"
    )
    res = subprocess.run([str(RECOMP), str(toml)], capture_output=True, text=True)
    if res.returncode != 0:
        print(res.stdout[-1500:])
        print(res.stderr[-1500:])
        sys.exit(1)

    code_ns = None
    if re.fullmatch(r"ovl_ogre4_\d\d", target):
        ovl_id = target.rsplit("_", 1)[1]
        code_ns = f"yakuza_ovl_{ovl_id}_code"
        wrap_module_in_namespace(gaps_dir, code_ns)

    reg_file = gaps_dir / "register_functions.cpp"
    txt = reg_file.read_text()
    pairs, seen = [], set()
    for line in txt.splitlines():
        m = re.search(r"g_ps2RecompiledFunctionTable\[\d+\]\s*=\s*([A-Za-z0-9_]+);\s*//\s*(0x[0-9a-fA-F]+)", line)
        if m:
            fn, addr = m.group(1), m.group(2)
            if addr not in seen:
                seen.add(addr)
                pairs.append((addr, fn))

    out_lines = [
        '#include "ps2_runtime.h"',
        '#include "ps2_recompiled_functions.h"',
        '#include "ps2_stubs.h"',
        '#include "ps2_recompiled_stubs.h"',
        '#include "ps2_syscalls.h"',
        '#include <cstdint>',
        "",
        f"namespace yakuza_mod_{gaps_name} {{",
        "struct Entry { uint32_t addr; PS2Runtime::RecompiledFunction fn; };",
        "static const Entry kEntries[] = {",
    ]
    for addr, fn in pairs:
        qualified = f"::{code_ns}::{fn}" if code_ns else fn
        out_lines.append(f"    {{{addr}u, {qualified}}},")
    out_lines += [
        "};",
        "void registerAll(PS2Runtime &runtime) {",
        "    for (const auto &e : kEntries) runtime.registerFunction(e.addr, e.fn);",
        "}",
        "} // namespace",
        "",
    ]
    (gaps_dir / f"register_{gaps_name}.cpp").write_text("\n".join(out_lines))
    reg_file.rename(gaps_dir / "register_functions.cpp.orig")
    print(f"[{gaps_name}] Wrote register_{gaps_name}.cpp ({len(pairs)} unique addresses)")

if __name__ == "__main__":
    main()
