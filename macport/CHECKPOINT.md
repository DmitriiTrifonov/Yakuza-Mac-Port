# Yakuza macOS ARM64 Port — Checkpoint для следующей сессии

> Дата: 2026-12-29 | Ветка: `macos-port` | Хост: Apple Silicon (M5 Pro)
> США ISO: `/Users/comanche_ak/Downloads/yakuza/yakuza.iso` (вне workspace)

---

## 1. Что уже сделано и проверено (WP1–WP4 — DONE)

Диалог Memory Card (`field-90`) полностью рендерится: **512×448**, читаемый текст
`The memory card (8MB) ... Would you like to format?`, `Yes`/`No` и **синяя плашка выбора**
на обоих бэкендах:
- PCSX2: `/tmp/yakuza_wp2_snap2/field-90.bmp` (512×448, 18 508 светящихся пикселей, 3 987 цветных)
- nativo: `/tmp/yakuza_wp2_nativo/field-91.png` (тот же экран, 1280×960)

### Что исправлено в WP2
1. **Баг A — `GS.cpp` / `Support.h`**, сверено с PS2 SDK в `disc/SLUS_213.48`
   (`sceGszbufaddr@0x102ac0`, `sceGsSetDefDispEnv@0x102688`, `sceGsSetDefDrawEnv@0x102b88`,
   `sceGsSetDefDrawEnv2@0x103f70`, `sceGsSetDefClear@0x102d70`, `sceGsSetDefDBuffDc@0x1041d8`):
   - `GsGParam` теперь 4×`int16_t` (interlace/omode/ffmode/version), как в SDK.
   - `sceGszbufaddr` читает реальную формулу (`psm,w,h` в `$a0/$a1/$a2`) и `g_gparam`:
     для 512×448 PSMCT24 в FIELD-режиме (`interlace=1, ffmode=0`) возвращает **0x70**, не 0xE0.
   - `sceGsSetDefDispEnv`: `PMODE=0x66`, правильные `SMODE2`, `MAGH=(2560/w)-1`,
     `DW=w*(MAGH+1)-1`, `DX/DY=636/50` (NTSC interlaced), `DH`, `PSM&0xF`, `BGCOLOR=0`.
   - `sceGsSetDefDrawEnv/2`: правильные `FRAME`, `ZBUF` (ZMSK при `ztest==0`), `XYOFFSET`,
     `SCISSOR`, `PRMODECONT/COLCLAMP/DTHE`, `TEST`, `fbw`; DrawEnv2 — floor `w>>6`.
   - `sceGsSetDefDBuffDc`: `fbp1=zbufAddr>>1` только в FRAME/не-interlaced режиме;
     в FIELD-режиме все `fbp=0`; clear-пакет без CTXT-бита, `PRIM=6`, `TEST_1`, `Q=1.0f`.
   - `decodeGsTrailingArgs2/3` читают `$t0..$t2` (`$8..$10`) по PS2 EEVES ABI.
   - **Дополнительный фикс `sceGsSwapDBuffDc`**: игра после инициализации переписывает
     `giftag0/giftag1.NLOOP` с 22 на **16** (отключая per-frame clear). HLE раньше всегда
     повторял `clear0/clear1`, что каждый кадр затирало Z-очисткой fallback-текстуру 4×4
     (`TBP0=0x1a00`, хвост Z-буфера) → пропадала синяя плашка. Теперь NLOOP из giftag
     соблюдается: 16 = только draw env, 22 = draw env + clear.
2. **Баг B — `mmi_translation_helpers.cpp`**: `PABSW`/`PABSH` используют `rt` вместо `rs`.
   Также пропатчены все 55 мест `PS2_PABSW`/`PS2_PABSH` в
   `build/usa/gen/ovl_main/{FUN_ovl_main__001a9e20,entry_00447e78,entry_0043be30}`;
   `build/urban-recomp/ps2_recomp` пересобран.
3. **`GIF_FLG_IMAGE2`**: в `gs_frontend.cpp` (`flg == 2 || flg == 3u`), а также в
   `tryProcessNativeImageUploadPacket`, `ps2_vif1_interpreter.cpp`, `ps2_memory.cpp`.
4. **PCSX2 GS options**:
   - `Bridge.cpp`: убран безусловный `GSC_UrbanReign`; добавлены опции `game_fixes=yakuza`,
     `align_sprite`, `native_scaling`, `half_pixel_offset`, `texture_inside_rt`.
   - `gs_pcsx2_backend.cpp`: добавлены `PS2X_PCSX2_GAME_FIXES`, `PS2X_PCSX2_ALIGN_SPRITE`,
     `PS2X_PCSX2_NATIVE_SCALING`, `PS2X_PCSX2_HALF_PIXEL_OFFSET`,
     `PS2X_PCSX2_TEXTURE_INSIDE_RT` (и уже был `PS2X_PCSX2_BLENDING`).
   - `macport/main.cpp`: `PS2X_PCSX2_OPTIONS` заменён на реальные переменные:
     `PS2X_PCSX2_GAME_FIXES=yakuza`, `PS2X_PCSX2_BLENDING=4`,
     `PS2X_PCSX2_ALIGN_SPRITE=1`, `PS2X_PCSX2_NATIVE_SCALING=2`.
   - В логе подтверждено: `options: fxaa=1;blending=4;game_fixes=yakuza;align_sprite=1;native_scaling=2;`.

### Изменённые файлы (в `thirdparty/urban-reign-macos`, пока не закоммичены)
- `runtime/ps2xRecomp/src/lib/mmi_translation_helpers.cpp`
- `runtime/ps2xRuntime/src/lib/Kernel/Stubs/GS.cpp`
- `runtime/ps2xRuntime/src/lib/Kernel/Stubs/Helpers/Support.h`
- `runtime/ps2xRuntime/src/lib/gs/gs_frontend.cpp`
- `runtime/ps2xRuntime/src/lib/gs/gs_pcsx2_backend.cpp`
- `runtime/ps2xRuntime/src/lib/ps2_memory.cpp`
- `runtime/ps2xRuntime/src/lib/ps2_vif1_interpreter.cpp`
- `thirdparty/pcsx2-gs/compat/Bridge.cpp`
- `thirdparty/pcsx2-gs/include/pcsx2gs_api.h`
- `thirdparty/pcsx2/pcsx2/GS/GSState.cpp`

Плюс `macport/main.cpp`.

### Команды сборки и проверки
```sh
cmake --build build/usa-mac --target Yakuza pcsx2gs -j 8
cmake --build build/urban-recomp -j 8

# PCSX2: field-90.bmp (512x448, текст + синяя плашка)
PS2X_GS_RENDERER=pcsx2 \
PS2X_PCSX2_SNAPSHOT_DIR=/tmp/yakuza_wp2_snap2 \
PS2X_PCSX2_SNAPSHOT_EVERY=30 \
timeout 12 ./build/usa-mac/bin/Yakuza "/Users/comanche_ak/Downloads/yakuza/yakuza.iso" disc/SLUS_213.48

# nativo: field-91.png
PS2X_GS_RENDERER=nativo PS2X_SCREENSHOT_FIELDS=30,90 PS2X_SCREENSHOT_DIR=/tmp/yakuza_wp2_nativo \
timeout 25 ./build/usa-mac/bin/Yakuza "/Users/comanche_ak/Downloads/yakuza/yakuza.iso" disc/SLUS_213.48
```

---

## 1.5. WP3 — DONE (FMV и звук SPU2)

- `macport/gen_usa.py`:
  - парсит `config/overrides.toml` (`[general].force_recompile`) через `tomllib`;
  - вырезает из `stubs` строго по hex-адресу 16 функций (`sceSdRemote*`, `sceMpeg*`, `sceIpu*`;
    `sceMpegFlush@0x0012EC48` корректно совпадает с `_sceMpegFlush@0x0012EC48`);
  - в генерируемый TOML добавлен `auto_stub_by_name = false`, иначе recompiler всё равно
    делал заглушки по имени. В итоге реальным гостевым кодом собраны все 40 `force_recompile`
    (16 из overrides + 24, уже отсутствовавших в `stubs`).
  - `build_resume_registration()` автоматически генерирует `build/usa/main_resumes.cpp`
    (292 записи / 168 функций) и `build/usa/ovl_main_resumes.cpp` (2141 запись / 126 функций)
    из `case 0x...u: goto label_` в сгенерированных исходниках.
  - Генерация: `main` — 4854 recompiled / 189 stubs / 0 failures; `ovl_main` — 65048 recompiled.
    Проверено: `sceSdRemoteInit_0x111490`, `sceMpegCreate_0x12cfd8`, `_sceMpegFlush_0x12ec48`,
    `sceIpuInit_0x12fc68`, `sceDmaRecvN_0x104b48`, `sceMpegGetPicture_0x12dc78` — реальный
    сгенерированный код, не stub-обёртки.
- `macport/main.cpp` — `yakuza_sceDmaRecvN` приведён к SDK `sceDmaRecvN@0x104b48`:
  `CheckAddress` (`0x7xxxxxxx` → `0x8xxxxxxx`), пропуск записи MADR при `0xffffffff`,
  сохранение остальных битов CHCR при сбросе `MOD`/`DIR` и установке `STR`.
  Работает для `fromSPR` (`0x1000d000`) и `fromIPU` (`0x1000b000`).
- **Проверка на PCSX2** (скрипт: `120v:cross:5` — No на форматирование, `220v:left:5`,
  `250v:cross:5` — Yes на «continue without saving?»):
  - Memory Card диалог → подтверждение → FMV opening; кадры `field-390..1380` яркие и цветные
    (`/tmp/yakuza_wp3_fmv/field-420.bmp`, `/tmp/yakuza_wp3_fmv/field-600.bmp` — «WHAT DO YOU...»);
  - IPU реально декодирует (`start b3/b5`, FDEC/BCLR в `PS2X_IPU_PICLOG`), DMA `fromIPU`
    получает `madr 80003300` (scratchpad после CheckAddress);
  - SPU2 не молчит: `keyon=100 adma=925 voiceSamples!=0: 86050 output!=0: 49706`
    (далее ADMA/звук продолжает идти).
- Сборка после перегенерации: `cmake --build build/usa-mac --target Yakuza -j 8` — успешно
  (полный rebuild ~16.5 мин из-за 65k функций `ovl_main`).

---

## 1.6. WP4 — DONE (все оверлеи + переключение)

- `macport/gen_ogre4.py`:
  - собирает все 11 оверлеев `ogre4_02..12` (сгенерировано ~80k функций) в
    `build/usa/gen/ovl_ogre4_XX/`;
  - каждый `.cpp` оборачивается в `namespace yakuza_ovl_XX_code` строго после
    include/#ifdef/#endif-префикса, а `ps2_recompiled_functions.h` — в тот же namespace;
  - регистрационный helper остаётся в `namespace yakuza_ovl_XX` и ссылается на
    `::yakuza_ovl_XX_code::<fn>`.
- `macport/gen_ovl_gaps.py`:
  - TARGETS строится для `ovl_ogre4_02..12` из MWo3-заголовка (`load`, `text_size`);
  - gaps-исходники и их заголовок оборачиваются в тот же `yakuza_ovl_XX_code`,
    регистрация — в `yakuza_mod_ovl_ogre4_XX_gaps` с квалифицированными именами.
- `macport/CMakeLists.txt`: цикл по `02..12` создаёт/линкует для каждого оверлея
  code, reg и gaps библиотеки, плюс `overlay_switcher.cpp` в `Yakuza`.
- `macport/overlay_switcher.{h,cpp}`:
  - `install()` регистрирует стартовый `ogre4_02` и подменяет `FlushCache` (`0x00105420`)
    на `yakuza_overlay_switcher::flushCache`;
  - хук читает `"MWo3"` (`0x336f574d`) из `0x62b300` и `id` (`2..12`) из `0x62b304`;
    при смене id очищает слоты таблицы `[0x62b300, 0x780000)` через
    `g_ps2RecompiledFunctionTable`, регистрирует code+gaps нужного оверлея,
    логирует `[yakuza-overlay] switched to MWo3 id=N`; возвращает `0` и `$ra`-PC.
- **Проверено:**
  - полная сборка `cmake --build build/usa-mac --target Yakuza -j 8` — успешно (~3.5 мин);
  - PCSX2 smoke (Memory Card → FMV) после WP4 работает: кадры `field-840/870` яркие/цветные;
  - тест переключения (`/tmp/test_overlay_switch`): старт — `0x62b340` (overlay 2);
    id=3 — появляются `0x62b4f0` и gap `0x62b390`; id=5 — `0x62b4f0`/`0x62b3a0`
    есть, а 3-only `0x62b534` очищен; PC после хука = `0x12345` (возврат по `$ra`).
- Оверлеи 3..12 в реальном прохождении пока не проверялись (нужен WP5 full smoke).

### Git / submodule
- `thirdparty/urban-reign-macos` теперь submodule на форк
  `https://github.com/DmitriiTrifonov/urban-reign-macos.git`, ветка `yakuza-macos-port`
  (коммит `bebf11e` с правками WP2/WP3-рантайма).
- Основной репо: ветка `macos-port`, запушено в origin (`74c2b02` submodule, `c41e493` WP3).

---

## 2. Следующие шаги (WP5–WP6)

### Шаг 4 — WP5 (P2, интеграция и full smoke-тест)
- Подключить 32 патча из `config/memory_patches.txt` (фикс зелёной полосы внизу при `scale >= 2`).
- Проверить `ovl_main.patches.toml` (`0x0029dc88`, 60 FPS — `urban-recomp` игнорирует `switch = "fps60"` и применяет его всегда).
- Прогнать сквозной путь: запуск → Memory Card → FMV → главное меню → New Game → Камурочо на `pcsx2` и `nativo`.
- Обновить `macport/STATUS.md`.

### Шаг 5 — WP6 (P3, только после зелёного WP5)
- Профиль `SLPM_661.68` (JP / RU перевод) — адреса в `macport/main.cpp` вынести в таблицу профиля `USA` vs `JP`.
