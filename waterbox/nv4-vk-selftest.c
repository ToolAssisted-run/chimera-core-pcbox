/* nv4-vk-selftest.c - synthetic NV4 (RIVA TNT) and NV10 (GeForce 256 Celsius)
 * 3D test exercising PCBox's real Vulkan compute rasterizer through miniBox's
 * Vulkan bridge, pixel-compared against PCBox's CPU rasterizer, including
 * same-process and cross-process savestate reload.
 *
 * Called only by the test runners (run-wbx --vk-selftest / run-native); normal
 * emulation never calls these exports.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

#include <86box/86box.h>
#include <86box/device.h>
#include <86box/dma.h>
#include <86box/mem.h>
#include <86box/pci.h>
#include <86box/rom.h>
#include <86box/timer.h>
#include <86box/thread.h>
#include <86box/video.h>
#include <86box/vid_svga.h>
#include <86box/nv/vid_nv4.h>
#include "nv4_pgraph_3d.h"

#include "emulibc.h"
#include "chimera.h"

#define TEST_VRAM_SIZE (4u << 20)
#define TEST_COL_BASE  0x010000u
#define TEST_Z_BASE    0x040000u
#define TEST_TEX_BASE  0x100000u
#define TEST_W         64
#define TEST_H         64
#define TEST_PITCH     (TEST_W * 4u)
#define TEST_DMA_INST  1u /* PRAMIN offset 0x10 */

static nv4_t    *g_nv4;
static monitor_t g_mon;
static int       g_celsius;

static uint64_t fnv64(const uint8_t *p, size_t n)
{
	uint64_t h = 14695981039346656037ULL;
	for (size_t i = 0; i < n; i++) {
		h ^= p[i];
		h *= 1099511628211ULL;
	}
	return h;
}

static void write_texture(uint8_t *vram, uint32_t seed)
{
	/* 8x8 A8R8G8B8 linear/swizzled-friendly texture pattern at TEST_TEX_BASE */
	uint32_t *tex = (uint32_t *)(vram + TEST_TEX_BASE);
	for (uint32_t i = 0; i < 64; i++) {
		uint32_t x = i & 7u, y = (i >> 3) & 7u;
		uint32_t r = ((x * 31u + seed * 37u) & 0xffu);
		uint32_t g = ((y * 29u + seed * 53u) & 0xffu);
		uint32_t b = (((x ^ y) * 35u + 90u + seed * 19u) & 0xffu);
		tex[i] = 0xff000000u | (r << 16) | (g << 8) | b;
	}
}

static void write_dma_obj(nv4_t *nv4)
{
	/* Linear read/write VRAM DMA object at instance TEST_DMA_INST:
	 * word 0: class 0x3d | page table present (bit 12) | linear (bit 13), target=0 (VRAM), adjust=0
	 * word 1: limit = vram_mask
	 * word 2: frame 0 | writable | present */
	const uint32_t off = TEST_DMA_INST << 4;
	nv4_ramin_write32(nv4, off + 0, 0x3du | (1u << 12) | (1u << 13));
	nv4_ramin_write32(nv4, off + 4, nv4->vram_mask);
	nv4_ramin_write32(nv4, off + 8, 0x00000003u);
}

static void submit_tri(nv4_t *nv4, nv4_3d_state_t *s, const float xy[3][2],
                       float z0, float z1, float z2, uint32_t c0, uint32_t c1, uint32_t c2)
{
	float a[3][AT_COUNT];
	float ax[3][AX_COUNT];
	uint32_t cols[3] = { c0, c1, c2 };
	float zs[3] = { z0, z1, z2 };
	int si = nv4_3d_place(nv4, s);
	if (si < 0)
		return;
	memset(a, 0, sizeof a);
	memset(ax, 0, sizeof ax);
	for (int i = 0; i < 3; i++) {
		a[i][AT_Q] = 1.0f;
		a[i][AT_Z] = zs[i];
		a[i][AT_R] = (float)((cols[i] >> 16) & 0xffu);
		a[i][AT_G] = (float)((cols[i] >> 8) & 0xffu);
		a[i][AT_B] = (float)(cols[i] & 0xffu);
		a[i][AT_A] = (float)((cols[i] >> 24) & 0xffu);
		a[i][AT_U0] = xy[i][0] / 8.0f;
		a[i][AT_V0] = xy[i][1] / 8.0f;
		ax[i][AX_Q0] = 1.0f;
		ax[i][AX_SA] = 255.0f;
	}
	nv4_3d_raster(nv4, si, xy, a, ax);
}

static void fill_state_base(nv4_3d_state_t *s, int celsius)
{
	memset(s, 0, sizeof *s);
	s->celsius   = celsius;
	s->col_base  = TEST_COL_BASE;
	s->z_base    = TEST_Z_BASE;
	s->col_pitch = TEST_PITCH;
	s->z_pitch   = TEST_PITCH;
	s->col_lim   = TEST_COL_BASE + TEST_PITCH * TEST_H - 1u;
	s->z_lim     = TEST_Z_BASE + TEST_PITCH * TEST_H - 1u;
	s->col_fmt   = 12; /* A8R8G8B8 */
	s->bpp       = 4;
	s->z_bpp     = 4;
	s->z_on      = 1;
	s->cx0       = 0;
	s->cy0       = 0;
	s->cx1       = TEST_W;
	s->cy1       = TEST_H;
	s->zen       = 1;
	s->zfunc     = 2; /* LESS */
	s->zwrite    = 1;
	s->zclip0    = 0.0f;
	s->zclip1    = 65535.0f;
	s->wr_a      = 1;
	s->wr_r      = 1;
	s->wr_g      = 1;
	s->wr_b      = 1;
	if (celsius) {
		s->rc_n  = 1;
		s->rc_f0 = 4;      /* primary color RGB */
		s->rc_f1 = 0x1400; /* primary alpha */
	} else {
		s->texblend = 2; /* MODULATE */
	}
}

ECL_EXPORT void DebugVkBreakSync(int mask)
{
	chimera_vk_set_test_break_sync(mask);
}

ECL_EXPORT int DebugNv4VkBegin(int celsius, int use_gpu)
{
	if (g_nv4) {
		nv4_3d_close(g_nv4);
		free(g_nv4->svga.vram);
		free(g_nv4->svga.changedvram);
		free(g_nv4);
		g_nv4 = NULL;
	}
	g_nv4 = calloc(1, sizeof(nv4_t));
	if (!g_nv4)
		return 0;
	g_celsius = celsius ? 1 : 0;
	g_nv4->chip = g_celsius ? NV4_CHIP_NV10 : NV4_CHIP_TNT;
	g_nv4->vram_size = TEST_VRAM_SIZE;
	g_nv4->vram_mask = TEST_VRAM_SIZE - 1u;
	g_nv4->ramin_flip = TEST_VRAM_SIZE - 0x100000u; /* top 1 MiB of VRAM */
	g_nv4->svga.vram = calloc(1, TEST_VRAM_SIZE + 4096u);
	g_nv4->svga.changedvram = calloc(1, TEST_VRAM_SIZE >> 12);
	if (!g_nv4->svga.vram || !g_nv4->svga.changedvram)
		return 0;
	memset(&g_mon, 0, sizeof g_mon);
	g_mon.mon_changeframecount = 2;
	g_nv4->svga.monitor = &g_mon;
	g_nv4->render_threads = 1;
	g_nv4->gpu_raster = use_gpu ? 1 : 0;
	write_dma_obj(g_nv4);
	write_texture(g_nv4->svga.vram, 1u);
	nv4_3d_init(g_nv4);
	if (!g_nv4->batch3d)
		return 0;
	if (use_gpu && !g_nv4->batch3d->gpu)
		return 0;
	return 1;
}

ECL_EXPORT int DebugNv4VkStep(int step, uint64_t *out_color_hash, uint64_t *out_depth_hash,
                              uint32_t *out_lit, uint64_t *out_gpu_batches, uint64_t *out_gpu_fallbacks)
{
	if (!g_nv4 || !g_nv4->batch3d)
		return 0;
	nv4_3d_state_t s;
	if (step == 0) {
		/* Clear color buffer to dark blue and depth buffer to max Z */
		uint32_t *col = (uint32_t *)(g_nv4->svga.vram + TEST_COL_BASE);
		uint32_t *zbuf = (uint32_t *)(g_nv4->svga.vram + TEST_Z_BASE);
		for (int i = 0; i < TEST_W * TEST_H; i++) {
			col[i] = 0xff101820u;
			zbuf[i] = 0xffffff00u;
		}
		/* Triangle 1: far textured triangle */
		fill_state_base(&s, g_celsius);
		s.tex[0].on = 1;
		s.tex[0].dma = TEST_DMA_INST;
		s.tex[0].offset = TEST_TEX_BASE;
		s.tex[0].wlog = 3;
		s.tex[0].hlog = 3;
		s.tex[0].levels = 1;
		s.tex[0].size = 8 * 8 * 4;
		s.tex[0].bpp = 4;
		s.tex[0].wrap_u = 1;
		s.tex[0].wrap_v = 1;
		s.tex[0].min = 1;
		s.tex[0].mag = 1;
		if (g_celsius) {
			s.tex[0].cfmt = 0x12; /* IMAGE A8R8G8B8 linear */
			s.tex[0].linear = 1;
			s.tex[0].w = 8;
			s.tex[0].h = 8;
			s.tex[0].pitch = 32;
			s.rc_f0 = 8; /* texture 0 RGB */
			s.rc_f1 = 0x1800;
		} else {
			s.tex[0].fmt = 5; /* A8R8G8B8 */
		}
		const float zfar  = g_celsius ? 20000.0f : 0.60f;
		const float znear = g_celsius ? 12000.0f : 0.30f;
		const float zback = g_celsius ? 26000.0f : 0.80f;
		const float zmid  = g_celsius ? 15000.0f : 0.45f;
		const float t1[3][2] = { { 4, 4 }, { 58, 8 }, { 10, 58 } };
		submit_tri(g_nv4, &s, t1, zfar, zfar, zfar,
		           0xffffffffu, 0xffd0e0ffu, 0xffffe0d0u);

		/* Triangle 2: intersecting Gouraud triangle (nearer on left, farther on right) */
		fill_state_base(&s, g_celsius);
		const float t2[3][2] = { { 12, 54 }, { 56, 52 }, { 34, 6 } };
		submit_tri(g_nv4, &s, t2, znear, zback, zmid,
		           0xffe84030u, 0xff30e850u, 0xff4070f0u);
		nv4_3d_flush(g_nv4);
	} else if (step == 1) {
		/* Step 1 (after a savestate save/load!): alpha-blended triangle over
		 * existing VRAM pixels, proving VRAM survived the load and uploaded cleanly. */
		fill_state_base(&s, g_celsius);
		s.ablend = 1;
		s.sblend = 5; /* SRC_ALPHA */
		s.dblend = 6; /* INV_SRC_ALPHA */
		s.zen = 0;
		s.zwrite = 0;
		const float t3[3][2] = { { 18, 18 }, { 60, 24 }, { 24, 60 } };
		submit_tri(g_nv4, &s, t3, 5000.0f, 5000.0f, 5000.0f,
		           0x80f0c020u, 0x8020c0f0u, 0x80e040c0u);
		nv4_3d_flush(g_nv4);
	} else if (step == 2) {
		/* Step 2: mutate the texture in VRAM and render again, proving the
		 * texture cache detects modified bytes (and was cleared on load). */
		write_texture(g_nv4->svga.vram, 7u);
		fill_state_base(&s, g_celsius);
		s.zen = 0;
		s.zwrite = 0;
		s.tex[0].on = 1;
		s.tex[0].dma = TEST_DMA_INST;
		s.tex[0].offset = TEST_TEX_BASE;
		s.tex[0].wlog = 3;
		s.tex[0].hlog = 3;
		s.tex[0].levels = 1;
		s.tex[0].size = 8 * 8 * 4;
		s.tex[0].bpp = 4;
		s.tex[0].wrap_u = 1;
		s.tex[0].wrap_v = 1;
		s.tex[0].min = 1;
		s.tex[0].mag = 1;
		if (g_celsius) {
			s.tex[0].cfmt = 0x12;
			s.tex[0].linear = 1;
			s.tex[0].w = 8;
			s.tex[0].h = 8;
			s.tex[0].pitch = 32;
			s.rc_f0 = 8;
			s.rc_f1 = 0x1800;
		} else {
			s.tex[0].fmt = 5;
		}
		const float t4[3][2] = { { 2, 32 }, { 32, 2 }, { 40, 40 } };
		submit_tri(g_nv4, &s, t4, 4000.0f, 4000.0f, 4000.0f,
		           0xffffffffu, 0xffffffffu, 0xffffffffu);
		nv4_3d_flush(g_nv4);
	}
	if (g_nv4->batch3d->gpu)
		nv4_gpu_wait(g_nv4->batch3d->gpu, g_nv4);

	const uint8_t *colp = g_nv4->svga.vram + TEST_COL_BASE;
	const uint8_t *zp   = g_nv4->svga.vram + TEST_Z_BASE;
	const uint32_t *col32 = (const uint32_t *)colp;
	uint32_t lit = 0;
	for (int i = 0; i < TEST_W * TEST_H; i++)
		if (col32[i] != 0xff101820u)
			lit++;
	if (out_color_hash)
		*out_color_hash = fnv64(colp, TEST_PITCH * TEST_H);
	if (out_depth_hash)
		*out_depth_hash = fnv64(zp, TEST_PITCH * TEST_H);
	if (out_lit)
		*out_lit = lit;
	if (out_gpu_batches || out_gpu_fallbacks) {
		uint64_t nb = 0, nf = 0;
		if (g_nv4->batch3d->gpu)
			nv4_gpu_counts(g_nv4->batch3d->gpu, &nb, &nf);
		if (out_gpu_batches)
			*out_gpu_batches = nb;
		if (out_gpu_fallbacks)
			*out_gpu_fallbacks = nf;
	}
	return 1;
}

ECL_EXPORT void DebugNv4VkEnd(void)
{
	if (!g_nv4)
		return;
	nv4_3d_close(g_nv4);
	free(g_nv4->svga.vram);
	free(g_nv4->svga.changedvram);
	free(g_nv4);
	g_nv4 = NULL;
}
