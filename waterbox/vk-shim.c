/* vk-shim.c - guest end of Chimera's Vulkan bridge for PCBox's NV4/NV10
 * Vulkan compute rasterizer.
 *
 * In the sandbox (CHIMERA_GUEST), Chimera hands the core one callback through
 * SetVulkanBridge(). miniBox's guest half (vk-guest.c + generated
 * vk-bridge-guest.c) translates every Vulkan command into a call across that
 * callback. After a savestate load (StateLoaded()), the old host Vulkan device
 * is already destroyed, so a quiet switch drops any leftover destroy commands
 * until the old guest shadow mappings are released and a fresh Vulkan device
 * is opened on the new context.
 *
 * In the native reference build (no CHIMERA_GUEST), PCBox opens the host's
 * Vulkan loader directly via dlopen(), so these helpers are no-ops.
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

#include "chimera.h"

static int s_break_sync;

void chimera_vk_set_test_break_sync(int mask) { s_break_sync = mask; }
int chimera_vk_test_break_sync(void) { return s_break_sync; }

#ifdef CHIMERA_GUEST

typedef uint64_t (*chimera_vk_bridge_fn)(uint64_t op, uint64_t a, uint64_t b,
                                         uint64_t c, uint64_t d, uint64_t e);

extern bool     chimera_vk_install(chimera_vk_bridge_fn fn);
extern void    *chimera_vk_lookup(const char *name);
extern uint64_t chimera_vk_context_id(void);
extern void     chimera_vk_description(char *out, uint32_t size);
extern void     chimera_vk_forget_mappings(void);

static chimera_vk_bridge_fn s_host;
static int s_installed;
static int s_quiet;
static int s_state_loaded;

/* Opcodes below 100 are bridge metadata questions (list length, context id,
 * device description) and always cross even while quiet is active. */
static uint64_t bridge_wrap(uint64_t op, uint64_t a, uint64_t b,
                            uint64_t c, uint64_t d, uint64_t e)
{
	if (s_quiet && op >= 100)
		return 0;
	return s_host(op, a, b, c, d, e);
}

void chimera_vk_bridge_install(uint64_t addr)
{
	s_host = (chimera_vk_bridge_fn)(uintptr_t)addr;
	s_installed = (s_host != NULL) && chimera_vk_install(bridge_wrap);
	if (!s_installed && s_host)
		fprintf(stderr, "chimera: the Vulkan bridge was offered and refused\n");
}

int chimera_vk_bridge_present(void) { return s_installed; }

void *chimera_vk_bridge_get_gipa(void)
{
	return s_installed ? chimera_vk_lookup("vkGetInstanceProcAddr") : NULL;
}

uint64_t chimera_vk_bridge_context_id(void)
{
	return s_installed ? chimera_vk_context_id() : 0;
}

void chimera_vk_bridge_describe(char *out, uint32_t size)
{
	if (size)
		out[0] = 0;
	if (s_installed)
		chimera_vk_description(out, size);
}

void chimera_vk_bridge_note_state_loaded(void)
{
	s_state_loaded = 1;
	if (s_installed)
		s_quiet = 1;
}

int chimera_vk_bridge_take_state_loaded(void)
{
	const int was = s_state_loaded;
	s_state_loaded = 0;
	return was;
}

void chimera_vk_bridge_quiet(void) { s_quiet = 1; }

void chimera_vk_bridge_old_device_gone(void)
{
	if (!s_quiet)
		return;
	chimera_vk_forget_mappings();
	s_quiet = 0;
}

#else

void chimera_vk_bridge_install(uint64_t addr) { (void)addr; }
int chimera_vk_bridge_present(void) { return 0; }
void *chimera_vk_bridge_get_gipa(void) { return NULL; }
uint64_t chimera_vk_bridge_context_id(void) { return 0; }
void chimera_vk_bridge_describe(char *out, uint32_t size) { if (size) out[0] = 0; }
void chimera_vk_bridge_note_state_loaded(void) {}
int chimera_vk_bridge_take_state_loaded(void) { return 0; }
void chimera_vk_bridge_quiet(void) {}
void chimera_vk_bridge_old_device_gone(void) {}

#endif
