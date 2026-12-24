/* zlib.h - a stand-in for zlib's header, for the core's build only.
 *
 * PCBox uses zlib in two places: cdrom_image.c inflates the header of an
 * encrypted Alcohol 120% / Daemon Tools image (.mdx, or an .mds whose tracks
 * are encrypted), and qcow2.c compresses/decompresses qcow2 clusters. The core
 * does not carry zlib; inflateInit/inflateInit2/deflateInit2 fail cleanly. */
#ifndef CHIMERA_ZLIB_STUB_H
#define CHIMERA_ZLIB_STUB_H

#define Z_NULL 0
#define Z_OK 0
#define Z_STREAM_END 1
#define Z_NO_FLUSH 0
#define Z_FINISH 4
#define Z_STREAM_ERROR (-2)
#define Z_BUF_ERROR (-5)
#define Z_DEFAULT_COMPRESSION (-1)
#define Z_DEFLATED 8
#define Z_DEFAULT_STRATEGY 0

typedef unsigned int uInt;
typedef unsigned char Bytef;

typedef struct {
	const unsigned char *next_in;
	uInt avail_in;
	unsigned char *next_out;
	uInt avail_out;
	unsigned long total_out;
	void *zalloc, *zfree, *opaque;
} z_stream;

static inline int inflateInit(z_stream *s) { (void)s; return Z_STREAM_ERROR; }
static inline int inflateInit2(z_stream *s, int windowBits) { (void)s; (void)windowBits; return Z_STREAM_ERROR; }
static inline int inflate(z_stream *s, int flush) { (void)s; (void)flush; return Z_STREAM_ERROR; }
static inline int inflateEnd(z_stream *s) { (void)s; return Z_STREAM_ERROR; }
static inline int deflateInit2(z_stream *s, int level, int method, int windowBits, int memLevel, int strategy)
{
	(void)s; (void)level; (void)method; (void)windowBits; (void)memLevel; (void)strategy;
	return Z_STREAM_ERROR;
}
static inline int deflate(z_stream *s, int flush) { (void)s; (void)flush; return Z_STREAM_ERROR; }
static inline int deflateEnd(z_stream *s) { (void)s; return Z_STREAM_ERROR; }

#endif
