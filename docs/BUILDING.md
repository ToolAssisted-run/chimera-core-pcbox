# Building and testing chimera-core-pcbox

## Prerequisites

- Linux (`x86_64` or `aarch64`) with GCC/G++ (C++20 required for PCBox's
  `src/cpu/xtce`), Meson, Ninja, Python 3, `nasm`, and `cmake`.
- A built Chimera checkout (`CHIMERA_ROOT`) with miniBox's host library
  (`build/meson-linux`) and C++ guest toolchain (`build/meson-cpp`):

```sh
mb="$CHIMERA_ROOT/extern/chimera-common-minibox"
meson setup "$mb/build/meson-linux" "$mb" && ninja -C "$mb/build/meson-linux"
meson setup "$mb/build/meson-cpp" "$mb" -Dguest_cpp=true && ninja -C "$mb/build/meson-cpp"
```

- XTIDE Universal BIOS revision 638 (`XUB_SRC`, fetched as documented in
  `waterbox/xtide-bios/xub.ref`) - required by the build itself, because
  the package embeds the open-source XT-IDE card ROMs built from source.
- Optional for tests:
  - `FREE_BIOS_SRC`: checkout of Sergey Kiselev's 8088 BIOS at the commit in
    `tests/free-bios/8088_bios.ref` (needed to boot the free Xi 8088 test PC).
  - `xorriso`: needed for the CD-ROM audio track test.
  - `FREEDOS_FLOPPY`: FreeDOS 1.3 `FD13-FloppyEdition` `144m/x86BOOT.img`
    (needed for FreeDOS floppy, hard disk, and save-data export tests).
  - A Vulkan 1.1+ driver (or Mesa Lavapipe via `VK_ICD_FILENAMES`): needed
    for the NV4/NV10 Vulkan compute bridge tests.
  - Commercial ROM sets / game disks (`PCBOX_ROMS`, `PCBOX_KROZ`,
    `PCBOX_DOOM`, `PCBOX_ALLEYCAT`, `PCBOX_POP`): optional local-only tests;
    skipped when absent.

## Building

```sh
git submodule update --init --recursive
sh waterbox/apply-patches.sh

mb="$CHIMERA_ROOT/extern/chimera-common-minibox"
meson setup build/meson-native -Dminibox_dir="$mb" -Dxub_src="$XUB_SRC"
ninja -C build/meson-native

XUB_SRC="$XUB_SRC" sh waterbox/setup-guest.sh -m "$mb"
ninja -C build/meson-guest core.wbx

# Regenerate waterbox/waterbox.config if machines/options changed:
python3 tools/gen-config.py build/meson-native/list-machines \
  waterbox/chimera-input.c waterbox/waterbox.config

# Package into build/Cores/pcbox.chimeraCore:
XUB_SRC="$XUB_SRC" sh waterbox/build-package.sh -m "$mb" -o build/Cores
```

## Running the test script

```sh
env -u DISPLAY \
  CHIMERA_ROOT="$CHIMERA_ROOT" \
  XUB_SRC="$XUB_SRC" \
  FREE_BIOS_SRC="$FREE_BIOS_SRC" \
  FREEDOS_FLOPPY="$FREEDOS_FLOPPY" \
  LD_LIBRARY_PATH="$HOME/qt/6.12.0/gcc_64/lib" \
  sh waterbox/run-gate.sh
```

Set `VK_ICD_FILENAMES=/path/to/lvp_icd.json` if running Vulkan compute tests
on a machine without a hardware Vulkan driver installed.
