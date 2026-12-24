#!/usr/bin/env python3
"""Checks that waterbox/waterbox.config narrows settings to each machine's
compatible hardware and labels every machine with its socket name.

Usage:
  check-machine-options.py <list-machines> <waterbox.config> [<libchimera.so>]

Verifies against PCBox's own tables (list-machines) that:
- machineSetting and machines are declared, one entry per offered machine;
- every machine's label includes its socket / CPU class name (for example
  '8088', '80286', 'Socket 3', 'Socket 7', 'Slot 1', 'Socket 423',
  'Socket 478');
- each machine's settingOverrides narrow cpu, bios (when the board has
  selectable BIOS choices), fpu (when the board has more than one FPU
  option), video, sound, mouse, and hardDiskController strictly to devices
  compatible with that board, with defaults drawn from those options;
- boards with a single fixed BIOS omit the bios setting via 'when';
- when libchimera.so is provided, Chimera's own ce_package_settings_shown
  and ce_package_settings agree on which settings appear and what defaults
  each board receives.
"""
import ctypes
import json
import os
import re
import subprocess
import sys

BIOS_LEFT_OUT = {'ibm5160_1501512_6359116'}


def socket_name(machine_type):
    s = re.sub(r'^\[\d{4}\]\s*', '', machine_type or '')
    s = re.sub(r'\s*\([^)]*\)\s*$', '', s)
    return s.strip()


def id_of(val):
    return val.split(' - ', 1)[0]


def check_engine(lib_path, cfg_text, cfg, errors):
    lib = ctypes.CDLL(lib_path)
    lib.ce_package_settings_shown.argtypes = [
        ctypes.c_char_p, ctypes.c_uint64,
        ctypes.c_char_p, ctypes.c_uint64,
        ctypes.c_char_p, ctypes.c_uint64,
        ctypes.POINTER(ctypes.c_uint64),
    ]
    lib.ce_package_settings_shown.restype = ctypes.c_char_p
    lib.ce_package_settings.argtypes = [
        ctypes.c_char_p, ctypes.c_uint64,
        ctypes.c_char_p, ctypes.c_uint64,
        ctypes.POINTER(ctypes.c_uint64),
    ]
    lib.ce_package_settings.restype = ctypes.c_char_p

    cfg_b = cfg_text.encode('utf-8')
    slots_b = b'{}'
    video_opts = next(s['options'] for s in cfg['settings'] if s['name'] == 'video')
    gf256 = next(v for v in video_opts if id_of(v) == 'nv10_geforce256_agp')
    ega = next(v for v in video_opts if id_of(v) == 'ega')

    def shown(settings_dict):
        s_b = json.dumps(settings_dict).encode('utf-8')
        n = ctypes.c_uint64(0)
        ptr = lib.ce_package_settings_shown(cfg_b, len(cfg_b), slots_b, len(slots_b), s_b, len(s_b), ctypes.byref(n))
        if not ptr:
            return []
        return [e['name'] for e in json.loads(ptr[:n.value].decode('utf-8'))]

    def effective(settings_dict):
        s_b = json.dumps(settings_dict).encode('utf-8')
        n = ctypes.c_uint64(0)
        ptr = lib.ce_package_settings(cfg_b, len(cfg_b), s_b, len(s_b), ctypes.byref(n))
        if not ptr:
            return {}
        return json.loads(ptr[:n.value].decode('utf-8'))

    # Slot 1 board (686bx): offers bios and recompiler, omits cassetteBasic and fpu;
    # videoMemoryMB only appears when an NVIDIA card is chosen (never for CGA or EGA).
    m_686 = '686bx - [i440BX] Gigabyte GA-686BX'
    s_686 = set(shown({'machine': m_686}))
    if 'bios' not in s_686:
        errors.append('engine: 686bx did not expose bios')
    if 'cassetteBasic' in s_686:
        errors.append('engine: 686bx exposed cassetteBasic')
    if 'fpu' in s_686:
        errors.append('engine: 686bx exposed fpu even though all its CPUs have internal FPU only')
    if 'recompiler' not in s_686:
        errors.append('engine: 686bx did not expose recompiler')
    if 'videoMemoryMB' in s_686:
        errors.append('engine: 686bx exposed videoMemoryMB with default non-NVIDIA video card')
    if 'videoMemoryMB' in set(shown({'machine': m_686, 'video': ega})):
        errors.append('engine: 686bx exposed videoMemoryMB for EGA (KB card, not MB)')
    s_686_nv = set(shown({'machine': m_686, 'video': gf256}))
    if 'videoMemoryMB' not in s_686_nv:
        errors.append('engine: 686bx did not expose videoMemoryMB for GeForce 256')

    # Socket 423 board (ms6529): fixed BIOS (omits bios), non-ISA (default video must not be CGA).
    m_6529 = 'ms6529 - [Intel i845] MSI MS-6529'
    s_6529 = set(shown({'machine': m_6529}))
    e_6529 = effective({'machine': m_6529})
    if 'bios' in s_6529:
        errors.append('engine: ms6529 exposed bios even though it has a single fixed BIOS')
    if id_of(e_6529.get('video', '')) == 'cga':
        errors.append('engine: ms6529 defaulted video to incompatible ISA card cga')
    if 'videoMemoryMB' not in s_6529:
        errors.append('engine: ms6529 did not expose videoMemoryMB with its default NVIDIA card')

    # Xi 8088: fixed BIOS (omits bios), offers fpu, omits recompiler, cassetteBasic and videoMemoryMB.
    m_xi = 'xi8088 - [8088] Xi8088'
    s_xi = set(shown({'machine': m_xi}))
    if 'bios' in s_xi or 'recompiler' in s_xi or 'cassetteBasic' in s_xi or 'videoMemoryMB' in s_xi or 'fpu' not in s_xi:
        errors.append('engine: xi8088 shown settings unexpected: %s' % sorted(s_xi))

    # IBM PC (1981): offers bios, cassetteBasic, fpu; omits recompiler and videoMemoryMB.
    m_pc = 'ibmpc - [8088] IBM PC (1981)'
    s_pc = set(shown({'machine': m_pc}))
    if 'bios' not in s_pc or 'cassetteBasic' not in s_pc or 'fpu' not in s_pc or 'recompiler' in s_pc or 'videoMemoryMB' in s_pc:
        errors.append('engine: ibmpc shown settings unexpected: %s' % sorted(s_pc))


def main():
    if len(sys.argv) < 3 or len(sys.argv) > 4:
        sys.exit(__doc__)
    list_bin, cfg_path = sys.argv[1], sys.argv[2]
    lib_path = sys.argv[3] if len(sys.argv) == 4 and os.path.exists(sys.argv[3]) else None

    cfg_text = open(cfg_path, encoding='utf-8').read()
    cfg = json.loads(cfg_text)
    settings_by_name = {s['name']: s for s in cfg.get('settings', [])}

    errors = []
    if cfg.get('machineSetting') != 'machine':
        errors.append('machineSetting is %r, expected "machine"' % (cfg.get('machineSetting'),))

    machines_decl = cfg.get('machines')
    if not isinstance(machines_decl, list) or not machines_decl:
        errors.append('machines array is missing or empty')
        print('\n'.join(errors), file=sys.stderr)
        return 1

    machine_opts = settings_by_name.get('machine', {}).get('options', [])
    machine_ids = [id_of(v) for v in machine_opts]
    out = subprocess.run([list_bin] + machine_ids, capture_output=True, text=True, check=True).stdout
    tables = json.loads(out)['machines']
    by_id = {m['id']: m for m in tables}

    if len(machines_decl) != len(tables):
        errors.append('machines has %d entries, expected %d' % (len(machines_decl), len(tables)))

    decl_by_val = {}
    for entry in machines_decl:
        if entry.get('id') != 'PC':
            errors.append('machine entry %r has id %r, expected "PC"' % (entry.get('label'), entry.get('id')))
        when = entry.get('when', [])
        if len(when) != 1 or when[0] not in machine_opts:
            errors.append('machine entry %r has invalid when=%r' % (entry.get('label'), when))
            continue
        decl_by_val[when[0]] = entry

    bios_when = set(settings_by_name.get('bios', {}).get('when', []))
    fpu_when = set(settings_by_name.get('fpu', {}).get('when', []))
    basic_when = set(settings_by_name.get('cassetteBasic', {}).get('when', []))
    rec_when = set(settings_by_name.get('recompiler', {}).get('when', []))
    vmem_decl = settings_by_name.get('videoMemoryMB', {})

    for mv in machine_opts:
        mid = id_of(mv)
        m = by_id[mid]
        entry = decl_by_val.get(mv)
        if not entry:
            errors.append('no machines[] entry for %s' % mv)
            continue

        sock = socket_name(m.get('machineType', ''))
        label = entry.get('label', '')
        if sock and sock not in label:
            errors.append('%s: label %r does not include socket name %r' % (mid, label, sock))

        overrides = entry.get('settingOverrides', {})

        # CPU compatibility
        expected_cpus = {'auto'} | {'%s/%d' % (c['family'], c['rspeed']) for c in m['cpus']}
        cpu_over = overrides.get('cpu', {})
        cpu_opts = cpu_over.get('options')
        if not cpu_opts:
            errors.append('%s: missing cpu settingOverrides.options' % mid)
        else:
            got_cpus = {id_of(v) for v in cpu_opts}
            if got_cpus != expected_cpus:
                extra = sorted(got_cpus - expected_cpus)[:5]
                missing = sorted(expected_cpus - got_cpus)[:5]
                errors.append('%s: cpu options mismatch (extra=%s missing=%s)' % (mid, extra, missing))
            if cpu_over.get('default') not in cpu_opts:
                errors.append('%s: cpu default %r not in options' % (mid, cpu_over.get('default')))

        # BIOS compatibility
        valid_bios = {b['id'] for b in m['bios']
                      if not b['id'].startswith('diag_') and b['id'] not in BIOS_LEFT_OUT}
        if valid_bios:
            if mv not in bios_when:
                errors.append('%s: has %d selectable BIOSes but is missing from bios.when' % (mid, len(valid_bios)))
            bios_over = overrides.get('bios', {})
            bios_opts = bios_over.get('options')
            if not bios_opts:
                errors.append('%s: missing bios settingOverrides.options' % mid)
            else:
                got_bios = {id_of(v) for v in bios_opts}
                if got_bios != ({'auto'} | valid_bios):
                    errors.append('%s: bios options %s != expected %s' % (mid, sorted(got_bios), sorted({'auto'} | valid_bios)))
                if bios_over.get('default') not in bios_opts:
                    errors.append('%s: bios default %r not in options' % (mid, bios_over.get('default')))
        else:
            if mv in bios_when:
                errors.append('%s: has a single fixed BIOS but is still in bios.when' % mid)

        # FPU compatibility
        valid_fpus = {f['id'] for c in m['cpus'] for f in c['fpus']}
        if len(valid_fpus) > 1:
            if mv not in fpu_when:
                errors.append('%s: has multiple FPUs (%s) but is missing from fpu.when' % (mid, sorted(valid_fpus)))
            fpu_over = overrides.get('fpu', {})
            fpu_opts = fpu_over.get('options', [])
            if {id_of(v) for v in fpu_opts} != valid_fpus:
                errors.append('%s: fpu options mismatch' % mid)
            if fpu_over.get('default') not in fpu_opts:
                errors.append('%s: fpu default not in options' % mid)
        else:
            if mv in fpu_when:
                errors.append('%s: has only one FPU (%s) but is in fpu.when' % (mid, sorted(valid_fpus)))

        # Video, sound, mouse, HDC compatibility
        for setting_name, key in (('video', 'video'), ('sound', 'sound'), ('mouse', 'mouse'), ('hardDiskController', 'hdc')):
            valid_ids = {d['id'] for d in m[key]}
            over = overrides.get(setting_name, {})
            opts = over.get('options')
            if not opts:
                errors.append('%s: missing %s settingOverrides.options' % (mid, setting_name))
                continue
            got_ids = {id_of(v) for v in opts}
            bad = sorted(got_ids - valid_ids)
            if bad:
                errors.append('%s: %s offers incompatible device(s): %s' % (mid, setting_name, bad))
            if over.get('default') not in opts:
                errors.append('%s: %s default %r not in options' % (mid, setting_name, over.get('default')))

        # cassetteBasic and recompiler gating
        if m['hasBasic'] != (mv in basic_when):
            errors.append('%s: cassetteBasic.when mismatch (hasBasic=%s)' % (mid, m['hasBasic']))
        if m['is386Plus'] != (mv in rec_when):
            errors.append('%s: recompiler.when mismatch (is386Plus=%s)' % (mid, m['is386Plus']))

    # Specific check for issue #875's reported reproduction case:
    # 686bx (Slot 1) must not offer pentium4w and must label Slot 1.
    e_686 = decl_by_val.get('686bx - [i440BX] Gigabyte GA-686BX', {})
    if 'Slot 1' not in e_686.get('label', ''):
        errors.append('686bx label missing Slot 1')
    if any(id_of(v).startswith('pentium4') for v in e_686.get('settingOverrides', {}).get('cpu', {}).get('options', [])):
        errors.append('686bx still offers Pentium 4 CPU')

    if 'exposedWhen' not in vmem_decl:
        errors.append('videoMemoryMB is missing exposedWhen')

    if lib_path and not errors:
        check_engine(lib_path, cfg_text, cfg, errors)

    if errors:
        for e in errors:
            print('FAIL:', e, file=sys.stderr)
        return 1
    print('ok: %d machines checked (labels, CPU, BIOS, FPU, video, sound, mouse, HDC%s)' % (
        len(tables), ', engine live check' if lib_path else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
