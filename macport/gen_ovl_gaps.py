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

TARGETS = {
    "ovl_main": (ROOT / "disc" / "MAIN.BIN", ROOT / "config" / "yakuza.ovl_main.csv", OUT / "ovl_main.elf", 0x167C80, 0x480000),
    "ovl_ogre4_02": (ROOT / "extracted" / "b0" / "overlay" / "ogre4_02.bin", ROOT / "config" / "yakuza.ovl_ogre4_02.csv", OUT / "ovl_ogre4_02.elf", 0x62B300, 0x6B8EC0),
}

def main() -> None:
    target = sys.argv[1] if len(sys.argv) > 1 else "ovl_main"
    bin_path, csv_in, elf, base, code_end = TARGETS[target]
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
        out_lines.append(f"    {{{addr}u, {fn}}},")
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
