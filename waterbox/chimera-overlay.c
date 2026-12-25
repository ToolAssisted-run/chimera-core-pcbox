/* chimera-overlay.c - writable disks over read-only files.
 *
 * The frontend mounts every file of a project read-only, and the native
 * reference must behave as the sandbox does. A disk image 86Box opens for
 * writing (a floppy, a hard disk) is therefore given a stream over the
 * mounted file in which the bytes written are kept in the machine's own
 * memory, 4 KiB at a time, and read back from there; everything not written
 * is read from the file. So the user's file is never changed, a state
 * carries exactly what was written (the blocks are ordinary memory), and an
 * image of gigabytes costs nothing until the machine writes to it.
 *
 * An overlay belongs to the file's name for the whole session: 86Box closes
 * and reopens its images (a hard reset, a disk swapped back in), and what the
 * machine wrote is still there when it does. (After the PCem core's
 * pcem-hdd.c, there written against PCem's hard disk code; here a stdio
 * stream, which both C libraries make with fopencookie.)
 */
#define _GNU_SOURCE
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>

#include "chimera.h"
#include "emulibc.h"

#define BLOCK 4096
#define SLAB_BLOCKS 256       /* 1 MiB slabs: bypass musl's small-heap bins and exponential expand_heap */
#define MAX_OVERLAYS 16

typedef struct {
	char name[256];
	FILE *base;           /* the mounted file, read-only */
	int64_t base_size;
	int64_t size;         /* grows when the machine writes past the end */
	uint8_t **blocks;     /* NULL where nothing was written */
	int64_t nblocks;
	int64_t written;      /* blocks held */
	uint8_t *slab;        /* current 1 MiB slab being carved into 4 KiB blocks */
	int slab_used;        /* blocks already carved from current slab (0..SLAB_BLOCKS) */
} overlay_t;

static uint8_t *alloc_block(overlay_t *o)
{
	if (!o->slab || o->slab_used >= SLAB_BLOCKS) {
		uint8_t *s = malloc((size_t)SLAB_BLOCKS * BLOCK);
		if (!s)
			return NULL;
		o->slab = s;
		o->slab_used = 0;
	}
	return o->slab + (size_t)o->slab_used++ * BLOCK;
}

static overlay_t g_overlays[MAX_OVERLAYS];
static int g_count;

typedef struct {
	overlay_t *o;
	int64_t pos;
} stream_t;

static int grow(overlay_t *o, int64_t blocks)
{
	if (blocks <= o->nblocks)
		return 1;
	int64_t n = o->nblocks ? o->nblocks : 64;
	while (n < blocks)
		n *= 2;
	uint8_t **b = realloc(o->blocks, (size_t)n * sizeof *b);
	if (!b)
		return 0;
	memset(b + o->nblocks, 0, (size_t)(n - o->nblocks) * sizeof *b);
	o->blocks = b;
	o->nblocks = n;
	return 1;
}

/* a block's bytes as they stand: written ones from memory, the rest from
 * the file (zeros past its end) */
static void read_block(overlay_t *o, int64_t i, uint8_t *out)
{
	if (i < o->nblocks && o->blocks[i]) {
		memcpy(out, o->blocks[i], BLOCK);
		return;
	}
	memset(out, 0, BLOCK);
	int64_t off = i * BLOCK;
	if (off < o->base_size && o->base) {
		int64_t n = o->base_size - off < BLOCK ? o->base_size - off : BLOCK;
		if (fseeko(o->base, off, SEEK_SET) == 0)
			(void)!fread(out, 1, (size_t)n, o->base);
	}
}

static ssize_t s_read(void *c, char *buf, size_t size)
{
	stream_t *s = c;
	overlay_t *o = s->o;
	size_t done = 0;
	uint8_t blk[BLOCK];
	while (done < size && s->pos < o->size) {
		int64_t i = s->pos / BLOCK, at = s->pos % BLOCK;
		int64_t n = BLOCK - at;
		if ((int64_t)(size - done) < n)
			n = (int64_t)(size - done);
		if (o->size - s->pos < n)
			n = o->size - s->pos;
		read_block(o, i, blk);
		memcpy(buf + done, blk + at, (size_t)n);
		done += (size_t)n;
		s->pos += n;
	}
	return (ssize_t)done;
}

static ssize_t s_write(void *c, const char *buf, size_t size)
{
	stream_t *s = c;
	overlay_t *o = s->o;
	size_t done = 0;
	while (done < size) {
		int64_t i = s->pos / BLOCK, at = s->pos % BLOCK;
		int64_t n = BLOCK - at;
		if ((int64_t)(size - done) < n)
			n = (int64_t)(size - done);
		if (!grow(o, i + 1)) {
			errno = ENOSPC;
			return done ? (ssize_t)done : -1;
		}
		if (!o->blocks[i]) {
			uint8_t *b = alloc_block(o);
			if (!b) {
				errno = ENOSPC;
				return done ? (ssize_t)done : -1;
			}
			read_block(o, i, b);
			o->blocks[i] = b;
			o->written++;
		}
		memcpy(o->blocks[i] + at, buf + done, (size_t)n);
		done += (size_t)n;
		s->pos += n;
		if (s->pos > o->size)
			o->size = s->pos;
	}
	return (ssize_t)done;
}

static int s_seek(void *c, off_t *offset, int whence)
{
	stream_t *s = c;
	int64_t to = whence == SEEK_SET ? *offset : whence == SEEK_CUR ? s->pos + *offset : s->o->size + *offset;
	if (to < 0) {
		errno = EINVAL;
		return -1;
	}
	s->pos = to;
	*offset = to;
	return 0;
}

static int s_close(void *c)
{
	free(c);   /* the overlay stays: it is the disk's, for the session */
	return 0;
}

/* A stream over the mounted file `name` that takes writes, or NULL when
 * there is no such file. */
FILE *chimera_overlay_open(const char *name)
{
	overlay_t *o = NULL;
	for (int i = 0; i < g_count; i++)
		if (!strcmp(g_overlays[i].name, name))
			o = &g_overlays[i];
	if (!o) {
		FILE *base = fopen(name, "rb");
		if (!base || g_count >= MAX_OVERLAYS) {
			if (base)
				fclose(base);
			return NULL;
		}
		o = &g_overlays[g_count++];
		memset(o, 0, sizeof *o);
		snprintf(o->name, sizeof o->name, "%s", name);
		o->base = base;
		fseeko(base, 0, SEEK_END);
		o->base_size = o->size = ftello(base);
	}
	stream_t *s = calloc(1, sizeof *s);
	if (!s)
		return NULL;
	s->o = o;
	cookie_io_functions_t io = { s_read, s_write, s_seek, s_close };
	FILE *f = fopencookie(s, "r+", io);
	if (!f)
		free(s);
	return f;
}

/* what the machine wrote, for the tests and the save data */
int chimera_overlay_count(void) { return g_count; }
const char *chimera_overlay_name(int i) { return i >= 0 && i < g_count ? g_overlays[i].name : NULL; }
int64_t chimera_overlay_size(int i) { return i >= 0 && i < g_count ? g_overlays[i].size : 0; }
int64_t chimera_overlay_blocks(int i) { return i >= 0 && i < g_count ? g_overlays[i].written : 0; }

/* the whole image as it stands, from `offset`, into `out` */
int64_t chimera_overlay_read(int i, int64_t offset, uint8_t *out, int64_t len)
{
	if (i < 0 || i >= g_count || offset < 0 || len <= 0)
		return 0;
	stream_t s = { &g_overlays[i], offset };
	return (int64_t)s_read(&s, (char *)out, (size_t)len);
}

/* Stress test for heavy disk writes + subsequent realloc (Chimera issue #878):
 * writes `mib` MiB of distinct 4 KiB blocks to the mounted file `name`, then
 * grows a heap buffer via realloc (as scsi_cdrom_buf_alloc does) and verifies
 * readback across the written range. Called only by run-wbx --overlay-stress. */
ECL_EXPORT int DebugOverlayStress(uint32_t mib)
{
	FILE *f = chimera_overlay_open("overlay_stress.img");
	if (!f) {
		fprintf(stderr, "overlay-stress: open overlay_stress.img failed\n");
		return 1;
	}
	uint8_t buf[BLOCK];
	const int64_t total_blocks = (int64_t)mib * 256;
	for (int64_t i = 0; i < total_blocks; i++) {
		const uint8_t tag = (uint8_t)((i * 131 + 17) & 0xff);
		buf[0] = tag;
		buf[1] = (uint8_t)(i & 0xff);
		buf[2] = (uint8_t)((i >> 8) & 0xff);
		buf[3] = (uint8_t)((i >> 16) & 0xff);
		buf[BLOCK - 1] = (uint8_t)(tag ^ 0xa5);
		if (fseeko(f, i * BLOCK, SEEK_SET) != 0 || fwrite(buf, 1, BLOCK, f) != BLOCK) {
			fprintf(stderr, "overlay-stress: write failed at block %lld/%lld (%.1f MiB)\n",
			        (long long)i, (long long)total_blocks, (double)i / 256.0);
			fclose(f);
			return 2;
		}
	}
	/* Verify heap realloc still succeeds after heavy disk writes (as scsi_cdrom_buf_alloc does) */
	uint8_t *grow_buf = calloc(1, 2048);
	if (!grow_buf) {
		fprintf(stderr, "overlay-stress: calloc(2048) failed\n");
		fclose(f);
		return 3;
	}
	for (size_t sz = 4096; sz <= 65536; sz *= 2) {
		uint8_t *nb = realloc(grow_buf, sz);
		if (!nb) {
			fprintf(stderr, "overlay-stress: realloc(%zu) failed\n", sz);
			free(grow_buf);
			fclose(f);
			return 4;
		}
		grow_buf = nb;
		grow_buf[sz - 1] = 0x5a;
	}
	free(grow_buf);
	/* Verify readback across start, middle, and end */
	const int64_t step = total_blocks > 64 ? total_blocks / 64 : 1;
	for (int64_t i = 0; i < total_blocks; i += step) {
		const uint8_t tag = (uint8_t)((i * 131 + 17) & 0xff);
		memset(buf, 0, sizeof buf);
		if (fseeko(f, i * BLOCK, SEEK_SET) != 0 || fread(buf, 1, BLOCK, f) != BLOCK) {
			fprintf(stderr, "overlay-stress: read failed at block %lld\n", (long long)i);
			fclose(f);
			return 5;
		}
		if (buf[0] != tag || buf[1] != (uint8_t)(i & 0xff) || buf[2] != (uint8_t)((i >> 8) & 0xff) ||
		    buf[3] != (uint8_t)((i >> 16) & 0xff) || buf[BLOCK - 1] != (uint8_t)(tag ^ 0xa5)) {
			fprintf(stderr, "overlay-stress: mismatch at block %lld\n", (long long)i);
			fclose(f);
			return 6;
		}
	}
	fclose(f);
	printf("overlay-stress: ok (%u MiB, %lld blocks written and verified)\n", mib, (long long)total_blocks);
	return 0;
}
