# AGENTS.md - chimera-core-pcbox

Operating notes for working on `chimera-core-pcbox`. Follow Chimera's own
`AGENTS.md` alongside these rules: write in plain language, keep all `.md`
files strictly ASCII, never commit commercial ROMs or games, and report
plainly what ran, what skipped, and whether Vulkan ran on Lavapipe or a
real GPU.

## Layout

- `extern/pcbox/` - upstream PCBox git submodule. Never commit edits inside
  this submodule; all upstream changes live in `patches/*.patch` behind
  `#ifdef CHIMERA_CORE` (or `#ifdef CHIMERA_GUEST`) and are applied by
  `waterbox/apply-patches.sh`.
- `patches/` - numbered upstream patches (currently `0001` through `0012`).
- `waterbox/` - platform layer (`chimera-plat.c`), guest interface and
  settings composer (`cinterface.c`), input (`chimera-input.c`), audio mixer
  (`chimera-audio.c`), in-memory disk overlays (`chimera-overlay.c`), Vulkan
  bridge shim (`vk-shim.c`), synthetic NV4/NV10 Vulkan compute self-test
  (`nv4-vk-selftest.c`), test runners (`run-native.c`, `run-wbx.c`),
  packaging (`build-package.sh`), translations (`languages/*.json`), and
  main test script (`run-gate.sh`).
- `tools/` - declaration generator (`gen-config.py`), proper-noun checker
  (`check-names.py`), ROM SHA-1 helper (`pin-roms.py`), Award CMOS recorder
  (`record-award-cmos.py`).
- `tests/` - free 8088 BIOS builder, probe floppy, CD-ROM audio/swap image
  builders, DOS disk helper.
- `docs/` - `BUILDING.md` and `PLAN.md`.

## Key build rules

- Do not put `-D__thread=` or `-D_Thread_local=` on C++ files: PCBox's
  `resid-fp` uses `std::call_once`, which must match libstdc++'s TLS
  declarations. Keep those two defines on `language: 'c'` only in
  `meson.build`.
- Keep `nv4_pgraph_3d_gpu.c` and `nv_gpu_vk.c` in the `nv4vk` static library
  with `-DNV4_GPU_HAVE_VULKAN` and miniBox's vendored Vulkan headers
  (`waterbox/compat/vulkan/vulkan.h` wraps `vk_platform.h` + `vulkan_core.h`).
- Always run `wbx-tp-rewrite.py` on `core.wbx` on both `x86_64` and
  `aarch64` before `check-wbx.sh` and packaging.
- Whenever `waterbox/waterbox.config` or `waterbox/languages/*.json`
  changes, run `tools/check-names.py`, Chimera's `tools/check-core-texts.py`,
  and Chimera's `test-packages` against `build/Cores`.

## Verification

Run `waterbox/run-gate.sh` with `CHIMERA_ROOT`, `XUB_SRC`, and
`FREE_BIOS_SRC` set (plus optional `FREEDOS_FLOPPY`, `xorriso` on `PATH`,
and a Vulkan driver or `VK_ICD_FILENAMES` for Lavapipe). Every new test
must be broken on purpose once and seen to fail before being accepted.
