/*
 * zlib as curl sees it in Nintendo's SDK: the game links its own zlib 1.2.3,
 * but curl was compiled against the SDK's 1.2.11 header, whose version string
 * it hands to inflateInit (the z_stream layout is the same).
 */
#include "Contrib/Contrib/Zlib/zlib.h"
#undef ZLIB_VERSION
#define ZLIB_VERSION "1.2.11.f-NINTENDO-SDK-v1"
