# chimera-core-pcbox: PCBox, the PC emulator, in miniBox's sandbox, as a
# Chimera core.
#
# Native reference build (run-native, run-wbx, list-machines):
#     meson setup build/meson-native -Dminibox_dir=<miniBox> -Dxub_src=<xub> && ninja -C build/meson-native
# Guest (core.wbx) build, through the cross file waterbox/setup-guest.sh writes:
#     XUB_SRC=<xub> sh waterbox/setup-guest.sh -m <miniBox> && ninja -C build/meson-guest core.wbx
project('chimera-core-pcbox', 'c', 'cpp',
  default_options: ['c_std=gnu11', 'cpp_std=gnu++20', 'optimization=3', 'debug=false',
                    'warning_level=0', 'b_ndebug=true'])

up = 'extern/pcbox/src'
py = find_program('python3')

# the submodule is upstream as it is; the patches are laid over it
run_command(files('waterbox/apply-patches.sh'), check: true)

mb = get_option('minibox_dir')
if mb == ''
  error('pass -Dminibox_dir=<miniBox checkout>')
endif

arch = host_machine.cpu_family()
dynarec = get_option('dynarec') and (arch == 'x86_64' or arch == 'aarch64')

src_args = [up, '--arch', arch]
if dynarec
  src_args += '--dynarec'
endif
upstream_sources = []
foreach s : run_command(py, files('waterbox/sources.py'), src_args, check: true).stdout().strip().split('\n')
  upstream_sources += up / s
endforeach

# Generate siddefs-fp.h from upstream's template for vendored resid-fp
resid_conf = configuration_data()
resid_conf.set('PACKAGE_VERSION', '1.3.1-spicelite')
resid_conf.set('RESIDFP_INLINING', '1')
resid_conf.set('RESIDFP_INLINE', 'inline')
resid_conf.set('RESIDFP_BRANCH_HINTS', '1')
resid_conf.set('HAVE_BUILTIN_EXPECT', '1')
configure_file(
  input: up / 'sound/resid-fp/siddefs-fp.h.in',
  output: 'siddefs-fp.h',
  configuration: resid_conf)

common = [
  '-D_FILE_OFFSET_BITS=64', '-D_LARGEFILE_SOURCE=1', '-D_LARGEFILE64_SOURCE=1',
  '-DRELEASE_BUILD', '-DCHIMERA_CORE',
  # the ESFM synthesizer's C rather than its inline assembly, whose
  # addressing the guest's large code model cannot take: one program in
  # both builds
  '-D_ESFMU_DISABLE_ASM_OPTIMIZATIONS',
  # one thread: PCBox's C thread-local variables become plain variables
  '-fno-strict-aliasing',
  # one answer from a floating-point expression on every machine
  '-ffp-contract=off',
]
if arch == 'x86_64'
  common += ['-msse2', '-mfpmath=sse']
endif
if dynarec
  common += '-DUSE_DYNAREC'
endif
add_project_arguments(common, language: ['c', 'cpp'])
# PCBox's C files take their random numbers from the core's generator
# (cinterface.c): one sequence in both builds, kept in machine memory;
# and C thread-locals (__thread and C11 _Thread_local) become plain variables
# (kept intact in C++ so libstdc++'s std::call_once TLS declarations match).
add_project_arguments(['-D__thread=', '-D_Thread_local=', '-Drand=chimera_rand', '-Dsrand=chimera_srand'], language: 'c')

inc = [
  include_directories('waterbox/compat', up / 'include', up / 'cpu', up / 'cpu/xtce',
                      up / 'sound/resid-fp', up / 'sound/saasound', up / 'cpu/softfloat3e'),
]
if dynarec
  inc += include_directories(up / 'codegen')
endif

# position-independent for the native executable; on x86_64 the guest cross
# file passes -fPIE -mcmodel=small (linking -static -no-pie at 0x36f00000000
# with zero relocations, avoiding -mcmodel=large's 64-bit indirect calls).
emu = static_library('emupcbox', upstream_sources, include_directories: inc,
  pic: not meson.is_cross_build())

saasound_sources = [
  up / 'sound/saasound/SAAAmp.cpp',
  up / 'sound/saasound/SAADevice.cpp',
  up / 'sound/saasound/SAAEnv.cpp',
  up / 'sound/saasound/SAAFreq.cpp',
  up / 'sound/saasound/SAAImpl.cpp',
  up / 'sound/saasound/SAANoise.cpp',
  up / 'sound/saasound/SAASndC.cpp',
]
saasound = static_library('saasound', saasound_sources, include_directories: inc,
  cpp_args: ['-DHAVE_CONFIG_H=1'],
  pic: not meson.is_cross_build())

# NV4/NV10 Vulkan compute rasterizer (RIVA TNT / TNT2 / GeForce 256 / GeForce2):
# compiled with miniBox's vendored Vulkan headers and -DNV4_GPU_HAVE_VULKAN.
vk_headers_inc = mb / 'extern/vulkan-headers/include'
vk_bridge_dir = mb / 'source/vk'
vk_bridge_gen = custom_target('vk-bridge',
  input: [
    vk_bridge_dir / 'gen-vk-bridge.py',
    mb / 'extern/vulkan-headers/registry/vk.xml',
    vk_bridge_dir / 'vk-entry-points.txt',
  ],
  output: ['vk-bridge-ops.h', 'vk-bridge-guest.c', 'vk-bridge-host.inc'],
  command: [py, '@INPUT0@', '@INPUT1@', '@INPUT2@', '@OUTDIR@'])

nv4vk = static_library('nv4vk',
  [up / 'video/nv/nv_gpu_vk.c', up / 'video/nv/nv4/subsystems/nv4_pgraph_3d_gpu.c'],
  include_directories: inc,
  c_args: ['-DNV4_GPU_HAVE_VULKAN', '-I' + vk_headers_inc],
  pic: not meson.is_cross_build())

# The XTIDE Universal BIOS (GPL), the ROM of PCBox's XT-IDE cards, which
# the core carries: built from the source revision waterbox/xtide-bios/xub.ref
# pins and written as C arrays, the image's SHA-1 checked (embed.py).
xub = get_option('xub_src')
if xub == ''
  error('pass -Dxub_src=<XTIDE Universal BIOS revision 638> (waterbox/xtide-bios/xub.ref says how to fetch it)')
endif
xtide_roms = custom_target('xtide-roms',
  output: 'chimera-xtide-roms.c',
  input: files('waterbox/xtide-bios/embed.py', 'waterbox/xtide-bios/build.sh', 'waterbox/xtide-bios/xub.ref'),
  command: [py, '@INPUT0@', '@INPUT1@', xub, '@OUTPUT@'])

plat_sources = [xtide_roms] + files(
  'waterbox/chimera-plat.c', 'waterbox/cinterface.c', 'waterbox/chimera-input.c',
  'waterbox/chimera-audio.c', 'waterbox/chimera-overlay.c', 'waterbox/vk-shim.c',
  'waterbox/nv4-vk-selftest.c',
  up / 'plat/cdrom_ioctl_dummy.c', up / 'plat/floppy_ioctl_dummy.c')

if meson.is_cross_build()
  # ---- the guest: core.wbx --------------------------------------------------
  mbdir = meson.get_external_property('minibox_dir')
  mbuild = meson.get_external_property('minibox_build')
  sr = meson.get_external_property('guest_sysroot')
  executable('core',
    plat_sources + [vk_bridge_gen[0], vk_bridge_gen[1], vk_bridge_dir / 'vk-guest.c'],
    name_suffix: 'wbx',
    include_directories: inc + [include_directories('waterbox', up / 'video/nv/nv4/subsystems')],
    c_args: ['-I' + vk_headers_inc, '-I' + vk_bridge_dir],
    link_whole: [emu, saasound, nv4vk],
    link_args: [
      '-static', '-no-pie',
      '-Wl,--eh-frame-hdr', '-Wl,-O2', '-Wl,--no-relax',
      '-T', mbdir / 'source/guest/linkscript.T',
      '-Wl,-u,pthread_once', '-Wl,-u,pthread_cond_wait',
      '-Wl,-u,pthread_cond_broadcast', '-Wl,-u,pthread_key_create',
      mbuild / 'source/guest/cxxglue.c.o', mbuild / 'source/guest/emulibc.c.o',
      '-L' + sr / 'lib', '-lstdc++', '-lgcc', '-lgcc_eh', '-lc'])
else
  # ---- the native reference -------------------------------------------------
  m = meson.get_compiler('c').find_library('m', required: false)
  dl = meson.get_compiler('c').find_library('dl', required: false)
  executable('run-native', plat_sources + files('waterbox/run-native.c'),
    include_directories: [include_directories('waterbox/native-shim', 'waterbox', up / 'video/nv/nv4/subsystems')] + inc,
    c_args: ['-I' + mb / 'source/guest/include', '-I' + mb / 'extern/jsmn'],
    link_whole: [emu, saasound, nv4vk],
    dependencies: [m, dl])

  # PCBox's own tables, for the declaration (tools/gen-config.py)
  executable('list-machines', plat_sources + files('waterbox/list-machines.c'),
    include_directories: [include_directories('waterbox/native-shim', 'waterbox', up / 'video/nv/nv4/subsystems')] + inc,
    c_args: ['-I' + mb / 'source/guest/include', '-I' + mb / 'extern/jsmn'],
    link_whole: [emu, saasound, nv4vk],
    dependencies: [m, dl])

  mbhost = mb / 'build/meson-linux/source/host'
  executable('run-wbx',
    [files('waterbox/run-wbx.c'), vk_bridge_gen[0], vk_bridge_gen[2], vk_bridge_dir / 'vk-host.c'],
    c_args: ['-I' + mb / 'source/host', '-I' + vk_bridge_dir, '-I' + vk_headers_inc],
    link_args: [mbhost / 'libminiboxhost.so'],
    dependencies: [dl],
    build_rpath: mbhost)
endif
