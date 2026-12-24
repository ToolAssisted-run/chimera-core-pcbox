/* chimera-audio.c - the frame's sound, as PCBox's sound backend.
 *
 * PCBox's sound cards and CD audio open sources through sound_backend_t
 * (sound_backend_openal), each at its own sample rate and block length
 * (48000 Hz 20 ms for PC speaker and Sound Blaster PCM, 49716 Hz ~28 ms for
 * OPL FM, 44100 Hz 100 ms for CD audio, or a dynamic rate for PCI cards such
 * as the CT5880). Chimera takes one stereo stream per frame at 48000 Hz.
 *
 * Every source resamples its arriving 16-bit stereo blocks to 48000 Hz
 * (linear interpolation, in integers) and mixes them into a shared timeline
 * ring a fixed delay (120 ms = 5760 samples) ahead of the output read cursor.
 * Because every block finishes before its samples are read (even a 100 ms CD
 * block arrives with 20 ms to spare), nothing is dropped, all sources stay
 * phase-locked to each other, and every FrameAdvance emits the exact number
 * of 48000 Hz pairs for the emulated milliseconds advanced.
 *
 * All state lives in ordinary static arrays so savestates carry it whole.
 */
#include <stdint.h>
#include <string.h>

#include <86box/86box.h>
#include <86box/sound.h>

#include "chimera.h"

#define OUT_RATE    48000
#define RING        32768            /* power of two (~682 ms at 48 kHz) */
#define RING_MASK   (RING - 1)
#define MIX_DELAY   (OUT_RATE * 120 / 1000) /* 5760 samples (120 ms) */
#define MAX_SOURCES 32
#define AUDIO_CAP   48000

/* the frame's sound, handed to the frontend */
static int16_t g_out[AUDIO_CAP * 2];
static int g_outPairs;

/* shared 48 kHz timeline accumulation ring */
static int32_t g_ring[RING * 2];
static uint64_t g_readPos;   /* 48 kHz sample pairs already emitted */

typedef struct {
	int active;
	int rate;                /* source sample rate in Hz */
	uint64_t in;             /* source input pairs consumed since open */
	uint64_t out;            /* 48 kHz pairs produced since open */
	uint64_t baseOut;        /* timeline 48 kHz index when source opened */
	int16_t prev[2];         /* last input pair of the previous block */
} chimera_audio_src_t;

static chimera_audio_src_t g_sources[MAX_SOURCES];
static int g_backendHandle;

int16_t *chimera_audio_buffer(void) { return g_out; }
int chimera_audio_pairs(void) { return g_outPairs; }
void chimera_audio_frame_start(void) { g_outPairs = 0; }

static int16_t clamp16(int32_t v)
{
	return (int16_t)(v > 32767 ? 32767 : v < -32768 ? -32768 : v);
}

void chimera_audio_advance_ms(uint64_t target_ms)
{
	const uint64_t targetPos = target_ms * (OUT_RATE / 1000);
	while (g_readPos < targetPos) {
		int32_t *r = &g_ring[(g_readPos & RING_MASK) * 2];
		if (g_outPairs < AUDIO_CAP) {
			g_out[g_outPairs * 2]     = clamp16(r[0]);
			g_out[g_outPairs * 2 + 1] = clamp16(r[1]);
			g_outPairs++;
		}
		r[0] = r[1] = 0;
		g_readPos++;
	}
}

static void *chimera_snd_init(void)
{
	return &g_backendHandle;
}

static void chimera_snd_close(void *priv)
{
	(void)priv;
	memset(g_sources, 0, sizeof g_sources);
}

static void *chimera_snd_init_source(void *priv, int sample_rate, int buffer_size)
{
	(void)priv;
	(void)buffer_size;
	if (sample_rate <= 0)
		sample_rate = OUT_RATE;
	for (int i = 0; i < MAX_SOURCES; i++) {
		if (!g_sources[i].active) {
			chimera_audio_src_t *s = &g_sources[i];
			memset(s, 0, sizeof *s);
			s->active = 1;
			s->rate = sample_rate;
			/* Anchor the new source at the current emulated time on the timeline. */
			s->baseOut = chimera_ms * (OUT_RATE / 1000);
			return s;
		}
	}
	return NULL;
}

static void chimera_snd_close_source(void *priv, void *src)
{
	(void)priv;
	if (!src)
		return;
	chimera_audio_src_t *s = (chimera_audio_src_t *)src;
	s->active = 0;
}

static void *chimera_snd_replace_source(void *priv, void *old, int sample_rate, int buffer_size)
{
	uint64_t nextBase = chimera_ms * (OUT_RATE / 1000);
	if (old) {
		chimera_audio_src_t *o = (chimera_audio_src_t *)old;
		nextBase = o->baseOut + o->out;
		o->active = 0;
	}
	chimera_audio_src_t *n = (chimera_audio_src_t *)chimera_snd_init_source(priv, sample_rate, buffer_size);
	if (n)
		n->baseOut = nextBase;
	return n;
}

static void chimera_snd_give_buffer(void *priv, void *src, const void *buf, int size, int gain)
{
	(void)priv;
	(void)gain;
	if (!src || !buf || size < 2)
		return;
	chimera_audio_src_t *s = (chimera_audio_src_t *)src;
	if (!s->active)
		return;
	const int16_t *inBuf = (const int16_t *)buf;
	const int pairs = size / 2;

	if (s->rate == OUT_RATE) {
		for (int i = 0; i < pairs; i++) {
			const uint64_t pos = s->baseOut + s->out + MIX_DELAY;
			if (pos >= g_readPos && pos < g_readPos + RING) {
				int32_t *r = &g_ring[(pos & RING_MASK) * 2];
				r[0] += inBuf[i * 2];
				r[1] += inBuf[i * 2 + 1];
			}
			s->out++;
		}
		s->prev[0] = inBuf[(pairs - 1) * 2];
		s->prev[1] = inBuf[(pairs - 1) * 2 + 1];
		s->in += (uint64_t)pairs;
		return;
	}

	const uint64_t first = s->in;
	const uint64_t last  = s->in + (uint64_t)pairs - 1;
	for (;;) {
		const uint64_t num  = s->out * (uint64_t)s->rate;
		const uint64_t j    = num / OUT_RATE;
		const uint64_t frac = num % OUT_RATE;
		if (j >= last)
			break;
		int16_t a[2], b[2];
		for (int c = 0; c < 2; c++) {
			a[c] = (j + 1 == first || j < first) ? s->prev[c] : inBuf[(j - first) * 2 + c];
			b[c] = inBuf[(j + 1 - first) * 2 + c];
		}
		const uint64_t pos = s->baseOut + s->out + MIX_DELAY;
		if (pos >= g_readPos && pos < g_readPos + RING) {
			int32_t *r = &g_ring[(pos & RING_MASK) * 2];
			for (int c = 0; c < 2; c++)
				r[c] += (int32_t)(((int64_t)a[c] * (int64_t)(OUT_RATE - frac) +
				                   (int64_t)b[c] * (int64_t)frac) / OUT_RATE);
		}
		s->out++;
	}
	s->prev[0] = inBuf[(pairs - 1) * 2];
	s->prev[1] = inBuf[(pairs - 1) * 2 + 1];
	s->in += (uint64_t)pairs;
}

const sound_backend_t sound_backend_openal = {
	.name           = "Chimera",
	.internal_name  = "chimera",
	.give_buffer    = chimera_snd_give_buffer,
	.init_source    = chimera_snd_init_source,
	.close_source   = chimera_snd_close_source,
	.replace_source = chimera_snd_replace_source,
	.init           = chimera_snd_init,
	.close          = chimera_snd_close,
};
