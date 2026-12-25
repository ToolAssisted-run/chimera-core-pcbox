# chimera-core-pcbox port plan and notes

This document records how PCBox is adapted to run inside Chimera's miniBox
sandbox, the upstream patches required, how Vulkan compute rasterization
works across Chimera's Vulkan bridge, and what has been measured.

## Upstream version

- Repository: https://github.com/PCBox/PCBox
- Submodule path: `extern/pcbox`
- Upstream commit built: `82458da2db052e10db9c6c73a688fe490b516d22`

## Hardware offered

In addition to the classic IBM PC, XT, AT, Xi 8088, 486SP3 and P55T2P4
boards, this core exposes PCBox's stronger Pentium II/III/4 boards,
NVIDIA 3D cards, and PCI sound cards requested in Chimera issue #870:

- `686bx` - `[i440BX] Gigabyte GA-686BX` (Slot 1, AGP/PCI/ISA, Celeron
  Coppermine up to 800 MHz, Pentium II/III, up to 1 GB RAM).
- `ms6529` - `[Intel i845] MSI MS-6529` (Socket 423, AGP/PCI, no ISA,
  Pentium 4 Willamette up to 2.0 GHz, up to 1 GB RAM in this core).
- `platinix2` - `[Intel i845] QDI PlatiniX 2` (Socket 478, AGP/PCI, no ISA,
  Pentium 4 Willamette up to 2.0 GHz, up to 1 GB RAM in this core).
- Video cards: `cga`, `mda`, `hercules`, `ega`, `vga`, `nv4_tnt_pci`,
  `nv4_tnt_agp`, `nv5_tnt2_pci`, `nv5_tnt2_agp`, `nv5_tnt2_ultra_agp`,
  `nv10_geforce256_agp`, `nv10_geforce256_ddr_agp`, `nv11_geforce2_mx_agp`,
  `nv15_geforce2_gts_agp`, `nv15_geforce2_pro_agp`.
- Sound cards: classic ISA sound cards plus `es1371` (Ensoniq AudioPCI)
  and `ct5880` (Creative Sound Blaster PCI 128), neither requiring external
  ROMs.
- Per-machine declarations (`machineSetting: "machine"`, `machines[]`, and
  `settingOverrides`): every board is labelled with its CPU socket/class
  name (`8088`, `80286`, `Socket 3`, `Socket 7`, `Slot 1`, `Socket 423`,
  `Socket 478`) and narrows CPU, BIOS (omitted on fixed-BIOS boards), FPU
  (omitted on internal-FPU-only boards), video, sound, mouse, hard disk
  controller, `cassetteBasic`, `recompiler`, and `videoMemoryMB` strictly
  to hardware compatible with the selected board (Chimera issue #875).
- Memory layout: `[64, 4, 16, 64, 8192]` MiB (`mmap` arena 8 GiB, covering
  up to 1 GB guest RAM, 262 MB dynarec code pool, up to 64 MB VRAM, Vulkan
  mapped staging buffers, and large writable hard disk overlays such as a
  Windows XP installation on a 4 GB disk, Chimera issue #878). Written 4 KiB
  disk overlay blocks in `waterbox/chimera-overlay.c` are carved from 1 MiB
  slabs so musl maps them directly instead of driving `__expand_heap`'s
  exponential `mmap` step up to 512 MiB chunks, and writes that already match
  the read-only seed (such as zero-filling an empty image) do not allocate
  blocks; reads copy directly from written blocks or read only the requested
  range from the seed, with unbuffered `fopencookie` streams (`_IONBF`).
  Auto `memoryKB=0` defaults to 256 MB on boards whose motherboard maximum
  exceeds 256 MB.
- Storage speed and guest code model (owner-decided, 2026-12-25, Chimera
  issue #881):
  - `hardDiskSpeed` selects PCBox's emulated hard disk speed preset and
    defaults to `ramdisk` (matching standalone PCBox's default, skipping
    mechanical seek and rotation delays so a 4 GB Windows XP full format
    no longer stretches to ~10+ emulated minutes as under `1997_5400rpm`).
    Dated RPM presets from `1989_3500rpm` through `2004_10000rpm` remain
    selectable for period-accurate timing.
  - `cdromSpeed` selects the ATAPI CD-ROM read speed from `1x` to `72x`
    (default `8x`, matching standalone PCBox) or `turbo` (speed 73 / DVD 17 /
    HD 3, skipping seek and disc-rate limits).
  - On `x86_64`, `core.wbx` builds with `-O3 -mcmodel=small -fPIE` (linked
    `-static -no-pie` at `0x36f00000000` with zero ELF relocations; the
    binary fits well inside 2 GiB, and `patches/0010` stays intact for
    bit-for-bit `sandbox == native` determinism). On an Intel i5-6500T host
    running synthetic Pentium III 450 MHz (`686bx`, dynarec on, 60 fps)
    protected-mode workloads, steady host FPS rose from `8.36` to `10.94 fps`
    (+30.9%) on `pm_unpack`, `3.13` to `3.83 fps` (+22.4%) on `pm_repmovsd`,
    and `27.32` to `29.45 fps` (+7.8%) on `alu`. On `aarch64`, the guest
    keeps miniBox's standard flags.

- XTIDE Universal BIOS r638 source (user-decided, 2026-12-25): the pinned
  GPL-2.0-or-later assembly source tree (`extern/xub-r638/`, 174 source files,
  tree SHA-256 `d23d621f...`) is vendored in this repository and still built
  from source with `nasm` (never committed as a binary), because recursive
  `wget` from `xtideuniversalbios.org` triggered IP firewall drops that hung
  CI jobs for 2+ hours. `XUB_SRC` / `-Dxub_src` now defaults to
  `extern/xub-r638`.

## Upstream patch series (`patches/`)

Every upstream change is guarded by `#ifdef CHIMERA_CORE` (or
`#ifdef CHIMERA_GUEST`) and verified idempotent by `waterbox/apply-patches.sh`:

1. `0001-chimera-the-machine-clock-starts-at-the-project-date.patch` -
   starts the RTC from the project's `clockStart` setting via `gmtime_r`.
2. `0002-chimera-random-numbers-come-from-the-core-not-the-host.patch` -
   replaces host-time/rdtsc seeding with the core's deterministic generator.
3. `0003-chimera-the-picture-is-handed-over-in-place-not-by-a-thread.patch` -
   runs the video blit directly on the main thread (`monitor_t *monitor`)
   instead of spawning `blit_thread`.
4. `0004-chimera-the-configuration-is-read-as-bytes.patch` - reads the
   in-memory configuration stream with `fgets` instead of `fgetws`.
5. `0005-chimera-no-hard-disk-sounds.patch` - skips host hard disk audio
   profile loading.
6. `0006-chimera-the-ports-a-program-reads-are-noted-for-lag-frames.patch` -
   notifies Chimera's lag counter on input port reads in `inb`/`inw`/`inl`.
7. `0007-chimera-cd-audio-is-made-in-place-not-by-a-thread.patch` - fills
   CD audio directly from `cd_poll()` instead of a background thread.
8. `0008-chimera-synchronous-ide-and-sound-workers.patch` - keeps IDE
   sector reads and `snd_worker` sound rendering synchronous on the single
   guest thread.
9. `0009-chimera-the-cmos-is-written-from-the-settings-at-power-on.patch` -
   writes AT/Award CMOS defaults from settings when no NVR file exists.
10. `0010-chimera-deterministic-recompiler-address-encoding.patch` - forces
    address-independent indirect calls/jumps in the x86_64 recompiler so
    native and sandbox emit identical code sizes.
11. `0011-chimera-stdio-positioned-io-for-disk-overlays.patch` - replaces
    `fileno()` + `pread`/`pwrite`/`fstat` in `minivhd_util.c` with
    single-threaded `fseeko`/`fread`/`fwrite`/`ftello` so writable disk
    overlays (`fopencookie()` streams with no host file descriptor) work.
12. `0012-chimera-nv4-vulkan-compute-through-the-bridge.patch` - bridges
    PCBox's NV4/NV10 Vulkan compute rasterizer (`nv_gpu_vk.c`,
    `nv4_pgraph_3d_gpu.c`, `nv4_pgraph_3d.c`, `nv4_core.c`) across
    miniBox's Vulkan bridge:
    - loads `vkGetInstanceProcAddr` from `chimera_vk_lookup()` inside the
      guest and skips `VK_EXT_external_memory_host` pointer import;
    - falls back from coherent to non-coherent `HOST_VISIBLE` memory types
      (miniBox's Vulkan host strips `VK_MEMORY_PROPERTY_HOST_COHERENT_BIT`)
      and flushes/invalidates mapped ranges aligned to `nonCoherentAtomSize`
      before submits and after fence waits;
    - compiles specialization variants synchronously on first use (zero
      background compiler threads, fast startup and savestate rebuild);
    - drains `nv4_gpu_wait()` at the end of every `FrameAdvance` so guest
      VRAM is always complete before any savestate or screen blit;
    - detects `StateLoaded()` and context-ID changes, quietly drops stale
      handles, frees orphaned guest shadow mappings, clears the texture
      cache, and rebuilds the Vulkan device cleanly on the new context.

## What was tested and what was not tested

Tested locally on Linux x86_64 (see `waterbox/run-gate.sh` output):

- Native and sandbox (`core.wbx`) builds, `check-wbx` (zero TLS symbols,
  zero `%fs` accesses, zero stack-below-rsp accesses), package build,
  Chimera contract tests (29/29), text key checks (64/64), and proper-noun
  checks across all 26 language tables.
- Free Xi 8088 PC (Sergey Kiselev's 8088 BIOS + probe floppy + XTIDE
  Universal BIOS r638 + 10 MB hard disk): keyboard, COM1 serial mouse,
  gameport joystick, lag frames, floppy/HDD write overlays (including 575 MiB
  slab stress test and zero-write non-allocation check), `hardDiskSpeed` and
  `cdromSpeed` timing (`ramdisk` + `turbo` vs `1997_5400rpm` + `8x`: 0 vs 24
  BIOS ticks for 64 full-stroke IDE verifies and 190 vs 205 ticks for 1 MiB
  ATAPI reads, `sandbox == native` for both), AdLib FM audio,
  virtual time, 3200-frame `sandbox == native`, save/load before every
  frame, stale-state negative control, cross-process savestate resume,
  3600-frame CD-ROM data + 5-second CD audio track (peak 7998 across 500
  consecutive frames, zero gaps), 3400-frame CD Swap (A -> B -> A),
  31000-frame FreeDOS 1.3 floppy boot (`sandbox == native`), 4500-frame
  FreeDOS 1.3 hard disk boot + `chimera-run --export-savedata`,
  `chimera-run --check-turbo-states`, and headless Chimera Qt 6.12 window
  tests (3/3).
- Missing-ROM and bus refusals by exact filename for `686bx`, `ms6529`,
  `platinix2`, non-ISA `cga` refusal on `ms6529`, and `nv10_geforce256_ddr_agp`.
- Real NV4 (RIVA TNT) and NV10 (GeForce 256 / GeForce2 Celsius) SPIR-V
  compute shader execution through miniBox's Vulkan bridge on Mesa Lavapipe
  (`llvmpipe`, software Vulkan 1.4): depth-buffered textured + Gouraud +
  alpha-blended + mutated-texture 3D batches matched CPU software
  bit-for-bit across color and depth buffers, with 0 refused bridge calls,
  across straight runs, same-process savestate reload, and cross-process
  savestate reload; negative controls confirmed that omitting the bridge,
  skipping `vkFlushMappedMemoryRanges`, or skipping
  `vkInvalidateMappedMemoryRanges` are all caught.
- `chimera-run --gpu` handoff of `SetVulkanBridge` and `CHIMERA_NO_GPU=1`
  refusal on `pcbox.chimeraCore`.

Not tested in this environment:

- A real discrete GPU driver (Vulkan compute tests ran on Mesa Lavapipe
  software Vulkan, because this host has no user-accessible DRM render node).
- Commercial motherboard BIOSes (GA-686BX, MS-6529, PlatiniX 2, IBM PC/XT/AT,
  486SP3, P55T2P4), commercial NVIDIA video BIOSes, Windows 98/2000/XP
  installations, or commercial games such as AirStrike 3D or Chicago 1930.
- `aarch64`, Windows, and macOS host builds (only Linux `x86_64` ran locally).
