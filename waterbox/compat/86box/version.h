/* Written from upstream's src/include/86box/version.h.in as its CMake writes it for the
 * pinned PCBox commit. Moves with the upstream version the core builds. */
#ifndef EMU_VERSION_H
#define EMU_VERSION_H

#define _LSTR(s) L ## s
#define LSTR(s) _LSTR(s)

/* Version info. */
#define EMU_NAME    "PCBox"
#define EMU_NAME_W  LSTR(EMU_NAME)

#define EMU_VERSION       "6.0"
#define EMU_VERSION_W     LSTR(EMU_VERSION)
#define EMU_VERSION_EX    "3.50" /* frozen due to IDE re-detection behavior on Windows */
#define EMU_VERSION_MAJ   6
#define EMU_VERSION_MIN   0
#define EMU_VERSION_PATCH 0

/* #undef EMU_BUILD */
#define EMU_BUILD_NUM      0
/* #undef EMU_GIT_HASH */

#define EMU_VERSION_SUFFIX ""
#define EMU_VERSION_ROMS_SUFFIX ""

#ifdef EMU_BUILD
# define EMU_BUILD_W        LSTR(EMU_BUILD)
# define EMU_VERSION_FULL   EMU_VERSION EMU_VERSION_SUFFIX " [" EMU_BUILD "]"
# define EMU_VERSION_FULL_W EMU_VERSION_W L" [" EMU_BUILD_W L"]"
#else
# define EMU_VERSION_FULL   EMU_VERSION EMU_VERSION_SUFFIX
# define EMU_VERSION_FULL_W EMU_VERSION_W
#endif
#ifdef EMU_GIT_HASH
# define EMU_GIT_HASH_W LSTR(EMU_GIT_HASH)
#endif

#define COPYRIGHT_YEAR "2026"

/* Web URL info. */
#define EMU_SITE       "pcbox-emu.xyz"
#define EMU_SITE_W     LSTR(EMU_SITE)
#ifdef RELEASE_BUILD
# define EMU_ROMS_URL  "https://github.com/PCBox/roms/releases/v6.0"
# define EMU_DOCS_URL  "https://86box.readthedocs.io/en/v6.0/"
#else
# define EMU_ROMS_URL  "https://github.com/PCBox/roms/releases/latest"
# define EMU_DOCS_URL  "https://86box.readthedocs.io"
#endif
#define EMU_ROMS_URL_W LSTR(EMU_ROMS_URL)
#define EMU_DOCS_URL_W LSTR(EMU_DOCS_URL)

#endif /*EMU_VERSION_H*/
