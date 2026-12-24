#!/usr/bin/env python3
"""The PCBox sources this core compiles, one path a line, relative to the
upstream tree's src/ folder.

The list is read from upstream's own CMakeLists.txt files (every
add_executable and add_library block under src/), so it moves with the
pinned upstream, and then narrowed: the user interfaces, the host's sound and
MIDI outputs, the network back ends, the printers, host modems and optional
host libraries are not part of a machine the core runs, and the platform
layer is the core's own (waterbox/chimera-plat.c).

  sources.py <upstream src folder> [--dynarec] [--arch x86_64|aarch64] [--vulkan]
"""
import os
import re
import sys

# Libraries (CMake target names) that are not built at all.
LEFT_OUT_LIBS = {
    'plat', 'plat_common', 'ui', 'osd', 'imgui',  # the front ends (qt/, sdl/, osd/, plat/)
    'vnc', 'minitrace',                           # a VNC server, a tracing aid
    'mt32emu',                                    # munt, an MT-32 synthesizer (MIDI out)
    'v90modem',                                   # host modem DSP library (uses pthreads)
    'chdr-static', 'chdr', 'chdr-lzma', 'miniz', 'zstd',
    'saasound',                                   # built with -DHAVE_CONFIG_H=1 in meson.build
    'dynarec', 'cgt',                             # the recompiler: only with --dynarec
}

# Top-level or nested directories under src/ that are never built.
LEFT_OUT_DIRS = {
    'qt', 'unix', 'mac', 'sdl', 'osd', 'plat', 'printer',
    'cdrom/libchdr',
    'cpu/tests',
    'device/modem',
    'network/services',
    'video/rendition',
}

# Single files that are not built: they reach the host (sound and MIDI
# outputs, networks, a GDB server, Discord, host CD and floppy drives), need a
# library the core does not carry (FreeType, libpng, libsndfile, libslirp,
# libserialport, libchdr), or start a thread of their own.
LEFT_OUT_FILES = {
    # the host's sound and MIDI outputs; the core's platform layer takes
    # the sound instead
    'sound/snd_backend_openal.c',
    'sound/midi_rtmidi.cpp', 'sound/midi_fluidsynth.c', 'sound/midi_mt32.c',
    'sound/midi_opl4.c', 'sound/midi_opl4_yrw801.c', 'sound/midi_soundcanvas.c',
    'sound/midi_88emu.c', 'sound/snd_opl2board.c', 'sound/snd_opl_opl2board.cpp',
    # a serial port joined to the host: a real port, a file, a pipe, the
    # console, FujiNet, emulated host modem, automation
    'char/char_serial.c', 'char/char_file.c', 'char/char_pipe.c',
    'char/char_stdio.c', 'char/char_fujinet.c', 'char/char_modem.c',
    'char/char_automation.c',
    # a real MIDI port on the host
    'sound/snd_mpu401_passthrough.c',
    # networks: the core keeps the cards and network.c, not the host's side
    'network/net_pcap.c', 'network/net_slirp.c', 'network/net_slirp_dhcp.c',
    'network/net_slirp_rarp.c',
    'network/net_switch.c', 'network/net_vde.c', 'network/net_tap.c',
    'network/net_null.c', 'network/utils/getline.c',
    # printers that write files through FreeType and libpng
    'printer/png.c', 'printer/prt_escp.c', 'printer/prt_ps.c',
    'printer/prt_text.c', 'printer/prt_cpmap.c',
    # CHD images (uses libchdr) and archives (uses libarchive); stubbed in chimera-plat.c
    'cdrom/cdrom_chd.c', 'utils/media_archive.c',
    # optional host features
    'gdbstub.c', 'discord.c', 'thread.cpp', 'vnc.c', 'vnc_keymap.c',
    'device/vfio.c', 'automation.c',
    # NV4 Vulkan compute lane: built in meson.build with -DNV4_GPU_HAVE_VULKAN
    'video/nv/nv4/subsystems/nv4_pgraph_3d_gpu.c',
}


def blocks(text):
    text = re.sub(r'#[^\n]*', '', text)
    for m in re.finditer(r'add_(?:library|executable)\(\s*(\S+)([^)]*)\)', text):
        yield m.group(1), m.group(2).split()
    # network/ gathers its files in a list first: list(APPEND net_sources ...)
    for m in re.finditer(r'list\(\s*APPEND\s+(\S+)([^)]*)\)', text):
        yield m.group(1), m.group(2).split()


def skip_rel(rel):
    norm = rel.replace(os.sep, '/')
    for d in LEFT_OUT_DIRS:
        if norm == d or norm.startswith(d + '/'):
            return True
    return False


def main():
    src = sys.argv[1]
    args = sys.argv[2:]
    dynarec = '--dynarec' in args
    vulkan = '--vulkan' in args
    arch = 'x86_64'
    if '--arch' in args:
        arch = args[args.index('--arch') + 1]

    left_libs = set(LEFT_OUT_LIBS)
    if dynarec:
        left_libs -= {'dynarec', 'cgt'}

    out = []
    for dp, dn, fn in sorted(os.walk(src)):
        dn.sort()
        rel = os.path.relpath(dp, src)
        if rel != '.' and skip_rel(rel):
            dn[:] = []
            continue
        if 'CMakeLists.txt' not in fn:
            continue
        for lib, words in blocks(open(os.path.join(dp, 'CMakeLists.txt')).read()):
            if lib in left_libs:
                continue
            for w in words:
                if not re.search(r'\.(c|cc|cpp)$', w):
                    continue
                path = os.path.normpath(os.path.join(rel, w)).replace(os.sep, '/')
                if path in LEFT_OUT_FILES:
                    continue
                out.append(path)

    # Unconditional target_sources() entries in device/CMakeLists.txt
    out.append('device/mouse_wacom_tablet.c')

    if dynarec:
        # added by target_sources() under if(DYNAREC) and the architecture
        out.append('cpu/386_dynarec_ops.c')
        if arch == 'x86_64':
            out += [
                'codegen/codegen_backend_x86-64.c',
                'codegen/codegen_backend_x86-64_ops.c',
                'codegen/codegen_backend_x86-64_ops_sse.c',
                'codegen/codegen_backend_x86-64_uops.c',
            ]
        elif arch == 'aarch64':
            out += [
                'codegen/codegen_backend_arm64.c',
                'codegen/codegen_backend_arm64_ops.c',
                'codegen/codegen_backend_arm64_uops.c',
                'codegen/codegen_backend_arm64_imm.c',
            ]

    if vulkan:
        out.append('video/nv/nv_gpu_vk.c')

    missing = [p for p in out if not os.path.exists(os.path.join(src, p))]
    if missing:
        sys.exit('not in the upstream tree: ' + ' '.join(missing))
    seen = set()
    for p in out:
        if p not in seen:
            seen.add(p)
            print(p)


if __name__ == '__main__':
    main()
