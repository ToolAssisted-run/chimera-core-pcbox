#!/usr/bin/env python3
"""gen-config.py <list-machines> <chimera-input.c> <out waterbox.config>

Writes the package's declaration from 86Box's own tables, as the pinned
86Box reports them (waterbox/list-machines.c), for the machines this core
offers (MACHINES below). What a person reads in it is keys of the
package's language tables (tools/texts.py); the values of a choice are
"id - Name", the id being 86Box's internal name, which the core takes
(cinterface.c strips what follows " - ").
"""
import json
import re
import subprocess
import sys

# One character a button writes into a movie, and the axes: the PCem core's,
# so that a PC movie's columns mean the same in both cores.
MNEMONICS = {
    "Escape": "E",
    "1": "1",
    "2": "2",
    "3": "3",
    "4": "4",
    "5": "5",
    "6": "6",
    "7": "7",
    "8": "8",
    "9": "9",
    "0": "0",
    "Minus": "M",
    "Equals": "E",
    "Backspace": "B",
    "Tab": "T",
    "Q": "Q",
    "W": "W",
    "E": "E",
    "R": "r",
    "T": "T",
    "Y": "Y",
    "U": "U",
    "I": "I",
    "O": "O",
    "P": "P",
    "Left Bracket": "B",
    "Right Bracket": "B",
    "Enter": "E",
    "Left Ctrl": "C",
    "A": "A",
    "S": "S",
    "D": "D",
    "F": "F",
    "G": "G",
    "H": "H",
    "J": "J",
    "K": "K",
    "L": "l",
    "Semicolon": "S",
    "Apostrophe": "A",
    "Backquote": "B",
    "Left Shift": "S",
    "Backslash": "B",
    "Z": "Z",
    "X": "X",
    "C": "C",
    "V": "V",
    "B": "B",
    "N": "N",
    "M": "M",
    "Comma": "C",
    "Period": "P",
    "Slash": "S",
    "Right Shift": "S",
    "Keypad Multiply": "M",
    "Left Alt": "A",
    "Space": "S",
    "Caps Lock": "L",
    "F1": "1",
    "F2": "2",
    "F3": "3",
    "F4": "4",
    "F5": "5",
    "F6": "6",
    "F7": "7",
    "F8": "8",
    "F9": "9",
    "F10": "0",
    "Num Lock": "L",
    "Scroll Lock": "L",
    "Keypad 7": "7",
    "Keypad 8": "8",
    "Keypad 9": "9",
    "Keypad Minus": "M",
    "Keypad 4": "4",
    "Keypad 5": "5",
    "Keypad 6": "6",
    "Keypad Plus": "P",
    "Keypad 1": "1",
    "Keypad 2": "2",
    "Keypad 3": "3",
    "Keypad 0": "0",
    "Keypad Period": "P",
    "F11": "F",
    "F12": "F",
    "Keypad Enter": "E",
    "Right Ctrl": "C",
    "Keypad Divide": "D",
    "Print Screen": "S",
    "Right Alt": "A",
    "Home": "H",
    "Up": "U",
    "Page Up": "U",
    "Left": "L",
    "Right": "R",
    "End": "E",
    "Down": "D",
    "Page Down": "D",
    "Insert": "I",
    "Delete": "D",
    "Left Windows": "W",
    "Right Windows": "W",
    "Menu": "M",
    "Mouse Left": "l",
    "Mouse Right": "r",
    "Mouse Middle": "M",
    "Joystick 1 Button 1": "1",
    "Joystick 1 Button 2": "2",
    "Joystick 2 Button 1": "1",
    "Joystick 2 Button 2": "2",
    "CD Swap": "C"
}
AXES = [
    {
        "name": "Mouse X",
        "min": -128,
        "max": 127,
        "neutral": 0,
        "header": "mX"
    },
    {
        "name": "Mouse Y",
        "min": -128,
        "max": 127,
        "neutral": 0,
        "header": "mY"
    },
    {
        "name": "Mouse Position X",
        "min": 0,
        "max": 65535,
        "neutral": 32768,
        "header": "MPX"
    },
    {
        "name": "Mouse Position Y",
        "min": 0,
        "max": 65535,
        "neutral": 32768,
        "header": "MPY"
    },
    {
        "name": "Joystick 1 X",
        "min": 0,
        "max": 65535,
        "neutral": 32767,
        "header": "J1X"
    },
    {
        "name": "Joystick 1 Y",
        "min": 0,
        "max": 65535,
        "neutral": 32767,
        "header": "J1Y"
    },
    {
        "name": "Joystick 2 X",
        "min": 0,
        "max": 65535,
        "neutral": 32767,
        "header": "J2X"
    },
    {
        "name": "Joystick 2 Y",
        "min": 0,
        "max": 65535,
        "neutral": 32767,
        "header": "J2Y"
    }
]

# The machines offered: Xi 8088 (free BIOS for tests), classic IBM PC/XT/AT,
# 486 and Pentium boards, plus Slot 1 440BX (Gigabyte GA-686BX for Celeron /
# Pentium II / Pentium III + AGP) and Intel i845 Socket 423 / Socket 478 boards
# for Pentium 4 Willamette up to 2 GHz + AGP.
MACHINES = ['xi8088', 'ibmpc', 'ibmpc82', 'ibmxt', 'ibmat',
            '486sp3', 'p55t2p4', '686bx', 'ms6529', 'platinix2']

# BIOS choices upstream offers that the core does not: the IBM XT's "(Alt)"
# BIOS reads a second chip's file (BIOS_5160_08NOV82_U19_6359116.BIN) that
# the ROM set does not hold. waterbox/cinterface.c refuses the same ids.
BIOS_LEFT_OUT = {'ibm5160_1501512_6359116'}

# Choices the core offers out of what PCBox lets each machine have.
VIDEO = [
    'cga', 'mda', 'hercules', 'ega', 'vga',
    'nv4_tnt_pci', 'nv4_tnt_agp',
    'nv5_tnt2_pci', 'nv5_tnt2_agp', 'nv5_tnt2_ultra_agp',
    'nv10_geforce256_agp', 'nv10_geforce256_ddr_agp',
    'nv11_geforce2_mx_agp',
    'nv15_geforce2_gts_agp', 'nv15_geforce2_pro_agp',
]
SOUND = [
    'none', 'adlib', 'cms', 'tndy', 'ssi2001',
    'sb', 'sb2.0', 'sbprov1', 'sbprov2', 'sb16',
    'es1371', 'ct5880',
]
MICE = ['none', 'msserial', 'mssystems', 'logibus', 'msbus', 'ps2']
JOYSTICKS = ['none', '2axis_2button', '2axis_4button', '4axis_4button', '2button_gamepad', '4button_gamepad',
             'ch_flightstick_pro', 'thrustmaster_fcs', 'sidewinder_pad']
# Hard disk controllers: the XTIDE Universal BIOS cards, which take any
# geometry and need no machine BIOS support (an XT has none), for an 8-bit
# and a 16-bit machine. (86Box's tables of controllers are not exported by
# list-machines; the names are src/disk/hdc_xtide.c's.)
HDC = [('none', 'None'), ('xtide', 'PC/XT XTIDE'), ('xtide_at_1ch', 'PC/AT XTIDE (Primary Only)'),
       ('internal', 'Internal')]
# Hard disk speed presets from PCBox's src/disk/hdd_table.c. 'ramdisk' skips
# seek and rotation delays (matching standalone PCBox's default); dated RPM
# presets emulate period mechanical timing.
HDD_SPEEDS = [
    ('ramdisk', 'RAM Disk (max. speed)'),
    ('1989_3500rpm', '1989 (3500 RPM)'),
    ('1992_3600rpm', '1992 (3600 RPM)'),
    ('1993_4000rpm', '1993 (4000 RPM)'),
    ('1994_4500rpm', '1994 (4500 RPM)'),
    ('1995_5200rpm', '1995 (5200 RPM)'),
    ('1996_5400rpm', '1996 (5400 RPM)'),
    ('1997_5400rpm', '1997 (5400 RPM)'),
    ('1998_5400rpm', '1998 (5400 RPM)'),
    ('2000_7200rpm', '2000 (7200 RPM)'),
    ('2004_10000rpm', '2004 (10000 RPM)'),
]
CDROM_SPEEDS = [
    ('1', '1x'),
    ('2', '2x'),
    ('4', '4x'),
    ('8', '8x'),
    ('12', '12x'),
    ('16', '16x'),
    ('24', '24x'),
    ('32', '32x'),
    ('48', '48x'),
    ('52', '52x'),
    ('72', '72x'),
    ('turbo', 'Turbo (max. speed)'),
]
# The XT-IDE cards' ROMs, the XTIDE Universal BIOS, are carried by the core
# (waterbox/xtide-bios): they are not firmware the user brings.
HDC_FILES = {}
FLOPPY_DRIVES = ['none', '525_1dd', '525_2dd', '525_2qd', '525_2hd', '35_1dd', '35_2dd', '35_2hd', '35_2ed']

# The files a video card reads, by 86Box's paths (src/video): the character
# shapes of the IBM cards, the EGA's and VGA's BIOS.
VIDEO_FILES = {
    'cga': ['roms/video/mda/mda.rom'],
    'mda': ['roms/video/mda/mda.rom'],
    'hercules': ['roms/video/mda/mda.rom'],
    'ega': ['roms/video/ega/ibm_6277356_ega_card_u44_27128.bin'],
    'vga': ['roms/video/vga/ibm_vga.bin'],
    'nv4_tnt_pci': ['roms/video/nvidia/nv4/elsa_erazor_ii_pci_2.03.01.rom'],
    'nv4_tnt_agp': ['roms/video/nvidia/nv4/elsa_erazor_ii_agp_2.05.00.rom'],
    'nv5_tnt2_pci': ['roms/video/nvidia/nv4/elsa_erazor_iii_3.05.00.rom'],
    'nv5_tnt2_agp': ['roms/video/nvidia/nv4/elsa_erazor_iii_3.05.00.rom'],
    'nv5_tnt2_ultra_agp': ['roms/video/nvidia/nv4/elsa_erazor_iii_ultra_3.05.00.rom'],
    'nv10_geforce256_agp': ['roms/video/nvidia/nv10/elsa-68c076dff1361896972312.rom'],
    'nv10_geforce256_ddr_agp': ['roms/video/nvidia/nv10/creative.rom'],
    'nv11_geforce2_mx_agp': ['roms/video/nvidia/nv11/gf2mx.rom'],
    'nv15_geforce2_gts_agp': ['roms/video/nvidia/nv15/gf2gtsinno3d.BIN'],
    'nv15_geforce2_pro_agp': ['roms/video/nvidia/nv15/BIOS.BIN'],
}
# Machines without a BIOS choice: the file their default configuration
# reads. (PCBox's "is this machine there" asks for either of the Xi 8088's
# two files, and the machine then reads the 128 KB one: see PLAN.md.)
MACHINE_FILES = {
    'xi8088': ['roms/machines/xi8088/bios-xi8088-128k.bin'],
    '486sp3': ['roms/machines/486sp3/awsi2737.bin'],
    'p55t2p4': ['roms/machines/p55t2p4/0207_j2.bin'],
    'ms6529': ['roms/machines/ms6529/ms6529_ivens_oem.BIN'],
    'platinix2': ['roms/machines/platinix2/P2_V23.BIN'],
}

# IBM's cassette BASIC for the IBM PC: one 32 KB file (86Box also takes the
# four 8 KB chips' files, and reads them only when this one is missing)
BASIC_FILES = {
    'ibmpc': 'roms/machines/ibmpc/ibm-basic-1.00.rom',
    'ibmpc82': 'roms/machines/ibmpc82/ibm-basic-1.10.rom',
}

# Each declared file's SHA-1 in the ROM set of 86Box, tag v6.0
# (tools/pin-roms.py writes the table). A file the set does not hold is
# declared by name only.
PINS = json.load(open(__file__.rsplit('/', 1)[0] + '/rom-sha1.json'))['sha1'] \
    if __import__('os').path.exists(__file__.rsplit('/', 1)[0] + '/rom-sha1.json') else {}

TEXT_ARG = '\x1f'


def flat(path):
    """the firmware's id: the path in 86Box's ROM set, '/' as '_'
    (chimera-plat.c, chimera_flat_name)"""
    return path[len('roms/'):].replace('/', '_')


def labelled(item):
    return '%s - %s' % (item['id'], item['name'])


def socket_name(machine_type):
    """Strip the leading '[YYYY] ' year and trailing '(...)' qualifier from
    PCBox's machine_types[] name, leaving the socket / CPU class name
    ('8088', '80286', 'Socket 3', 'Socket 7', 'Slot 1', 'Socket 423',
    'Socket 478')."""
    s = re.sub(r'^\[\d{4}\]\s*', '', machine_type or '')
    s = re.sub(r'\s*\([^)]*\)\s*$', '', s)
    return s.strip()


def machine_label(m):
    """Human-readable machine label shown in Chimera's Machine picker,
    always including the socket / CPU class name."""
    sock = socket_name(m.get('machineType', ''))
    name = m['name']
    if not sock:
        return name
    match = re.match(r'^\[([^\]]+)\]\s*(.*)$', name)
    if match:
        bracket, rest = match.group(1), match.group(2)
        if sock.lower() in bracket.lower():
            return name
        return '[%s / %s] %s' % (sock, bracket, rest)
    return '[%s] %s' % (sock, name)


def main():
    out = subprocess.run([sys.argv[1]] + MACHINES, capture_output=True, text=True, check=True).stdout
    tables = json.loads(out)['machines']
    by_id = {m['id']: m for m in tables}

    machine_values = [labelled(m) for m in tables]
    settings = []

    def setting(name, display, typ, default, **extra):
        s = {'name': name, 'display': 'setting.%s' % display, 'type': typ, 'default': default}
        s.update(extra)
        s['description'] = extra.pop('description', 'setting.%s.about' % display)
        settings.append(s)

    setting('machine', 'machine', 'enum', labelled(by_id['xi8088']), options=machine_values)

    # BIOS choices, across the machines; 'auto' is each machine's own default.
    # Only machines with more than one selectable BIOS expose this setting;
    # each board's settingOverrides narrows it to that board's own BIOSes.
    bios_auto = 'auto - the machine\'s default BIOS'
    bios_values = [bios_auto]
    bios_by_machine = {}
    seen = set()
    for m in tables:
        mv = labelled(m)
        m_bios = []
        for b in m['bios']:
            if b['id'].startswith('diag_') or b['id'] in BIOS_LEFT_OUT:
                continue  # diagnostic ROMs: not a BIOS a program runs on
            v = '%s - %s' % (b['id'], b['name'])
            if v not in m_bios:
                m_bios.append(v)
            if v not in seen:
                seen.add(v)
                bios_values.append(v)
        if m_bios:
            bios_by_machine[mv] = [bios_auto] + m_bios
    setting('bios', 'bios', 'enum', bios_values[0], options=bios_values,
            when=[mv for mv in machine_values if mv in bios_by_machine])

    # CPUs, across the machines; 'auto' is the machine's first. Each board's
    # settingOverrides narrows this list to the processors that board takes.
    cpu_auto = 'auto - the machine\'s first processor'
    cpu_values = [cpu_auto]
    cpu_by_machine = {}
    seen = set()
    for m in tables:
        mv = labelled(m)
        m_cpus = []
        for c in m['cpus']:
            v = '%s/%d - %s %s MHz' % (c['family'], c['rspeed'], c['familyName'], c['name'])
            if v not in m_cpus:
                m_cpus.append(v)
            if v not in seen:
                seen.add(v)
                cpu_values.append(v)
        cpu_by_machine[mv] = [cpu_auto] + m_cpus
    setting('cpu', 'cpu', 'enum', cpu_values[0], options=cpu_values)

    # FPUs: put 'none - None' first so it is the clear default on boards where
    # a coprocessor is optional. Boards whose CPUs all have a built-in FPU
    # (Pentium / Slot 1 / Socket 423 / Socket 478) omit this setting.
    fpu_values = []
    fpu_by_machine = {}
    seen = set()
    for m in tables:
        mv = labelled(m)
        m_fpus = []
        for c in m['cpus']:
            for f in c['fpus']:
                v = labelled(f)
                if v not in m_fpus:
                    m_fpus.append(v)
                if v not in seen:
                    seen.add(v)
                    fpu_values.append(v)
        m_fpus.sort(key=lambda v: (0 if v.startswith('none ') else 1))
        if len(m_fpus) > 1:
            fpu_by_machine[mv] = m_fpus
    fpu_values.sort(key=lambda v: (0 if v.startswith('none ') else 1))
    setting('fpu', 'fpu', 'enum', fpu_values[0], options=fpu_values,
            when=[mv for mv in machine_values if mv in fpu_by_machine])

    setting('memoryKB', 'memorykb', 'int', 0, min=0, max=min(1048576, max(m['ram']['max'] for m in tables)))

    def choices(key, wanted):
        vals = []
        for want in wanted:
            for m in tables:
                hit = next((d for d in m[key] if d['id'] == want), None)
                if hit:
                    vals.append(labelled(hit))
                    break
        return vals

    def machine_choices(m, key, wanted):
        by_dev = {d['id']: d for d in m[key]}
        return [labelled(by_dev[want]) for want in wanted if want in by_dev]

    video_values = choices('video', VIDEO)
    setting('video', 'video', 'enum', video_values[0], options=video_values)
    vmem_cards = []
    for want in VIDEO:
        for m in tables:
            hit = next((d for d in m['video'] if d['id'] == want), None)
            if hit:
                if hit.get('hasMemory'):
                    vmem_cards.append(labelled(hit))
                break
    vmem_machines = [
        labelled(m) for m in tables
        if any(d['id'] in VIDEO and d.get('hasMemory') for d in m['video'])
    ]
    vmem_values = ['auto - card default', '16 - 16 MB', '32 - 32 MB', '64 - 64 MB']
    setting('videoMemoryMB', 'videomemorymb', 'enum', vmem_values[0], options=vmem_values,
            when=vmem_machines, exposedWhen={'setting': 'video', 'in': vmem_cards})
    setting('renderer', 'renderer', 'enum', 'software', options=['software', 'vulkan-hw'])
    sound_values = choices('sound', SOUND)
    setting('sound', 'sound', 'enum', sound_values[0], options=sound_values)
    drives = {d['id']: d for d in tables[0]['floppyDrives']}
    drive_values = [labelled(drives[d]) for d in FLOPPY_DRIVES]
    setting('floppyA', 'floppya', 'enum', labelled(drives['525_2dd']), options=drive_values)
    setting('floppyB', 'floppyb', 'enum', labelled(drives['none']), options=drive_values)
    mouse_values = choices('mouse', MICE)
    setting('mouse', 'mouse', 'enum', mouse_values[0], options=mouse_values)
    sticks = {j['id']: j for j in tables[0]['joystick']}
    stick_values = [labelled(sticks[j]) for j in JOYSTICKS]
    setting('joystick', 'joystick', 'enum', stick_values[0], options=stick_values)
    hdc_values = ['%s - %s' % h for h in HDC]
    setting('hardDiskController', 'harddiskcontroller', 'enum', hdc_values[0], options=hdc_values)
    active_hdcs = [v for v in hdc_values if not v.startswith('none ')]
    hdd_speed_values = ['%s - %s' % s for s in HDD_SPEEDS]
    setting('hardDiskSpeed', 'harddiskspeed', 'enum', hdd_speed_values[0], options=hdd_speed_values,
            exposedWhen={'setting': 'hardDiskController', 'in': active_hdcs})
    cdrom_speed_values = ['%s - %s' % s for s in CDROM_SPEEDS]
    setting('cdromSpeed', 'cdromspeed', 'enum', '8 - 8x', options=cdrom_speed_values,
            exposedWhen={'setting': 'hardDiskController', 'in': active_hdcs})
    # IBM's cassette BASIC, in ROM on the IBM PC and XT: the PC reads it from
    # files of its own when it is on (86Box's enable_basic)
    setting('cassetteBasic', 'cassettebasic', 'bool', True,
            when=[labelled(m) for m in tables if m.get('hasBasic')])
    # the recompiler, for a 386-class processor and up
    setting('recompiler', 'recompiler', 'bool', False,
            when=[labelled(m) for m in tables if m.get('is386Plus')])
    setting('clockStart', 'clockstart', 'datetime', 946684800, min=0, max=7258118400)
    setting('framesPerSecond', 'framespersecond', 'int', 100, min=1, max=1000)

    # Per-machine declarations: Chimera shows each board's socket-annotated
    # label on Step 1 of New Project and applies its settingOverrides so only
    # hardware compatible with that board is offered.
    hdc_label_by_id = dict(HDC)
    machines_decl = []
    for m in tables:
        mv = labelled(m)
        overrides = {
            'cpu': {'options': cpu_by_machine[mv], 'default': cpu_auto},
        }
        if mv in bios_by_machine:
            overrides['bios'] = {'options': bios_by_machine[mv], 'default': bios_auto}
        if mv in fpu_by_machine:
            overrides['fpu'] = {'options': fpu_by_machine[mv], 'default': fpu_by_machine[mv][0]}
        m_video = machine_choices(m, 'video', VIDEO)
        overrides['video'] = {'options': m_video, 'default': m_video[0]}
        m_sound = machine_choices(m, 'sound', SOUND)
        overrides['sound'] = {'options': m_sound, 'default': m_sound[0]}
        m_mouse = machine_choices(m, 'mouse', MICE)
        overrides['mouse'] = {'options': m_mouse, 'default': m_mouse[0]}
        m_hdc_ids = {d['id'] for d in m['hdc']}
        m_hdc = ['%s - %s' % (hid, hdc_label_by_id[hid]) for hid, _ in HDC if hid in m_hdc_ids]
        overrides['hardDiskController'] = {'options': m_hdc, 'default': m_hdc[0]}
        machines_decl.append({
            'id': 'PC',
            'label': machine_label(m),
            'when': [mv],
            'settingOverrides': overrides,
        })

    # The firmware: each file a machine's BIOS choice or a video card reads.
    # One entry per file; its condition is every choice that reads it.
    needs = {}   # file -> list of conditions

    def need(path, cond):
        needs.setdefault(path, []).append(cond)

    names = {}
    for m in tables:
        mv = labelled(m)
        names_m = m['name']
        if m['bios']:
            for b in m['bios']:
                if b['id'].startswith('diag_') or b['id'] in BIOS_LEFT_OUT:
                    continue
                bv = '%s - %s' % (b['id'], b['name'])
                choice = [bv] + ([bios_values[0]] if b['id'] == m['biosDefault'] else [])
                for f in b['files']:
                    need(f, {'all': [{'setting': 'machine', 'is': mv}, {'setting': 'bios', 'in': choice}]})
                    names[f] = ('machine', names_m)
        for f in MACHINE_FILES.get(m['id'], []):
            need(f, {'setting': 'machine', 'is': mv})
            names[f] = ('machine', names_m)
    for mid, path in BASIC_FILES.items():
        if mid not in by_id:
            continue
        need(path, {'all': [{'setting': 'machine', 'is': labelled(by_id[mid])}, {'setting': 'cassetteBasic', 'is': True}]})
        names[path] = ('machine', by_id[mid]['name'])
    for v in video_values:
        vid = v.split(' - ')[0]
        for f in VIDEO_FILES.get(vid, []):
            need(f, {'setting': 'video', 'is': v})
            names.setdefault(f, ('video', v.split(' - ', 1)[1]))

    for v in hdc_values:
        for f in HDC_FILES.get(v.split(' - ')[0], []):
            need(f, {'setting': 'hardDiskController', 'is': v})
            names.setdefault(f, ('hdc', v.split(' - ', 1)[1]))

    firmware = []
    for path in sorted(needs):
        conds = needs[path]
        kind, owner = names[path]
        base = path.rsplit('/', 1)[1]
        entry = {
            'id': flat(path),
            'display': 'firmware.%s_rom%s%s%s%s' % (kind, TEXT_ARG, owner, TEXT_ARG, base),
            'description': 'firmware.%s_rom.about%s%s%s%s' % (kind, TEXT_ARG, owner, TEXT_ARG, path),
            'name': base,
            'label': 'firmware.file%s%s' % (TEXT_ARG, path),
            'requiredWhen': conds[0] if len(conds) == 1 else {'any': conds},
        }
        if path in PINS:
            entry['sha1'] = PINS[path]
        if path.endswith('mda.rom'):
            entry['display'] = 'firmware.font_rom' + TEXT_ARG + base
            entry['description'] = 'firmware.font_rom.about' + TEXT_ARG + path
        firmware.append(entry)

    # the buttons, in the order the core's input table has them
    src = open(sys.argv[2]).read()
    table = src[src.index('buttons[] = {'):src.index('};', src.index('buttons[] = {'))]
    buttons = re.findall(r'\{ "([^"]+)", (?:0x[0-9A-Fa-f]+|0) \}', table)
    missing = [b for b in buttons if b not in MNEMONICS]
    if missing:
        sys.exit('no mnemonic for: ' + ', '.join(missing))

    cfg = {
        'coreName': 'PCBox',
        'systemId': 'PC',
        'systemNames': {'PC': 'IBM PC compatible'},
        'machineSetting': 'machine',
        'machines': machines_decl,
        'author': 'the PCBox and 86Box developers (after PCem by Sarah Walker); chimera port',
        'url': 'https://github.com/ToolAssisted-run/chimera-core-pcbox',
        'runsOn': ['windows-x86_64', 'linux-x86_64', 'macos-x86_64',
                   'windows-aarch64', 'linux-aarch64', 'macos-aarch64'],
        'romFile': 'rom',
        'deterministic': True,
        'memoryLayoutMiB': [64, 4, 16, 64, 8192],
        '_memoryLayoutMiB_note': 'sbrk, sealed, invisible, plain, mmap. PCBox allocates the machine\'s RAM '
                                 '(up to 1 GB), its recompiler code pool (262 MB), video memory (up to 64 MB), '
                                 'lookup tables, the 2048x2048 screen bitmap, the 16 MB frame buffer, and the '
                                 'writable disk overlay (waterbox/chimera-overlay.c, 4 KiB blocks carved from '
                                 '1 MiB slabs; a Windows XP install writes over 1 GiB of blocks) from the mmap '
                                 'arena. 8192 MiB comfortably covers a 4+ GB hard disk install alongside 1 GB '
                                 'guest RAM. The arena is virtual address space committed only as pages are '
                                 'touched, so smaller setups cost only what they actually write.',
        'video': {
            '_comment': 'The capacity: PCBox draws into a 2048x2048 bitmap. The live size comes from '
                        'GetVideoWidth/Height every frame: 640x200 for CGA text, 720x350 for MDA, 640x480 for VGA.',
            'width': 2048, 'height': 2048, 'virtualWidth': 640, 'virtualHeight': 480,
            'vsyncNumerator': 100, 'vsyncDenominator': 1,
            '_vsync_note': 'A frame is a slice of machine time, not a scanout: 10 ms at 100 frames a second, '
                           'the PCem core\'s cadence. The framesPerSecond setting changes it.',
            'getBgra': 'GetVideoBgra',
            'gpuStatesSurviveTheContext': True,
            'greenzoneSurvivesReload': True,
        },
        'audio': {
            '_comment': 'The cards\' sound at 48000 Hz, with FM, wavetable and CD audio converted to it '
                        '(waterbox/chimera-audio.c). 86Box hands it over in 20 ms blocks, so a 10 ms frame has '
                        'a block or none.',
            'samplesPerFrame': 48000, 'channels': 2, 'rate': 48000, 'get': 'GetAudio',
        },
        'lag': {'inputWasRead': 'InputWasRead'},
        'extensions': {e: 'PC' for e in ['.img', '.ima', '.dsk', '.vfd', '.fdi', '.86f', '.td0', '.imd', '.mfm']},
        'input': {
            'name': 'PC Keyboard, Mouse and Joysticks',
            '_comment': 'The PCem core\'s controller, name for name and in the same order: a 101/102-key '
                        'keyboard, three mouse buttons and two gameport sticks of two buttons; then CD Swap, '
                        'which puts the next of the project\'s CDs in the drive. Past 64 buttons, '
                        'so every button rides SetButton. The order is waterbox/chimera-input.c\'s.',
            'buttons': buttons,
            'mnemonics': {b: MNEMONICS[b] for b in buttons},
            'axes': AXES,
        },
        'settings': settings,
        'firmware': firmware,
    }
    with open(sys.argv[3], 'w') as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
        f.write('\n')


if __name__ == '__main__':
    main()
