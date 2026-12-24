# chimera-core-pcbox

PCBox (https://github.com/PCBox/PCBox), an IBM PC and Windows-era x86
computer emulator forked from 86Box, packaged as a Chimera core
(`pcbox.chimeraCore`) inside the miniBox sandbox.

This core targets faster late-1990s and early-2000s PC hardware alongside
classic IBM PC, XT, AT, 486 and Pentium systems:

- **Motherboards:** IBM PC (1981 and 1982), IBM XT, IBM AT, Xi 8088,
  ASUS PCI/I-486SP3, ASUS P/I-P55T2P4 (Pentium), Gigabyte GA-686BX
  (Intel i440BX, Slot 1 Pentium II/III and Celeron up to 800 MHz),
  MSI MS-6529 (Intel i845, Socket 423 Pentium 4 up to 2.0 GHz), and
  QDI PlatiniX 2 (Intel i845, Socket 478 Pentium 4 up to 2.0 GHz).
- **Video cards:** IBM CGA, MDA, Hercules, EGA, VGA, plus NVIDIA RIVA TNT
  (PCI/AGP), RIVA TNT2 / TNT2 Ultra (PCI/AGP), GeForce 256 / GeForce 256
  DDR (AGP), GeForce2 MX (AGP), and GeForce2 GTS / Pro (AGP), with
  configurable VRAM (`videoMemoryMB`: `auto`, `16`, `32`, `64`).
- **Sound cards:** AdLib, CMS, Tandy, Innovation SSI-2001, Sound Blaster
  1.0/2.0/Pro/16, Ensoniq AudioPCI (ES1371), and Creative Sound Blaster
  PCI 128 (CT5880).
- **Renderers (`renderer` setting):**
  - `software` (default): deterministic single-threaded CPU rasterization.
  - `vulkan-hw`: runs PCBox's NV4 (RIVA TNT / TNT2) and NV10 (GeForce 256 /
    GeForce2 Celsius) Vulkan compute rasterizer through Chimera's Vulkan
    bridge. Faster 3D shading, not deterministic across machines/drivers.

## Supplying ROMs and media

No commercial BIOS, video ROM, operating system or game is included.
The package carries only the open-source XTIDE Universal BIOS (revision 638)
for the XT-IDE cards. Every other motherboard BIOS and video card ROM is
supplied by the user (named by its path inside the PCBox/86Box ROM set,
with `/` replaced by `_`). Disk writes stay in memory overlays and export
through Chimera's Save Data export without modifying your disk image files.

## Building and testing

See [docs/BUILDING.md](docs/BUILDING.md) for prerequisites, build commands,
and running the test script (`waterbox/run-gate.sh`).
See [docs/PLAN.md](docs/PLAN.md) for architecture notes, the upstream patch
series, and what has been measured and verified.
