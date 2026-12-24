/* chimera.h - what the core's own files share: the platform layer
 * (chimera-plat.c), the audio mixer (chimera-audio.c) and the guest
 * interface (cinterface.c). */
#ifndef CHIMERA_PCBOX_H
#define CHIMERA_PCBOX_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

/* The machine's folder, and the program's, as PCBox is told them. Neither
 * exists: every path under them is turned into a mounted file's name
 * (chimera_flat_name). */
#define CHIMERA_VM_PATH  "/vm/"
#define CHIMERA_EXE_PATH "/pcbox/"
/* the configuration the core composes from the project's settings */
#define CHIMERA_CFG_NAME "pcbox.cfg"

/* the platform layer */
const char *chimera_flat_name(const char *path, char *out, size_t outsz);
const char *chimera_flat_name_ex(const char *path, char *out, size_t outsz, int *is_rom);
extern char chimera_thread_refused[128];
extern char chimera_first_message[512];

/* ROMs the core carries (waterbox/xtide-bios/embed.py writes the table):
 * a file of PCBox's ROM set, by the name the core gives it, answered from
 * memory. A carried ROM wins over a mounted file of the same name, so what
 * a machine runs on does not depend on what is beside it. */
struct chimera_rom { const char *name; const unsigned char *data; size_t size; const char *sha1; };
extern const struct chimera_rom chimera_builtin_roms[];
const struct chimera_rom *chimera_builtin_rom(const char *name);

/* writable disks over read-only files (chimera-overlay.c) */
FILE *chimera_overlay_open(const char *name);
int chimera_overlay_count(void);
const char *chimera_overlay_name(int i);
int64_t chimera_overlay_size(int i);
int64_t chimera_overlay_blocks(int i);
int64_t chimera_overlay_read(int i, int64_t offset, uint8_t *out, int64_t len);

/* the guest interface */
extern uint64_t chimera_ms;           /* milliseconds of machine time run */
extern int chimera_powered_off;
FILE *chimera_cfg_open(void);
void chimera_file_opened(const char *name, int rom, int found);
void chimera_file_asked(const char *name, int rom, int found);
void chimera_drive_activity(int tag, int active);

/* the controller (chimera-input.c); the axes in the declaration's order */
enum { CHIMERA_AXIS_MOUSE_X, CHIMERA_AXIS_MOUSE_Y, CHIMERA_AXIS_MOUSE_POS_X, CHIMERA_AXIS_MOUSE_POS_Y,
       CHIMERA_AXIS_JOY1_X, CHIMERA_AXIS_JOY1_Y, CHIMERA_AXIS_JOY2_X, CHIMERA_AXIS_JOY2_Y, CHIMERA_AXES };
void chimera_set_button(int index, int state);
void chimera_set_packed(uint64_t packed);
void chimera_set_axis(int index, int value);
void chimera_apply_input(int screenW, int screenH);
void chimera_joystick_process(uint8_t gameport);
void chimera_port_read(uint16_t port);
const char *chimera_button_name(int index);
int chimera_button_count(void);
extern int chimera_input_read;
/* the CD Swap button's press (cinterface.c): the next of the project's CDs */
void chimera_cd_swap(void);

/* the audio mixer (chimera-audio.c) */
void chimera_audio_frame_start(void);
void chimera_audio_advance_ms(uint64_t target_ms);
int16_t *chimera_audio_buffer(void);
int chimera_audio_pairs(void);

/* The C library's random numbers, as PCBox asks for them (rand and srand
 * are renamed to these in every C file of upstream's the core compiles): one
 * generator for both builds, whose state is machine memory. */
int chimera_rand(void);
void chimera_srand(unsigned seed);

/* Vulkan compute bridge shim (waterbox/vk-shim.c) and NV4 frame-end sync */
void chimera_vk_bridge_install(uint64_t addr);
int chimera_vk_bridge_present(void);
void *chimera_vk_bridge_get_gipa(void);
uint64_t chimera_vk_bridge_context_id(void);
void chimera_vk_bridge_describe(char *out, uint32_t size);
void chimera_vk_bridge_note_state_loaded(void);
int chimera_vk_bridge_take_state_loaded(void);
void chimera_vk_bridge_quiet(void);
void chimera_vk_bridge_old_device_gone(void);
void chimera_vk_set_test_break_sync(int mask);
int chimera_vk_test_break_sync(void);
void chimera_nv4_frame_end(void);
int chimera_nv4_gpu_active(void);

#endif
